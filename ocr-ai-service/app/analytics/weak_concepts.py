# -*- coding: utf-8 -*-
"""Phase 10 — Concepts faibles d'un apprenant, avec la page du cours à réviser.

Un concept est « faible » si son niveau est WEAK (score lissé < 0,50). On renvoie aussi
les concepts « à consolider » (LEARNING, score < 0,65). Pour chaque concept : score,
nombre de réponses, tendance, et les pages du cours où la notion est expliquée
(tirées de la traçabilité des questions ratées) pour guider la révision.
"""
from __future__ import annotations

from collections import Counter
from datetime import datetime

try:
    from app.analytics.mastery import concept_key, concept_mastery
except Exception:  # noqa: BLE001
    raise

CONSOLIDATE_BELOW = 0.65


def weak_concepts(answers: list[dict], now: datetime | None = None, limit: int = 10,
                  include_learning: bool = True) -> list[dict]:
    mastery = concept_mastery(answers, now)
    wrong_pages: dict[str, Counter] = {}
    for a in answers:
        if not int(a["correct"]):
            wrong_pages.setdefault(concept_key(a.get("concept")), Counter())[(a.get("course_id"), a.get("page"))] += 1
    out = []
    for key, m in mastery.items():
        if m["level"] == "WEAK" or (include_learning and m["level"] == "LEARNING" and m["score"] < CONSOLIDATE_BELOW):
            pages = [{"course_id": c, "page": p} for (c, p), _ in wrong_pages.get(key, Counter()).most_common(3)]
            out.append({**m, "concept_key": key, "status": "faible" if m["level"] == "WEAK" else "à consolider",
                        "revise": pages})
    out.sort(key=lambda m: (m["level"] != "WEAK", m["score"], -m["n"]))
    return out[:limit]
