# -*- coding: utf-8 -*-
"""Évaluation des profils d'apprenants (K-means) : mêmes mesures pour l'ancienne et la nouvelle version.

    python -m app.engagement.evaluate_profiles --tag v1                 # simulation + démonstration
    python -m app.engagement.evaluate_profiles --tag v1 --reel export.csv   # + données réelles (export)

Chaque mesure est rapportée PAR SOURCE (simulation / démonstration / réel) : un chiffre global sur des
données à 85 % fabriquées ne dit rien de la plateforme réelle.

Mesures et raison de leur choix :
  séparation interne (sans vérité) : silhouette (cohésion vs séparation, -1..1), Davies-Bouldin (plus bas =
      mieux, ressemblance au groupe le plus proche), Calinski-Harabasz (variance entre / dans les groupes ;
      ne se compare qu'à données égales) — trois biais différents : on cherche leur accord, pas un seul score ;
  accord avec la vérité (simulation, démonstration seulement) : ARI (corrigé du hasard, 0 = hasard,
      1 = parfait) et AMI (information mutuelle corrigée, moins sensible à des nombres de groupes différents) ;
  stabilité : bootstrap sur les APPRENANTS (100 tirages) ; chaque modèle tiré classe les apprenants NON tirés
      (hors sac) : ARI hors sac (stabilité globale) et Jaccard par profil (Hennig 2007 : < 0,5 profil dissous,
      0,6-0,75 tendance, > 0,85 très stable) ;
  utilité (quiz) : Kruskal-Wallis + taille d'effet ε² + comparaisons deux à deux (Mann-Whitney, correction de
      Holm) — MARQUÉ « circulaire » sur simulation et démonstration : les simulateurs fabriquent le score au
      quiz à partir de l'attention.
"""
from __future__ import annotations

import argparse
import importlib
import json
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import (adjusted_mutual_info_score, adjusted_rand_score, calinski_harabasz_score,
                             davies_bouldin_score, silhouette_score)

from app.engagement.common import MODELS_DIR, SEED, to_jsonable
from app.engagement.events import from_csv, load
from app.engagement.features import session_features
from app.engagement.sessions import build_visits

DEMO_EVENTS = Path("data/engagement/demo/demo_events.csv")
DEMO_TRUTH = Path("data/engagement/demo/demo_truth.csv")
N_BOOT = 100


# ── données ───────────────────────────────────────────────────────────────────
def session_table(events: pd.DataFrame) -> pd.DataFrame:
    visits, sessions = build_visits(events)
    return session_features(visits, sessions)


def sources(sim_version: str = "v1") -> dict:
    """{nom: (séances, {user_id: type vrai} ou None)}"""
    out = {}
    ev, truth, _ = load("simulation", n_users=240, seed=7, version=sim_version)
    out["simulation"] = (session_table(ev), truth["user_type"])
    if DEMO_EVENTS.exists():
        tr = pd.read_csv(DEMO_TRUTH)
        types = tr.drop_duplicates("user_id").set_index("user_id")["type_apprenant"].to_dict()
        out["demonstration"] = (session_table(from_csv(str(DEMO_EVENTS))), types)
    return out


# ── mesures ───────────────────────────────────────────────────────────────────
def _points(prof_mod, bundle, sfeat):
    pts = prof_mod.assign_points(bundle, sfeat).drop_duplicates("user_id").reset_index(drop=True)
    data = prof_mod._table(sfeat, bundle.get("level", "apprenant"))
    data = data[data["user_id"].isin(pts["user_id"])].set_index("user_id").loc[pts["user_id"]].reset_index()
    Z = prof_mod._prepare(bundle, data)
    return pts, Z


def internal(Z, labels) -> dict:
    if len(set(labels)) < 2 or len(Z) <= len(set(labels)):
        return {}
    return {"silhouette": float(silhouette_score(Z, labels)), "davies_bouldin": float(davies_bouldin_score(Z, labels)),
            "calinski_harabasz": float(calinski_harabasz_score(Z, labels))}


def external(pts, user_type) -> dict:
    truth = pts["user_id"].map(user_type)
    ok = truth.notna()
    if ok.sum() < 3:
        return {}
    t, c = truth[ok].to_numpy(), pts.loc[ok, "profil"].to_numpy()
    table = pd.crosstab(pd.Series(t, name="type vrai"), pd.Series(c, name="profil"))
    return {"ari": float(adjusted_rand_score(t, c)), "ami": float(adjusted_mutual_info_score(t, c)),
            "tableau": table.to_dict("index")}


def _bootstrap_sfeat(sfeat, users, rng):
    """Séances d'un échantillon d'apprenants tirés AVEC remise (copies renommées)."""
    pick = rng.choice(users, size=len(users), replace=True)
    parts = []
    for copy, u in enumerate(pick):
        s = sfeat[sfeat["user_id"] == u].copy()
        s["user_id"] = int(u) * 1000 + copy
        s["session_id"] = s["session_id"].astype(str) + f"#{copy}"
        parts.append(s)
    return pd.concat(parts, ignore_index=True), set(pick)


def stability(prof_mod, fit_kw, sfeat, full_pts, seed=SEED, n_boot=N_BOOT) -> dict:
    rng = np.random.default_rng(seed)
    users = full_pts["user_id"].to_numpy()
    full = full_pts.set_index("user_id")["cluster"]
    aris, jac = [], {c: [] for c in sorted(full.unique())}
    for b in range(n_boot):
        boot, drawn = _bootstrap_sfeat(sfeat, users, rng)
        oob = [u for u in users if u not in drawn]
        if len(oob) < 5:
            continue
        try:
            bundle = prof_mod.fit(boot, seed=seed + b + 1, **fit_kw)
        except Exception:  # noqa: BLE001  (tirage dégénéré)
            continue
        pts = prof_mod.assign_points(bundle, sfeat[sfeat["user_id"].isin(oob)]).drop_duplicates("user_id")
        new = pts.set_index("user_id")["cluster"].loc[oob]
        ref = full.loc[oob]
        aris.append(adjusted_rand_score(ref, new))
        for c in jac:                                   # Jaccard du profil c avec son meilleur correspondant
            a = set(ref[ref == c].index)
            if not a:
                continue
            best = max((len(a & set(new[new == d].index)) / len(a | set(new[new == d].index))
                        for d in new.unique()), default=0.0)
            jac[c].append(best)
    names = full_pts.drop_duplicates("cluster").set_index("cluster")["profil"].to_dict()
    return {"n_tirages": len(aris), "ari_hors_sac_moyen": float(np.mean(aris)) if aris else None,
            "ari_hors_sac_p05": float(np.percentile(aris, 5)) if aris else None,
            "jaccard_par_profil": {names[c]: (float(np.mean(v)) if v else None) for c, v in jac.items()}}


def quiz_test(pts, sfeat, circular: bool) -> dict:
    from scipy.stats import kruskal, mannwhitneyu
    q = sfeat.dropna(subset=["score_quiz"]).groupby("user_id")["score_quiz"].mean()
    d = pts.set_index("user_id").join(q, how="inner").dropna(subset=["score_quiz"])
    groups = {p: g["score_quiz"].to_numpy() for p, g in d.groupby("profil") if len(g) >= 3}
    out = {"circulaire": circular, "moyennes": d.groupby("profil")["score_quiz"].agg(["mean", "count"]).round(3)
           .to_dict("index")}
    if len(groups) < 2:
        out["statut"] = "non testable (moins de 2 profils avec au moins 3 apprenants)"
        return out
    H, p = kruskal(*groups.values())
    n, k = sum(len(g) for g in groups.values()), len(groups)
    out.update({"H": float(H), "p_value": float(p), "epsilon2": float(H / (n - 1)),   # Tomczak & Tomczak 2014
                "n": n, "k": k})
    pairs = []
    for a, b in combinations(groups, 2):
        _u, pv = mannwhitneyu(groups[a], groups[b], alternative="two-sided")
        pairs.append([a, b, float(pv)])
    pairs.sort(key=lambda x: x[2])
    m = len(pairs)
    adj_prev = 0.0
    for i, pr in enumerate(pairs):                      # Holm : p ajustée = max cumulée de (m - i) × p
        adj_prev = max(adj_prev, min(1.0, (m - i) * pr[2]))
        pr.append(adj_prev)
    out["deux_a_deux_holm"] = [{"a": a, "b": b, "p": p_, "p_holm": ph} for a, b, p_, ph in pairs]
    return out


def evaluate_source(prof_mod, fit_kw, name, sfeat, user_type, n_boot=N_BOOT) -> dict:
    bundle = prof_mod.fit(sfeat, seed=SEED, **fit_kw)
    pts, Z = _points(prof_mod, bundle, sfeat)
    res = {"source": name, "n_apprenants": int(pts["user_id"].nunique()), "n_seances": int(len(sfeat)),
           "k": bundle["k"], "profils": pts["profil"].value_counts().to_dict(),
           "interne": internal(Z, pts["cluster"].to_numpy()),
           "verite": external(pts, user_type) if user_type else {},
           # stabilité de la PARTITION à k fixé (comme la V1, k = 5 fixé) : comparable entre versions
           "stabilite": stability(prof_mod, {**fit_kw, "k": bundle["k"]}, sfeat, pts, n_boot=n_boot),
           "quiz": quiz_test(pts, sfeat, circular=name in ("simulation", "demonstration"))}
    if hasattr(prof_mod, "evaluation_extras"):
        res.update(prof_mod.evaluation_extras(bundle, sfeat, pts))
        res["sensibilite_ablation"] = sensitivity_ablation(prof_mod, bundle, sfeat, pts, user_type)
    return res, bundle


def _ari_truth(pts, user_type):
    if not user_type:
        return None
    t = pts["user_id"].map(user_type)
    ok = t.notna()
    return float(adjusted_rand_score(t[ok], pts.loc[ok, "cluster"]))


def sensitivity_ablation(prof_mod, bundle, sfeat, pts, user_type) -> dict:
    """Sensibilité (le résultat tient-il si l'on bouge un réglage ?) et ablation (que vaut chaque dimension ?).
    Tout à k FIXÉ (celui du modèle) pour isoler l'effet du réglage étudié. Mesures : accord avec la partition
    de référence (ARI), part d'apprenants qui changent de NOM de profil, ARI avec la vérité si connue."""
    k = bundle["k"]
    ref = pts.set_index("user_id")

    def compare(b):
        p = prof_mod.assign_points(b, sfeat).set_index("user_id").loc[ref.index]
        return {"ari_vs_reference": round(float(adjusted_rand_score(ref["cluster"], p["cluster"])), 3),
                "noms_changes": round(float((ref["profil"] != p["profil"]).mean()), 3),
                "ari_verite": None if not user_type else round(_ari_truth(p.reset_index(), user_type), 3),
                "silhouette": round(float(silhouette_score(prof_mod._prepare(b, prof_mod.learner_table(sfeat)
                                                            .set_index("user_id").loc[ref.index].reset_index()),
                                                           p["cluster"])), 3) if len(set(p["cluster"])) > 1 else None}

    out = {"k_fixe": k, "sensibilite": {}, "ablation": {}}
    for clip in ((1, 99), (10, 90)):
        out["sensibilite"][f"plafonds_{clip[0]}_{clip[1]}"] = compare(prof_mod.fit(sfeat, k=k, clip_pct=clip, n_boot_k=5))
    for f in (0.75, 1.25):
        rules = [(n, v, t * f, sgn, ph) for n, v, t, sgn, ph in prof_mod.NAME_RULES]
        out["sensibilite"][f"seuils_noms_x{f}"] = compare(prof_mod.fit(sfeat, k=k, rules=rules, n_boot_k=5))
    for kk in (k - 1, k + 1):
        if kk >= 2:
            out["sensibilite"][f"k_{kk}"] = compare(prof_mod.fit(sfeat, k=kk, n_boot_k=5))
    seeds = [compare(prof_mod.fit(sfeat, k=k, seed=s, n_boot_k=5))["ari_vs_reference"] for s in (1, 2, 3, 4, 5)]
    out["sensibilite"]["graines_ari_moyen"] = round(float(np.mean(seeds)), 3)
    for dim, feats in prof_mod.DIMENSIONS.items():
        keep = [f for f in prof_mod.FEATURES if f not in feats]
        out["ablation"][f"sans_{dim}"] = compare(prof_mod.fit(sfeat, k=k, features=keep, n_boot_k=5))
    return out


def transfer(prof_mod, fit_kw, train_sfeat, test_sfeat, test_types) -> dict:
    """Entraîné sur la simulation, appliqué au jeu de démonstration (autre générateur, vrais cours)."""
    bundle = prof_mod.fit(train_sfeat, seed=SEED, **fit_kw)
    pts = prof_mod.assign_points(bundle, test_sfeat).drop_duplicates("user_id")
    return external(pts, test_types)


def too_few_real(prof_mod, fit_kw, sfeat, srcs, reason: str) -> dict:
    """Données réelles trop peu nombreuses pour former des profils (ex. 4 comptes) : AUCUNE métrique de
    clustering n'est calculée (elle n'aurait pas de sens). On rapporte à la place, en le marquant « indicatif » :
      - comportement de chaque apprenant réel (variables V2, médianes) ;
      - écart avec la simulation et la démonstration (médiane réel - médiane source), premier signal pour la
        calibration de la simulation ;
      - classement par le modèle appris sur la DÉMONSTRATION (le générateur le plus proche des vrais cours)."""
    out = {"statut": "insuffisant", "raison": reason, "n_apprenants": int(sfeat["user_id"].nunique()),
           "n_seances": int(len(sfeat)), "avertissement": "classement INDICATIF par un modèle appris sur des "
           "données de démonstration : ce n'est pas une évaluation des profils sur données réelles"}
    if not hasattr(prof_mod, "learner_table"):
        return out
    feats = list(prof_mod.FEATURES)
    real = prof_mod.learner_table(sfeat)
    out["apprenants"] = real[["user_id", "n_seances"] + feats].round(3).to_dict("records")
    med = real[feats].median()
    out["ecart_medianes"] = {}
    for name in ("simulation", "demonstration"):
        if name in srcs:
            other = prof_mod.learner_table(srcs[name][0])[feats].median()
            out["ecart_medianes"][name] = {f: round(float(med[f] - other[f]), 3) for f in feats}
    if "demonstration" in srcs:
        bundle = prof_mod.fit(srcs["demonstration"][0], seed=SEED, **fit_kw)
        pts = prof_mod.assign_points(bundle, sfeat)
        out["classement_indicatif_modele_demonstration"] = pts[["user_id", "profil", "statut", "confiance"]] \
            .to_dict("records")
    return out


def run(module: str, tag: str, fit_kw: dict, reel: str | None = None, n_boot: int = N_BOOT,
        sim_version: str = "v1") -> dict:
    prof_mod = importlib.import_module(module)
    srcs = sources(sim_version)
    if reel:
        srcs["reel"] = (session_table(from_csv(reel)), None)
    out = {"tag": tag, "module": module, "fit": fit_kw, "simulateur": sim_version, "sources": {}}
    for name, (sfeat, types) in srcs.items():
        try:
            out["sources"][name], _ = evaluate_source(prof_mod, fit_kw, name, sfeat, types, n_boot=n_boot)
        except ValueError as e:                         # NotEnoughLearners (V2) : échantillon trop petit
            if name != "reel":
                raise
            out["sources"][name] = too_few_real(prof_mod, fit_kw, sfeat, srcs, str(e))
    if "demonstration" in srcs:
        out["transfert_simulation_vers_demonstration"] = transfer(
            prof_mod, fit_kw, srcs["simulation"][0], *srcs["demonstration"])
    if not reel:
        out["reel"] = "en attente : lancer avec --reel <export CSV> (scripts/export_engagement.py)"
    path = MODELS_DIR / f"profils_evaluation_{tag}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(to_jsonable(out), ensure_ascii=False, indent=1), encoding="utf-8")
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="v1")
    ap.add_argument("--module", default="app.engagement.profiles")
    ap.add_argument("--reel", default=None)
    ap.add_argument("--boot", type=int, default=N_BOOT)
    ap.add_argument("--sim-version", default="v1", choices=["v1", "v2"])
    a = ap.parse_args()
    from app.engagement.common import PROFILES_K, PROFILES_LEVEL
    kw = {"k": PROFILES_K, "level": PROFILES_LEVEL} if a.module.endswith(".profiles") else {}
    res = run(a.module, a.tag, kw, a.reel, a.boot, a.sim_version)
    print(json.dumps(to_jsonable(res), ensure_ascii=False, indent=1)[:6000])


if __name__ == "__main__":
    main()
