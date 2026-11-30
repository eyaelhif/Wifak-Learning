# -*- coding: utf-8 -*-
"""Constantes et petites fonctions partagées par le module d'engagement."""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

MODELS_DIR = Path("models/engagement")
RESULTS_DIR = MODELS_DIR / "results"
SEED = 42

# Types d'événements acceptés (mêmes valeurs que le TrackingController Spring)
EVENT_TYPES = {
    "course_open", "course_leave", "slide_open", "tab_hidden", "tab_visible",
    "idle_start", "idle_end", "quiz_answer", "heartbeat", "quiz_start", "quiz_end",
}

READING_WPM = 200           # vitesse de lecture moyenne (mots par minute)
MIN_EXPECTED_S = 10.0       # une diapositive presque vide demande quand même quelques secondes
MAX_VISIT_S = 600.0         # une diapositive laissée ouverte plus de 10 min compte 10 min (plafond)
# Inactivité « tolérée » : le navigateur signale l'inactivité après 60 s sans souris ni clavier, même si
# l'apprenant LIT. Au début de chaque diapositive, l'inactivité n'est donc pas comptée pendant
#     max(IDLE_GRACE, IDLE_PERSONAL × vitesse habituelle de l'apprenant) × temps de lecture attendu
# (vitesse habituelle = temps passé ÷ temps attendu sur ses visites sans onglet ni inactivité, ≥ 1).
# Un lecteur moyen a droit à 1,5 fois le temps attendu ; un lecteur 2 fois plus lent, à 3 fois.
# Mettre les deux à 0 rétablit l'ancien comportement (toute inactivité comptée).
IDLE_GRACE = 1.5
IDLE_PERSONAL = 1.5
SESSION_GAP_S = 30 * 60     # au-delà de 30 min sans événement : nouvelle séance
COMPLETED_PROGRESS = 0.95   # cours considéré comme terminé à partir de 95 % des diapositives vues
PROFILES_LEVEL = "apprenant"  # profils : on groupe les APPRENANTS (moyenne de leurs séances) ; "seance" = une séance par point
PROFILES_K = 5              # profils V1 : k fixé à 5 (comparaison de k = 2 à 6, models/engagement/compare_k.md) (None = k choisi par la silhouette)
# Profils V2 (profiles_v2.py) : variables en 4 dimensions, moyenne pondérée, k choisi par une règle écrite
# (indices + stabilité bootstrap), noms à seuils absolus, statut provisoire / ambigu, composition par source,
# trajectoire. False = V1 inchangée (comparaison avant / après : app.engagement.evaluate_profiles).
PROFILES_V2 = True
PROFILES_K_V2 = None        # None = k choisi par la règle ; un entier force k (le rapport garde le k de la règle)


def expected_seconds(words: float) -> float:
    """Temps de lecture attendu d'une diapositive (s) : mots ÷ 200 mots/min, au moins 10 s."""
    try:
        w = float(words)
    except (TypeError, ValueError):
        w = 0.0
    if not math.isfinite(w) or w < 0:
        w = 0.0
    return max(MIN_EXPECTED_S, w / READING_WPM * 60.0)


def parse_meta(meta) -> dict:
    """La colonne `meta` arrive en texte JSON (MySQL) ou déjà en dictionnaire (simulation)."""
    if isinstance(meta, dict):
        return meta
    if meta is None or (isinstance(meta, float) and math.isnan(meta)):
        return {}
    try:
        value = json.loads(meta)
        return value if isinstance(value, dict) else {}
    except (TypeError, ValueError):
        return {}


def to_jsonable(obj):
    """Convertit numpy / pandas en types JSON (pour les résultats lus par l'API)."""
    if isinstance(obj, dict):
        return {str(k): to_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [to_jsonable(v) for v in obj]
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating, float)):
        f = float(obj)
        return None if not math.isfinite(f) else round(f, 6)
    if isinstance(obj, np.ndarray):
        return to_jsonable(obj.tolist())
    if hasattr(obj, "isoformat"):
        return obj.isoformat()
    return obj


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(to_jsonable(data), ensure_ascii=False, indent=1), encoding="utf-8")
