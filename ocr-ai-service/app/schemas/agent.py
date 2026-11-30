# -*- coding: utf-8 -*-
"""Requête et réponse de l'agent conversationnel (route /api/v1/agent/chat)."""
from typing import Any

from pydantic import BaseModel, Field


class AgentCourse(BaseModel):
    """Cours publié : identifiant de l'analyse (service IA), identifiant du cours (base), titre."""
    python_course_id: str
    course_id: int | str | None = None
    title: str | None = None


class AgentCourseProgress(BaseModel):
    """Progression de l'apprenant dans un cours (fournie par le backend, jamais par le navigateur)."""
    course_id: int | str | None = None
    python_course_id: str | None = None
    title: str | None = None
    progress: int = 0
    completed: bool = False
    quiz_total: int | None = None
    quiz_answered: int | None = None
    quiz_correct: int | None = None
    quiz_answers: dict[str, str] | None = None
    time_spent_seconds: int | None = None
    last_accessed: str | None = None


class AgentUser(BaseModel):
    identified: bool = False
    name: str | None = None
    progress: list[AgentCourseProgress] = Field(default_factory=list)


class AgentChatRequest(BaseModel):
    message: str = Field(min_length=2, max_length=1000)
    # conversation (mémoire de l'agent) ; le backend le préfixe par l'identifiant de l'utilisateur
    thread_id: str = Field(pattern=r"^[A-Za-z0-9_.:-]{6,120}$")
    courses: list[AgentCourse] = Field(default_factory=list)
    scope_course: AgentCourse | None = None       # assistant d'un cours : recherche dans ce cours seulement
    user: AgentUser | None = None


class AgentLink(BaseModel):
    course_id: int | str | None = None
    python_course_id: str | None = None
    title: str | None = None


class AgentSource(BaseModel):
    type: str = "course_passage"
    title: str | None = None
    content: str = ""
    page: int | None = None
    confidence: float | None = None
    course_id: int | str | None = None
    course_title: str | None = None


class AgentChatResponse(BaseModel):
    question: str
    standalone_question: str | None = None
    answer: str
    found: bool
    mode: str                     # llm | not_found | failed | catalog | info
    intent: str | None = None     # cours | catalogue | progression | recommandation | salutation
    course: AgentLink | None = None
    sources: list[AgentSource] = Field(default_factory=list)
    related: list[AgentLink] = Field(default_factory=list)
    thread_id: str | None = None
    seconds: float | None = None
    detail: dict[str, Any] = Field(default_factory=dict)
