# -*- coding: utf-8 -*-
"""Mesure du document hiérarchique (outil de développement, sans effet sur les cours).

Pour chaque PDF : extraction habituelle (OCRService) puis CourseDocumentBuilder,
avec le moteur demandé (« auto » = Docling si prêt, « pipeline » = chaîne actuelle).

Écrit models/titles/document_<tag>.json : document complet par PDF, blocs bruts
(pour rejouer l'assemblage hors ligne), durées et mesures de fidélité :
  - coverage_native   : part des mots du texte natif du PDF (PyMuPDF) présents
                        dans le document affiché (pages avec couche texte) ;
  - coverage_pipeline : idem par rapport au texte extrait par la chaîne
                        actuelle (inclut l'OCR des pages scannées) ;
  - extra_words       : mots du document absents du texte de référence
                        (contrôle : rien d'inventé) ;
  - order_ratio       : similarité de l'ORDRE des mots (difflib) entre le texte
                        de référence et le document (ordre de lecture).
"""
from __future__ import annotations

import difflib
import importlib
import json
import re
import shutil
import tempfile
import time
import unicodedata
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / "models" / "titles"
_WORD = re.compile(r"[a-z0-9]+")


def _words(text: str) -> list[str]:
    s = unicodedata.normalize("NFKD", (text or "").lower())
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    return [w for w in _WORD.findall(s) if len(w) > 1 or w.isdigit()]


def _document_words(doc: dict) -> list[str]:
    out: list[str] = []
    for b in doc.get("blocks", []):
        parts = [b.get("text") or "", b.get("caption") if isinstance(b.get("caption"), str) else ""]
        parts += [it.get("text", "") for it in b.get("items") or []]
        parts += [" ".join(r) for r in b.get("rows") or []]
        for p in parts:
            out += _words(p)
    return out


def _coverage(ref: list[str], got: list[str]) -> tuple[float | None, float | None]:
    if not ref:
        return None, None
    rc, gc = Counter(ref), Counter(got)
    kept = sum(min(n, gc[w]) for w, n in rc.items())
    extra = sum(max(0, n - rc[w]) for w, n in gc.items())
    return round(kept / len(ref), 4), round(extra / max(len(got), 1), 4)


def _order(ref: list[str], got: list[str], limit: int = 12000) -> float | None:
    if not ref or not got:
        return None
    sm = difflib.SequenceMatcher(None, ref[:limit], got[:limit], autojunk=False)
    matched = sum(m.size for m in sm.get_matching_blocks())
    return round(matched / max(1, min(len(ref[:limit]), len(got[:limit]))), 4)


def _native_words(pdf: Path) -> list[str]:
    import fitz

    out: list[str] = []
    with fitz.open(pdf) as d:
        for page in d:
            out += _words(page.get_text() or "")
    return out


def run(upload_ids: list[str], tag: str, engine: str = "auto", single_read: bool = True) -> Path:
    """`single_read=False` : ancienne façon (le PDF est rouvert à l'étape 8),
    pour vérifier que la lecture unique donne exactement le même résultat."""
    from app.evaluation.title_dump import reload_pipeline

    reload_pipeline()
    import app.services.course_document as course_document
    course_document = importlib.reload(course_document)
    from app.core.config import settings
    from app.services.ocr_service import OCRService

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    status = OUT_DIR / f"document_{tag}.status"
    old = getattr(settings, "docling_enabled", True)
    results: dict = {"tag": tag, "engine": engine, "single_read": single_read, "docs": {}}
    try:
        settings.docling_enabled = engine != "pipeline"
        ocr = OCRService()
        for k, uid in enumerate(upload_ids, 1):
            status.write_text(f"{k}/{len(upload_ids)} {uid}", encoding="utf-8")
            src = ROOT / settings.upload_dir / uid / "original.pdf"
            if not src.exists():
                results["docs"][uid] = {"error": "introuvable"}
                continue
            work = f"_doc_eval_{k}"
            with tempfile.TemporaryDirectory() as tmp:
                pdf = Path(tmp) / work / "original.pdf"
                pdf.parent.mkdir(parents=True)
                shutil.copy2(src, pdf)
                t = time.time()
                try:
                    extracted = ocr.extract_document(pdf, "application/pdf", keep_pdf_facts=single_read)
                    t_ocr = time.time() - t
                    doc = course_document.CourseDocumentBuilder().build(
                        pdf, extracted.pages, work, "", keep_raw=True, facts=extracted.pdf_facts)
                    t_doc = time.time() - t - t_ocr
                    raw = doc.pop("_raw", None)
                    got = _document_words(doc)
                    native = _native_words(pdf)
                    pipeline_ref: list[str] = []
                    for page in extracted.pages:
                        pipeline_ref += _words(getattr(page, "text", "") or "")
                    cov_n, extra_n = _coverage(native, got)
                    cov_p, extra_p = _coverage(pipeline_ref, got)
                    results["docs"][uid] = {
                        "document": doc, "raw": raw,
                        "seconds_ocr": round(t_ocr, 1), "seconds_document": round(t_doc, 1),
                        "fidelity": {
                            "words_document": len(got), "words_native": len(native),
                            "words_pipeline": len(pipeline_ref),
                            "coverage_native": cov_n, "extra_vs_native": extra_n,
                            "coverage_pipeline": cov_p, "extra_vs_pipeline": extra_p,
                            "order_native": _order(native, got), "order_pipeline": _order(pipeline_ref, got),
                        },
                    }
                except Exception as exc:  # noqa: BLE001
                    import traceback
                    results["docs"][uid] = {"error": f"{type(exc).__name__}: {exc}",
                                            "trace": traceback.format_exc()[-3000:]}
                finally:
                    shutil.rmtree(ROOT / settings.results_dir / "images" / work, ignore_errors=True)
    finally:
        settings.docling_enabled = old
    out = OUT_DIR / f"document_{tag}.json"
    out.write_text(json.dumps(results, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    status.write_text("done", encoding="utf-8")
    return out
