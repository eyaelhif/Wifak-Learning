# -*- coding: utf-8 -*-
"""OCR 5 : avant / après sur des pages lues comme des scans (outil de dev).

Les 92 pages de mesure (models/titles/compare_t150.json) sont rendues en image
à 150 dpi, comme un scan, puis lues par Tesseract avec le réglage
`ocr_scan_fixes` désactivé (avant) puis activé (après). La couche texte du PDF
sert de référence : on compte les mots de la référence retrouvés (rappel) et
la part des mots lus qui sont justes (précision).

Variantes :
  normale       les pages telles quelles (vérifie qu'on ne casse rien) ;
  tournée 90 / tournée 180 / négatif : pages TOURNÉES ou INVERSÉES ARTIFICIELLEMENT
                (aucun vrai scan tourné dans les cours de mesure) — à présenter comme tel.
Les cours ne sont jamais modifiés.

    .venv\\Scripts\\python -m scripts.compare_scans            (≈ 15-25 min)
    .venv\\Scripts\\python -m scripts.compare_scans rapide     (≈ 5 min)
Résultat : models/ocr/ocr5_scans.md (+ .json)
"""
from __future__ import annotations

import json
import re
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUT = ROOT / "models" / "ocr"


def words(text: str) -> Counter:
    return Counter(w for w in re.findall(r"\w+", (text or "").lower()) if len(w) >= 2 and not w.isdigit())


def score(ref: Counter, got: Counter) -> tuple[float, float]:
    common = sum((ref & got).values())
    return (100.0 * common / max(sum(ref.values()), 1), 100.0 * common / max(sum(got.values()), 1))


def main() -> None:
    import fitz
    from PIL import Image, ImageOps

    from app.core.config import settings
    from app.services.ocr_service import OCRService

    quick = "rapide" in sys.argv[1:]
    listed = json.loads((ROOT / "models" / "titles" / "compare_t150.json").read_text(encoding="utf-8"))["pages"]
    ocr = OCRService()
    pages = []
    for item in listed:
        pdf = ROOT / settings.upload_dir / item["upload"] / "original.pdf"
        if not pdf.exists():
            continue
        with fitz.open(pdf) as doc:
            if not 1 <= int(item["page"]) <= len(doc):
                continue
            page = doc[int(item["page"]) - 1]
            ref = page.get_text() or ""
            pix = page.get_pixmap(matrix=fitz.Matrix(150 / 72, 150 / 72), alpha=False)
            image = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        if sum(words(ref).values()) >= 5:
            pages.append({"upload": item["upload"], "page": int(item["page"]), "ref": ref, "image": image})
    rich = [p for p in pages if sum(words(p["ref"]).values()) >= 30]
    n_all, n_sub = (30, 10) if quick else (len(pages), 30)
    variants = [
        ("normale", pages[:n_all], lambda im: im),
        ("tournée 90", rich[:n_sub], lambda im: im.rotate(90, expand=True)),
        ("tournée 180", rich[:n_sub], lambda im: im.rotate(180, expand=True)),
        ("négatif", rich[:n_sub], lambda im: ImageOps.invert(im)),
    ]
    old = getattr(settings, "ocr_scan_fixes", True)
    out: dict = {"variants": {}}
    total = sum(len(v[1]) for v in variants) * 2
    done = 0
    try:
        for name, items, make in variants:
            rows = []
            for p in items:
                image = make(p["image"])
                row = {"upload": p["upload"], "page": p["page"]}
                ref = words(p["ref"])
                for flag, label in ((False, "avant"), (True, "apres")):
                    settings.ocr_scan_fixes = flag
                    t = time.time()
                    result = ocr._ocr_page_lines(image, engine="tesseract")
                    text = " ".join(s["text"] for s in result["segments"])
                    rec, prec = score(ref, words(text))
                    row[label] = {"rappel": round(rec, 1), "precision": round(prec, 1),
                                  "secondes": round(time.time() - t, 2),
                                  "rotation": result.get("rotation", 0),
                                  "zones_foncees": sum(1 for s in result["segments"] if s["key"][0] >= 1000)}
                    row[label + "_mots"] = words(text)
                    done += 1
                    print(f"\r{done}/{total} {name:12s}", end="", flush=True)
                gained = sorted((row["apres_mots"] - row["avant_mots"]) & ref)[:12]
                lost = sorted((row["avant_mots"] - row["apres_mots"]) & ref)[:12]
                row["gagnes"], row["perdus"] = gained, lost
                del row["avant_mots"], row["apres_mots"]
                rows.append(row)
            out["variants"][name] = rows
    finally:
        settings.ocr_scan_fixes = old
    print()

    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "ocr5_scans.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    md = ["# OCR 5 : pages lues comme des scans, avant / après", "",
          "Référence : couche texte du PDF. Rappel = mots de la référence retrouvés ; "
          "précision = mots lus qui sont justes. Variantes « tournée » et « négatif » : "
          "pages transformées ARTIFICIELLEMENT.", "",
          "| variante | pages | rappel avant | rappel après | précision avant | précision après "
          "| s/page avant | s/page après | pages redressées | zones foncées relues |",
          "|---|---|---|---|---|---|---|---|---|---|"]

    def mean(rows, label, key):
        return sum(r[label][key] for r in rows) / max(len(rows), 1)

    for name, rows in out["variants"].items():
        md.append(f"| {name} | {len(rows)} | {mean(rows, 'avant', 'rappel'):.1f} % | {mean(rows, 'apres', 'rappel'):.1f} % "
                  f"| {mean(rows, 'avant', 'precision'):.1f} % | {mean(rows, 'apres', 'precision'):.1f} % "
                  f"| {mean(rows, 'avant', 'secondes'):.1f} | {mean(rows, 'apres', 'secondes'):.1f} "
                  f"| {sum(1 for r in rows if r['apres']['rotation'])} "
                  f"| {sum(1 for r in rows if r['apres']['zones_foncees'])} |")
    md += ["", "## Pages qui changent (rappel ± 2 points ou plus), à relire", ""]
    for name, rows in out["variants"].items():
        for r in rows:
            delta = r["apres"]["rappel"] - r["avant"]["rappel"]
            if abs(delta) < 2:
                continue
            md.append(f"- **{name}** {r['upload'][:8]} p{r['page']} : rappel {r['avant']['rappel']} → "
                      f"{r['apres']['rappel']} %"
                      + (f" · redressée {r['apres']['rotation']}°" if r["apres"]["rotation"] else "")
                      + (f" · {r['apres']['zones_foncees']} ligne(s) relue(s) en négatif" if r["apres"]["zones_foncees"] else "")
                      + (f" · gagnés : {', '.join(r['gagnes'])}" if r["gagnes"] else "")
                      + (f" · **perdus** : {', '.join(r['perdus'])}" if r["perdus"] else ""))
    (OUT / "ocr5_scans.md").write_text("\n".join(md), encoding="utf-8")
    print("\n".join(md[4:6 + len(out["variants"])]))
    print("Détail :", OUT / "ocr5_scans.md")


if __name__ == "__main__":
    main()
