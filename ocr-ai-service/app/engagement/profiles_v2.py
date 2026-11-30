# -*- coding: utf-8 -*-
"""Profils d'apprenants, version 2 : K-means justifié, noms vérifiables, statut de confiance, trajectoire.

Activée par `PROFILES_V2 = True` (common.py) ; `profiles.py` (V1) reste inchangé pour la comparaison
(evaluate_profiles.py). Mêmes fonctions publiques que la V1 : fit, assign_points, assign, quiz_difference.

Ce qui change, et pourquoi (mesures : models/engagement/profils_evaluation_*.json) :

1. VARIABLES — 4 dimensions, une variable par comportement (Spearman |ρ| ≥ 0,8 = doublon retiré) :
     lecture     part_survol (diapositives vues < 37 % du temps attendu), ratio_median (rythme de lecture)
     attention   part_hors_page (temps sur un autre onglet), part_inactif (temps sans activité, lecture lente tolérée)
     engagement  couverture (diapositive la plus avancée ÷ diapositives du cours), taux_retour (retours en arrière)
     régularité  seances_par_semaine
   retirées : onglets_par_heure (ρ = 0,90 à 0,98 avec part_hors_page : doublon), duree_min (dépend de la
   longueur du cours, pas de l'apprenant), ratio_ecart_type (ρ ≈ 0,6 avec 3 autres variables : mélange de
   survol, d'inactivité et d'onglets ; l'ablation montre ce qu'il apporte).
2. AGRÉGATION — par apprenant, moyenne PONDÉRÉE par la durée des séances (une séance de 2 min ne pèse pas
   autant qu'une heure) ; les groupes sont formés avec les apprenants d'au moins MIN_SESSIONS séances,
   les autres sont classés ensuite avec le statut « provisoire ».
3. CHOIX DE k — règle écrite : k admissible si son plus petit profil réunit au moins 5 % des apprenants
   (et 3 au moins) et si sa stabilité bootstrap hors sac (ARI) atteint 0,6 ; parmi les admissibles, meilleur
   rang moyen sur silhouette ↑, Davies-Bouldin ↓, Calinski-Harabasz ↑ et stabilité ↑ ; égalité -> plus petit
   k (parcimonie). Aucun admissible -> k le plus stable.
4. NOMS — seuils ABSOLUS sur le centre du profil (unités d'origine), pas un classement relatif ; chaque nom
   a sa phrase de preuve ; plusieurs critères -> nom mixte ; aucun -> « Profil intermédiaire ».
5. CONFIANCE — par apprenant : « ambigu » si sa distance au 2e centre le plus proche dépasse à peine celle au
   plus proche (d1 / d2 ≥ 0,85) ; « provisoire » sous MIN_SESSIONS séances.
6. SOURCES — composition de chaque profil (réel / démonstration / simulation) ; un profil fait à ≥ 80 % d'une
   source minoritaire est signalé « artefact probable » (cas observé : les 4 vrais comptes isolés en un profil).
7. TRAJECTOIRE — profil recalculé sur une fenêtre glissante de 3 séances consécutives : « stable » ou
   « en évolution » au lieu d'une étiquette définitive.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
from sklearn.metrics import (adjusted_rand_score, calinski_harabasz_score, davies_bouldin_score,
                             silhouette_score)
from sklearn.preprocessing import StandardScaler

from app.engagement.profiles import ari_vs_truth, quiz_difference  # noqa: F401  (réexportés, inchangés)

DIMENSIONS = {
    "lecture": ["part_survol", "ratio_median"],
    "attention": ["part_hors_page", "part_inactif"],
    "engagement": ["couverture", "taux_retour"],
    "regularite": ["seances_par_semaine"],
}
FEATURES = [f for fs in DIMENSIONS.values() for f in fs]
WEIGHTED = ["part_survol", "ratio_median", "part_hors_page", "part_inactif", "taux_retour"]
CLIP_PCT = (5, 95)
MIN_SESSIONS = 3            # en dessous : profil « provisoire » (non utilisé pour former les groupes)
MIN_FIT_LEARNERS = 12       # moins d'apprenants confirmés : groupes formés avec tous (signalé)
MIN_LEARNERS = 8            # moins d'apprenants au total : pas de profils (NotEnoughLearners)
K_RANGE = range(2, 9)
MIN_SHARE = 0.05            # plus petit profil admissible : 5 % des apprenants (et 3 au moins)
MIN_STABILITY = 0.6         # stabilité bootstrap hors sac minimale (ARI)
AMBIGUOUS = 0.85            # d1 / d2 au-dessus : apprenant entre deux profils
DOMINANCE = 0.80            # part d'une source minoritaire au-dessus : artefact probable
WINDOW = 3                  # trajectoire : fenêtre de 3 séances consécutives

# Seuils des noms (unités d'origine). part_survol : une diapositive « survolée » = vue moins de 37 % du temps
# de lecture attendu (sessions.py : ratio_temps < -1). Choix d'expert DOCUMENTÉS ; leur effet est mesuré par
# l'analyse de sensibilité (± 25 %, evaluate_profiles).
NAME_RULES = [
    # (nom, variable, seuil, sens, phrase)
    # 25 % = un quart des diapositives (révisé : 35 % ratait les survoleurs simulés, médiane 30 % ; vérifié
    # ensuite sur le jeu de démonstration, autre générateur)
    ("Lecture superficielle", "part_survol", 0.25, +1, "survole {v:.0%} des diapositives"),
    ("Attention dispersée", "part_hors_page", 0.20, +1, "passe {v:.0%} du temps sur un autre onglet"),
    ("Peu actif", "part_inactif", 0.20, +1, "reste inactif {v:.0%} du temps"),
]
ATTENTIVE = {"part_survol": 0.20, "part_hors_page": 0.10, "part_inactif": 0.10}
DEEP_READER = 0.5            # ratio_median ≥ 0,5 (≈ 1,6 fois le temps attendu) sans distraction : lecture approfondie
LOW_COVERAGE = 0.40
LOW_REGULARITY = 0.75        # moins de 0,75 séance par semaine

# Noms affichés (compréhensibles par la personne qui suit l'engagement) et CODE stable de chaque profil.
# Le back-office choisit ses recommandations d'après le code : on peut changer un nom sans rien casser.
LABEL_ACTIF = "Actif"
LABEL_ACTIF_APPROFONDI = "Actif · lecture approfondie"
LABEL_MIXTE = "Profil mixte"
TENDANCE_GAP = 0.05          # profil mixte : tendance affichée si la 1re part dépasse la 2e d'au moins 5 points
PROFILE_CODES = {
    "Lecture superficielle": "SUPERFICIEL", "Attention dispersée": "DISPERSE", "Peu actif": "PEU_ACTIF",
    LABEL_ACTIF_APPROFONDI: "ACTIF_APPROFONDI", LABEL_ACTIF: "ACTIF", LABEL_MIXTE: "MIXTE",
    "Profil intermédiaire": "MIXTE",
    # anciens noms (modèles enregistrés avant le changement de libellés)
    "Survoleur": "SUPERFICIEL", "Distrait": "DISPERSE", "Inactif": "PEU_ACTIF",
    "Lecteur approfondi": "ACTIF_APPROFONDI", "Lecteur attentif": "ACTIF",
}


def profile_code(name: str | None) -> str:
    """Code stable d'un nom de profil : « Attention dispersée · progression faible » -> DISPERSE,
    « Profil mixte · tendance peu actif » -> MIXTE. Nom inconnu -> INCONNU."""
    if not name:
        return "INCONNU"
    for label, code in sorted(PROFILE_CODES.items(), key=lambda x: -len(x[0])):
        if name.startswith(label):
            return code
    return "INCONNU"


DEMO_USER_START = 900_001   # même seuil que EngagementController.java (apprenants de démo_dataset.py)


def source_of(user_id, session_id: str = "") -> str:
    """Source d'un apprenant. Seuls des marqueurs EXPLICITES comptent : préfixe de séance « sim- » (simulate.py),
    « demo- » ou identifiant ≥ 900001 (demo_dataset.py). Une plage d'identifiants ne suffit pas : un vrai employé
    peut avoir l'identifiant 10042."""
    sid = str(session_id)
    if sid.startswith("sim-"):
        return "simulation"
    if sid.startswith("demo-") or int(user_id) >= DEMO_USER_START:
        return "demonstration"
    return "reel"


# ── table par apprenant ───────────────────────────────────────────────────────
def _learner_rows(sf: pd.DataFrame) -> dict:
    w = sf["duree_min"].clip(lower=0.1).to_numpy()
    row = {c: float(np.average(sf[c].to_numpy(dtype=float), weights=w)) for c in WEIGHTED}
    prog = sf.groupby("course_id").apply(
        lambda g: (g["max_diapo"].max() + 1) / g["total_slides"].max()
        if pd.notna(g["total_slides"].max()) and g["total_slides"].max() > 0 else np.nan, include_groups=False)
    row["couverture"] = float(np.clip(prog.mean(), 0, 1)) if prog.notna().any() else np.nan
    start = pd.to_datetime(sf["start"])
    weeks = max((start.max() - start.min()).total_seconds() / 86400 / 7, 1.0)
    row["seances_par_semaine"] = len(sf) / weeks
    row["n_seances"] = len(sf)
    q = sf["score_quiz"].dropna()
    row["score_quiz"] = float(q.mean()) if len(q) else np.nan
    row["source"] = source_of(sf["user_id"].iloc[0], sf["session_id"].iloc[0])
    return row


def learner_table(sfeat: pd.DataFrame) -> pd.DataFrame:
    rows = {u: _learner_rows(g) for u, g in sfeat.groupby("user_id")}
    t = pd.DataFrame.from_dict(rows, orient="index")
    t.index.name = "user_id"
    t["couverture"] = t["couverture"].fillna(t["couverture"].median() if t["couverture"].notna().any() else 0.5)
    return t.reset_index()


def _table(sfeat: pd.DataFrame, level: str = "apprenant") -> pd.DataFrame:  # même signature que la V1
    return learner_table(sfeat)


def _matrix(data: pd.DataFrame, features: list[str]) -> np.ndarray:
    return data[features].to_numpy(dtype=float)


def _prepare(bundle: dict, data: pd.DataFrame) -> np.ndarray:
    X = _matrix(data, bundle["features"])
    lo, hi = bundle["clip"]
    return bundle["scaler"].transform(np.clip(X, lo, hi))


# ── choix de k ────────────────────────────────────────────────────────────────
def _oob_stability(Z: np.ndarray, k: int, seed: int, n_boot: int = 30) -> float:
    rng = np.random.default_rng(seed)
    ref = KMeans(n_clusters=k, n_init=10, random_state=seed).fit(Z).labels_
    aris = []
    for b in range(n_boot):
        idx = rng.choice(len(Z), size=len(Z), replace=True)
        oob = np.setdiff1d(np.arange(len(Z)), idx)
        if len(oob) < 5 or len(np.unique(idx)) <= k:
            continue
        km = KMeans(n_clusters=k, n_init=5, random_state=seed + b + 1).fit(Z[idx])
        aris.append(adjusted_rand_score(ref[oob], km.predict(Z[oob])))
    return float(np.mean(aris)) if aris else 0.0


def choose_k(Z: np.ndarray, seed: int = 42, k_range=K_RANGE, n_boot: int = 100) -> tuple[int, list[dict]]:
    n = len(Z)
    rows = []
    for k in [k for k in k_range if k <= max(2, n // 3)]:
        km = KMeans(n_clusters=k, n_init=10, random_state=seed).fit(Z)
        if len(set(km.labels_)) < 2:
            continue
        sizes = np.bincount(km.labels_, minlength=k)
        rows.append({"k": k, "silhouette": float(silhouette_score(Z, km.labels_)),
                     "davies_bouldin": float(davies_bouldin_score(Z, km.labels_)),
                     "calinski_harabasz": float(calinski_harabasz_score(Z, km.labels_)),
                     "stabilite": _oob_stability(Z, k, seed, n_boot),
                     "plus_petit": int(sizes.min()), "part_plus_petit": float(sizes.min() / n),
                     "inertie": float(km.inertia_)})
    if not rows:
        return 2, rows
    df = pd.DataFrame(rows)
    df["admissible"] = (df["part_plus_petit"] >= MIN_SHARE) & (df["plus_petit"] >= 3) & (df["stabilite"] >= MIN_STABILITY)
    ranks = pd.concat([df["silhouette"].rank(ascending=False), df["davies_bouldin"].rank(ascending=True),
                       df["calinski_harabasz"].rank(ascending=False), df["stabilite"].rank(ascending=False)], axis=1)
    df["rang_moyen"] = ranks.mean(axis=1)
    pool = df[df["admissible"]]
    if len(pool):
        best = pool.sort_values(["rang_moyen", "k"]).iloc[0]["k"]
    else:
        best = df.sort_values(["stabilite", "k"], ascending=[False, True]).iloc[0]["k"]
    for r, (_i, d) in zip(rows, df.iterrows()):
        r["admissible"], r["rang_moyen"] = bool(d["admissible"]), float(d["rang_moyen"])
    return int(best), rows


# ── noms ──────────────────────────────────────────────────────────────────────
def name_profile(centre: pd.Series, means: pd.Series, rules=NAME_RULES, attentive=ATTENTIVE) -> tuple[str, str]:
    """(nom, phrase de preuve) d'un centre exprimé dans les unités d'origine."""
    fired = [(c[2] and centre[c[1]] / c[2], c) for c in rules if centre[c[1]] >= c[2]]
    proofs = []
    if fired:
        fired.sort(key=lambda x: -x[0])
        names = [c[0] for _s, c in fired]
        name = names[0] if len(names) == 1 else " · ".join(n.split(" (")[0] for n in names[:2])
        proofs = [c[4].format(v=centre[c[1]]) + f" (moyenne {means[c[1]]:.0%})" for _s, c in fired]
    elif all(centre[v] < s for v, s in attentive.items()):
        if centre["ratio_median"] >= DEEP_READER:
            name = LABEL_ACTIF_APPROFONDI
            proofs = [f"lit {np.exp(centre['ratio_median']):.1f} fois le temps attendu, sans distraction notable"]
        else:
            name = LABEL_ACTIF
            proofs = [f"survole {centre['part_survol']:.0%} des diapositives, {centre['part_hors_page']:.0%} du temps "
                      f"hors page, {centre['part_inactif']:.0%} inactif"]
    else:
        name = "Profil intermédiaire"
        proofs = ["aucun critère franchi nettement : comportement mixte"]
    tags = []
    if centre["couverture"] < LOW_COVERAGE:
        tags.append(f"progression faible ({centre['couverture']:.0%} du cours)")
    if centre["seances_par_semaine"] < LOW_REGULARITY:
        tags.append(f"irrégulier ({centre['seances_par_semaine']:.1f} séance/semaine)")
    return name, "; ".join(proofs + tags)


MAJORITY = 0.60            # un nom doit être vrai pour au moins 60 % des apprenants du profil


def _rule_ok(row, rule) -> bool:
    return row[rule[1]] >= rule[2]


def _attentive_ok(row, attentive=ATTENTIVE) -> bool:
    return all(row[v] < s for v, s in attentive.items())


def name_cluster(members: pd.DataFrame, means: pd.Series, rules=NAME_RULES, attentive=ATTENTIVE) -> tuple[str, str]:
    """Nom d'un profil vérifié sur ses MEMBRES : un critère ne donne son nom que s'il est vrai pour au moins
    MAJORITY des apprenants du profil (la médiane d'un groupe hétérogène peut « ressembler » à un profil actif
    alors que ses membres sont distraits ou inactifs). Sinon : « Profil mixte » (avec sa tendance si elle se
    détache d'au moins TENDANCE_GAP), et les parts mesurées dans la preuve."""
    med = members[FEATURES].median()
    n = max(len(members), 1)
    shares = [(float(members.apply(lambda r: _rule_ok(r, c), axis=1).mean()), c) for c in rules]
    fired = sorted([(sh, c) for sh, c in shares if sh >= MAJORITY], key=lambda x: -x[0])
    tags = name_profile(med, means, rules, attentive)[1].split("; ")
    tags = [t for t in tags if t.startswith(("progression faible", "irrégulier"))]
    if fired:
        names = [c[0] for _sh, c in fired]
        name = names[0] if len(names) == 1 else " · ".join(x.split(" (")[0] for x in names[:2])
        proofs = [c[4].format(v=med[c[1]]) + f" (moyenne {means[c[1]]:.0%}) — vrai pour {sh:.0%} des apprenants du profil"
                  for sh, c in fired]
        return name, "; ".join(proofs + tags)
    att = members[members.apply(lambda r: _attentive_ok(r, attentive), axis=1)]
    if len(att) / n >= MAJORITY:
        deep = float((att["ratio_median"] >= DEEP_READER).mean())
        name = LABEL_ACTIF_APPROFONDI if deep >= MAJORITY else LABEL_ACTIF
        proof = (f"{len(att) / n:.0%} des apprenants du profil lisent sans distraction notable (survol < 20 %, "
                 f"hors page < 10 %, inactivité < 10 %)")
        if name == LABEL_ACTIF_APPROFONDI:
            proof += f" ; {deep:.0%} d'entre eux lisent nettement plus lentement que le temps attendu"
        return name, "; ".join([proof] + tags)
    parts = ", ".join(f"{c[0].split(' (')[0].lower()} {sh:.0%}" for sh, c in shares)
    # tendance : le comportement le plus fréquent, s'il se détache nettement (sinon « Profil mixte » seul)
    cands = sorted([(sh, c[0]) for sh, c in shares] + [(len(att) / n, LABEL_ACTIF)], key=lambda x: -x[0])
    name = LABEL_MIXTE
    if cands[0][0] > 0 and (len(cands) < 2 or cands[0][0] - cands[1][0] >= TENDANCE_GAP):
        name = f"{LABEL_MIXTE} · tendance {cands[0][1].lower()}"
    return name, (f"aucun comportement ne concerne au moins {MAJORITY:.0%} des apprenants du profil "
                  f"({parts} ; actif {len(att) / n:.0%})"
                  + ("; " + "; ".join(tags) if tags else ""))


def short_tags(centre: pd.Series) -> list[str]:
    """Traits secondaires courts, pour distinguer deux profils de même nom."""
    out = []
    if centre["couverture"] < LOW_COVERAGE:
        out.append("progression faible")
    if centre["seances_par_semaine"] < LOW_REGULARITY:
        out.append("irrégulier")
    if not out:
        out.append("bonne progression" if centre["couverture"] >= 0.7 else "progression moyenne")
    return out


def _unique(names: dict, centres: pd.DataFrame | None = None) -> dict:
    """Deux profils de même nom : précisés par leur trait secondaire (« Attention dispersée · progression faible »),
    puis numérotés seulement si cela ne suffit pas."""
    out = dict(names)
    if centres is not None:
        for n in set(names.values()):
            same = [k for k in names if names[k] == n]
            if len(same) > 1:
                for k in same:
                    out[k] = f"{n} · {short_tags(centres.loc[k])[0]}"
    seen: dict[str, int] = {}
    for k in sorted(out):
        n = out[k]
        seen[n] = seen.get(n, 0) + 1
        if seen[n] > 1:
            out[k] = f"{n} ({seen[n]})"
    return out


class NotEnoughLearners(ValueError):
    """Trop peu d'apprenants pour former des profils fiables."""


# ── entraînement ──────────────────────────────────────────────────────────────
def fit(sfeat: pd.DataFrame, seed: int = 42, k: int | None = None, level: str = "apprenant",
        features: list[str] | None = None, clip_pct=CLIP_PCT, rules=NAME_RULES, n_boot_k: int = 100,
        k_range=K_RANGE) -> dict:
    feats = list(features or FEATURES)
    data = learner_table(sfeat)
    if len(data) < MIN_LEARNERS:
        raise NotEnoughLearners(f"{len(data)} apprenant(s) : il en faut au moins {MIN_LEARNERS} pour former des profils")
    confirmed = data["n_seances"] >= MIN_SESSIONS
    fit_on = data[confirmed] if confirmed.sum() >= MIN_FIT_LEARNERS else data
    X = _matrix(fit_on, feats)
    lo, hi = np.percentile(X, clip_pct[0], axis=0), np.percentile(X, clip_pct[1], axis=0)
    scaler = StandardScaler().fit(np.clip(X, lo, hi))
    Z = scaler.transform(np.clip(X, lo, hi))
    # k imposé (évaluation, réglage PROFILES_K_V2) : la courbe des critères reste calculée pour le rapport,
    # avec moins de tirages (elle ne décide plus de rien)
    auto_k, curve = choose_k(Z, seed, k_range=k_range, n_boot=n_boot_k if k is None else min(n_boot_k, 5))
    best_k = k or auto_k
    km = KMeans(n_clusters=best_k, n_init=20, random_state=seed).fit(Z)
    centres = pd.DataFrame(scaler.inverse_transform(km.cluster_centers_), columns=feats)
    # Noms : ils décrivent les APPRENANTS du profil -> médiane de leurs valeurs d'ORIGINE (non plafonnées, toutes les
    # variables, même celles retirées en ablation), pas le centre calculé sur des données plafonnées (avec des
    # plafonds 10/90, 57 % des noms changeaient alors que la partition restait la même).
    members = fit_on.assign(_c=km.labels_)
    full = members.groupby("_c")[FEATURES].median().reindex(range(best_k))
    means = fit_on[FEATURES].mean()
    named = {i: name_cluster(members[members["_c"] == i], means, rules) for i in range(best_k)}
    names = _unique({i: n for i, (n, _p) in named.items()}, full)
    pca = PCA(n_components=2, random_state=seed).fit(Z)
    bundle = {"version": 2, "scaler": scaler, "kmeans": km, "k": best_k, "k_auto": auto_k, "curve": curve,
              "names": names, "preuves": {i: p for i, (_n, p) in named.items()}, "centres": centres,
              "centres_z": pd.DataFrame(km.cluster_centers_, columns=feats), "features": feats,
              "clip": (lo, hi), "pca": pca, "pca_variance": pca.explained_variance_ratio_.tolist(), "level": "apprenant",
              "n_points": int(len(data)), "n_confirmes": int(confirmed.sum()), "forme_sur": "confirmes"
              if len(fit_on) < len(data) else "tous", "taille_groupes": np.bincount(km.labels_, minlength=best_k).tolist()}
    pts = assign_points(bundle, sfeat, data=data)
    bundle["sources"] = source_report(pts)
    bundle["ari_stabilite"] = [next((r["stabilite"] for r in curve if r["k"] == best_k), None)]
    return bundle


# ── affectation ───────────────────────────────────────────────────────────────
def assign_points(bundle: dict, sfeat: pd.DataFrame, data: pd.DataFrame | None = None) -> pd.DataFrame:
    data = learner_table(sfeat) if data is None else data
    Z = _prepare(bundle, data)
    d = bundle["kmeans"].transform(Z)                     # distances aux centres
    order = np.argsort(d, axis=1)
    labels = order[:, 0]
    d1 = d[np.arange(len(d)), order[:, 0]]
    d2 = d[np.arange(len(d)), order[:, 1]] if d.shape[1] > 1 else d1 * 2
    ratio = d1 / np.maximum(d2, 1e-9)
    xy = bundle["pca"].transform(Z)
    out = data[["user_id", "n_seances", "source"]].copy()
    out["cluster"] = labels
    out["profil"] = [bundle["names"][k] for k in labels]
    out["code"] = [profile_code(bundle["names"][k]) for k in labels]
    out["confiance"] = np.round(1 - ratio, 3)
    out["statut"] = np.where(data["n_seances"] < MIN_SESSIONS, "provisoire",
                             np.where(ratio >= AMBIGUOUS, "ambigu", "confirme"))
    out["profil_proche"] = [bundle["names"][k] for k in order[:, 1]] if d.shape[1] > 1 else out["profil"]
    out["pca_x"], out["pca_y"] = xy[:, 0], xy[:, 1]
    return out


def assign(bundle: dict, sfeat: pd.DataFrame) -> pd.DataFrame:
    """Profil de chaque SÉANCE pour l'API : profil de l'apprenant + son statut."""
    pts = assign_points(bundle, sfeat)
    out = sfeat[["session_id", "user_id", "course_id"]].copy()
    return out.merge(pts, on="user_id", how="left")


def source_report(pts: pd.DataFrame) -> dict:
    total = pts["source"].value_counts(normalize=True)
    rep = {}
    for prof, g in pts.groupby("profil"):
        share = g["source"].value_counts(normalize=True)
        top, top_share = share.index[0], float(share.iloc[0])
        artefact = bool(top_share >= DOMINANCE and total.get(top, 0) < 0.5 and len(g) >= 2)
        rep[prof] = {"n": int(len(g)), "composition": {k: round(float(v), 3) for k, v in share.items()},
                     "artefact_probable": artefact,
                     "alerte": (f"{top_share:.0%} de ce profil vient de la source « {top} », minoritaire dans les "
                                f"données : il sépare probablement les sources plutôt que des comportements")
                     if artefact else None}
    return rep


def trajectory(bundle: dict, sfeat: pd.DataFrame, user_id, window: int = WINDOW) -> dict:
    """Profil sur des fenêtres glissantes de `window` séances consécutives d'un apprenant."""
    s = sfeat[sfeat["user_id"] == user_id].sort_values("start")
    if len(s) < window:
        return {"points": [], "tendance": "trop peu de séances"}
    pts = []
    for i in range(window, len(s) + 1):
        part = s.iloc[i - window:i]
        row = pd.DataFrame([_learner_rows(part)])
        row["couverture"] = row["couverture"].fillna(0.5)
        k = int(bundle["kmeans"].predict(_prepare(bundle, row))[0])
        pts.append({"jusqu_au": pd.Timestamp(part["start"].iloc[-1]).isoformat(), "profil": bundle["names"][k]})
    last = [p["profil"] for p in pts[-3:]]
    return {"points": pts, "tendance": "stable" if len(set(last)) == 1 else "en évolution"}


def evaluation_extras(bundle: dict, sfeat: pd.DataFrame, pts: pd.DataFrame) -> dict:
    """Informations propres à la V2 pour le rapport d'évaluation."""
    return {"k_auto": bundle["k_auto"], "choix_k": bundle["curve"], "n_confirmes": bundle["n_confirmes"],
            "forme_sur": bundle["forme_sur"], "noms": bundle["names"], "preuves": bundle["preuves"],
            "statuts": pts["statut"].value_counts().to_dict(), "sources": bundle["sources"]}
