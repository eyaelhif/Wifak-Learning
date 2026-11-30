# -*- coding: utf-8 -*-
"""Comparaison du nombre de profils k (expérience, ne modifie PAS les modèles en production).

    .venv\\Scripts\\python.exe -m app.engagement.compare_k            # données MySQL
    -> models/engagement/compare_k.md

Pour chaque k : silhouette, Davies-Bouldin, Calinski-Harabasz, stabilité (ARI), taille des groupes,
noms des profils et test de Kruskal-Wallis sur les scores de quiz. Même préparation que l'entraînement
(niveau, variables, plafonnement 5e / 95e percentile, standardisation).
"""
from __future__ import annotations

import argparse

import numpy as np
import pandas as pd
from sklearn.metrics import calinski_harabasz_score, davies_bouldin_score

from app.engagement import profiles
from app.engagement.common import MODELS_DIR, PROFILES_LEVEL, SEED


def compare(sfeat: pd.DataFrame, ks=range(2, 7), level: str = PROFILES_LEVEL, seed: int = SEED) -> list[dict]:
    rows = []
    for k in ks:
        b = profiles.fit(sfeat, seed=seed, k=k, level=level)
        data = profiles._table(sfeat, level)
        Z = profiles._prepare(b, data)
        labels = b["kmeans"].labels_
        assigned = profiles.assign(b, sfeat)
        q = profiles.quiz_difference(assigned, sfeat, level)
        sizes = {b["names"][i]: int(n) for i, n in enumerate(np.bincount(labels))}
        rows.append({
            "k": k,
            "silhouette": next(c["silhouette"] for c in b["curve"] if c["k"] == k),
            "davies_bouldin": float(davies_bouldin_score(Z, labels)),
            "calinski_harabasz": float(calinski_harabasz_score(Z, labels)),
            "ari_moyen": float(np.mean(b["ari_stabilite"])), "ari_min": float(np.min(b["ari_stabilite"])),
            "plus_petit_groupe": int(min(sizes.values())), "groupes": sizes,
            "kruskal_p": q.get("p_value"), "kruskal_H": q.get("H"),
        })
    return rows


def report(rows: list[dict], n_points: int, level: str) -> str:
    L = ["# Choix du nombre de profils k", "",
         f"Niveau : {level} ({n_points} points). Même préparation que l'entraînement.", "",
         "| k | Silhouette ↑ | Davies-Bouldin ↓ | Calinski-Harabasz ↑ | ARI moyen ↑ | ARI min | Plus petit groupe | Kruskal p ↓ |",
         "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        p = "—" if r["kruskal_p"] is None else f"{r['kruskal_p']:.3g}"
        L.append(f"| {r['k']} | {r['silhouette']:.3f} | {r['davies_bouldin']:.2f} | {r['calinski_harabasz']:.1f} | "
                 f"{r['ari_moyen']:.2f} | {r['ari_min']:.2f} | {r['plus_petit_groupe']} | {p} |")
    L += ["", "## Profils obtenus", ""]
    for r in rows:
        L.append(f"- **k = {r['k']}** : " + ", ".join(f"{n} ({c})" for n, c in r["groupes"].items()))
    return "\n".join(L) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description="Compare plusieurs valeurs de k pour les profils.")
    ap.add_argument("--source", default="mysql")
    ap.add_argument("--kmin", type=int, default=2)
    ap.add_argument("--kmax", type=int, default=6)
    a = ap.parse_args()
    from app.engagement.events import load
    from app.engagement.features import session_features
    from app.engagement.sessions import build_visits
    events, _truth, _now = load(a.source)
    visits, sessions = build_visits(events)
    sfeat = session_features(visits, sessions)
    rows = compare(sfeat, range(a.kmin, a.kmax + 1))
    n_points = len(profiles._table(sfeat, PROFILES_LEVEL))
    text = report(rows, n_points, PROFILES_LEVEL)
    (MODELS_DIR / "compare_k.md").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
