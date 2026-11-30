# -*- coding: utf-8 -*-
"""Comparaison des moteurs OCR (Tesseract / PaddleOCR) sur de vraies pages de cours.

Outil de mesure, sans effet sur les cours. Chaque page demandée est rendue en image (comme
un scan, à `dpi` points par pouce), lue par chaque moteur, puis passe par EXACTEMENT la même
détection des titres, du texte, des figures et des logos que lors d'un import. La couche texte
du PDF sert de référence pour le texte.

    POST /api/v1/dev/ocr_compare?tag=…   body {"pages": [{"upload": id, "page": n}, …],
                                               "engines": ["tesseract", "paddle"], "dpi": 150}
Résultat : models/titles/compare_<tag>.json
"""
from __future__ import annotations

import json
import time
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / "models" / "titles"


def compare(pages: list[dict], engines: list[str], tag: str, dpi: int = 150) -> Path:
    import fitz
    from PIL import Image

    from app.core.config import settings
    from app.evaluation.title_dump import reload_pipeline

    reload_pipeline()
    from app.services.ocr_service import OCRService

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    status = OUT_DIR / f"compare_{tag}.status"
    ocr = OCRService()
    out: dict = {"tag": tag, "dpi": dpi, "engines": engines, "pages": []}

    # 1. Lecture de chaque page par chaque moteur.
    read: dict[str, list[tuple[int, dict]]] = defaultdict(list)
    for n, item in enumerate(pages):
        uid, number = item["upload"], int(item["page"])
        status.write_text(f"lecture {n + 1}/{len(pages)}", encoding="utf-8")
        record = {"upload": uid, "page": number, "ref": "", "engines": {}}
        out["pages"].append(record)
        pdf = ROOT / settings.upload_dir / uid / "original.pdf"
        if not pdf.exists():
            record["error"] = "introuvable"
            continue
        with fitz.open(pdf) as doc:
            if not 1 <= number <= len(doc):
                record["error"] = "page absente"
                continue
            page = doc[number - 1]
            record["ref"] = page.get_text() or ""
            zoom = dpi / 72.0
            pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
            image = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        for engine in engines:
            t = time.time()
            try:
                result = ocr._ocr_page_lines(image, engine=engine)
            except Exception as exc:  # noqa: BLE001
                record["engines"][engine] = {"error": str(exc)}
                continue
            result["unit"] = 72.0 / dpi
            record["engines"][engine] = {"seconds": round(time.time() - t, 2),
                                         "used": result.get("engine"),
                                         "engine_error": result.get("engine_error", "")[:2000]}
            read[engine].append((len(out["pages"]) - 1, result))

    # 2. Titres, texte, figures : même traitement que l'import, document par document.
    for engine, items in read.items():
        status.write_text(f"analyse {engine}", encoding="utf-8")
        by_doc: dict[str, list[tuple[int, dict]]] = defaultdict(list)
        for index, result in items:
            by_doc[out["pages"][index]["upload"]].append((index, result))
        for doc_items in by_doc.values():
            ocr._ocr_assign_levels([r for _i, r in doc_items])
            for index, result in doc_items:
                elements, text = ocr._ocr_elements(result)
                entry = out["pages"][index]["engines"][engine]
                entry["headings"] = [{"text": e["text"], "level": e["level"]}
                                     for e in elements if e["kind"] == "heading"]
                entry["text"] = text
                entry["confidence"] = round(result.get("confidence", 0.0), 1)
                entry["layout"] = [
                    [r["label"], round(r["score"], 2), [round(v) for v in r["bbox"]]]
                    for r in result.get("layout") or []
                ]
                entry["figures"] = [
                    {"kind": f["kind"], "area": round(float(f["area"]), 3), "label": f.get("label", ""),
                     "bbox": [round(v) for v in f["bbox"]]}
                    for f in result.get("figures") or []
                ]
    target = OUT_DIR / f"compare_{tag}.json"
    target.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    status.write_text("done", encoding="utf-8")
    return target
