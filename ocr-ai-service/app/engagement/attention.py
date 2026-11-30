# -*- coding: utf-8 -*-
"""Attention diapositive par diapositive : modèle de Markov caché (HMM).

Observations par diapositive (features.HMM_FEATURES) : ratio_temps, log(1 + secondes hors page),
part de temps inactif. Elles sont standardisées (moyenne 0, écart-type 1) avant l'entraînement.

  1. nombre d'états choisi par le BIC (2 à 5) : la distraction prend plusieurs formes (survol,
     départ sur un autre onglet, inactivité), que des gaussiennes séparent mieux avec plusieurs états ;
  2. Baum-Welch (non supervisé) sur toutes les séances (une séquence = une séance) ;
  3. on NOMME chaque état d'après sa moyenne : « attentif » (rythme proche de l'attendu, pas de hors
     page, peu d'inactivité), « survol », « autre onglet », « inactif », « lent » ;
     P(distrait) = 1 − somme des probabilités des états attentifs ;
  4. forward-backward -> P(distrait) pour chaque diapositive ; Viterbi -> état le plus probable ;
  5. décrochage = première diapositive où P(distrait) > 0,7 pendant au moins 2 diapositives ;
  6. score de concentration d'une séance = moyenne de P(attentif) × 100.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from app.engagement.features import HMM_FEATURES
from app.engagement.hmm import GaussianHMM

DROP_THRESHOLD = 0.7
DROP_MIN_RUN = 2


def _sequences(sf: pd.DataFrame):
    sf = sf.sort_values(["session_id", "seq"], kind="stable")
    lengths = sf.groupby("session_id", sort=False).size().to_numpy()
    return sf, sf[HMM_FEATURES].to_numpy(dtype=float), lengths


RATIO_OK = 0.6                 # |log(temps / attendu)| < 0,6 : entre 0,55 et 1,8 fois le temps attendu
AWAY_OK = float(np.log1p(10))  # moins de 10 s hors page en moyenne
IDLE_OK = 0.15                 # moins de 15 % du temps inactif


def name_states(means_raw: np.ndarray) -> list[str]:
    """Nom de chaque état d'après sa moyenne (variables NON standardisées)."""
    i = {f: k for k, f in enumerate(HMM_FEATURES)}
    names = []
    for m in means_raw:
        r, away, idle = m[i["ratio_temps"]], m[i["log_hors_page"]], m[i["part_inactif"]]
        if away >= AWAY_OK:
            names.append("autre onglet")
        elif idle >= IDLE_OK:
            names.append("inactif")
        elif r <= -RATIO_OK:
            names.append("survol")
        elif abs(r) < RATIO_OK:
            names.append("attentif")
        else:
            names.append("lent")
    if "attentif" not in names:                       # aucun état « propre » : le plus proche
        score = (np.abs(means_raw[:, i["ratio_temps"]]) + means_raw[:, i["log_hors_page"]]
                 + 3.0 * means_raw[:, i["part_inactif"]])
        names[int(np.argmin(score))] = "attentif"
    return names


ATTENTIVE_NAMES = {"attentif", "lent"}               # lent : lit plus lentement, mais reste sur la page


def rule_baseline(sf: pd.DataFrame) -> np.ndarray:
    """Règle simple à battre : distrait si survol, plus de 30 s hors page ou plus de 30 % d'inactivité."""
    return ((sf["ratio_temps"] < -1.0) | (sf["hors_page_s"] > 30) | (sf["part_inactif"] > 0.3)).to_numpy()


def fit(sf: pd.DataFrame, n_states: int | None = None, candidates=(2, 3, 4, 5), seed: int = 42) -> dict:
    """Entraîne le HMM. Sans `n_states`, le nombre d'états est choisi par le BIC."""
    sf, X, lengths = _sequences(sf)
    mu, sd = X.mean(axis=0), X.std(axis=0) + 1e-9
    Z = (X - mu) / sd
    bics, models = {}, {}
    for k in ([n_states] if n_states else candidates):
        models[k] = GaussianHMM(n_states=k, seed=seed).fit(Z, lengths)
        bics[k] = models[k].bic(Z, lengths)
    best = min(bics, key=bics.get)
    model = models[best]
    names = name_states(model.means_ * sd + mu)
    attentive = [k for k, n in enumerate(names) if n in ATTENTIVE_NAMES]
    return {"model": model, "mu": mu, "sd": sd, "names": names, "attentive": attentive,
            "n_states": best, "bic": bics, "n_obs": int(len(X)), "n_sequences": int(len(lengths))}


def decode(bundle: dict, sf: pd.DataFrame) -> pd.DataFrame:
    """Ajoute à chaque diapositive : p_distrait, etat (A / D) et etat_detail (nom de l'état Viterbi)."""
    sf, X, lengths = _sequences(sf)
    Z = (X - bundle["mu"]) / bundle["sd"]
    m, att = bundle["model"], bundle["attentive"]
    out = sf.copy()
    out["p_distrait"] = 1.0 - m.predict_proba(Z, lengths)[:, att].sum(axis=1)
    states = m.predict(Z, lengths)
    out["etat"] = np.where(np.isin(states, att), "A", "D")
    out["etat_detail"] = [bundle["names"][k] for k in states]
    return out


def session_summary(decoded: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for sid, s in decoded.groupby("session_id", sort=False):
        p = s["p_distrait"].to_numpy()
        high = p > DROP_THRESHOLD
        start = None
        for k in range(len(high) - DROP_MIN_RUN + 1):
            if high[k:k + DROP_MIN_RUN].all():
                start = k
                break
        rows.append({
            "session_id": sid, "user_id": int(s["user_id"].iloc[0]), "course_id": int(s["course_id"].iloc[0]),
            "concentration": round(100.0 * float(1.0 - p.mean()), 1),
            "decrochage_seq": start,
            "decrochage_diapo": int(s["slide_index"].iloc[start]) if start is not None else None,
            "n_diapos": len(s),
        })
    return pd.DataFrame(rows)


def course_slide_map(decoded: pd.DataFrame) -> pd.DataFrame:
    """Carte des diapositives : part d'apprenants distraits sur chaque diapositive de chaque cours."""
    g = decoded.groupby(["course_id", "slide_index"])
    return pd.DataFrame({
        "taux_distrait": g["p_distrait"].mean(),
        "temps_median_s": g["duration_s"].median(),
        "mots": g["words"].median(),
        "n_vues": g.size(),
    }).reset_index()


def validate_against_truth(decoded: pd.DataFrame, states: dict) -> dict:
    """Simulation seulement : compare les états trouvés aux états réellement simulés,
    pour le HMM et pour la règle simple (le HMM doit faire mieux)."""
    decoded = decoded.assign(_regle=rule_baseline(decoded))
    truth, pred, rule = [], [], []
    for sid, s in decoded.groupby("session_id", sort=False):
        seq = states.get(sid)
        if seq is None or len(seq) != len(s):
            continue
        truth += [x == "D" for x in seq]
        pred += list(s["etat"].to_numpy() == "D")
        rule += list(s["_regle"].to_numpy())
    t, p, r = np.array(truth, bool), np.array(pred, bool), np.array(rule, bool)
    if not len(t):
        return {}

    def scores(y):
        tp, fp, fn = np.sum(y & t), np.sum(y & ~t), np.sum(~y & t)
        prec, rec = tp / max(tp + fp, 1), tp / max(tp + fn, 1)
        return {"exactitude": float((y == t).mean()), "precision_distrait": float(prec),
                "rappel_distrait": float(rec), "f1_distrait": float(2 * prec * rec / max(prec + rec, 1e-9))}
    return {"n_diapositives": int(len(t)), "part_distrait_reelle": float(t.mean()),
            "hmm": scores(p), "regle_simple": scores(r)}
