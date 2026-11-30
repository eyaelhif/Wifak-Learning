# -*- coding: utf-8 -*-
"""Routes de développement : mesure de la détection des titres (app.evaluation.title_dump).

Réservées aux appels depuis l'ordinateur lui-même (127.0.0.1) ; elles ne modifient aucun cours.
  POST /dev/titles?tag=…&force_ocr=false   body {"uploads": [id, …]}  -> lance la mesure en arrière-plan
"""
from __future__ import annotations

import threading

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

router = APIRouter()


class TitleRun(BaseModel):
    uploads: list[str]
    # Pages à détailler ligne par ligne (taille, police, gras) : {"id": [n, …]}
    diag: dict[str, list[int]] = {}


@router.post("/titles")
def run_titles(req: TitleRun, request: Request, tag: str, force_ocr: bool = False) -> dict:
    host = request.client.host if request.client else ""
    if host not in ("127.0.0.1", "::1", "localhost"):
        raise HTTPException(status_code=403, detail="Réservé à l'ordinateur local.")
    if not tag.replace("_", "").replace("-", "").isalnum():
        raise HTTPException(status_code=400, detail="tag invalide")

    def job():
        # Rechargé à chaque appel : une modification du code de mesure (ou du
        # pipeline, voir `reload_pipeline`) est prise en compte sans
        # redémarrer le service.
        import importlib
        import app.evaluation.title_dump as title_dump
        title_dump = importlib.reload(title_dump)
        try:
            title_dump.dump(req.uploads, tag, force_ocr, diag=req.diag)
        except Exception as exc:  # noqa: BLE001
            from app.evaluation.title_dump import OUT_DIR
            (OUT_DIR / f"run_{tag}.status").write_text(f"error {exc}", encoding="utf-8")

    threading.Thread(target=job, daemon=True).start()
    return {"statut": "démarré", "tag": tag, "documents": len(req.uploads)}


class CompareRun(BaseModel):
    pages: list[dict]
    engines: list[str] = ["tesseract", "paddle"]
    dpi: int = 150


@router.post("/ocr_compare")
def run_compare(req: CompareRun, request: Request, tag: str) -> dict:
    """Compare les moteurs OCR (voir app/evaluation/ocr_compare.py)."""
    host = request.client.host if request.client else ""
    if host not in ("127.0.0.1", "::1", "localhost"):
        raise HTTPException(status_code=403, detail="Réservé à l'ordinateur local.")
    if not tag.replace("_", "").replace("-", "").isalnum():
        raise HTTPException(status_code=400, detail="tag invalide")

    def job():
        import importlib
        import app.evaluation.ocr_compare as ocr_compare
        ocr_compare = importlib.reload(ocr_compare)
        try:
            ocr_compare.compare(req.pages, req.engines, tag, req.dpi)
        except Exception as exc:  # noqa: BLE001
            (ocr_compare.OUT_DIR / f"compare_{tag}.status").write_text(f"error {exc}", encoding="utf-8")

    threading.Thread(target=job, daemon=True).start()
    return {"statut": "démarré", "tag": tag, "pages": len(req.pages)}


class DocumentRun(BaseModel):
    uploads: list[str]


@router.post("/document")
def run_document(req: DocumentRun, request: Request, tag: str, engine: str = "auto") -> dict:
    """Document hiérarchique de PDF déjà importés (voir app/evaluation/document_eval.py)."""
    host = request.client.host if request.client else ""
    if host not in ("127.0.0.1", "::1", "localhost"):
        raise HTTPException(status_code=403, detail="Réservé à l'ordinateur local.")
    if not tag.replace("_", "").replace("-", "").isalnum() or engine not in ("auto", "pipeline"):
        raise HTTPException(status_code=400, detail="paramètres invalides")

    def job():
        import importlib
        import app.evaluation.document_eval as document_eval
        document_eval = importlib.reload(document_eval)
        try:
            document_eval.run(req.uploads, tag, engine)
        except Exception as exc:  # noqa: BLE001
            (document_eval.OUT_DIR / f"document_{tag}.status").write_text(f"error {exc}", encoding="utf-8")

    threading.Thread(target=job, daemon=True).start()
    return {"statut": "démarré", "tag": tag, "documents": len(req.uploads), "engine": engine}
