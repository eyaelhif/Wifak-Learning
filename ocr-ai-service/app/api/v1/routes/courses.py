import re
from functools import lru_cache
from pathlib import Path

import fitz
from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import Response, StreamingResponse

from app.core.config import settings

from app.schemas.course import (AskAllRequest, AskAllResponse, AskRequest, AskResponse,
                                CourseAnalysisResponse, SearchResponse)
from app.services.course_analysis_service import CourseAnalysisService
from app.services import progress_tracker

router = APIRouter()


@lru_cache
def get_course_analysis_service() -> CourseAnalysisService:
    return CourseAnalysisService()


@router.post("/analyze", response_model=CourseAnalysisResponse)
async def analyze_course(
    file: UploadFile = File(...),
    source_course_id: str | None = Form(default=None),
    created_by: str | None = Form(default=None),
    job_id: str | None = Form(default=None),
    course_title: str | None = Form(default=None),
) -> CourseAnalysisResponse:
    service = get_course_analysis_service()
    return await service.analyze_upload(
        file=file, source_course_id=source_course_id, created_by=created_by, job_id=job_id,
        course_title=course_title,
    )


@router.post("/ask-all", response_model=AskAllResponse)
def ask_all_courses(request: AskAllRequest) -> AskAllResponse:
    """Assistant du catalogue : une question sur l'ensemble des cours publiés (liste envoyée par le backend)."""
    return get_course_analysis_service().ask_all(request.question, request.courses, request.top_k)


# Réponses en direct : NDJSON (un objet JSON par ligne), envoyé pendant la rédaction de la réponse
_STREAM_HEADERS = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}


@router.post("/ask-all/stream")
def ask_all_courses_stream(request: AskAllRequest) -> StreamingResponse:
    events = get_course_analysis_service().ask_all_stream(request.question, request.courses, request.top_k)
    return StreamingResponse(events, media_type="application/x-ndjson", headers=_STREAM_HEADERS)


@router.post("/{course_id}/ask/stream")
def ask_course_stream(course_id: str, request: AskRequest) -> StreamingResponse:
    events = get_course_analysis_service().ask_stream(course_id, request.question, request.top_k)
    return StreamingResponse(events, media_type="application/x-ndjson", headers=_STREAM_HEADERS)


@router.get("/progress/{job_id}")
def get_analysis_progress(job_id: str) -> dict:
    """Progression d'une analyse en cours (étape, pourcentage, page, temps restant)."""
    return progress_tracker.get(job_id)


@router.get("/{course_id}/analysis", response_model=CourseAnalysisResponse)
def get_analysis(course_id: str) -> CourseAnalysisResponse:
    return get_course_analysis_service().get_analysis(course_id)


@router.get("/{course_id}/search", response_model=SearchResponse)
def search_course(
    course_id: str,
    query: str = Query(min_length=2, max_length=500),
    top_k: int = Query(default=5, ge=1, le=10),
) -> SearchResponse:
    return get_course_analysis_service().search(course_id, query, top_k)


@router.post("/{course_id}/ask", response_model=AskResponse)
def ask_course(course_id: str, request: AskRequest) -> AskResponse:
    return get_course_analysis_service().ask(course_id, request.question, request.top_k)


# ── Support d'origine : pages du PDF importé, rendues en image ─────────────
# Utilisé par la relecture des diapositives (back office) : le formateur voit
# la page d'où vient chaque diapositive, sans le lecteur PDF du navigateur.
_UUID = re.compile(r"^[0-9a-fA-F-]{36}$")


def _source_pdf(course_id: str) -> Path:
    path = settings.upload_dir / course_id / "original.pdf"
    if not _UUID.match(course_id) or not path.is_file():
        raise HTTPException(status_code=404, detail="PDF d'origine introuvable")
    return path


@router.get("/{course_id}/source/pages")
def source_page_count(course_id: str) -> dict:
    with fitz.open(_source_pdf(course_id)) as doc:
        return {"pages": doc.page_count}


@router.get("/{course_id}/source/pages/{page}")
def source_page_image(course_id: str, page: int, zoom: float = Query(default=1.6, ge=0.5, le=3.0)) -> Response:
    with fitz.open(_source_pdf(course_id)) as doc:
        if not 1 <= page <= doc.page_count:
            raise HTTPException(status_code=404, detail="Page inexistante")
        png = doc[page - 1].get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False).tobytes("png")
    return Response(content=png, media_type="image/png", headers={"Cache-Control": "max-age=3600"})
