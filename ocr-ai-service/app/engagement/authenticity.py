# -*- coding: utf-8 -*-
"""Indice d'authenticité d'une formation : a-t-elle été réellement suivie, ou seulement cochée ?

Une ligne = une formation TERMINÉE (un apprenant × un cours, au moins une réponse au quiz).
Les signaux viennent des traces déjà enregistrées (learning_events) :

  couverture        temps réellement lu (hors onglet et inactivité) ÷ temps de lecture attendu du cours
  part_survol       part des diapositives vues moins de 30 % du temps attendu
  part_attentif     part des diapositives dans un état « attentif » du HMM (attention.py)
  part_hors_page    part du temps passé sur un autre onglet ou sans activité
  rafales           part des diapositives quittées en moins de 3 secondes
  vu_avant_quiz     part du cours vue AVANT la première réponse au quiz (saut au quiz)
  temps_reponse_s   temps médian par question du quiz
  relances          réponses données une 2e fois à une même question (information, hors modèle)
  ecart_rythme      vitesse de lecture comparée à celle de l'apprenant sur ses autres cours (log)
  score_quiz        part de bonnes réponses

Trois façons de calculer un score d'anomalie (plus haut = plus suspect), comparées dans
train_authenticity.py : des RÈGLES (référence), Isolation Forest et LOF (scikit-learn).
Le score est ensuite converti en INDICE de 0 à 100 (100 = tout à fait normal) et chaque alerte
est accompagnée de ses raisons en clair. L'indice SIGNALE : la décision reste à l'administrateur.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.neighbors import LocalOutlierFactor
from sklearn.preprocessing import RobustScaler

SIGNALS = ["couverture", "part_survol", "part_attentif", "part_hors_page", "rafales",
           "vu_avant_quiz", "temps_reponse_s", "ecart_rythme", "score_quiz"]
# `relances` (quiz refait sans relire) est calculé mais n'entre pas dans le modèle : sur Wifak, une
# réponse est définitive et le quiz ne se passe qu'une fois ; il reste affiché dans les raisons.
# +1 : une valeur HAUTE est suspecte ; -1 : une valeur BASSE est suspecte
DIRECTION = {"couverture": -1, "part_survol": +1, "part_attentif": -1, "part_hors_page": +1, "rafales": +1,
             "vu_avant_quiz": -1, "temps_reponse_s": -1, "relances": +1, "ecart_rythme": -1, "score_quiz": -1}
LABELS = {
    "couverture": "Temps de lecture", "part_survol": "Diapositives survolées", "part_attentif": "Attention (HMM)",
    "part_hors_page": "Temps hors page", "rafales": "Navigation en rafale", "vu_avant_quiz": "Cours vu avant le quiz",
    "temps_reponse_s": "Temps de réponse au quiz", "relances": "Quiz refait sans relire",
    "ecart_rythme": "Écart au rythme habituel", "score_quiz": "Score au quiz",
}
METHODS = ("regles", "isolation_forest", "lof")
METHOD_LABELS = {"regles": "Règles (référence)", "isolation_forest": "Isolation Forest", "lof": "LOF"}

SKIM = 0.30          # diapositive survolée : moins de 30 % du temps attendu
BURST_S = 3.0        # diapositive quittée en moins de 3 s
CAP = 1.5            # une diapositive ne compte pas plus de 1,5 fois son temps attendu
LOF_K = 35           # voisins de LOF (assez grand pour qu'un petit groupe de bâcleurs ne se « protège » pas)


# ── signaux ────────────────────────────────────────────────────────────────────

def _quiz_stats(events: pd.DataFrame) -> pd.DataFrame:
    """Par inscription : réponses, bonnes réponses, temps médian par question, relances, 1re réponse."""
    rows = []
    ev = events[events["event_type"].isin(["quiz_answer", "slide_open", "quiz_start", "quiz_end"])]
    for (uid, cid), g in ev.groupby(["user_id", "course_id"], sort=False):
        g = g.sort_values("ts", kind="stable")
        qa = g[g["event_type"] == "quiz_answer"]
        if qa.empty:
            continue
        gaps, seen, relances, correct = [], set(), 0, 0
        prev_t = None
        fin = None
        for typ, ts, meta, sid in zip(g["event_type"], g["ts"], g["meta"], g["session_id"]):
            if typ == "quiz_end":
                fin = meta.get("reason") or fin
                continue
            if typ in ("slide_open", "quiz_start"):
                prev_t = (ts, sid) if (typ == "quiz_start" or meta.get("kind") == "quiz") else None
                if typ == "slide_open" and meta.get("kind") != "quiz":
                    seen = set()                       # le cours a été relu : une nouvelle réponse n'est pas une relance
                continue
            q = meta.get("question")
            if q in seen:
                relances += 1
            seen.add(q)
            correct += bool(meta.get("correct"))
            if prev_t is not None and prev_t[1] == sid:
                gaps.append((ts - prev_t[0]) / pd.Timedelta(seconds=1))
            prev_t = (ts, sid)
        rows.append({"user_id": uid, "course_id": cid, "n_reponses": len(qa), "score_quiz": correct / len(qa),
                     "temps_reponse_s": float(np.median(gaps)) if gaps else np.nan,
                     "relances": relances / max(len({m.get("question") for m in qa["meta"]}), 1),
                     "premiere_reponse": qa["ts"].min(), "fin_quiz": fin})
    return pd.DataFrame(rows)


def compute_signals(events: pd.DataFrame, visits: pd.DataFrame) -> pd.DataFrame:
    """Une ligne par formation terminée (au moins une réponse au quiz). `visits` = sortie de
    sessions.build_visits, avec si possible la colonne p_distrait du HMM (attention.decode)."""
    quiz = _quiz_stats(events)
    if quiz.empty:
        return pd.DataFrame(columns=["user_id", "course_id"] + SIGNALS)
    v = visits[visits["kind"] != "quiz"].copy()
    v["effectif_s"] = (v["duration_s"] - v["hors_page_s"] - v["part_inactif"] * v["duration_s"]).clip(lower=0)
    v["absent_s"] = (v["hors_page_s"] + v["part_inactif"] * v["duration_s"]).clip(upper=v["duration_s"])

    # temps attendu de chaque diapositive de contenu du cours (vue par au moins un apprenant)
    slide_exp = v.groupby(["course_id", "slide_index"])["expected_s"].median()
    course_exp = slide_exp.groupby(level=0).sum()
    course_n = slide_exp.groupby(level=0).size()

    per_slide = v.groupby(["user_id", "course_id", "slide_index"]).agg(
        eff=("effectif_s", "sum"), exp=("expected_s", "median"), first=("start", "min"))
    per_slide["lu"] = np.minimum(per_slide["eff"], CAP * per_slide["exp"])
    per_slide["survol"] = per_slide["eff"] < SKIM * per_slide["exp"]

    att = 1.0 - v["p_distrait"] if "p_distrait" in v else ((v["ratio_temps"] > -1.0) & (v["hors_page_s"] <= 30)
                                                            & (v["part_inactif"] <= 0.3)).astype(float)
    v["attentif"] = att
    g = v.groupby(["user_id", "course_id"])
    base = pd.DataFrame({
        "part_attentif": g["attentif"].mean(),
        "part_hors_page": g["absent_s"].sum() / g["duration_s"].sum().clip(lower=1),
        "rafales": g["duration_s"].apply(lambda d: float((d < BURST_S).mean())),
        "ratio_median": g["ratio_temps"].median(),
    })
    ps = per_slide.groupby(level=[0, 1])
    base["lu_s"] = ps["lu"].sum()
    base["part_survol"] = ps["survol"].mean()
    base = base.reset_index()
    base["couverture"] = base["lu_s"] / base["course_id"].map(course_exp).clip(lower=1)

    out = quiz.merge(base, on=["user_id", "course_id"], how="left")
    # part du cours vue avant la première réponse au quiz
    first = per_slide.reset_index()[["user_id", "course_id", "slide_index", "first"]]
    first = first.merge(out[["user_id", "course_id", "premiere_reponse"]], on=["user_id", "course_id"])
    before = first[first["first"] < first["premiere_reponse"]].groupby(["user_id", "course_id"]).size()
    out = out.set_index(["user_id", "course_id"])
    out["vu_avant_quiz"] = (before.reindex(out.index).fillna(0)
                            / out.index.get_level_values(1).map(course_n).to_numpy().clip(min=1)).clip(upper=1)
    out = out.reset_index()

    # écart au rythme habituel de l'apprenant (ses AUTRES cours) ; 0 s'il n'a qu'un cours
    rm = out.set_index(["user_id", "course_id"])["ratio_median"]
    ecart = []
    for (uid, cid), r in rm.items():
        others = rm.loc[uid].drop(index=cid, errors="ignore").dropna()
        ecart.append(float(r - others.median()) if len(others) and pd.notna(r) else 0.0)
    out["ecart_rythme"] = ecart

    fill = {"couverture": 0.0, "part_survol": 1.0, "part_attentif": 0.0, "part_hors_page": 0.0, "rafales": 0.0,
            "vu_avant_quiz": 0.0, "relances": 0.0, "ecart_rythme": 0.0}
    out = out.fillna(fill)
    med_t = out["temps_reponse_s"].median()
    out["temps_reponse_s"] = out["temps_reponse_s"].fillna(med_t if pd.notna(med_t) else 10.0)
    return out[["user_id", "course_id", "n_reponses", "relances", "fin_quiz"] + SIGNALS]


# ── modèles ────────────────────────────────────────────────────────────────────

def matrix(sig: pd.DataFrame) -> np.ndarray:
    X = sig[SIGNALS].astype(float).copy()
    X["temps_reponse_s"] = np.log1p(X["temps_reponse_s"].clip(lower=0))
    X["couverture"] = X["couverture"].clip(upper=2.0)
    return X.to_numpy()


def rule_score(sig: pd.DataFrame) -> np.ndarray:
    """Référence : nombre de règles déclenchées (+ un départage continu par la couverture)."""
    flags = ((sig["couverture"] < 0.30).astype(int) + (sig["temps_reponse_s"] < 5).astype(int)
             + (sig["vu_avant_quiz"] < 0.50).astype(int) + (sig["rafales"] > 0.50).astype(int)
             + (sig["part_hors_page"] > 0.50).astype(int))
    return flags.to_numpy(float) + 0.5 * (1.0 - sig["couverture"].clip(upper=1.0).to_numpy(float))


def fit(sig: pd.DataFrame, method: str, seed: int = 42) -> dict:
    """Entraîne la méthode (sans étiquettes) ; renvoie un bundle avec les scores de référence."""
    bundle = {"method": method, "signals": SIGNALS, "seed": seed}
    if method == "regles":
        ref = rule_score(sig)
    else:
        X = matrix(sig)
        scaler = RobustScaler().fit(X)
        Z = scaler.transform(X)
        if method == "isolation_forest":
            model = IsolationForest(n_estimators=300, random_state=seed).fit(Z)
            ref = -model.score_samples(Z)
        else:
            k = int(min(LOF_K, max(2, len(Z) - 1)))
            model = LocalOutlierFactor(n_neighbors=k, novelty=True).fit(Z)
            ref = -model.negative_outlier_factor_      # scores des points d'entraînement (sans se compter eux-mêmes)
        bundle.update(scaler=scaler, model=model)
    bundle["ref_scores"] = np.sort(np.asarray(ref, float))
    bundle["medians"] = sig[SIGNALS].median().to_dict()
    q75, q25 = sig[SIGNALS].quantile(0.75), sig[SIGNALS].quantile(0.25)
    bundle["spreads"] = ((q75 - q25) / 1.349).to_dict()
    return bundle


def score(bundle: dict, sig: pd.DataFrame, in_sample: bool = False) -> np.ndarray:
    """Score d'anomalie (plus haut = plus suspect). in_sample=True : les formations qui ont servi à
    entraîner le modèle (LOF doit alors utiliser ses scores d'entraînement, sinon chaque point est
    son propre voisin et paraît normal)."""
    if bundle["method"] == "regles":
        return rule_score(sig)
    if in_sample and bundle["method"] == "lof":
        return -bundle["model"].negative_outlier_factor_
    Z = bundle["scaler"].transform(matrix(sig))
    return -bundle["model"].score_samples(Z)


def to_index(bundle: dict, scores: np.ndarray) -> np.ndarray:
    """Indice 0-100 : part des formations de référence AU MOINS aussi suspectes (100 = tout à fait normal).
    Ex. 3 = plus suspect que 97 % des formations de référence."""
    ref = bundle["ref_scores"]
    n = len(ref)
    return 100.0 * (n - np.searchsorted(ref, np.asarray(scores, float), side="left")) / max(n, 1)


def choose_threshold(scores: np.ndarray, y: np.ndarray, min_precision: float = 0.8) -> float:
    """Seuil d'alerte : le plus grand rappel avec une précision ≥ min_precision (sinon le meilleur F1)."""
    order = np.argsort(-scores)
    s, t = scores[order], y[order].astype(bool)
    tp = np.cumsum(t)
    k = np.arange(1, len(s) + 1)
    prec, rec = tp / k, tp / max(t.sum(), 1)
    ok = np.flatnonzero(prec >= min_precision)
    if len(ok):
        i = ok[np.argmax(rec[ok])]
    else:
        f1 = 2 * prec * rec / np.maximum(prec + rec, 1e-9)
        i = int(np.argmax(f1))
    return float(s[i])


# ── explications ───────────────────────────────────────────────────────────────

def _phrase(sig_name: str, x: float) -> str:
    if sig_name == "couverture":
        return f"temps de lecture égal à {x:.0%} du temps attendu"
    if sig_name == "part_survol":
        return f"{x:.0%} des diapositives survolées"
    if sig_name == "part_attentif":
        return f"attentif sur {x:.0%} des diapositives seulement"
    if sig_name == "part_hors_page":
        return f"{x:.0%} du temps sur un autre onglet ou sans activité"
    if sig_name == "rafales":
        return f"{x:.0%} des diapositives quittées en moins de 3 s"
    if sig_name == "vu_avant_quiz":
        return f"quiz commencé après avoir vu {x:.0%} du cours"
    if sig_name == "temps_reponse_s":
        return f"{x:.0f} s par question au quiz (médiane)"
    if sig_name == "relances":
        return "quiz refait sans relire le cours"
    if sig_name == "ecart_rythme":
        return f"lecture {math.exp(-x):.1f} fois plus rapide que sur ses autres cours"
    if sig_name == "score_quiz":
        return f"score au quiz de {x:.0%}"
    return sig_name


def reasons(bundle: dict, row: pd.Series, top: int = 3, min_z: float = 1.5) -> list[str]:
    """Les signaux les plus éloignés de la normale, dans le sens suspect, en phrases."""
    zs = []
    for s in SIGNALS:
        spread = bundle["spreads"].get(s) or 0.0
        spread = spread if spread > 1e-9 else max(abs(bundle["medians"].get(s, 0.0)) * 0.1, 0.05)
        z = DIRECTION[s] * (float(row[s]) - float(bundle["medians"][s])) / spread
        zs.append((z, s))
    zs.sort(reverse=True)
    out = [_phrase(s, float(row[s])) for z, s in zs[:top] if z >= min_z]
    if float(row.get("relances", 0) or 0) > 0:
        out.insert(0, _phrase("relances", 1.0))
    fin = row.get("fin_quiz")
    if fin == "ONGLET":
        out.insert(0, "quiz interrompu : l'apprenant a quitté l'onglet du quiz")
    elif fin == "QUITTE":
        out.insert(0, "quiz interrompu : l'apprenant a quitté la page")
    return out[:top + 1]


def level(index: float, alert_index: float) -> str:
    if index <= alert_index:
        return "douteux"
    if index <= max(20.0, alert_index):
        return "a_verifier"
    return "fiable"
