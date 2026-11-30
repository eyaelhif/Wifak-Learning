# -*- coding: utf-8 -*-
"""Diagnostic des titres (outil de dev) : pour chaque ligne cherchée, ce que
décide la détection des titres (taille, corps de la page, puce, gras, italique,
niveau calculé) et le niveau final dans les éléments de la page.

    .venv\\Scripts\\python -m scripts.diag_titres
Résultat : models/titles/diag_titres.json (le cours n'est jamais modifié).
"""
from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CASES = {
    # cours REST : annotations « @GET, @PUT… », « @Produces », « @GET » (pages 5 et 8)
    "ae253a11-91bf-4eff-86eb-4abcba47d517": ["@GET", "@PUT", "@POST", "@DELETE", "@Produces", "@Consumes"],
    # rapport SOX : titres en italique
    "1ffb6454-7965-42a4-adec-9aa6d668d2fb": ["Auditor Focus", "Sarbanes"],
}


def main() -> None:
    import sys
    sys.path.insert(0, str(ROOT))
    from app.core.config import settings
    from app.services.ocr_service import OCRService

    ocr = OCRService()
    log: list[dict] = []
    state = {"page": None}
    orig_tier = OCRService._line_tier
    orig_parse = OCRService._parse_lines

    def parse_lines(self, page, *a, **k):
        state["page"] = int(getattr(page, "number", -1)) + 1
        return orig_parse(self, page, *a, **k)

    def line_tier(self, size, body, marker, all_bold, bold_reliable, text, all_italic=False):
        res = orig_tier(self, size, body, marker, all_bold, bold_reliable, text, all_italic)
        if any(w.lower() in (text or "").lower() for w in state.get("words", [])):
            log.append({"page": state["page"], "text": text[:100], "size": round(size, 2), "body": round(body, 2),
                        "ratio": round(size / body, 2) if body else None, "marker": marker,
                        "all_bold": all_bold, "all_italic": all_italic, "bold_reliable": bold_reliable,
                        "tier": res})
        return res

    if len(sys.argv) > 2:  # .venv\\Scripts\\python -m scripts.diag_titres <id_upload> "mot 1" "mot 2"
        CASES.clear()
        CASES[sys.argv[1]] = sys.argv[2:]
    OCRService._line_tier = line_tier
    OCRService._parse_lines = parse_lines
    out: dict = {}
    try:
        for uid, words in CASES.items():
            src = ROOT / settings.upload_dir / uid / "original.pdf"
            if not src.exists():
                out[uid] = {"error": "introuvable"}
                continue
            state["words"] = words
            log.clear()
            with tempfile.TemporaryDirectory() as tmp:
                pdf = Path(tmp) / "_diag_titres" / "original.pdf"
                pdf.parent.mkdir(parents=True)
                shutil.copy2(src, pdf)
                try:
                    doc = ocr.extract_document(pdf, "application/pdf")
                finally:
                    shutil.rmtree(ROOT / settings.results_dir / "images" / "_diag_titres", ignore_errors=True)
            pages = sorted({r["page"] for r in log if r["page"]})
            final = {}
            for p in doc.pages:
                if p.page_number in pages:
                    final[p.page_number] = [
                        {"kind": e.get("kind"), "level": e.get("level"), "text": (e.get("text") or "")[:80]}
                        for e in (p.elements or []) if e.get("text")
                        and any(w.lower() in e.get("text", "").lower() for w in words)]
            out[uid] = {"tier_calls": list(log), "final": final}
    finally:
        OCRService._line_tier = orig_tier
        OCRService._parse_lines = orig_parse
    target = ROOT / "models" / "titles" / "diag_titres.json"
    target.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("Résultat :", target)


if __name__ == "__main__":
    main()
