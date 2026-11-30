# -*- coding: utf-8 -*-
"""Extraction des titres par la VRAIE chaîne d'analyse (outil de mesure, sans effet sur les cours).

Pour chaque PDF demandé : OCRService.extract_document (couche texte native ou Tesseract) puis
CourseStructureAnalyzer.analyze, exactement comme lors de l'import d'un cours. On enregistre, page
par page, les lignes reconnues comme titres (niveau 1 ou 2), le titre de cours détecté et la façon
dont la page a été lue (texte natif ou OCR). Le PDF est copié dans un dossier temporaire et les
images produites sont supprimées à la fin : les cours existants ne sont jamais modifiés.

    python -m app.evaluation.title_dump --tag avant [--force-ocr] <id_upload> ...
"""
from __future__ import annotations

import argparse
import asyncio
import json
import shutil
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / "models" / "titles"


def reload_pipeline() -> None:
    """Recharge le code d'extraction (outil de développement uniquement) pour
    mesurer une modification sans redémarrer le service."""
    import importlib
    import sys
    names = sorted(n for n in sys.modules if n.startswith("app.services.ocr."))
    names += ["app.services.text_cleaner", "app.services.ocr_service",
              "app.services.structure_analyzer"]
    for name in names:
        module = sys.modules.get(name)
        if module is not None:
            importlib.reload(module)


def _diag_lines(pdf: Path, pages: list[int]) -> dict:
    """Lignes brutes de la couche texte (taille, police, gras) des pages demandées."""
    import fitz
    out: dict = {}
    with fitz.open(pdf) as doc:
        for n in pages:
            if not 1 <= n <= len(doc):
                continue
            rows = []
            for block in doc[n - 1].get_text("dict").get("blocks", []):
                for line in block.get("lines", []):
                    spans = [s for s in line.get("spans", []) if (s.get("text") or "").strip()]
                    if not spans:
                        continue
                    rows.append({
                        "text": " ".join(s["text"].strip() for s in spans)[:120],
                        "size": round(max(s.get("size", 0) for s in spans), 1),
                        "font": spans[0].get("font", ""),
                        "bold": all(bool(s.get("flags", 0) & 16) for s in spans),
                        "bbox": [round(v) for v in line.get("bbox", [0, 0, 0, 0])],
                    })
            out[n] = rows
    return out


def dump(upload_ids: list[str], tag: str, force_ocr: bool = False,
         diag: dict | None = None) -> Path:
    reload_pipeline()
    from app.core.config import settings
    from app.services.ocr_service import OCRService
    from app.services.structure_analyzer import CourseStructureAnalyzer

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    status = OUT_DIR / f"run_{tag}.status"
    ocr = OCRService()
    analyzer = CourseStructureAnalyzer()
    old_pref = settings.prefer_pdf_text_layer
    results = {"tag": tag, "force_ocr": force_ocr, "docs": {}}
    t0 = time.time()
    try:
        if force_ocr:
            settings.prefer_pdf_text_layer = False
        for k, uid in enumerate(upload_ids, 1):
            src = ROOT / settings.upload_dir / uid / "original.pdf"
            if not src.exists():
                results["docs"][uid] = {"error": "introuvable"}
                continue
            status.write_text(f"{k}/{len(upload_ids)} {uid}", encoding="utf-8")
            work_name = f"_titles_eval_{tag}_{k}"
            with tempfile.TemporaryDirectory() as tmp:
                pdf = Path(tmp) / work_name / "original.pdf"
                pdf.parent.mkdir(parents=True)
                shutil.copy2(src, pdf)
                t = time.time()
                try:
                    doc = ocr.extract_document(pdf, "application/pdf")
                    structure = asyncio.run(analyzer.analyze(doc.cleaned_text, doc.pages))
                except Exception as exc:  # noqa: BLE001
                    results["docs"][uid] = {"error": str(exc)}
                    continue
                finally:
                    shutil.rmtree(ROOT / settings.results_dir / "images" / work_name, ignore_errors=True)
            pages = {}
            wanted = (diag or {}).get(uid) or []
            elements_of = {}
            for p in doc.pages:
                if p.page_number in wanted:
                    elements_of[p.page_number] = [
                        {k: e.get(k) for k in ("kind", "level", "text", "bold") if e.get(k) is not None}
                        for e in (p.elements or [])
                    ]
                heads = [{"text": e.get("text", ""), "level": e.get("level", 0)}
                         for e in (p.elements or []) if e.get("text") and e.get("level")]
                pages[p.page_number] = {"ocr": p.confidence < 99.0, "headings": heads,
                                        "n_text": sum(1 for e in (p.elements or []) if e.get("text"))}
            blocks = [{"type": b.type, "title": b.title, "page": b.page}
                      for b in structure["structured_content"] if b.type in ("chapter_title", "subchapter_title")]
            results["docs"][uid] = {"title": structure.get("title"), "pages": pages, "blocks": blocks,
                                    "seconds": round(time.time() - t, 1)}
            if wanted:
                results["docs"][uid]["diag"] = {
                    "lines": _diag_lines(src, wanted), "elements": elements_of,
                }
    finally:
        settings.prefer_pdf_text_layer = old_pref
    results["seconds"] = round(time.time() - t0, 1)
    out = OUT_DIR / f"run_{tag}.json"
    out.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    status.write_text("done", encoding="utf-8")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", required=True)
    ap.add_argument("--force-ocr", action="store_true")
    ap.add_argument("uploads", nargs="+")
    a = ap.parse_args()
    print(dump(a.uploads, a.tag, a.force_ocr))


if __name__ == "__main__":
    main()
