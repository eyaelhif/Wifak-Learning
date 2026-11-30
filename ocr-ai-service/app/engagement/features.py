# -*- coding: utf-8 -*-
"""Feature engineering à deux niveaux.

  1. diapositive  (pour le HMM)      : ratio_temps, hors_page (log), part_inactif, retour
  2. séance       (pour les profils) : rythme, régularité, distractions, survol, retours, quiz, heure
"""
from __future__ import annotations

import numpy as np
import pandas as pd


# ── 1. diapositive ─────────────────────────────────────────────────────────────
# `retour` (0/1) n'est pas donné au HMM : une variable binaire crée des états « retour » artificiels
# avec des gaussiennes ; il reste utilisé au niveau de la séance (taux_retour).
HMM_FEATURES = ["ratio_temps", "log_hors_page", "part_inactif"]


def slide_features(visits: pd.DataFrame) -> pd.DataFrame:
    v = visits.copy()
    v["log_hors_page"] = np.log1p(v["hors_page_s"])
    return v


# ── 2. séance ──────────────────────────────────────────────────────────────────
SESSION_FEATURES = ["duree_min", "nb_diapos", "ratio_median", "ratio_ecart_type", "onglets_par_heure",
                    "part_hors_page", "part_inactif", "taux_retour", "part_survol", "score_quiz", "quiz_absent",
                    "heure_sin", "heure_cos"]


def session_features(visits: pd.DataFrame, sessions: pd.DataFrame) -> pd.DataFrame:
    g = visits.groupby("session_id")
    f = pd.DataFrame({
        "duree_min": g["duration_s"].sum() / 60.0,
        "nb_diapos": g["slide_index"].nunique(),
        "ratio_median": g["ratio_temps"].median(),
        "ratio_ecart_type": g["ratio_temps"].std().fillna(0.0),
        "part_hors_page": g["hors_page_s"].sum() / g["duration_s"].sum().clip(lower=1),
        "part_inactif": (visits["part_inactif"] * visits["duration_s"]).groupby(visits["session_id"]).sum()
                        / g["duration_s"].sum().clip(lower=1),
        "taux_retour": g["retour"].mean(),
        "part_survol": g["ratio_temps"].apply(lambda x: float((x < -1.0).mean())),
    })
    s = sessions.set_index("session_id")
    f = f.join(s[["user_id", "course_id", "start", "n_tab_hidden", "quiz_answered", "quiz_correct"]], how="left")
    # Profils V2 (profiles_v2.py) : progression dans le cours = diapositive la plus avancée atteinte ÷ nombre de
    # diapositives du cours. Colonnes AJOUTÉES : SESSION_FEATURES (et donc la V1) ne change pas.
    f["max_diapo"] = g["slide_index"].max()
    f["total_slides"] = pd.to_numeric(s["total_slides"], errors="coerce").reindex(f.index)
    hours = (f["duree_min"] / 60.0).clip(lower=1 / 60)
    f["onglets_par_heure"] = (f["n_tab_hidden"] / hours).clip(upper=60)
    f["score_quiz"] = np.where(f["quiz_answered"] > 0, f["quiz_correct"] / f["quiz_answered"].clip(lower=1), np.nan)
    f["quiz_absent"] = f["score_quiz"].isna().astype(int)
    h = f["start"].dt.hour + f["start"].dt.minute / 60.0
    f["heure_sin"], f["heure_cos"] = np.sin(2 * np.pi * h / 24), np.cos(2 * np.pi * h / 24)
    return f.reset_index().rename(columns={"index": "session_id"})


def session_matrix(feats: pd.DataFrame) -> np.ndarray:
    """Matrice prête pour le clustering : score de quiz absent -> médiane (+ indicateur quiz_absent)."""
    X = feats[SESSION_FEATURES].copy()
    X["score_quiz"] = X["score_quiz"].fillna(X["score_quiz"].median() if X["score_quiz"].notna().any() else 0.5)
    return X.to_numpy(dtype=float)
