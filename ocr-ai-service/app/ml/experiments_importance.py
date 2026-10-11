# -*- coding: utf-8 -*-
"""« Challenge » du modèle d'importance : toutes les pistes testées, avec le MÊME protocole.

Chaque configuration est évaluée par validation croisée par cours RÉPÉTÉE (5 répartitions
aléatoires des cours × 5 plis) sur les 80 % d'entraînement ; le hold-out et le test humain ne
sont jamais utilisés ici. Mesures : F1 macro (moyenne ± écart-type sur les répétitions),
AUC ROC hors pli et précision@5 par cours (première répétition).

Pistes (et pourquoi) :
  1. référence : vote rég. logistique (mots + structure) + gradient boosting (structure) ;
  2. plongements lexicaux pré-entraînés (spaCy fr/en_core_*_md, locaux, app/nlp/wordvectors.py) :
     le sens des mots plutôt que les mots eux-mêmes ;
  3. vocabulaire TRANSVERSAL (mots présents dans ≥ 4 cours) : éviter d'apprendre le thème d'un cours ;
  4. structure seule ; réglages du gradient boosting ;
  5. contexte (phrases voisines) et seuil de décision optimisé : déjà testés sans gain (DS_MODULE.md).

    python -m app.ml.experiments_importance        # ~5 min -> models/importance/experiments.md
"""
from __future__ import annotations

import random
import time
from pathlib import Path

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score, roc_auc_score
from sklearn.pipeline import Pipeline

from app.ml.ensemble import Dense, SoftVote
from app.ml.evaluation import holdout_split_by_group
from app.nlp.dataset_schema import read_dataset
from app.nlp.feature_extraction import build_features

SEED = 42
DATA = next((f for f in ("data/datasets/annotation_v2_2_labeled.csv", "data/datasets/annotation_v2_1_labeled.csv")
             if Path(f).exists()))
GOLD = ["data/datasets/gold_test_v2.csv", "data/datasets/gold_test_v3.csv", "data/datasets/gold_test_v5.csv"]


def lr(C, views):
    return lambda: Pipeline([("f", build_features(views)),
                             ("clf", LogisticRegression(C=C, class_weight="balanced", max_iter=5000,
                                                        solver="liblinear", random_state=SEED))])


def hgb(depth=3, lr_=0.05, it=200, leaf=20):
    return lambda: Pipeline([("f", build_features(("struct",))), ("d", Dense()),
                             ("clf", HistGradientBoostingClassifier(max_depth=depth, learning_rate=lr_, max_iter=it,
                                                                    min_samples_leaf=leaf, l2_regularization=1.0,
                                                                    class_weight="balanced", random_state=SEED))])


def vote(*makers):
    return lambda: SoftVote([(f"m{i}", m()) for i, m in enumerate(makers)])


def configs() -> list[tuple[str, str, object]]:
    from app.nlp import wordvectors
    c = [("1. référence", "vote rég. log. (mots + structure) + boosting (structure)", vote(lr(10, ("word", "struct")), hgb())),
         ("1. référence", "rég. log. mots + structure", lr(10, ("word", "struct")))]
    if wordvectors.available():
        c += [("2. plongements lexicaux", "rég. log. plongements seuls", lr(0.3, ("wv",))),
              ("2. plongements lexicaux", "rég. log. plongements + structure", lr(0.3, ("wv", "struct"))),
              ("2. plongements lexicaux", "vote rég. log. (plongements + structure) + boosting",
               vote(lr(1, ("wv", "struct")), hgb()))]
    c += [("3. vocabulaire transversal", "rég. log. mots transversaux + structure", lr(10, ("xword", "struct"))),
          ("3. vocabulaire transversal", "vote rég. log. (mots transversaux + structure) + boosting",
           vote(lr(10, ("xword", "struct")), hgb())),
          ("4. structure", "rég. log. structure seule", lr(3, ("struct",))),
          ("4. structure", "boosting structure (profondeur 3)", hgb()),
          ("4. structure", "boosting structure (profondeur 2, 300 arbres)", hgb(2, 0.05, 300)),
          ("4. structure", "vote rég. log. (structure) + boosting (structure)", vote(lr(3, ("struct",)), hgb()))]
    return c


def repeated(make, X, Y, G, n_splits=5, n_repeats=5):
    yb = (Y == "IMPORTANT").astype(int)
    docs = sorted(set(G))
    f1s, first_scores = [], None
    for rep in range(n_repeats):
        rng = random.Random(rep)
        order = docs[:]
        rng.shuffle(order)
        fold = {d: i % n_splits for i, d in enumerate(order)}
        fid = np.array([fold[g] for g in G])
        scores = np.zeros(len(Y))
        per = []
        for k in range(n_splits):
            tr, te = np.where(fid != k)[0], np.where(fid == k)[0]
            m = make().fit([X[i] for i in tr], Y[tr])
            p = m.predict_proba([X[i] for i in te])[:, list(m.classes_).index("IMPORTANT")]
            scores[te] = p
            per.append(f1_score(yb[te], (p >= 0.5).astype(int), average="macro", labels=[0, 1], zero_division=0))
        f1s.append(float(np.mean(per)))
        if first_scores is None:
            first_scores = scores
    auc = roc_auc_score(yb, first_scores)
    p5 = np.mean([yb[np.where(G == d)[0][np.argsort(-first_scores[G == d])[:5]]].mean() for d in docs])
    return float(np.mean(f1s)), float(np.std(f1s)), float(auc), float(p5)


def main() -> None:
    labels = ("IMPORTANT", "NON_IMPORTANT")
    rows = [r for r in read_dataset(DATA) if r.get("importance") in labels]
    gold = {r["row_id"] for g in GOLD if Path(g).exists() for r in read_dataset(g)}
    data = [r for r in rows if r["row_id"] not in gold]
    y = np.array([r["importance"] for r in data])
    groups = np.array([r["source_file"] for r in data])
    tr, _ = holdout_split_by_group(groups, 0.2, SEED)
    X, Y, G = [data[i] for i in tr], y[tr], groups[tr]
    print(f"[challenge] {DATA} : {len(X)} phrases d'entraînement, {int((Y == 'IMPORTANT').sum())} IMPORTANT, "
          f"{len(set(G))} cours — validation croisée par cours répétée (5 × 5)")
    L = ["# Challenge du modèle d'importance — toutes les pistes, même protocole", "",
         f"Données : `{DATA}` · {len(X)} phrases d'entraînement ({int((Y == 'IMPORTANT').sum())} IMPORTANT), "
         f"{len(set(G))} cours. Validation croisée par cours répétée (5 répartitions aléatoires × 5 plis) ; "
         "hold-out et test humain jamais utilisés ici.", "",
         "| Piste | Configuration | F1 macro (moy. ± é.-t. sur 5 répétitions) | AUC ROC | précision@5 |",
         "|---|---|---|---|---|"]
    for group, name, make in configs():
        t = time.time()
        f, sd, auc, p5 = repeated(make, X, Y, G)
        print(f"  {name:62s} F1 {f:.3f} ± {sd:.3f}  AUC {auc:.3f}  P@5 {p5:.3f}  ({time.time() - t:.0f} s)")
        L.append(f"| {group} | {name} | {f:.3f} ± {sd:.3f} | {auc:.3f} | {p5:.3f} |")
    out = Path("models/importance/experiments.md")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(L), encoding="utf-8")
    print(f"[challenge] -> {out}")


if __name__ == "__main__":
    main()
