# -*- coding: utf-8 -*-
"""Règles expertes de la grille d'annotation v2.1, sous forme de classifieur.

La grille définit le type de connaissance par des tests ORDONNÉS avec un indice
explicite dans la phrase ou dans le titre de section. Ce module code ces tests à la
main. Il sert :
  - de baseline aux modèles supervisés (Phase 5) ;
  - de modèle déployé si la validation croisée montre qu'il fait mieux qu'eux
    (c'est le cas avec les 245 exemples actuels, voir models/knowledge_type/report.md).

`GridRuleTypeClassifier` a la même interface qu'un modèle scikit-learn (fit / predict),
il est enregistré avec joblib comme les autres : le prédicteur (Phase 7) le charge
sans savoir s'il s'agit de règles ou d'un modèle appris.
"""
from __future__ import annotations

import numpy as np
from sklearn.base import BaseEstimator, ClassifierMixin

try:
    from app.nlp.feature_extraction import CUES, SECTION_CUES
    from app.nlp.preprocessing import preprocess
except Exception:  # noqa: BLE001
    from feature_extraction import CUES, SECTION_CUES  # type: ignore
    from preprocessing import preprocess  # type: ignore

FINE_LABELS = ["DEFINITION", "FACT", "PROCESS", "COMPARISON", "ADVANTAGE", "DISADVANTAGE", "APPLICATION"]


def rule_type(row: dict) -> str:
    """Tests de la grille v2.1, dans l'ordre ; renvoie un label fin (7 classes)."""
    t = preprocess(row.get("text", ""), row.get("language", "")).clean
    sec = row.get("section_title", "") or ""
    colon = t.find(":")
    if CUES["cue_definition"].search(t) or (0 < colon <= 40) or SECTION_CUES["sec_definition"].search(sec):
        return "DEFINITION"
    if CUES["cue_comparison"].search(t):
        return "COMPARISON"
    if CUES["cue_process"].search(t):
        return "PROCESS"
    if CUES["cue_disadvantage"].search(t) or SECTION_CUES["sec_disadvantage"].search(sec):
        return "DISADVANTAGE"
    if CUES["cue_advantage"].search(t) or SECTION_CUES["sec_advantage"].search(sec):
        return "ADVANTAGE"
    if CUES["cue_application"].search(t) or SECTION_CUES["sec_application"].search(sec):
        return "APPLICATION"
    return "FACT"


def evaluation_polarity(row: dict) -> str:
    """Pour une phrase EVALUATION : ADVANTAGE ou DISADVANTAGE d'après les indices
    (utilisé par la génération de questions, Phase 8)."""
    fine = rule_type(row)
    return fine if fine in ("ADVANTAGE", "DISADVANTAGE") else "EVALUATION"


class GridRuleTypeClassifier(BaseEstimator, ClassifierMixin):
    """Classifieur à règles (aucun apprentissage). `scheme` regroupe les labels fins."""

    def __init__(self, scheme: dict | None = None):
        self.scheme = scheme

    def fit(self, X, y=None):
        self.classes_ = np.array(sorted(set((self.scheme or {}).values()) or FINE_LABELS))
        return self

    def predict(self, X):
        sch = self.scheme or {}
        return np.array([sch.get(rule_type(r), rule_type(r)) for r in X])
