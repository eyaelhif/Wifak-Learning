# -*- coding: utf-8 -*-
"""Évaluation commune aux modèles du module Data Science (phases 4 à 6).

- métriques : accuracy, précision / rappel / F1 par classe et en moyenne macro,
  kappa de Cohen, matrice de confusion ;
- validation croisée **par document** (GroupKFold sur `source_file`) : une phrase
  d'un cours n'est jamais à la fois en entraînement et en test, sinon le modèle
  « reconnaîtrait » le cours au lieu d'apprendre la tâche (fuite de données) ;
- découpage hold-out 80/20 **par document** ;
- rendus Markdown (rapport) et PNG (matrice de confusion, si matplotlib est installé).

Métrique principale : **F1 macro** (moyenne non pondérée des F1 par classe), car les
classes sont déséquilibrées : l'accuracy récompenserait un modèle qui prédit
toujours la classe majoritaire.
"""
from __future__ import annotations

import math
from collections import Counter
from pathlib import Path
from typing import Callable

import numpy as np
from sklearn.base import clone
from sklearn.metrics import (accuracy_score, cohen_kappa_score, confusion_matrix,
                             precision_recall_fscore_support)
from sklearn.model_selection import GroupKFold, GroupShuffleSplit


# ── Métriques ────────────────────────────────────────────────────────────────
def compute_metrics(y_true, y_pred, labels: list[str]) -> dict:
    p, r, f, s = precision_recall_fscore_support(y_true, y_pred, labels=labels, zero_division=0)
    mp, mr, mf, _ = precision_recall_fscore_support(y_true, y_pred, labels=labels, average="macro",
                                                    zero_division=0)
    return {
        "n": int(len(y_true)),
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "macro_precision": float(mp), "macro_recall": float(mr), "macro_f1": float(mf),
        "kappa": float(cohen_kappa_score(y_true, y_pred, labels=labels)) if len(set(y_true)) > 1 else float("nan"),
        "per_class": {lab: {"precision": float(p[i]), "recall": float(r[i]), "f1": float(f[i]),
                            "support": int(s[i])} for i, lab in enumerate(labels)},
        "confusion": confusion_matrix(y_true, y_pred, labels=labels).tolist(),
        "labels": list(labels),
    }


# ── Découpages par document ─────────────────────────────────────────────────
def holdout_split_by_group(groups, test_size: float = 0.2, seed: int = 42, tries: int = 50):
    """Découpage 80/20 par document. Comme les documents n'ont pas la même taille,
    on essaie plusieurs tirages et on garde celui dont la part de test est la plus
    proche de 20 % (critère fixé à l'avance, pas choisi d'après les scores)."""
    groups = np.asarray(groups)
    best = None
    for k in range(tries):
        gss = GroupShuffleSplit(n_splits=1, test_size=test_size, random_state=seed + k)
        tr, te = next(gss.split(np.zeros(len(groups)), groups=groups))
        gap = abs(len(te) / len(groups) - test_size)
        if best is None or gap < best[0]:
            best = (gap, tr, te)
    return best[1], best[2]


def group_cv_predict(make_model: Callable, X, y, groups, n_splits: int = 5):
    """Prédictions « hors pli » (out-of-fold) avec GroupKFold ; renvoie aussi le F1
    macro de chaque pli (pour la moyenne ± écart-type)."""
    y = np.asarray(y)
    groups = np.asarray(groups)
    n_splits = min(n_splits, len(set(groups)))
    oof = np.empty(len(y), dtype=object)
    fold_f1 = []
    for tr, te in GroupKFold(n_splits=n_splits).split(X, y, groups):
        m = make_model()
        m.fit(_take(X, tr), y[tr])
        pred = m.predict(_take(X, te))
        oof[te] = pred
        # F1 macro sur les classes présentes dans ce pli : une classe rare absente du
        # pli de test ne doit pas compter pour 0 (cas du type de connaissance)
        labels = sorted(set(y[te]))
        _, _, f, _ = precision_recall_fscore_support(y[te], pred, labels=labels, average="macro",
                                                     zero_division=0)
        fold_f1.append(float(f))
    return oof, fold_f1


def repeated_group_cv(make_model: Callable, X, y, groups, n_splits: int = 5, n_repeats: int = 5,
                      seed: int = 0) -> list[float]:
    """Validation croisée par cours RÉPÉTÉE : à chaque répétition, les cours sont répartis au
    hasard dans les plis. Renvoie le F1 macro moyen de chaque répétition.
    Pourquoi : avec 8 cours et ~90 phrases IMPORTANT, un seul découpage peut favoriser un
    modèle par chance (constaté : écart de 0,035 entre un découpage et la moyenne de 5)."""
    import random
    y, groups = np.asarray(y), np.asarray(groups)
    docs = sorted(set(groups))
    out = []
    for rep in range(n_repeats):
        rng = random.Random(seed + rep)
        order = docs[:]
        rng.shuffle(order)
        fold_of = {d: i % n_splits for i, d in enumerate(order)}
        fid = np.array([fold_of[g] for g in groups])
        f1s = []
        for k in range(n_splits):
            tr, te = np.where(fid != k)[0], np.where(fid == k)[0]
            if not len(te) or len(set(y[tr])) < 2:
                continue
            m = make_model()
            m.fit(_take(X, tr), y[tr])
            labels = sorted(set(y[te]))
            _, _, f, _ = precision_recall_fscore_support(y[te], m.predict(_take(X, te)), labels=labels,
                                                         average="macro", zero_division=0)
            f1s.append(float(f))
        out.append(float(np.mean(f1s)))
    return out


def _take(X, idx):
    if isinstance(X, list):
        return [X[i] for i in idx]
    return X[idx]


# ── Rendus ───────────────────────────────────────────────────────────────────
def pct(x: float) -> str:
    return "—" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{100 * x:.1f} %"


def md_confusion(m: dict, row_title: str = "réel \\ prédit") -> str:
    labs = m["labels"]
    lines = [f"| {row_title} | " + " | ".join(labs) + " |", "|---" * (len(labs) + 1) + "|"]
    for i, lab in enumerate(labs):
        lines.append(f"| **{lab}** | " + " | ".join(str(v) for v in m["confusion"][i]) + " |")
    return "\n".join(lines)


def md_per_class(m: dict) -> str:
    lines = ["| Classe | Précision | Rappel | F1 | Support |", "|---|---|---|---|---|"]
    for lab, d in m["per_class"].items():
        lines.append(f"| {lab} | {pct(d['precision'])} | {pct(d['recall'])} | {pct(d['f1'])} | {d['support']} |")
    return "\n".join(lines)


def save_confusion_png(m: dict, path: Path, title: str) -> bool:
    """Figure de la matrice de confusion (pour le rapport). Ignorée si matplotlib absent."""
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception:  # noqa: BLE001
        return False
    cm = np.array(m["confusion"])
    labs = m["labels"]
    fig, ax = plt.subplots(figsize=(3.6 + 1.0 * len(labs), 2.8 + 0.8 * len(labs)))
    ax.imshow(cm, cmap="Blues")
    ax.set_xticks(range(len(labs)), labs, rotation=30, ha="right")
    ax.set_yticks(range(len(labs)), labs)
    ax.set_xlabel("prédit")
    ax.set_ylabel("réel")
    import textwrap
    ax.set_title("\n".join(textwrap.wrap(title, 40)), fontsize=10)
    vmax = cm.max() if cm.size else 0
    for i in range(cm.shape[0]):
        for j in range(cm.shape[1]):
            ax.text(j, i, str(cm[i, j]), ha="center", va="center",
                    color="white" if cm[i, j] > vmax / 2 else "black")
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    try:   # image ouverte dans la visionneuse ou verrouillée par OneDrive : ne pas faire échouer l'entraînement
        fig.savefig(path, dpi=150)
    except OSError as e:
        print(f"  ({path.name} non mis à jour : fichier ouvert ou verrouillé — {e})")
        plt.close(fig)
        return False
    plt.close(fig)
    return True


def class_distribution(y) -> str:
    c = Counter(y)
    n = sum(c.values())
    return " · ".join(f"{k} {v} ({100 * v / n:.0f} %)" for k, v in c.most_common())


def fit_clone(model, X, y):
    m = clone(model)
    m.fit(X, y)
    return m
