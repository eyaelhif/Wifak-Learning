# -*- coding: utf-8 -*-
"""Phase 10 — Score de maîtrise par concept (par apprenant).

Première version (v1) : taux de réussite lissé et pondéré par la récence. Limite de
conception : une bonne réponse à une question FACILE (ou trouvée au hasard parmi 4
options) y compte autant qu'une bonne réponse à une question difficile.
Version retenue : une **estimation de la maîtrise tenant compte de la difficulté**
(modèle de Rasch, théorie de la réponse à l'item), toujours pondérée par la récence.
En simulation (`simulate.py`, politique aléatoire, 5 répétitions), sa corrélation de
Spearman avec la vraie maîtrise est légèrement supérieure à celle de la v1 et au taux de
réussite brut (banque réelle : 0,418 contre 0,404 et 0,389 ; banque synthétique : 0,404
contre 0,387 et 0,351 ; écarts-types ≈ 0,02) :

    P(bonne réponse) = g + (1 − g) · σ(θ − b)       g = 0,25 (hasard, 4 options)
    b = −1 (EASY), 0 (MEDIUM), +1 (HARD)             difficulté de la question
    poids d'une réponse  w = 0,5 ^ (âge en jours / 14)
    θ̂ = argmax  Σ w · log P(réponse | θ)  −  θ² / 2   (a priori N(0, 1) = lissage)

- réussir une question HARD fait monter θ̂ davantage que réussir une EASY ; rater une
  EASY le fait baisser davantage ;
- l'a priori N(0, 1) évite qu'un concept vu une seule fois soit déclaré maîtrisé ou nul ;
- `score` = σ(θ̂) ∈ [0, 1] : probabilité de maîtriser une question de difficulté moyenne ;
- `effective_n` = Σ w mesure la quantité d'information récente (confiance).

Niveaux :
    UNKNOWN   aucune réponse
    WEAK      score < 0,50
    LEARNING  0,50 ≤ score < 0,55, ou score ≥ 0,55 avec moins de 3 réponses récentes
    MASTERED  score ≥ 0,55 et effective_n ≥ 3

Seuil « maîtrisé » recalibré sur ASSISTments 2009-2010 (app/analytics/validate_assistments.py,
4 163 vrais élèves, séparation par élève) avec CES paramètres (hasard 0,25, a priori N(0, 1),
difficulté en 3 niveaux). L'ancien seuil (0,80 et 2 réponses) demandait 10 bonnes réponses moyennes
d'affilée : il n'était atteint que pour 1,3 % des séries élève × compétence, contre 43,8 % avec le
critère du tuteur ASSISTments (3 bonnes d'affilée). Le seuil retenu (choisi sur les élèves
d'apprentissage pour coïncider au mieux avec ce critère) donne, sur les élèves de test : maîtrise
déclarée après 3 réponses (médiane), accord avec le tuteur 75 %, maîtrise déclarée sans le critère
du tuteur 4,4 %, réussite à la réponse suivante 80,7 % (tuteur : 80,2 %).
"""
from __future__ import annotations

import math

from collections import defaultdict
from datetime import datetime, timezone

try:
    from app.quiz.distractor_generator import norm
except Exception:  # noqa: BLE001
    raise

HALF_LIFE_DAYS = 14.0
GUESS = 0.25
DIFFICULTY_B = {"EASY": -1.0, "MEDIUM": 0.0, "HARD": 1.0}
_GRID = [x / 20 for x in range(-80, 81)]          # θ de −4 à +4 par pas de 0,05
WEAK_BELOW = 0.50
MASTERED_FROM = 0.55          # recalibré sur ASSISTments (voir la docstring) ; avant : 0,80
MIN_EFFECTIVE_N = 3.0         # avant : 2
NO_CONCEPT = "(sans concept)"


def concept_key(concept: str | None) -> str:
    return norm(concept or "") or NO_CONCEPT


def _parse(ts: str) -> datetime:
    d = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def level_of(score: float, effective_n: float, n: int) -> str:
    if n == 0:
        return "UNKNOWN"
    if score < WEAK_BELOW:
        return "WEAK"
    if score >= MASTERED_FROM and effective_n >= MIN_EFFECTIVE_N:
        return "MASTERED"
    return "LEARNING"


def _sigmoid(x: float) -> float:
    return 1 / (1 + math.exp(-x))


def estimate_ability(items: list[tuple[float, float, int]]) -> float:
    """θ̂ (maximum a posteriori, a priori N(0,1)) à partir de (poids, difficulté b, correct)."""
    best, best_ll = 0.0, -1e18
    for th in _GRID:
        ll = -th * th / 2
        for w, b, c in items:
            p = GUESS + (1 - GUESS) * _sigmoid(th - b)
            ll += w * math.log(p if c else 1 - p)
        if ll > best_ll:
            best, best_ll = th, ll
    return best


def concept_mastery(answers: list[dict], now: datetime | None = None) -> dict[str, dict]:
    """answers : réponses d'UN apprenant (AnswerStore.answers(user_id)). Renvoie concept -> état."""
    now = now or datetime.now(timezone.utc)
    by = defaultdict(list)
    for a in answers:
        by[concept_key(a.get("concept"))].append(a)
    out = {}
    for key, lst in by.items():
        lst = sorted(lst, key=lambda a: a["answered_at"])
        sw = 0.0
        items = []
        for a in lst:
            age = max((now - _parse(a["answered_at"])).total_seconds() / 86400, 0.0)
            w = 0.5 ** (age / HALF_LIFE_DAYS)
            sw += w
            items.append((w, DIFFICULTY_B.get(a.get("difficulty") or "MEDIUM", 0.0), int(a["correct"])))
        theta = estimate_ability(items)
        score = _sigmoid(theta)
        recent, older = lst[-3:], lst[:-3]
        trend = None
        if older:
            trend = round(sum(a["correct"] for a in recent) / len(recent) -
                          sum(a["correct"] for a in older) / len(older), 3)
        display = next((a["concept"] for a in reversed(lst) if a.get("concept")), NO_CONCEPT)
        out[key] = {
            "concept": display, "score": round(score, 3), "ability": round(theta, 2), "n": len(lst),
            "correct": sum(int(a["correct"]) for a in lst), "effective_n": round(sw, 2),
            "accuracy_raw": round(sum(int(a["correct"]) for a in lst) / len(lst), 3),
            "last_seen": lst[-1]["answered_at"], "trend": trend,
            "level": level_of(score, sw, len(lst)),
            "course_ids": sorted({a.get("course_id") for a in lst if a.get("course_id")}),
        }
    return out
