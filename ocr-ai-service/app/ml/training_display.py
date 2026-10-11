# -*- coding: utf-8 -*-
"""Affichage de l'entraînement et de l'évaluation : dans le TERMINAL et en GRAPHIQUES (PNG).

Rien ici ne change l'entraînement ni les résultats : ce module ne fait que montrer ce que
`train_importance.py` / `train_knowledge_type.py` calculent déjà, pour la soutenance :

Terminal (texte) :
  - barres de F1 macro de chaque configuration (moyenne ± écart-type sur les 5 plis),
  - F1 de chaque pli du modèle retenu,
  - courbe d'apprentissage (score entraînement vs validation selon la taille des données),
  - matrices de confusion (effectifs et % par ligne) + précision / rappel / F1 par classe.

Graphiques (models/<tâche>/) :
  - cv_comparison.png   comparaison des modèles (barres + écart-type, baselines en gris)
  - ablation.png        étude d'ablation (quelles features apportent quoi)
  - learning_curve.png  courbe d'apprentissage (entraînement vs validation par document)
  - training_dashboard.png  les graphiques précédents + matrices de confusion sur une page

Une régression logistique n'a pas d'« époques » comme un réseau de neurones : l'équivalent
d'une courbe d'entraînement est la COURBE D'APPRENTISSAGE (score en fonction du nombre de
données d'entraînement), qui montre aussi le sur-apprentissage (écart train / validation).
"""
from __future__ import annotations

import math
import os
import sys
from pathlib import Path
from typing import Callable

import numpy as np
from sklearn.metrics import f1_score
from sklearn.model_selection import GroupKFold

# ── Terminal ─────────────────────────────────────────────────────────────────
try:                                   # couleurs ANSI dans l'invite de commandes Windows 10+
    if os.name == "nt":
        os.system("")
    _COLOR = sys.stdout.isatty()
except Exception:  # noqa: BLE001
    _COLOR = False
try:                                   # caractères █ ░ ─ dans la console Windows
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:  # noqa: BLE001
    pass


def _c(text: str, code: str) -> str:
    return f"\033[{code}m{text}\033[0m" if _COLOR else text


def section(title: str) -> None:
    line = "═" * 78
    print(f"\n{_c(line, '36')}\n  {_c(title, '1;36')}\n{_c(line, '36')}")


def bar(value: float, width: int = 36, vmax: float = 1.0) -> str:
    n = 0 if not vmax or math.isnan(value) else int(round(width * max(0.0, min(value, vmax)) / vmax))
    return "█" * n + "░" * (width - n)


def print_bars(rows: list[tuple[str, float, float | None]], selected: str | None = None,
               width: int = 36, baselines: set[str] = frozenset()) -> None:
    """rows : (nom, valeur, écart-type ou None), affichées de la meilleure à la moins bonne."""
    lw = max(len(r[0]) for r in rows) if rows else 10
    for name, v, sd in sorted(rows, key=lambda r: -r[1]):
        b = bar(v, width)
        if name == selected:
            b = _c(b, "32")
        elif name in baselines:
            b = _c(b, "90")
        sd_txt = f" ± {sd:.3f}" if sd is not None else "        "
        mark = _c("  ← retenu", "1;32") if name == selected else ("  (baseline)" if name in baselines else "")
        print(f"  {name:<{lw}}  {b}  {v:.3f}{sd_txt}{mark}")


def print_folds(folds: list[float], name: str) -> None:
    print(f"  F1 macro de chaque pli (validation croisée par document) — {name}")
    for i, f in enumerate(folds, 1):
        print(f"    pli {i}  {bar(f, 30)}  {f:.3f}")
    print(f"    moyenne {np.mean(folds):.3f} · écart-type {np.std(folds):.3f}")


def print_confusion(m: dict, title: str) -> None:
    labs, cm = m["labels"], np.array(m["confusion"])
    short = [l[:13] for l in labs]
    w = max(13, max(len(s) for s in short))
    print(f"\n  {_c(title, '1')}   (n = {m['n']}, accuracy {100 * m['accuracy']:.1f} %, "
          f"F1 macro {m['macro_f1']:.3f}, κ {m['kappa']:.3f})")
    print("  " + " " * (w + 9) + "prédit →")
    print("  " + f"{'réel ↓':<{w + 2}}" + "".join(f"{s:>{w + 2}}" for s in short))
    for i, lab in enumerate(short):
        tot = cm[i].sum() or 1
        cells = []
        for j in range(len(labs)):
            txt = f"{cm[i, j]} ({100 * cm[i, j] / tot:.0f}%)"
            txt = f"{txt:>{w + 2}}"
            cells.append(_c(txt, "32" if i == j else ("31" if cm[i, j] else "0")))
        print("  " + f"{lab:<{w + 2}}" + "".join(cells))
    if "roc_auc" in m:
        print(f"  AUC ROC {m['roc_auc']:.3f} (0,5 = hasard, 1 = parfait) · précision moyenne (AUC-PR) "
              f"{m['avg_precision']:.3f} (hasard = {m['prevalence']:.3f})")
    print(f"\n  {'classe':<{w}}  précision   rappel      F1   support")
    for lab, d in m["per_class"].items():
        print(f"  {lab[:w]:<{w}}  {100 * d['precision']:8.1f} %  {100 * d['recall']:6.1f} %  "
              f"{d['f1']:.3f}   {d['support']:>5}")


def print_per_document(y, oof, groups, labels) -> None:
    """F1 macro du modèle retenu sur chaque cours, quand ce cours était le pli de test."""
    y, oof, groups = np.asarray(y), np.asarray(oof), np.asarray(groups)
    print("\n  F1 macro par cours (le cours n'a jamais été vu pendant l'entraînement du pli)")
    for d in sorted(set(groups), key=lambda d: -f1_score(y[groups == d], oof[groups == d], average="macro",
                                                         labels=labels, zero_division=0)):
        m = groups == d
        f = f1_score(y[m], oof[m], average="macro", labels=labels, zero_division=0)
        rate = np.mean(y[m] == labels[0])
        print(f"    {d[:42]:<42} {bar(f, 20)} {f:.3f}   ({m.sum()} phrases, {100 * rate:.0f} % {labels[0]})")


def oof_scores(make_model: Callable, X: list, y, groups, positive: str, n_splits: int = 5) -> np.ndarray:
    """Probabilités « hors pli » (GroupKFold par document) de la classe `positive`."""
    y, groups = np.asarray(y), np.asarray(groups)
    p = np.zeros(len(y))
    for tr, te in GroupKFold(n_splits=min(n_splits, len(set(groups)))).split(X, y, groups):
        m = make_model().fit([X[i] for i in tr], y[tr])
        p[te] = m.predict_proba([X[i] for i in te])[:, list(m.classes_).index(positive)]
    return p


def ranking_report(y, scores, groups, positive: str, ks=(5, 10)) -> dict:
    """Métriques alignées sur l'usage (le quiz prend les phrases les mieux classées de chaque cours) :
    AUC ROC hors pli et précision@k par cours, comparées au hasard (taux de phrases importantes)."""
    from sklearn.metrics import roc_auc_score
    y, scores, groups = np.asarray(y), np.asarray(scores), np.asarray(groups)
    yb = (y == positive).astype(int)
    out = {"auc_oof": float(roc_auc_score(yb, scores)),
           "chance": float(np.mean([yb[groups == d].mean() for d in set(groups)]))}
    for k in ks:
        per = {}
        for d in sorted(set(groups)):
            idx = np.where(groups == d)[0]
            top = idx[np.argsort(-scores[idx])[:k]]
            per[d] = float(yb[top].mean())
        out[f"p@{k}"] = float(np.mean(list(per.values())))
        out[f"p@{k}_per_doc"] = per
    print(f"\n  Classement des phrases (ce que le quiz utilise) — hors pli, cours jamais vus :")
    print(f"    AUC ROC {out['auc_oof']:.3f}   (0,5 = hasard)")
    for k in ks:
        print(f"    précision@{k} par cours : {bar(out[f'p@{k}'], 20)} {out[f'p@{k}']:.3f}   "
              f"(au hasard : {out['chance']:.3f}, soit ×{out[f'p@{k}'] / max(out['chance'], 1e-9):.1f})")
    print("    → parmi les k phrases que le modèle classe en tête d'un cours, part réellement IMPORTANT")
    return out


def print_learning_curve(lc: dict) -> None:
    print("  données d'entraînement      F1 train        F1 validation (cours jamais vus)")
    for n, tr, trs, va, vas in zip(lc["n_train"], lc["train"], lc["train_sd"], lc["val"], lc["val_sd"]):
        print(f"  {int(n):>6} phrases   {bar(tr, 14)} {tr:.3f}   {bar(va, 14)} {va:.3f} ± {vas:.3f}")
    gap = lc["train"][-1] - lc["val"][-1]
    trend = lc["val"][-1] - lc["val"][0]
    print(f"\n  écart train − validation avec toutes les données : {gap:.3f} "
          f"({'sur-apprentissage marqué' if gap > 0.15 else 'modéré' if gap > 0.05 else 'faible'})")
    print(f"  gain en validation entre la plus petite et la plus grande taille : {trend:+.3f} "
          f"({'plus de données aiderait encore' if trend > 0.02 and lc['val'][-1] - lc['val'][-2] > 0.005 else 'la courbe se stabilise'})")


# ── Calcul de la courbe d'apprentissage (même protocole : par document) ─────────
def learning_curve_by_group(make_model: Callable, X: list, y, groups, fractions=(0.2, 0.4, 0.6, 0.8, 1.0),
                            n_splits: int = 5, seed: int = 42) -> dict:
    """Pour chaque pli GroupKFold : on entraîne sur une fraction des DOCUMENTS d'entraînement
    et on mesure le F1 macro sur ces données (train) et sur les documents du pli (validation)."""
    y, groups = np.asarray(y), np.asarray(groups)
    rng = np.random.RandomState(seed)
    res = {f: {"tr": [], "va": [], "n": []} for f in fractions}
    for tr, te in GroupKFold(n_splits=min(n_splits, len(set(groups)))).split(X, y, groups):
        docs = sorted(set(groups[tr]))
        rng.shuffle(docs)
        for f in fractions:
            keep = set(docs[: max(1, math.ceil(f * len(docs)))])
            sub = [i for i in tr if groups[i] in keep]
            if len(set(y[sub])) < 2:
                continue
            m = make_model().fit([X[i] for i in sub], y[sub])
            labels = sorted(set(y))
            res[f]["tr"].append(f1_score(y[sub], m.predict([X[i] for i in sub]), average="macro",
                                         labels=labels, zero_division=0))
            res[f]["va"].append(f1_score(y[te], m.predict([X[i] for i in te]), average="macro",
                                         labels=sorted(set(y[te])), zero_division=0))
            res[f]["n"].append(len(sub))
    fr = [f for f in fractions if res[f]["tr"]]
    return {"fractions": fr, "n_train": [float(np.mean(res[f]["n"])) for f in fr],
            "train": [float(np.mean(res[f]["tr"])) for f in fr], "train_sd": [float(np.std(res[f]["tr"])) for f in fr],
            "val": [float(np.mean(res[f]["va"])) for f in fr], "val_sd": [float(np.std(res[f]["va"])) for f in fr]}


# ── Graphiques ──────────────────────────────────────────────────────────────
def _plt():
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        return plt
    except Exception:  # noqa: BLE001
        return None


def _draw_bars(ax, rows, selected, baselines, title):
    rows = sorted(rows, key=lambda r: r[1])
    names = [r[0] for r in rows]
    vals = [r[1] for r in rows]
    err = [r[2] or 0 for r in rows]
    colors = ["#2e7d32" if n == selected else "#9e9e9e" if n in baselines else "#5c8fd6" for n in names]
    ax.barh(range(len(rows)), vals, xerr=err, color=colors, ecolor="#555", capsize=2)
    ax.set_yticks(range(len(rows)), names, fontsize=7)
    ax.set_xlim(0, 1)
    ax.set_xlabel("F1 macro (validation croisée par document)")
    ax.set_title(title, fontsize=10)
    for i, v in enumerate(vals):
        ax.text(min(v + (err[i] or 0) + 0.01, 0.93), i, f"{v:.3f}", va="center", fontsize=6)


def _draw_lc(ax, lc):
    n = lc["n_train"]
    for key, col, lab in (("train", "#c62828", "entraînement"), ("val", "#1565c0", "validation (cours jamais vus)")):
        m, sd = np.array(lc[key]), np.array(lc[key + "_sd"])
        ax.plot(n, m, "o-", color=col, label=lab)
        ax.fill_between(n, m - sd, m + sd, color=col, alpha=0.15)
    ax.set_ylim(0, 1.02)
    ax.set_xlabel("nombre de phrases d'entraînement")
    ax.set_ylabel("F1 macro")
    ax.set_title("Courbe d'apprentissage", fontsize=10)
    ax.legend(fontsize=7, loc="lower right")
    ax.grid(alpha=0.3)


def _draw_cm(ax, m, title):
    cm, labs = np.array(m["confusion"]), m["labels"]
    rowsum = cm.sum(axis=1, keepdims=True).clip(min=1)
    ax.imshow(cm / rowsum, cmap="Blues", vmin=0, vmax=1)
    ax.set_xticks(range(len(labs)), [l[:14] for l in labs], rotation=30, ha="right", fontsize=7)
    ax.set_yticks(range(len(labs)), [l[:14] for l in labs], fontsize=7)
    ax.set_xlabel("prédit", fontsize=8)
    ax.set_ylabel("réel", fontsize=8)
    ax.set_title(f"{title}\nF1 macro {m['macro_f1']:.3f} · κ {m['kappa']:.3f}", fontsize=9)
    for i in range(cm.shape[0]):
        for j in range(cm.shape[1]):
            p = cm[i, j] / rowsum[i, 0]
            ax.text(j, i, f"{cm[i, j]}\n{100 * p:.0f}%", ha="center", va="center", fontsize=7,
                    color="white" if p > 0.5 else "black")


def _save(fig, path: Path, dpi: int, plt) -> Path | None:
    """Enregistre la figure sans jamais faire échouer l'entraînement.
    Sous Windows, l'écriture échoue (OSError 22 « Invalid argument » / 13) quand l'image est
    encore ouverte dans la visionneuse Photos ou verrouillée par OneDrive (Bureau synchronisé) :
    on écrit d'abord un fichier temporaire, puis on le renomme ; si le fichier est verrouillé,
    on garde une copie horodatée à côté."""
    import time as _t
    try:
        tmp = path.with_name(path.stem + ".tmp.png")
        fig.savefig(tmp, dpi=dpi)
        try:
            os.replace(tmp, path)
            return path
        except OSError:
            alt = path.with_name(f"{path.stem}_{_t.strftime('%Y%m%d_%H%M%S')}.png")
            os.replace(tmp, alt)
            print(f"  ({path.name} est ouvert ou verrouillé : graphique enregistré sous {alt.name})")
            return alt
    except OSError as e:
        print(f"  (graphique {path.name} non enregistré : {e})")
        return None
    finally:
        plt.close(fig)


def save_plots(out: Path, task: str, cv_rows_plot, selected, baselines, ablation, lc,
               confusions: list[tuple[dict, str]]) -> list[Path]:
    """Écrit les PNG et renvoie leurs chemins (liste vide si matplotlib est absent)."""
    plt = _plt()
    if plt is None:
        print("  (matplotlib absent : graphiques non générés — lancer install_ds_deps.bat)")
        return []
    out.mkdir(parents=True, exist_ok=True)
    saved: list[Path | None] = []
    fig, ax = plt.subplots(figsize=(8, max(3, 0.28 * len(cv_rows_plot) + 1)))
    _draw_bars(ax, cv_rows_plot, selected, baselines, f"{task} — comparaison des modèles (vert = retenu)")
    fig.tight_layout(); saved.append(_save(fig, out / "cv_comparison.png", 150, plt))
    if ablation:
        fig, ax = plt.subplots(figsize=(7, 2.6))
        _draw_bars(ax, [(a, m, s) for a, m, s in ablation], None, set(), f"{task} — étude d'ablation (features)")
        fig.tight_layout(); saved.append(_save(fig, out / "ablation.png", 150, plt))
    if lc:
        fig, ax = plt.subplots(figsize=(6, 4))
        _draw_lc(ax, lc)
        fig.tight_layout(); saved.append(_save(fig, out / "learning_curve.png", 150, plt))
    # tableau de bord : tout sur une page
    fig = plt.figure(figsize=(15, 9))
    gs = fig.add_gridspec(2, 3)
    _draw_bars(fig.add_subplot(gs[:, 0]), cv_rows_plot, selected, baselines, "Comparaison des modèles")
    if lc:
        _draw_lc(fig.add_subplot(gs[0, 1]), lc)
    if ablation:
        _draw_bars(fig.add_subplot(gs[1, 1]), [(a, m, s) for a, m, s in ablation], None, set(), "Ablation")
    for k, (m, title) in enumerate(confusions[:2]):
        _draw_cm(fig.add_subplot(gs[k, 2]), m, title)
    fig.suptitle(f"{task} — entraînement et évaluation (modèle retenu : {selected})", fontsize=12)
    fig.tight_layout(); saved.append(_save(fig, out / "training_dashboard.png", 130, plt))
    # le tableau de bord en premier (c'est lui qu'on ouvre à la fin)
    return [p for p in [saved[-1]] + saved[:-1] if p is not None]


def open_files(paths: list[Path]) -> None:
    """Ouvre les graphiques dans la visionneuse d'images (Windows)."""
    for p in paths:
        try:
            if os.name == "nt":
                os.startfile(str(p))  # type: ignore[attr-defined]
        except Exception:  # noqa: BLE001
            pass
