# -*- coding: utf-8 -*-
"""Agent conversationnel (LangGraph) : réponse classique (JSON) ou en direct (NDJSON)."""
import json
import threading

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from app.chat.course_chatbot import stream_events
from app.core.config import settings
from app.core.logging import logger
from app.schemas.agent import AgentChatRequest, AgentChatResponse

router = APIRouter()

_AGENT = None
_AGENT_LOCK = threading.Lock()
_STREAM_HEADERS = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}


def get_agent():
    """Agent unique, construit à la première question avec le chatbot du service (mêmes index)."""
    global _AGENT
    with _AGENT_LOCK:
        if _AGENT is None:
            from app.agent.graph import CourseAgent
            from app.api.v1.routes.courses import get_course_analysis_service
            memory = settings.results_dir.parent / "agent_memory.sqlite"
            _AGENT = CourseAgent(get_course_analysis_service().chatbot, memory_path=memory)
        return _AGENT


def _run(request: AgentChatRequest) -> dict:
    result = get_agent().run(
        request.message, request.thread_id,
        courses=[c.model_dump() for c in request.courses],
        scope_course=request.scope_course.model_dump() if request.scope_course else None,
        user=request.user.model_dump() if request.user else None)
    detail = result.get("detail") or {}
    logger.info("agent_chat", thread=request.thread_id[-12:], intent=result.get("intent"), mode=result.get("mode"),
                course=(result.get("course") or {}).get("title"), attempts=detail.get("attempts"),
                llm_status=detail.get("llm_status"), llm_error=detail.get("llm_error"), seconds=result.get("seconds"),
                standalone=result.get("standalone_question"))
    return AgentChatResponse(**result).model_dump(mode="json")


def _missing_langgraph() -> str | None:
    try:
        import langgraph  # noqa: F401
        return None
    except ImportError:
        from app.agent.graph import INSTALL_HINT
        return INSTALL_HINT


@router.post("/chat", response_model=AgentChatResponse)
def agent_chat(request: AgentChatRequest) -> dict:
    missing = _missing_langgraph()
    if missing:
        raise HTTPException(status_code=503, detail=missing)
    return _run(request)


@router.post("/chat/stream")
def agent_chat_stream(request: AgentChatRequest) -> StreamingResponse:
    """Événements NDJSON (voir stream_events) : status, course, reset, draft, line, drop, final, error."""
    missing = _missing_langgraph()
    if missing:
        def error():
            yield json.dumps({"type": "error", "message": missing}, ensure_ascii=False) + "\n"
        return StreamingResponse(error(), media_type="application/x-ndjson", headers=_STREAM_HEADERS)
    return StreamingResponse(stream_events(lambda: _run(request)), media_type="application/x-ndjson",
                             headers=_STREAM_HEADERS)
