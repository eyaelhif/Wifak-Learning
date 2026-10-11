# -*- coding: utf-8 -*-
"""Phase 6 — Difficulté d'une connaissance / d'une question.

Pourquoi pas un modèle supervisé : la validation en aveugle du round 1 a montré
que la difficulté perçue d'une phrase n'est PAS reproductible entre annotateurs
(κ ≈ 0). Entraîner un modèle sur ce label reviendrait à apprendre du bruit. On
sépare donc deux notions :

1. **Difficulté a priori** (avant toute réponse d'apprenant) : une règle explicite,
   documentée et explicable, calculée à partir de la phrase source. Elle sert à
   démarrer (premier quiz d'un nouveau cours).

2. **Difficulté empirique** (dès que des apprenants ont répondu) : l'indice de
   difficulté classique de la théorie classique des tests, p = part de bonnes
   réponses à la question. Pour éviter qu'une question vue 2 fois soit jugée sur
   2 réponses, p est **lissé** vers la valeur a priori (moyenne bayésienne, comme
   si l'on ajoutait `PRIOR_WEIGHT` réponses fictives au taux attendu du niveau a
   priori). Plus il y a de réponses, plus la mesure réelle domine.

Niveaux : EASY / MEDIUM / HARD.

    from app.ml.difficulty import prior_difficulty, empirical_difficulty
    prior_difficulty(row, knowledge_type="DEFINITION")   -> ("EASY", 1, {...détail...})
    empirical_difficulty(n_correct=3, n_answers=10, prior_level="EASY") -> ("MEDIUM", 0.47)
"""
from __future__ import annotations

import re

try:
    from app.nlp.preprocessing import preprocess
except Exception:  # noqa: BLE001
    from preprocessing import preprocess  # type: ignore

LEVELS = ["EASY", "MEDIUM", "HARD"]

# ── 1. Règle a priori ───────────────────────────────────────────────────────
# Points de difficulté (additifs), chacun justifié par un principe pédagogique :
TYPE_POINTS = {
    "DEFINITION": 0,   # restituer ce qu'est une notion : mémorisation (Bloom, niveau 1)
    "FACT": 1,         # retenir une propriété / un chiffre
    "EVALUATION": 1,   # retenir un avantage / un inconvénient
    "PROCESS": 2,      # retrouver un ordre, une étape : compréhension (Bloom, niveau 2)
}
LONG_SENTENCE = 25     # mots : au-delà, plus d'éléments à retenir (+1)
_FORMULA = re.compile(r"[=<>≤≥∑∏√∂∫→]|\b[a-zA-Z]\s?[_^]\s?\w|\b(?:log|exp|argmax|argmin)\b")
_ACRONYM = re.compile(r"\b[A-Z][A-Z0-9]{1,6}s?\b")


def prior_difficulty(row: dict, knowledge_type: str = "FACT") -> tuple[str, int, dict]:
    """Renvoie (niveau, score, détail des points). Score 0-1 : EASY, 2 : MEDIUM, ≥3 : HARD."""
    p = preprocess(row.get("text", ""), row.get("language", ""))
    t = p.clean
    detail = {
        "type": TYPE_POINTS.get(knowledge_type, 1),
        "long": int(len(p.tokens) > LONG_SENTENCE),
        "number_or_formula": int(bool(re.search(r"\d", t)) or bool(_FORMULA.search(t))),
        "several_technical_terms": int(len(set(_ACRONYM.findall(t))) >= 2),
    }
    score = sum(detail.values())
    level = "EASY" if score <= 1 else "MEDIUM" if score == 2 else "HARD"
    return level, score, detail


# ── 2. Difficulté empirique ────────────────────────────────────────────────
# Taux de réussite attendu pour chaque niveau a priori (hypothèse de départ,
# corrigée par les vraies réponses) et seuils de classement du taux lissé.
EXPECTED_SUCCESS = {"EASY": 0.80, "MEDIUM": 0.60, "HARD": 0.40}
PRIOR_WEIGHT = 5           # équivaut à 5 réponses fictives
EASY_THRESHOLD = 0.70      # p ≥ 0,70 -> EASY
HARD_THRESHOLD = 0.45      # p < 0,45 -> HARD


def smoothed_success(n_correct: int, n_answers: int, prior_level: str = "MEDIUM") -> float:
    """Taux de réussite lissé : (bonnes + k·p0) / (réponses + k)."""
    p0 = EXPECTED_SUCCESS.get(prior_level, 0.60)
    return (n_correct + PRIOR_WEIGHT * p0) / (n_answers + PRIOR_WEIGHT)


def empirical_difficulty(n_correct: int, n_answers: int, prior_level: str = "MEDIUM") -> tuple[str, float]:
    p = smoothed_success(n_correct, n_answers, prior_level)
    level = "EASY" if p >= EASY_THRESHOLD else "HARD" if p < HARD_THRESHOLD else "MEDIUM"
    return level, round(p, 3)


if __name__ == "__main__":
    ex = [({"text": "Docker est une plateforme de conteneurisation.", "language": "fr"}, "DEFINITION"),
          ({"text": "Stop when the assignment function or centroids do not change between iterations",
            "language": "en"}, "PROCESS"),
          ({"text": "Un scénario de fragmentation pourrait entraîner une chute de 5 % du PIB mondial selon "
                    "une étude de l'OMC et du FMI publiée en 2023 sur les échanges commerciaux", "language": "fr"},
           "FACT")]
    for row, kt in ex:
        print(prior_difficulty(row, kt), "|", row["text"][:60])
    for c, n in [(0, 0), (2, 2), (3, 10), (9, 10), (30, 100)]:
        print(f"{c}/{n} bonnes réponses (a priori EASY) ->", empirical_difficulty(c, n, "EASY"))
