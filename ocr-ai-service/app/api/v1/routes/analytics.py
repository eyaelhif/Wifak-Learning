# -*- coding: utf-8 -*-
"""Maîtrise par notion d'un apprenant (app.analytics.mastery).

  POST /analytics/mastery   réponses d'UN apprenant -> état de chaque notion + notions à revoir

Le backend envoie les réponses aux quiz (notion, difficulté, correcte, date) ; rien n'est stocké ici.
"""
from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.analytics.mastery import MASTERED_FROM, MIN_EFFECTIVE_N, WEAK_BELOW, concept_mastery

router = APIRouter()

_LEVEL_ORDER = {"WEAK": 0, "LEARNING": 1, "MASTERED": 2, "UNKNOWN": 3}


class Answer(BaseModel):
    concept: str | None = None
    difficulty: str | None = None          # easy / medium / hard (casse indifférente)
    correct: bool
    answered_at: datetime
    course_id: str | None = None
    page: int | None = None


class MasteryRequest(BaseModel):
    answers: list[Answer] = Field(default_factory=list)


@router.post("/mastery")
def mastery(req: MasteryRequest) -> dict:
    answers = [{
        "concept": a.concept,
        "difficulty": (a.difficulty or "MEDIUM").strip().upper(),
        "correct": int(a.correct),
        "answered_at": a.answered_at.isoformat(),
        "course_id": a.course_id,
    } for a in req.answers]
    states = list(concept_mastery(answers).values()) if answers else []
    states.sort(key=lambda c: (_LEVEL_ORDER.get(c["level"], 9), c["score"]))
    return {
        "concepts": states,
        "weak_concepts": [c["concept"] for c in states if c["level"] == "WEAK"],
        "n_answers": len(answers),
        "thresholds": {"weak_below": WEAK_BELOW, "mastered_from": MASTERED_FROM,
                       "min_effective_n": MIN_EFFECTIVE_N},
    }
