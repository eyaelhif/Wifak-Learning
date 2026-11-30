# -*- coding: utf-8 -*-
"""Profils d'apprenants : clustering (K-means).
  0. niveau : par défaut on groupe les APPRENANTS (une ligne = moyenne de toutes ses séances ;
     quiz : score moyen sur ses séances avec quiz, quiz_absent = part de séances sans quiz).
     Un apprenant a ainsi UN profil, plus stable qu'un profil par séance ; level="seance" garde l'ancien mode.

  1. variables de séance (CLUSTER_FEATURES : sans l'heure ni nb_diapos), plafonnées au 5e / 95e percentile,
     puis standardisées (StandardScaler) ;
  2. K-means pour k = 2 … 8 ; k choisi par le score silhouette (séparation des groupes) ;
     l'inertie (méthode du coude) est aussi enregistrée pour le rapport ;
  3. chaque groupe est NOMMÉ d'après son centre (en écarts-types par rapport à la moyenne) :
     survoleur, distrait, révision, lecteur attentif… ;
  4. validation : stabilité (ARI entre 10 entraînements sur 80 % des séances, graines différentes)
     et utilité (les scores de quiz diffèrent-ils entre profils ? test de Kruskal-Wallis) ;
  5. ACP en 2 dimensions pour visualiser les groupes.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
from sklearn.metrics import adjusted_rand_score, silhouette_score
from sklearn.preprocessing import StandardScaler

from app.engagement.features import SESSION_FEATURES, session_matrix

# Variables utilisées pour le clustering : on retire l'heure (heure_sin, heure_cos : elle ne décrit pas
# un comportement de lecture), nb_diapos (presque redondant avec duree_min) et le quiz (score_quiz,
# quiz_absent) : les profils sont formés sur la LECTURE seule, le quiz sert ensuite à les VALIDER
# (Kruskal-Wallis) ; sinon le test serait circulaire.
CLUSTER_FEATURES = [f for f in SESSION_FEATURES
                    if f not in ("heure_sin", "heure_cos", "nb_diapos", "score_quiz", "quiz_absent")]
CLIP_PCT = (5, 95)        # valeurs extrêmes plafonnées au 5e et au 95e percentile avant la standardisation


def _matrix(data: pd.DataFrame, features: list[str]) -> np.ndarray:
    """Matrice de clustering ; score de quiz absent -> médiane (l'indicateur quiz_absent garde l'information)."""
    X = data[features].copy()
    if "score_quiz" in X:
        X["score_quiz"] = X["score_quiz"].fillna(X["score_quiz"].median() if X["score_quiz"].notna().any() else 0.5)
    return X.to_numpy(dtype=float)


def _prepare(bundle: dict, data: pd.DataFrame) -> np.ndarray:
    """Même préparation qu'à l'entraînement : variables, plafonnement, standardisation."""
    feats = bundle.get("features", SESSION_FEATURES)
    X = _matrix(data, feats)
    if bundle.get("clip") is not None:
        lo, hi = bundle["clip"]
        X = np.clip(X, lo, hi)
    return bundle["scaler"].transform(X)

# règles de nommage : (nom, variable, signe) ; un groupe prend le nom dont le critère est le plus fort
NAME_RULES = [
    ("Survoleur", "part_survol", +1),
    ("Distrait (autres onglets)", "part_hors_page", +1),
    ("Inactif", "part_inactif", +1),
    ("Révision", "taux_retour", +1),
]


def _name_clusters(centres_z: pd.DataFrame) -> dict[int, str]:
    """Nom de chaque groupe : la variable la plus anormale (en écarts-types) de son centre.
    Un groupe sans variable au-dessus de +0,5 écart-type est un « Lecteur attentif »."""
    candidates = []
    for k, row in centres_z.iterrows():
        for name, var, sign in NAME_RULES:
            candidates.append((sign * row[var], k, name))
    names, used = {}, set()
    for score, k, name in sorted(candidates, reverse=True):
        if score < 0.5 or k in names or name in used:
            continue
        names[k], used = name, used | {name}
    attentive = [k for k in centres_z.index if k not in names]
    # parmi les groupes restants, le plus rapide (séances courtes en diapositives) = « Lecteur régulier »
    for j, k in enumerate(sorted(attentive, key=lambda k: -centres_z.loc[k, "ratio_median"])):
        names[k] = "Lecteur attentif" if j == 0 else f"Lecteur attentif {j + 1}"
    return names


def learner_table(sfeat: pd.DataFrame) -> pd.DataFrame:
    """Une ligne par apprenant : moyenne des variables de ses séances (score_quiz : moyenne des séances
    avec quiz ; quiz_absent : part de ses séances sans quiz) + nombre de séances."""
    g = sfeat.groupby("user_id")
    t = g[SESSION_FEATURES].mean()
    t["n_seances"] = g.size()
    return t.reset_index()


def _table(sfeat: pd.DataFrame, level: str) -> pd.DataFrame:
    return learner_table(sfeat) if level == "apprenant" else sfeat


def fit(sfeat: pd.DataFrame, k_range=range(2, 9), seed: int = 42, k: int | None = None,
        level: str = "apprenant") -> dict:
    data = _table(sfeat, level)
    k_range = [kk for kk in k_range if kk < len(data)]
    X = _matrix(data, CLUSTER_FEATURES)
    lo, hi = np.percentile(X, CLIP_PCT[0], axis=0), np.percentile(X, CLIP_PCT[1], axis=0)
    X = np.clip(X, lo, hi)
    scaler = StandardScaler().fit(X)
    Z = scaler.transform(X)
    sample = np.random.default_rng(seed).choice(len(Z), size=min(len(Z), 4000), replace=False)
    curve = []
    for kk in k_range:
        km = KMeans(n_clusters=kk, n_init=10, random_state=seed).fit(Z)
        curve.append({"k": kk, "inertie": float(km.inertia_),
                      "silhouette": float(silhouette_score(Z[sample], km.labels_[sample]))})
    best_k = k or max(curve, key=lambda c: c["silhouette"])["k"]
    km = KMeans(n_clusters=best_k, n_init=20, random_state=seed).fit(Z)
    centres_z = pd.DataFrame(km.cluster_centers_, columns=CLUSTER_FEATURES)
    centres = pd.DataFrame(scaler.inverse_transform(km.cluster_centers_), columns=CLUSTER_FEATURES)
    names = _name_clusters(centres_z)
    # stabilité : 10 entraînements sur 80 % des séances, comparés au modèle complet (ARI)
    rng = np.random.default_rng(seed)
    aris = []
    for r in range(10):
        idx = rng.choice(len(Z), size=int(0.8 * len(Z)), replace=False)
        sub = KMeans(n_clusters=best_k, n_init=5, random_state=seed + r + 1).fit(Z[idx])
        aris.append(adjusted_rand_score(km.labels_, sub.predict(Z)))
    pca = PCA(n_components=2, random_state=seed).fit(Z)
    return {"scaler": scaler, "kmeans": km, "k": best_k, "names": names, "curve": curve,
            "centres": centres, "centres_z": centres_z, "ari_stabilite": aris, "pca": pca,
            "pca_variance": pca.explained_variance_ratio_.tolist(), "level": level, "n_points": len(data),
            "features": CLUSTER_FEATURES, "clip": (lo, hi), "taille_groupes": np.bincount(km.labels_).tolist()}


def assign_points(bundle: dict, sfeat: pd.DataFrame) -> pd.DataFrame:
    """Un point par élément groupé (apprenant ou séance) : profil + coordonnées ACP (pour les graphiques)."""
    data = _table(sfeat, bundle.get("level", "seance"))
    Z = _prepare(bundle, data)
    labels = bundle["kmeans"].predict(Z)
    xy = bundle["pca"].transform(Z)
    out = data[["user_id"] + (["session_id", "course_id"] if "session_id" in data else [])].copy()
    out["cluster"] = labels
    out["profil"] = [bundle["names"][k] for k in labels]
    out["pca_x"], out["pca_y"] = xy[:, 0], xy[:, 1]
    return out


def assign(bundle: dict, sfeat: pd.DataFrame) -> pd.DataFrame:
    """Profil de chaque SÉANCE (pour l'API) ; en mode apprenant, chaque séance reçoit le profil de son apprenant."""
    pts = assign_points(bundle, sfeat)
    if bundle.get("level", "seance") != "apprenant":
        return pts
    out = sfeat[["session_id", "user_id", "course_id"]].copy()
    return out.merge(pts, on="user_id", how="left")


def quiz_difference(assigned: pd.DataFrame, sfeat: pd.DataFrame, level: str = "seance") -> dict:
    """Kruskal-Wallis : les scores au quiz diffèrent-ils selon le profil ? (séances avec un quiz)"""
    from scipy.stats import kruskal
    d = assigned.merge(sfeat[["session_id", "score_quiz"]], on="session_id").dropna(subset=["score_quiz"])
    if level == "apprenant":                     # un point par apprenant : son score moyen
        d = d.groupby("user_id").agg(score_quiz=("score_quiz", "mean"), profil=("profil", "first")).reset_index()
    groups = [g["score_quiz"].to_numpy() for _, g in d.groupby("profil") if len(g) >= 3]
    means = d.groupby("profil")["score_quiz"].agg(["mean", "count"]).round(3).to_dict("index")
    if len(groups) < 2:
        return {"moyennes": means}
    stat, p = kruskal(*groups)
    return {"H": float(stat), "p_value": float(p), "moyennes": means}


def ari_vs_truth(assigned: pd.DataFrame, user_type: dict) -> float:
    """Simulation seulement : accord entre les profils trouvés et les types simulés (1 = parfait)."""
    assigned = assigned.drop_duplicates("user_id")          # un apprenant = un point
    truth = assigned["user_id"].map(user_type)
    ok = truth.notna()
    return float(adjusted_rand_score(truth[ok], assigned.loc[ok, "cluster"]))
