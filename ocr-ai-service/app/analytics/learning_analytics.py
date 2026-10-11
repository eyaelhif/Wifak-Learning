# -*- coding: utf-8 -*-
"""Phase 12 — Learning analytics.

Apprenant (`user_performance`) :
  - score global, nombre de réponses, temps de réponse moyen ;
  - réussite par type de connaissance et par difficulté ;
  - maîtrise par concept (Phase 10) et concepts faibles ;
  - progression : réussite par jour + moyenne glissante sur les 10 dernières réponses.

Cours (`item_analysis`) — analyse des questions (théorie classique des tests) :
  - p = part de bonnes réponses (indice de difficulté empirique) et niveau empirique ;
  - accord entre difficulté a priori (règle Phase 6) et empirique ;
  - discrimination = corrélation point-bisériale entre la réussite à la question et le
    score de l'apprenant sur les autres questions (≥ 5 apprenants) : une question
    réussie surtout par les bons apprenants discrimine bien ; une corrélation négative
    signale une question suspecte (mal formulée, mauvaise réponse attendue…).
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime

try:
    from app.analytics.mastery import concept_mastery
    from app.analytics.weak_concepts import weak_concepts
    from app.ml.difficulty import empirical_difficulty
except Exception:  # noqa: BLE001
    raise


def _rate(lst: list[dict]) -> dict:
    n = len(lst)
    return {"n": n, "correct": sum(int(a["correct"]) for a in lst),
            "accuracy": round(sum(int(a["correct"]) for a in lst) / n, 3) if n else None}


def user_performance(answers: list[dict], now: datetime | None = None) -> dict:
    if not answers:
        return {"n_answers": 0, "accuracy": None, "by_type": {}, "by_difficulty": {}, "concepts": {},
                "weak_concepts": [], "progression": []}
    by_type, by_diff, by_day = defaultdict(list), defaultdict(list), defaultdict(list)
    for a in answers:
        by_type[a.get("knowledge_type") or "?"].append(a)
        by_diff[a.get("difficulty") or "?"].append(a)
        by_day[a["answered_at"][:10]].append(a)
    ordered = sorted(answers, key=lambda a: a["answered_at"])
    rolling = []
    for i in range(len(ordered)):
        win = ordered[max(0, i - 9): i + 1]
        rolling.append(round(sum(int(a["correct"]) for a in win) / len(win), 3))
    rt = [a["response_ms"] for a in answers if a.get("response_ms")]
    return {
        "n_answers": len(answers), **{k: v for k, v in _rate(answers).items() if k != "n"},
        "mean_response_ms": round(sum(rt) / len(rt)) if rt else None,
        "by_type": {k: _rate(v) for k, v in sorted(by_type.items())},
        "by_difficulty": {k: _rate(v) for k, v in sorted(by_diff.items())},
        "concepts": concept_mastery(answers, now),
        "weak_concepts": weak_concepts(answers, now),
        "progression": [{"date": d, **_rate(v)} for d, v in sorted(by_day.items())],
        "rolling_accuracy_last10": rolling[-1],
    }


def _pearson(x: list[float], y: list[float]) -> float | None:
    n = len(x)
    if n < 3:
        return None
    mx, my = sum(x) / n, sum(y) / n
    sxy = sum((a - mx) * (b - my) for a, b in zip(x, y))
    sx = sum((a - mx) ** 2 for a in x) ** 0.5
    sy = sum((b - my) ** 2 for b in y) ** 0.5
    return None if sx == 0 or sy == 0 else round(sxy / (sx * sy), 3)


def item_analysis(answers: list[dict], min_users_discrimination: int = 5) -> list[dict]:
    """answers : toutes les réponses d'un cours (tous apprenants)."""
    by_q, by_user = defaultdict(list), defaultdict(list)
    for a in answers:
        by_q[a["question_id"]].append(a)
        by_user[a["user_id"]].append(a)
    out = []
    for qid, lst in by_q.items():
        n, c = len(lst), sum(int(a["correct"]) for a in lst)
        prior = lst[-1].get("difficulty") or "MEDIUM"
        emp, p_smooth = empirical_difficulty(c, n, prior)
        # discrimination : 1re réponse de chaque apprenant à la question vs son score sur les AUTRES questions
        xs, ys = [], []
        for u, ua in by_user.items():
            own = [a for a in ua if a["question_id"] == qid]
            other = [a for a in ua if a["question_id"] != qid]
            if own and other:
                xs.append(float(int(own[0]["correct"])))
                ys.append(sum(int(a["correct"]) for a in other) / len(other))
        disc = _pearson(xs, ys) if len(xs) >= min_users_discrimination else None
        out.append({"question_id": qid, "concept": lst[-1].get("concept"), "n": n, "users": len({a["user_id"] for a in lst}),
                    "p": round(c / n, 3), "p_smoothed": p_smooth, "difficulty_prior": prior,
                    "difficulty_empirical": emp, "prior_agrees": emp == prior, "discrimination": disc,
                    "flag": "à revoir (discrimination négative)" if disc is not None and disc < 0 else ""})
    return sorted(out, key=lambda r: r["p"])
