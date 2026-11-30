# -*- coding: utf-8 -*-
"""Validation externe du modèle de maîtrise par concept (Phase 10) sur ASSISTments 2009-2010.

Question posée : le modèle de la plateforme (Rasch avec hasard + pondération par la récence,
`app/analytics/mastery.py`) prédit-il correctement la PROCHAINE réponse d'un élève sur une
compétence, comparé aux modèles de référence du domaine (« knowledge tracing ») ?

Données : fichier « skill builder » d'ASSISTments 2009-2010 (vrais élèves, vraies réponses).
Une ligne = la première tentative d'un élève sur une question, avec la compétence travaillée
(skill), la question (problem_id), le résultat (correct 0/1) et l'ordre (order_id).

Protocole :
  - séparation PAR ÉLÈVE : 80 % des élèves pour l'apprentissage, 20 % pour le test (aucun
    élève du test n'est vu pendant l'apprentissage) ;
  - prédiction PAS À PAS : la réponse n° k d'un élève sur une compétence est prédite avec
    uniquement ses k réponses précédentes sur cette compétence ;
  - tout ce qui est appris ou réglé (difficulté des questions, paramètres BKT, coefficients PFA,
    a priori / oubli / hasard du modèle Rasch, seuil « maîtrisé ») l'est sur les élèves
    d'apprentissage seulement.

Modèles comparés :
  1. moyenne de la compétence (référence naïve, ignore l'élève) ;
  2. taux de réussite lissé de l'élève sur la compétence, (bonnes + 1) / (réponses + 2) ;
  3. BKT (Bayesian Knowledge Tracing, Corbett & Anderson 1995), 4 paramètres par compétence
     estimés par l'algorithme EM ;
  4. PFA (Performance Factors Analysis, Pavlik et al. 2009), régression logistique sur le nombre
     de réussites et d'échecs antérieurs, par compétence ;
  5. modèle de la plateforme TEL QUEL : P = 0,25 + 0,75·σ(θ̂ − b), a priori N(0, 1), difficulté
     en 3 niveaux (b = −1 / 0 / +1). ASSISTments 2009 ne donne pas de date par réponse, et une
     série d'exercices se fait en général en une ou quelques séances : avec une demi-vie de
     14 jours, les poids valent ≈ 1, d'où « pas d'oubli » dans cette version ;
  6. modèle de la plateforme RÉGLÉ : même formule, a priori, hasard, oubli (demi-vie comptée en
     nombre de réponses) et type de difficulté choisis sur les élèves d'apprentissage.

Métriques : AUC (capacité à classer bonnes / mauvaises réponses), RMSE, log-loss, erreur de
calibration (ECE, 10 classes) ; intervalles de confiance à 95 % par bootstrap PAR ÉLÈVE ;
différences appariées (mêmes tirages) entre le modèle réglé et chacun des autres.

Niveau « maîtrisé » : on mesure, sur les élèves de test, le taux de réussite des réponses données
alors que le modèle déclare la compétence maîtrisée, et le nombre de réponses nécessaires pour
l'atteindre, comparé au critère du tuteur ASSISTments lui-même (3 bonnes réponses d'affilée).

Utilisation :
    python -m app.analytics.validate_assistments --data data/assistments
    python -m app.analytics.validate_assistments --synthetic        (test du code, scores sans valeur)
"""
from __future__ import annotations

import argparse
import json
import time
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.sparse import csr_matrix
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score

ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / "models" / "mastery"
GRID = np.linspace(-4.0, 4.0, 161)                      # même grille que mastery.py (pas de 0,05)

# paramètres du modèle de la plateforme (copiés de app/analytics/mastery.py)
PLATFORM = {"guess": 0.25, "mu": 0.0, "sd": 1.0, "half_life": None, "btype": "3niveaux"}
WEAK_BELOW, MASTERED_FROM, MIN_EFFECTIVE_N = 0.50, 0.80, 2.0   # ANCIEN seuil de mastery.py (avant recalibrage)
NEW_MASTERED_FROM, NEW_MIN_EFFECTIVE_N = 0.55, 3.0                # seuil actuel de mastery.py

NEEDED = {"order_id", "user_id", "problem_id", "skill_id", "skill_name", "correct", "original", "answer_type"}
FIT_MAX_LEN = 200                                      # BKT : séquences tronquées à 200 réponses pour l'EM


def log(msg: str) -> None:
    print(f"[{datetime.now():%H:%M:%S}] {msg}", flush=True)


def _sig(x):
    return 1.0 / (1.0 + np.exp(-x))


# --------------------------------------------------------------------------- données
def find_csv(folder: Path) -> Path:
    files = sorted(folder.glob("*.csv"), key=lambda p: p.stat().st_size, reverse=True)
    if not files:
        raise FileNotFoundError(f"aucun fichier .csv dans {folder}")
    pref = [f for f in files if "skill_builder" in f.name.lower()]
    return (pref or files)[0]


def load_assistments(path: Path, original_only: bool = False) -> tuple[pd.DataFrame, dict]:
    raw = pd.read_csv(path, encoding="latin-1", low_memory=False,
                      usecols=lambda c: c.strip() in NEEDED)
    raw.columns = [c.strip() for c in raw.columns]
    missing = {"order_id", "user_id", "problem_id", "skill_id", "correct"} - set(raw.columns)
    if missing:
        raise ValueError(f"colonnes manquantes dans {path.name} : {sorted(missing)}")
    return clean(raw, original_only)


def clean(raw: pd.DataFrame, original_only: bool = False) -> tuple[pd.DataFrame, dict]:
    info = {"lignes_brutes": int(len(raw))}
    df = raw.dropna(subset=["skill_id"]).copy()
    info["sans_competence"] = int(len(raw) - len(df))
    df["correct"] = pd.to_numeric(df["correct"], errors="coerce")
    n = len(df)
    df = df[df["correct"].isin([0, 1])].copy()
    info["correct_non_binaire"] = int(n - len(df))
    df["correct"] = df["correct"].astype(int)
    sid = pd.to_numeric(df["skill_id"], errors="coerce")
    df["skill"] = np.where(sid.notna(), sid.fillna(-1).astype("int64").astype(str), df["skill_id"].astype(str))
    if "skill_name" not in df:
        df["skill_name"] = df["skill"]
    df["skill_name"] = df["skill_name"].fillna(df["skill"]).astype(str)
    n = len(df)
    df = df.drop_duplicates(["order_id", "skill"])
    info["doublons_retires"] = int(n - len(df))
    if original_only and "original" in df:
        n = len(df)
        df = df[df["original"] == 1]
        info["questions_d_aide_retirees"] = int(n - len(df))
    df = df.sort_values(["user_id", "order_id"], kind="stable").reset_index(drop=True)
    g = df.groupby(["user_id", "skill"], sort=False)
    df["seq"] = g.ngroup()
    df["k"] = g.cumcount()
    df["succ"] = g["correct"].cumsum() - df["correct"]
    df["fail"] = df["k"] - df["succ"]
    blk = (df["correct"] == 0).groupby(df["seq"]).cumsum()
    run = df.groupby([df["seq"], blk])["correct"].cumsum()
    df["streak"] = run.groupby(df["seq"]).shift(1).fillna(0).astype(int)   # bonnes d'affilée AVANT la réponse
    info.update({"lignes": int(len(df)), "eleves": int(df["user_id"].nunique()),
                 "competences": int(df["skill"].nunique()), "questions": int(df["problem_id"].nunique()),
                 "sequences": int(df["seq"].nunique()), "taux_reussite": round(float(df["correct"].mean()), 3)})
    return df, info


def split_users(df: pd.DataFrame, test_frac: float = 0.2, seed: int = 42):
    users = np.array(sorted(df["user_id"].unique()))
    rng = np.random.default_rng(seed)
    test_u = set(rng.choice(users, size=int(round(test_frac * len(users))), replace=False).tolist())
    is_test = df["user_id"].isin(test_u).to_numpy()
    return df[~is_test].reset_index(drop=True), df[is_test].reset_index(drop=True)


def item_difficulty(train: pd.DataFrame, m: float = 5.0) -> pd.DataFrame:
    """Difficulté de chaque question estimée sur les élèves d'apprentissage.
    b_cont : logit inverse du taux de réussite lissé vers celui de la compétence (0 = question moyenne).
    b3     : même chose ramenée à 3 niveaux (tiers des questions), comme EASY / MEDIUM / HARD."""
    sk = train.groupby("skill")["correct"].mean()
    it = train.groupby("problem_id").agg(n=("correct", "size"), c=("correct", "sum"), skill=("skill", "first"))
    p = (it["c"] + m * sk.reindex(it["skill"]).to_numpy()) / (it["n"] + m)
    p = p.clip(0.02, 0.98)
    gm = float(train["correct"].mean())
    it["b_cont"] = -(np.log(p / (1 - p)) - np.log(gm / (1 - gm)))
    q1, q2 = it["b_cont"].quantile([1 / 3, 2 / 3])
    it["b3"] = np.where(it["b_cont"] <= q1, -1.0, np.where(it["b_cont"] <= q2, 0.0, 1.0))
    return it[["b_cont", "b3"]]


def attach_b(df: pd.DataFrame, diff: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    d = diff.reindex(df["problem_id"].to_numpy())
    df["b3"] = d["b3"].fillna(0.0).to_numpy()            # question jamais vue : MEDIUM, comme sur la plateforme
    df["b_cont"] = d["b_cont"].fillna(0.0).to_numpy()
    return df


def _steps(seq: np.ndarray, k: np.ndarray):
    """Indices des lignes regroupés par rang k (chaque séquence apparaît au plus une fois par rang)."""
    codes, inv = np.unique(seq, return_inverse=True)
    order = np.argsort(k, kind="stable")
    ks = k[order]
    bounds = np.searchsorted(ks, np.arange(int(ks.max()) + 2)) if len(ks) else np.array([0])
    return len(codes), inv, order, bounds


# --------------------------------------------------------------------------- modèle de la plateforme
def rasch_run(df: pd.DataFrame, *, guess: float, mu: float, sd: float, half_life, btype: str):
    """Prédiction pas à pas avec la formule de mastery.py :
    θ̂ = argmax Σ w·log P(réponse | θ) − (θ − μ)² / (2 sd²),   P = g + (1 − g)·σ(θ − b),
    w = 0,5 ^ (réponses plus récentes / demi-vie). Récurrence : D ← d·D + log P(nouvelle réponse).
    Renvoie P(bonne réponse) AVANT chaque réponse, puis le score de maîtrise σ(θ̂) et effective_n
    APRÈS chaque réponse (ce que la plateforme afficherait une fois la réponse enregistrée)."""
    seq, k = df["seq"].to_numpy(), df["k"].to_numpy()
    b = df["b3" if btype == "3niveaux" else "b_cont"].to_numpy(float)
    y = df["correct"].to_numpy()
    n_seq, inv, order, bounds = _steps(seq, k)
    D = np.zeros((n_seq, GRID.size), np.float32)
    E = np.zeros(n_seq)
    prior = (-(GRID - mu) ** 2 / (2 * sd * sd)).astype(np.float32)
    d = 1.0 if not half_life else 0.5 ** (1.0 / half_life)
    pred, score, eff = np.empty(len(df)), np.empty(len(df)), np.empty(len(df))
    prior_t = prior
    for t in range(len(bounds) - 1):
        rows = order[bounds[t]:bounds[t + 1]]
        if rows.size == 0:
            continue
        s = inv[rows]
        th = GRID[np.argmax(D[s] + prior, axis=1)]
        pred[rows] = guess + (1 - guess) * _sig(th - b[rows])
        P = guess + (1 - guess) * _sig(GRID[None, :] - b[rows][:, None])
        P = np.clip(P, 1e-6, 1 - 1e-6)
        ll = np.where(y[rows][:, None] == 1, np.log(P), np.log(1 - P)).astype(np.float32)
        D[s] = d * D[s] + ll
        E[s] = d * E[s] + 1.0
        score[rows] = _sig(GRID[np.argmax(D[s] + prior_t, axis=1)])
        eff[rows] = E[s]
    return pred, score, eff


def logloss(y, p):
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))


def tune_rasch(train: pd.DataFrame, max_users: int = 1500, seed: int = 0) -> tuple[dict, list]:
    """Réglage par descente coordonnée (2 tours) sur la log-loss des élèves d'apprentissage."""
    users = train["user_id"].unique()
    if len(users) > max_users:
        keep = set(np.random.default_rng(seed).choice(users, max_users, replace=False).tolist())
        sub = train[train["user_id"].isin(keep)]
    else:
        sub = train
    y = sub["correct"].to_numpy()
    space = {"half_life": [None, 50, 20, 10, 5, 3, 2], "mu": [-1.0, -0.5, 0.0, 0.5, 1.0, 1.5],
             "sd": [0.5, 0.75, 1.0, 1.5, 2.0, 3.0], "guess": [0.0, 0.05, 0.1, 0.15, 0.25],
             "btype": ["3niveaux", "continue"]}
    best = dict(PLATFORM)
    cache = {}

    def ll_of(prm):
        key = tuple(sorted(prm.items(), key=lambda kv: kv[0]))
        if key not in cache:
            cache[key] = logloss(y, rasch_run(sub, **prm)[0])
        return cache[key]

    trace = [("plateforme", ll_of(best))]
    for _ in range(2):
        for name, values in space.items():
            for v in values:
                cand = {**best, name: v}
                if ll_of(cand) < ll_of(best) - 1e-6:
                    best = cand
            trace.append((name, ll_of(best)))
    return best, trace


# --------------------------------------------------------------------------- BKT
def _bkt_em(seqs: list[np.ndarray], iters: int = 40, tol: float = 1e-5):
    seqs = sorted((s[:FIT_MAX_LEN] for s in seqs), key=len, reverse=True)
    lens = np.array([len(s) for s in seqs])
    n, L = len(seqs), int(lens[0])
    C = np.zeros((n, L))
    M = np.zeros((n, L), bool)
    for i, s in enumerate(seqs):
        C[i, :len(s)] = s
        M[i, :len(s)] = True
    n_t = M.sum(axis=0)                                  # séquences encore actives au rang t (préfixe)
    L0, T, G, S = 0.4, 0.1, 0.2, 0.1
    prev_ll = -np.inf
    for _ in range(iters):
        eU = np.where(C == 1, G, 1 - G)
        eK = np.where(C == 1, 1 - S, S)
        aU, aK, sc = np.zeros((n, L)), np.zeros((n, L)), np.ones((n, L))
        u, kk = (1 - L0) * eU[:, 0], L0 * eK[:, 0]
        c = u + kk
        aU[:, 0], aK[:, 0], sc[:, 0] = u / c, kk / c, c
        for t in range(1, L):
            m = n_t[t]
            pu = aU[:m, t - 1] * (1 - T)
            pk = aU[:m, t - 1] * T + aK[:m, t - 1]
            u, kk = pu * eU[:m, t], pk * eK[:m, t]
            c = u + kk
            aU[:m, t], aK[:m, t], sc[:m, t] = u / c, kk / c, c
        ll = float(np.log(sc[M]).sum())
        bU, bK = np.ones((n, L)), np.ones((n, L))
        xi = np.zeros((n, L))
        for t in range(L - 2, -1, -1):
            m = n_t[t + 1]
            nu = bU[:m, t + 1] * eU[:m, t + 1] / sc[:m, t + 1]
            nk = bK[:m, t + 1] * eK[:m, t + 1] / sc[:m, t + 1]
            bU[:m, t] = (1 - T) * nu + T * nk
            bK[:m, t] = nk
            xi[:m, t] = aU[:m, t] * T * nk
        gU, gK = aU * bU, aK * bK
        has_next = np.zeros((n, L), bool)
        has_next[:, :-1] = M[:, 1:]
        L0 = float(gK[:, 0].mean())
        T = float(xi[has_next].sum() / max(gU[has_next].sum(), 1e-9))
        G = float((gU * C)[M].sum() / max(gU[M].sum(), 1e-9))
        S = float((gK * (1 - C))[M].sum() / max(gK[M].sum(), 1e-9))
        L0, T = min(max(L0, 0.01), 0.99), min(max(T, 1e-4), 0.5)
        G, S = min(max(G, 0.01), 0.3), min(max(S, 0.01), 0.3)   # bornes usuelles (évitent les solutions dégénérées)
        if ll - prev_ll < tol * abs(ll):
            break
        prev_ll = ll
    return {"L0": L0, "T": T, "G": G, "S": S}


def bkt_fit(train: pd.DataFrame) -> dict:
    params = {}
    for skill, g in train.groupby("skill", sort=False):
        seqs = [s["correct"].to_numpy(float) for _, s in g.groupby("seq", sort=False)]
        params[skill] = _bkt_em(seqs)
    vals = pd.DataFrame(params).T
    params["__defaut__"] = vals.median().to_dict()
    return params


def bkt_predict(df: pd.DataFrame, params: dict) -> np.ndarray:
    dflt = params["__defaut__"]
    P = pd.DataFrame([params.get(s, dflt) for s in df["skill"]])
    L0, T, G, S = (P[c].to_numpy() for c in ("L0", "T", "G", "S"))
    y = df["correct"].to_numpy()
    n_seq, inv, order, bounds = _steps(df["seq"].to_numpy(), df["k"].to_numpy())
    pk = np.full(n_seq, np.nan)
    pred = np.empty(len(df))
    for t in range(len(bounds) - 1):
        rows = order[bounds[t]:bounds[t + 1]]
        if rows.size == 0:
            continue
        s = inv[rows]
        cur = pk[s] if t else L0[rows]
        pred[rows] = cur * (1 - S[rows]) + (1 - cur) * G[rows]
        ok = y[rows] == 1
        post = np.where(ok, cur * (1 - S[rows]) / (cur * (1 - S[rows]) + (1 - cur) * G[rows]),
                        cur * S[rows] / (cur * S[rows] + (1 - cur) * (1 - G[rows])))
        pk[s] = post + (1 - post) * T[rows]
    return pred


# --------------------------------------------------------------------------- PFA
def _pfa_X(df: pd.DataFrame, index: dict) -> csr_matrix:
    j = df["skill"].map(index).fillna(-1).astype(int).to_numpy()
    ok = j >= 0
    r = np.flatnonzero(ok)
    ns = len(index)
    rows = np.concatenate([r, r, r])
    cols = np.concatenate([j[ok], ns + j[ok], 2 * ns + j[ok]])
    data = np.concatenate([np.ones(r.size), df["succ"].to_numpy(float)[ok], df["fail"].to_numpy(float)[ok]])
    return csr_matrix((data, (rows, cols)), shape=(len(df), 3 * ns))


def pfa_fit(train: pd.DataFrame):
    index = {s: i for i, s in enumerate(sorted(train["skill"].unique()))}
    model = LogisticRegression(C=1.0, max_iter=3000)
    model.fit(_pfa_X(train, index), train["correct"].to_numpy())
    return model, index


# --------------------------------------------------------------------------- métriques
def ece(y, p, bins: int = 10) -> float:
    idx = np.minimum((p * bins).astype(int), bins - 1)
    tot = 0.0
    for b in range(bins):
        m = idx == b
        if m.any():
            tot += m.sum() * abs(p[m].mean() - y[m].mean())
    return float(tot / len(y))


def scores(y, p) -> dict:
    return {"AUC": float(roc_auc_score(y, p)), "RMSE": float(np.sqrt(np.mean((y - p) ** 2))),
            "logloss": logloss(y, p), "ECE": ece(y, p)}


def bootstrap(test: pd.DataFrame, preds: dict, ref: str, n_boot: int = 200, seed: int = 1) -> dict:
    """IC 95 % en ré-échantillonnant les ÉLÈVES ; différences appariées par rapport à `ref`."""
    y = test["correct"].to_numpy()
    groups = test.groupby("user_id").indices
    keys = list(groups)
    rng = np.random.default_rng(seed)
    acc = {m: {"AUC": [], "RMSE": []} for m in preds}
    diff = {m: [] for m in preds if m != ref}
    for _ in range(n_boot):
        idx = np.concatenate([groups[keys[i]] for i in rng.integers(len(keys), size=len(keys))])
        yy = y[idx]
        aucs = {}
        for m, p in preds.items():
            pp = p[idx]
            aucs[m] = roc_auc_score(yy, pp)
            acc[m]["AUC"].append(aucs[m])
            acc[m]["RMSE"].append(np.sqrt(np.mean((yy - pp) ** 2)))
        for m in diff:
            diff[m].append(aucs[ref] - aucs[m])
    ci = lambda v: [float(np.percentile(v, 2.5)), float(np.percentile(v, 97.5))]   # noqa: E731
    return {"ic": {m: {k: ci(v) for k, v in d.items()} for m, d in acc.items()},
            "diff_auc": {m: {"moyenne": float(np.mean(v)), "ic": ci(v)} for m, v in diff.items()}}


# --------------------------------------------------------------------------- niveau « maîtrisé »
def _seq_summary(df: pd.DataFrame, flag_after: np.ndarray) -> dict:
    """flag_after[i] : niveau « maîtrisé » atteint APRÈS la réponse i. Résumé par séquence
    (élève × compétence) et réussite à la réponse qui SUIT une déclaration de maîtrise."""
    seq = df["seq"].to_numpy()
    k = df["k"].to_numpy()
    y = df["correct"].to_numpy()
    first = pd.Series(np.where(flag_after, k + 1, np.inf)).groupby(seq).min()
    before = pd.Series(flag_after).groupby(seq).shift(1).fillna(False).to_numpy(bool)
    reached = first[np.isfinite(first)]
    return {"atteint": np.isfinite(first),
            "part_sequences_atteignant": float(np.isfinite(first).mean()),
            "reponses_pour_atteindre_mediane": float(reached.median()) if len(reached) else None,
            "reussite_reponse_suivante": float(y[before].mean()) if before.any() else None,
            "n_reponses_suivantes": int(before.sum())}


def tutor_flag(df: pd.DataFrame) -> np.ndarray:
    """Critère du tuteur ASSISTments : 3 bonnes réponses d'affilée (réponse courante comprise)."""
    return (df["streak"].to_numpy() + df["correct"].to_numpy() >= 3) & (df["correct"].to_numpy() == 1)


def mastery_rule_stats(df: pd.DataFrame, score_after, eff_after, thr: float, min_n: float, tutor=None) -> dict:
    flag = (score_after >= thr) & (eff_after >= min_n)
    st = _seq_summary(df, flag)
    tut = _seq_summary(df, tutor_flag(df))["atteint"] if tutor is None else tutor
    rule = st.pop("atteint")
    tpr = float(rule[tut].mean()) if tut.any() else None
    fpr = float(rule[~tut].mean()) if (~tut).any() else None
    return {"seuil": thr, "min_reponses": min_n, **st,
            "accord_si_tuteur_maitrise": tpr, "maitrise_sans_critere_tuteur": fpr,
            "youden": None if tpr is None or fpr is None else tpr - fpr}


def tutor_rule_stats(df: pd.DataFrame) -> dict:
    st = _seq_summary(df, tutor_flag(df))
    st.pop("atteint")
    return st


def answers_to_mastery(prm: dict, thr: float, min_n: float, b: float = 0.0, cap: int = 50):
    """Nombre de bonnes réponses d'affilée (questions de difficulté b) pour atteindre « maîtrisé »."""
    g, mu, sd = prm["guess"], prm["mu"], prm["sd"]
    d = 1.0 if not prm["half_life"] else 0.5 ** (1.0 / prm["half_life"])
    D, E = np.zeros(GRID.size), 0.0
    prior = -(GRID - mu) ** 2 / (2 * sd * sd)
    logp = np.log(np.clip(g + (1 - g) * _sig(GRID - b), 1e-9, 1))
    for n in range(1, cap + 1):
        D, E = d * D + logp, d * E + 1
        if _sig(GRID[np.argmax(D + prior)]) >= thr and E >= min_n:
            return n
    return None


def choose_rule(train: pd.DataFrame, score_after, eff_after) -> dict:
    """Seuil et nombre minimal de réponses choisis sur les élèves d'apprentissage pour coïncider au
    mieux, séquence par séquence, avec le critère du tuteur (3 bonnes d'affilée) : on maximise
    (part des séquences « maîtrisées » selon le tuteur que la règle déclare aussi maîtrisées)
    − (part des séquences NON maîtrisées selon le tuteur que la règle déclare maîtrisées)."""
    tut = _seq_summary(train, tutor_flag(train))["atteint"]
    rows = [mastery_rule_stats(train, score_after, eff_after, round(float(t), 2), mn, tut)
            for t in np.arange(0.55, 0.951, 0.05) for mn in (1.0, 2.0, 3.0)]
    rows = [r for r in rows if r["youden"] is not None]
    return max(rows, key=lambda r: (round(r["youden"], 3), -(r["reponses_pour_atteindre_mediane"] or 99)))


# --------------------------------------------------------------------------- figures
def figures(out: Path, test, preds, res, names, synthetic: bool = False):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    out.mkdir(parents=True, exist_ok=True)
    order = sorted(preds, key=lambda m: res["scores"][m]["AUC"])
    fig, ax = plt.subplots(figsize=(8, 0.6 * len(order) + 1.2))
    for i, m in enumerate(order):
        a = res["scores"][m]["AUC"]
        lo, hi = res["bootstrap"]["ic"][m]["AUC"]
        col = "#2563eb" if m.startswith("rasch") else "#9ca3af"
        ax.barh(i, a, color=col)
        ax.errorbar(a, i, xerr=[[a - lo], [hi - a]], color="black", capsize=3, lw=1)
        ax.text(hi + 0.004, i, f"{a:.3f}", va="center", fontsize=9)
    ax.set_yticks(range(len(order)), [names[m] for m in order], fontsize=9)
    lo_all = min(res["bootstrap"]["ic"][m]["AUC"][0] for m in order)
    ax.set_xlim(max(0.45, lo_all - 0.03), min(1.0, max(res["scores"][m]["AUC"] for m in order) + 0.05))
    ax.set_xlabel("AUC de la réponse suivante (élèves de test, IC 95 % bootstrap par élève)")
    ax.spines[["top", "right"]].set_visible(False)
    if synthetic:
        ax.set_title("DONNÉES INVENTÉES — test du code, scores sans valeur", color="#b91c1c", fontsize=10)
    fig.tight_layout()
    fig.savefig(out / "maitrise_auc.png", dpi=150)
    plt.close(fig)

    y = test["correct"].to_numpy()
    fig, ax = plt.subplots(figsize=(5.5, 5.2))
    ax.plot([0, 1], [0, 1], ls="--", color="#9ca3af", lw=1)
    for m in [k for k in ("bkt", "pfa", "rasch_plateforme", "rasch_regle") if k in preds]:
        p = preds[m]
        idx = np.minimum((p * 10).astype(int), 9)
        xs = [p[idx == b].mean() for b in range(10) if (idx == b).sum() >= 50]
        ys = [y[idx == b].mean() for b in range(10) if (idx == b).sum() >= 50]
        ax.plot(xs, ys, marker="o", ms=4, label=names[m])
    ax.set_xlabel("Probabilité prédite de bonne réponse")
    ax.set_ylabel("Taux de bonnes réponses observé")
    ax.legend(fontsize=8)
    ax.spines[["top", "right"]].set_visible(False)
    if synthetic:
        ax.set_title("DONNÉES INVENTÉES — test du code", color="#b91c1c", fontsize=10)
    fig.tight_layout()
    fig.savefig(out / "maitrise_calibration.png", dpi=150)
    plt.close(fig)


# --------------------------------------------------------------------------- programme principal
NAMES = {"moyenne_competence": "Moyenne de la compétence", "taux_lisse": "Taux de réussite lissé de l'élève",
         "bkt": "BKT", "pfa": "PFA", "rasch_plateforme": "Plateforme, tel quel",
         "rasch_regle": "Plateforme, réglé"}


def run(df: pd.DataFrame, info: dict, out: Path, source: str, synthetic: bool, n_boot: int) -> dict:
    t0 = time.time()
    train, test = split_users(df)
    log(f"apprentissage : {train['user_id'].nunique()} élèves, {len(train)} réponses ; "
        f"test : {test['user_id'].nunique()} élèves, {len(test)} réponses")
    diff = item_difficulty(train)
    train, test = attach_b(train, diff), attach_b(test, diff)
    y = test["correct"].to_numpy()
    preds = {}

    sk = train.groupby("skill")["correct"].mean()
    preds["moyenne_competence"] = test["skill"].map(sk).fillna(train["correct"].mean()).to_numpy()
    preds["taux_lisse"] = ((test["succ"] + 1) / (test["k"] + 2)).to_numpy(float)

    log("BKT : estimation EM par compétence...")
    bkt = bkt_fit(train)
    preds["bkt"] = bkt_predict(test, bkt)

    log("PFA : régression logistique...")
    pfa, index = pfa_fit(train)
    preds["pfa"] = pfa.predict_proba(_pfa_X(test, index))[:, 1]

    log("Modèle de la plateforme, tel quel...")
    p_plat, s_plat, e_plat = rasch_run(test, **PLATFORM)
    preds["rasch_plateforme"] = p_plat

    log("Modèle de la plateforme : réglage sur les élèves d'apprentissage...")
    tuned, trace = tune_rasch(train)
    log(f"  paramètres retenus : {tuned}")
    p_tun, s_tun, e_tun = rasch_run(test, **tuned)
    preds["rasch_regle"] = p_tun

    res = {"source": source, "synthetique": synthetic, "donnees": info,
           "split": {"eleves_apprentissage": int(train["user_id"].nunique()), "eleves_test": int(test["user_id"].nunique()),
                     "reponses_apprentissage": int(len(train)), "reponses_test": int(len(test))},
           "scores": {m: scores(y, p) for m, p in preds.items()},
           "parametres_regles": tuned, "trace_reglage": trace}
    log(f"Bootstrap par élève ({n_boot} tirages)...")
    res["bootstrap"] = bootstrap(test, preds, ref="rasch_regle", n_boot=n_boot)

    # seuil « maîtrisé »
    log("Niveau « maîtrisé »...")
    _, s_tr, e_tr = rasch_run(train, **tuned)
    rule = choose_rule(train, s_tr, e_tr)
    res["maitrise"] = {
        "critere_tuteur_test": tutor_rule_stats(test),
        "plateforme_tel_quel_test": mastery_rule_stats(test, s_plat, e_plat, MASTERED_FROM, MIN_EFFECTIVE_N),
        "plateforme_nouveau_seuil_test": mastery_rule_stats(test, s_plat, e_plat, NEW_MASTERED_FROM, NEW_MIN_EFFECTIVE_N),
        "modele_regle_seuils_actuels_test": mastery_rule_stats(test, s_tun, e_tun, MASTERED_FROM, MIN_EFFECTIVE_N),
        "regle_choisie": {"seuil": rule["seuil"], "min_reponses": rule["min_reponses"],
                          "youden_apprentissage": rule["youden"]},
        "modele_regle_regle_choisie_test": mastery_rule_stats(test, s_tun, e_tun, rule["seuil"], rule["min_reponses"]),
        "bonnes_reponses_moyennes_pour_maitriser": {
            "plateforme_actuelle": answers_to_mastery(PLATFORM, MASTERED_FROM, MIN_EFFECTIVE_N),
            "modele_regle_regle_choisie": answers_to_mastery(tuned, rule["seuil"], rule["min_reponses"])},
    }
    res["bkt_parametres_medians"] = bkt["__defaut__"]
    res["duree_s"] = round(time.time() - t0, 1)

    out.mkdir(parents=True, exist_ok=True)
    figures(out / "figures", test, preds, res, NAMES, synthetic)
    (out / "metrics.json").write_text(json.dumps(res, ensure_ascii=False, indent=2, default=float), encoding="utf-8")
    (out / "params.json").write_text(json.dumps({"rasch": tuned, "maitrise": res["maitrise"]["regle_choisie"],
                                                 "attention": "réglé sur ASSISTments ; demi-vie en NOMBRE DE RÉPONSES, "
                                                              "pas en jours"}, ensure_ascii=False, indent=2),
                                     encoding="utf-8")
    (out / "report.md").write_text(report(res), encoding="utf-8")
    log(f"terminé en {res['duree_s']} s ; rapport : {out / 'report.md'}")
    return res


def _f(x, d=3):
    return "–" if x is None else f"{x:.{d}f}".replace(".", ",")


def report(r: dict) -> str:
    S, B = r["scores"], r["bootstrap"]
    L = []
    if r["synthetique"]:
        L += ["# ⚠ DONNÉES INVENTÉES — test du code uniquement", "",
              "Ces chiffres viennent de données générées par `assistments_synth.py`. Ils ne mesurent RIEN "
              "et ne doivent jamais être présentés. Téléchargez le vrai fichier ASSISTments puis relancez.", ""]
    L += ["# Validation externe du modèle de maîtrise par concept (ASSISTments 2009-2010)", "",
          f"Généré le {datetime.now():%d/%m/%Y %H:%M} — source : `{r['source']}`", "",
          "## Données", ""]
    d = r["donnees"]
    L += [f"- {d['lignes']} réponses (premières tentatives) de {d['eleves']} élèves, {d['competences']} compétences, "
          f"{d['questions']} questions ; taux de réussite global {_f(d['taux_reussite'])}.",
          f"- Nettoyage : {d['sans_competence']} lignes sans compétence, {d['correct_non_binaire']} lignes à "
          f"`correct` non binaire et {d['doublons_retires']} doublons (même réponse, même compétence) retirés"
          + (f", {d['questions_d_aide_retirees']} questions d'aide retirées." if "questions_d_aide_retirees" in d else "."),
          f"- Séparation par élève : {r['split']['eleves_apprentissage']} élèves d'apprentissage "
          f"({r['split']['reponses_apprentissage']} réponses), {r['split']['eleves_test']} élèves de test "
          f"({r['split']['reponses_test']} réponses).", "",
          "## Prédiction de la réponse suivante (élèves de test)", "",
          "| Modèle | AUC [IC 95 %] | RMSE | Log-loss | ECE |", "|---|---|---|---|---|"]
    for m in sorted(S, key=lambda m: -S[m]["AUC"]):
        lo, hi = B["ic"][m]["AUC"]
        L.append(f"| {NAMES[m]} | {_f(S[m]['AUC'])} [{_f(lo)} ; {_f(hi)}] | {_f(S[m]['RMSE'])} | "
                 f"{_f(S[m]['logloss'])} | {_f(S[m]['ECE'])} |")
    L += ["", "Différence d'AUC appariée (modèle de la plateforme réglé − autre modèle, mêmes tirages) :", ""]
    for m, v in B["diff_auc"].items():
        lo, hi = v["ic"]
        verdict = "meilleur" if lo > 0 else ("moins bon" if hi < 0 else "pas de différence nette")
        L.append(f"- vs {NAMES[m]} : {v['moyenne']:+.3f} [{lo:+.3f} ; {hi:+.3f}] → {verdict}".replace(".", ","))
    t = r["parametres_regles"]
    L += ["", "## Réglage du modèle de la plateforme (élèves d'apprentissage uniquement)", "",
          "| Paramètre | Plateforme | Réglé |", "|---|---|---|",
          f"| Hasard g | {_f(PLATFORM['guess'], 2)} | {_f(t['guess'], 2)} |",
          f"| A priori : moyenne | {_f(PLATFORM['mu'], 1)} | {_f(t['mu'], 1)} |",
          f"| A priori : écart-type | {_f(PLATFORM['sd'], 2)} | {_f(t['sd'], 2)} |",
          f"| Oubli (demi-vie) | aucun (14 jours ≈ aucun ici) | "
          f"{'aucun' if not t['half_life'] else str(t['half_life']) + ' réponses'} |",
          f"| Difficulté | 3 niveaux | {t['btype']} |", ""]
    M = r["maitrise"]
    tu = M["critere_tuteur_test"]

    def nxt(st):
        if st["reussite_reponse_suivante"] is None:
            return "– (n = 0)"
        return f"{_f(st['reussite_reponse_suivante'])} (n = {st['n_reponses_suivantes']})"

    L += ["## Niveau « maîtrisé » (élèves de test)", "",
          "Pour chaque série élève × compétence : la règle déclare-t-elle la maîtrise, après combien de réponses, "
          "et coïncide-t-elle avec le critère du tuteur ASSISTments (3 bonnes d'affilée, utilisé en classe) ?", "",
          "| Règle | Séries « maîtrisées » | Réponses nécessaires (médiane) | Accord si le tuteur dit maîtrisé | "
          "Maîtrise sans le critère du tuteur | Réussite à la réponse suivante |",
          "|---|---|---|---|---|---|",
          f"| Tuteur : 3 bonnes d'affilée | {_f(tu['part_sequences_atteignant'])} | "
          f"{_f(tu['reponses_pour_atteindre_mediane'], 0)} | – | – | {nxt(tu)} |"]
    for key, lab in (("plateforme_tel_quel_test", "Plateforme, ancien seuil (score ≥ 0,80 et ≥ 2 réponses)"),
                     ("plateforme_nouveau_seuil_test", "Plateforme, seuil actuel (score ≥ 0,55 et ≥ 3 réponses)"),
                     ("modele_regle_seuils_actuels_test", "Modèle réglé, ancien seuil"),
                     ("modele_regle_regle_choisie_test",
                      f"Modèle réglé, score ≥ {_f(M['regle_choisie']['seuil'], 2)} et ≥ "
                      f"{M['regle_choisie']['min_reponses']:.0f} réponse(s)")):
        s = M[key]
        L.append(f"| {lab} | {_f(s['part_sequences_atteignant'])} | {_f(s['reponses_pour_atteindre_mediane'], 0)} | "
                 f"{_f(s['accord_si_tuteur_maitrise'])} | {_f(s['maitrise_sans_critere_tuteur'])} | {nxt(s)} |")
    bm = M["bonnes_reponses_moyennes_pour_maitriser"]
    L += ["", "La dernière règle (seuil et nombre minimal de réponses) a été choisie sur les élèves d'apprentissage "
              "pour coïncider au mieux avec le critère du tuteur. « Réussite à la réponse suivante » n'existe que "
              "si l'élève a continué après la déclaration : peu de cas, à lire avec prudence.", "",
          f"Bonnes réponses d'affilée (questions moyennes, sans erreur) pour atteindre « maîtrisé » : "
          f"{bm['plateforme_actuelle'] or 'jamais (≤ 50)'} avec la plateforme actuelle, "
          f"{bm['modele_regle_regle_choisie'] or 'jamais (≤ 50)'} avec le modèle réglé et la règle choisie.", "",
          "## Limites (à dire à l'oral)", "",
          "- ASSISTments, ce sont des élèves de collège américains en mathématiques, pas des employés de banque : "
          "on valide la MÉTHODE (la formule et son réglage), pas les chiffres de Wifak Learning.",
          "- Pas de date par réponse dans ce fichier : l'oubli est testé en nombre de réponses, pas en jours.",
          "- Dans le tuteur, une série s'arrête souvent après 3 bonnes d'affilée : on observe peu de réponses "
          "après la maîtrise, ce qui limite la mesure du taux de réussite « maîtrisé ».",
          "- Une question liée à plusieurs compétences compte une fois par compétence (pratique usuelle).", "",
          "## Figures", "", "- `figures/maitrise_auc.png`", "- `figures/maitrise_calibration.png`", ""]
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", default=str(ROOT / "data" / "assistments"), help="dossier ou fichier .csv")
    ap.add_argument("--synthetic", action="store_true", help="données inventées (test du code)")
    ap.add_argument("--original-only", action="store_true", help="ne garder que les questions principales")
    ap.add_argument("--max-students", type=int, default=0, help="limiter le nombre d'élèves (test rapide)")
    ap.add_argument("--n-boot", type=int, default=200)
    a = ap.parse_args()
    if a.synthetic:
        from app.analytics.assistments_synth import make_synthetic
        df, info = clean(make_synthetic())
        source, out = "données inventées (assistments_synth.py)", OUT_DIR / "synthetique"
    else:
        p = Path(a.data)
        path = p if p.is_file() else find_csv(p)
        log(f"lecture de {path.name}...")
        df, info = load_assistments(path, a.original_only)
        source, out = path.name, OUT_DIR
    if a.max_students:
        keep = sorted(df["user_id"].unique())[: a.max_students]
        df, info = clean(df[df["user_id"].isin(keep)].drop(columns=["seq", "k", "succ", "fail", "streak"]))
    log(f"{info['lignes']} réponses, {info['eleves']} élèves, {info['competences']} compétences")
    run(df, info, out, source, a.synthetic, a.n_boot)


if __name__ == "__main__":
    main()
