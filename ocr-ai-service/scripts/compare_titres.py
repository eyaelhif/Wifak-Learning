# -*- coding: utf-8 -*-
"""Avant / après d'une correction des titres sur les 25 PDF de mesure (outil de dev).

Lance deux fois la VRAIE chaîne (extraction + chapitres) : réglage
`title_fixes_v2` désactivé (avant) puis activé (après), et liste, PDF par PDF,
les titres GAGNÉS et PERDUS, à relire. Les cours ne sont jamais modifiés.

    .venv\\Scripts\\python -m scripts.compare_titres
Résultat : models/titles/ocr4_diff.md
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUT = ROOT / "models" / "titles"


def heads(run: dict) -> dict:
    out = {}
    for uid, v in run["docs"].items():
        s = set()
        for p, info in (v.get("pages") or {}).items():
            for h in info.get("headings", []):
                s.add((int(p), h["level"], " ".join(h["text"].split())))
        out[uid] = {"heads": s, "title": v.get("title")}
    return out


def main() -> None:
    from app.core.config import settings
    from app.evaluation.title_dump import dump

    uploads = list(json.loads((OUT / "run_natif3.json").read_text(encoding="utf-8"))["docs"])
    old = getattr(settings, "title_fixes_v2", True)
    try:
        settings.title_fixes_v2 = False
        a = json.loads(dump(uploads, "ocr4_avant").read_text(encoding="utf-8"))
        settings.title_fixes_v2 = True
        b = json.loads(dump(uploads, "ocr4_apres").read_text(encoding="utf-8"))
    finally:
        settings.title_fixes_v2 = old
    A, Bh = heads(a), heads(b)
    lines = ["# OCR 4 : titres avant / après", ""]
    gained = lost = 0
    for uid in uploads:
        ga = sorted(Bh[uid]["heads"] - A[uid]["heads"])
        lo = sorted(A[uid]["heads"] - Bh[uid]["heads"])
        gained += len(ga)
        lost += len(lo)
        if not ga and not lo and A[uid]["title"] == Bh[uid]["title"]:
            continue
        lines.append(f"## {uid[:8]}")
        if A[uid]["title"] != Bh[uid]["title"]:
            lines.append(f"- titre du cours : « {A[uid]['title']} » → « {Bh[uid]['title']} »")
        for p, lvl, t in ga:
            lines.append(f"- **+ gagné** p{p} niveau {lvl} : {t}")
        for p, lvl, t in lo:
            lines.append(f"- **− perdu** p{p} niveau {lvl} : {t}")
        lines.append("")
    lines.insert(2, f"Titres gagnés : {gained} · titres perdus : {lost} · PDF : {len(uploads)}\n")
    (OUT / "ocr4_diff.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"Titres gagnés : {gained} · perdus : {lost}")
    print("Détail :", OUT / "ocr4_diff.md")


if __name__ == "__main__":
    main()
