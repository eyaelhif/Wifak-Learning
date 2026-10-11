# -*- coding: utf-8 -*-
"""Phase 11 — Quiz adaptatif.

Choisit N questions dans la banque d'un cours (questions validées, Phase 9) en fonction
de l'état de l'apprenant (maîtrise par concept, Phase 10) :

1. **Répartition par niveau de maîtrise du concept** (quotas, redistribués si un groupe
   est vide) :
       WEAK 50 % · LEARNING 20 % · UNKNOWN 20 % (découverte) · MASTERED 10 % (révision)
2. **Difficulté cible selon le niveau** : un concept faible commence par des questions
   EASY puis MEDIUM ; un concept pas encore évalué ou en cours d'apprentissage vise
   MEDIUM (c'est la question la plus informative quand on ne sait pas encore : en
   théorie de la réponse à l'item, l'information est maximale quand la difficulté est
   proche du niveau) ; un concept maîtrisé vise HARD (montée en difficulté). La difficulté d'une question est sa
   difficulté **empirique** dès qu'elle a au moins 5 réponses (Phase 6), sinon a priori.
3. **Anti-répétition** : une question réussie il y a moins de 24 h est exclue ; les
   questions jamais vues passent avant les questions déjà vues ; au plus 2 questions
   par concept dans un même quiz (diversité).
4. **Ordre** : des plus faciles aux plus difficiles (mise en confiance).

Chaque question choisie porte la raison de son choix (explicabilité).
"""
from __future__ import annotations

import random
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

try:
    from app.analytics.mastery import _parse, concept_key, concept_mastery
    from app.ml.difficulty import empirical_difficulty
except Exception:  # noqa: BLE001
    raise

QUOTAS = {"WEAK": 0.5, "LEARNING": 0.2, "UNKNOWN": 0.2, "MASTERED": 0.1}
TARGET = {"WEAK": ["EASY", "MEDIUM", "HARD"], "LEARNING": ["MEDIUM", "EASY", "HARD"],
          "UNKNOWN": ["MEDIUM", "EASY", "HARD"], "MASTERED": ["HARD", "MEDIUM", "EASY"]}
MIN_ANSWERS_EMPIRICAL = 5
MAX_PER_CONCEPT = 2
NO_REPEAT_HOURS = 24
ORDER = {"EASY": 0, "MEDIUM": 1, "HARD": 2}


def effective_difficulty(q: dict, stats: dict | None) -> tuple[str, str]:
    """(niveau, source) : empirique si assez de réponses, sinon a priori."""
    prior = q.get("difficulty") or "MEDIUM"
    s = (stats or {}).get(q["question_id"])
    if s and s["n"] >= MIN_ANSWERS_EMPIRICAL:
        return empirical_difficulty(s["correct"], s["n"], prior)[0], "empirique"
    return prior, "a priori"


def _quota_counts(n: int, available: dict[str, int]) -> dict[str, int]:
    counts = {k: 0 for k in QUOTAS}
    remaining = n
    active = {k for k, v in available.items() if v > 0}
    while remaining > 0 and active:
        total = sum(QUOTAS[k] for k in active)
        progressed = False
        for k in sorted(active, key=lambda k: (-QUOTAS[k], k)):   # ordre stable (reproductibilité)
            share = max(1, round(remaining * QUOTAS[k] / total)) if remaining else 0
            take = min(share, available[k] - counts[k], remaining)
            if take > 0:
                counts[k] += take
                remaining -= take
                progressed = True
            if counts[k] >= available[k]:
                active.discard(k)
            if remaining == 0:
                break
        if not progressed:
            break
    return counts


def select_questions(bank: list[dict], answers: list[dict], n: int = 10, *, stats: dict | None = None,
                     now: datetime | None = None, seed: int | None = None) -> list[dict]:
    """bank : questions validées d'un ou plusieurs cours ; answers : historique de l'apprenant."""
    now = now or datetime.now(timezone.utc)
    rng = random.Random(seed)
    mastery = concept_mastery(answers, now)
    seen = Counter(a["question_id"] for a in answers)
    recent_ok = {a["question_id"] for a in answers
                 if int(a["correct"]) and now - _parse(a["answered_at"]) < timedelta(hours=NO_REPEAT_HOURS)}

    groups: dict[str, list[dict]] = defaultdict(list)
    for q in bank:
        if q["question_id"] in recent_ok:
            continue
        key = concept_key(q.get("concept"))
        m = mastery.get(key)
        lvl = m["level"] if m else "UNKNOWN"
        diff, src = effective_difficulty(q, stats)
        groups[lvl].append({**q, "_key": key, "_level": lvl, "_score": m["score"] if m else None,
                            "_diff": diff, "_diff_src": src, "_seen": seen[q["question_id"]], "_r": rng.random()})

    counts = _quota_counts(n, {k: len(v) for k, v in groups.items()})
    chosen, per_concept = [], Counter()
    for lvl, k in counts.items():
        pref = {d: i for i, d in enumerate(TARGET[lvl])}
        # concepts les plus faibles d'abord, jamais vues d'abord, difficulté cible d'abord
        cands = sorted(groups.get(lvl, []), key=lambda q: (q["_score"] if q["_score"] is not None else 0.5,
                                                            q["_seen"], pref.get(q["_diff"], 3), q["_r"]))
        taken = 0
        for q in cands:
            if taken >= k:
                break
            if per_concept[q["_key"]] >= MAX_PER_CONCEPT:
                continue
            per_concept[q["_key"]] += 1
            taken += 1
            chosen.append(q)
    # complète si les contraintes de diversité ont empêché d'atteindre n
    if len(chosen) < n:
        rest = [q for g in groups.values() for q in g if q not in chosen]
        rest.sort(key=lambda q: (q["_seen"], q["_r"]))
        chosen += rest[: n - len(chosen)]

    out = []
    for q in sorted(chosen, key=lambda q: (ORDER.get(q["_diff"], 1), q["_r"])):
        sc = "" if q["_score"] is None else f", score {q['_score']:.2f}"
        reason = {"WEAK": "concept faible", "LEARNING": "concept en cours d'apprentissage",
                  "UNKNOWN": "concept pas encore évalué", "MASTERED": "révision d'un concept maîtrisé"}[q["_level"]]
        clean = {k: v for k, v in q.items() if not k.startswith("_")}
        clean["adaptive"] = {"concept_level": q["_level"], "concept_score": q["_score"],
                             "difficulty": q["_diff"], "difficulty_source": q["_diff_src"],
                             "times_seen": q["_seen"],
                             "reason": f"{reason} ({q.get('concept') or q['_key']}{sc}) → question {q['_diff']} ({q['_diff_src']})"}
        out.append(clean)
    return out
