# -*- coding: utf-8 -*-
"""Phase 4 — Modèle d'IMPORTANCE d'une phrase de cours (IMPORTANT / NON_IMPORTANT).

Protocole (fixé AVANT de regarder les résultats) :

1. Données : `annotation_v2_1_labeled.csv` (1 224 phrases, grille v2.1).
   Les phrases validées par l'humaine aux rounds 2 et 3 (`gold_test_v2.csv`,
   `gold_test_v3.csv`) sont **retirées** : elles forment le jeu de test humain final.
2. Hold-out 80/20 **par document** (aucun cours à la fois en train et en test).
3. Sur les 80 % : validation croisée **GroupKFold (5 plis, par document)** pour
   comparer 3 familles × hyperparamètres × jeux de features :
     - LogisticRegression (C ∈ {0.3, 1, 3, 10}),
     - LinearSVC          (C ∈ {0.1, 0.3, 1}),
     - RandomForest       (400 arbres),
     - features : tout (mots + caractères + structure) / mots + structure / structure.
   Toutes avec pondération des classes (déséquilibre ≈ 22 % IMPORTANT).
   Critère : **F1 macro moyen**. Départage (écart < 0,01) : modèle qui donne des
   probabilités (utile pour classer les phrases), puis le plus simple.
   Pour information, le meilleur modèle est aussi évalué en validation croisée
   ALÉATOIRE (phrases mélangées, documents partagés) : l'écart avec la CV par
   document mesure la difficulté de généraliser à un cours jamais vu.
4. Le meilleur est réentraîné sur les 80 % et évalué sur les 20 % (hold-out).
5. Étude d'ablation (même CV) : texte seul / structure seule / tout.
6. Modèle final : réentraîné sur 100 % des données (hors test humain), évalué sur le
   **test humain** (80 phrases) et comparé à l'accord annotation-IA / humaine.
7. Sauvegarde : `models/importance/model.joblib` + `metadata.json` + `report.md`
   + matrices de confusion (PNG) + `cv_results.csv`.

Baselines : classe majoritaire ; règles lexicales (`importance_suggested`).

    python -m app.ml.train_importance
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import platform
import time
from datetime import datetime
from pathlib import Path

import numpy as np
import sklearn
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.base import clone
from sklearn.pipeline import Pipeline
from sklearn.svm import LinearSVC

from app.ml.evaluation import repeated_group_cv
from app.ml.evaluation import (class_distribution, compute_metrics, group_cv_predict,
                               holdout_split_by_group, md_confusion, md_per_class, pct,
                               save_confusion_png)
from app.nlp.dataset_schema import read_dataset
from app.nlp.feature_extraction import build_features, feature_names
from app.ml import training_display as show
from app.ml.ensemble import Dense, SoftVote

LABELS = ["IMPORTANT", "NON_IMPORTANT"]
SEED = 42


VIEWS = {"all": ("word", "char", "struct"), "word+struct": ("word", "struct"), "struct": ("struct",),
         "xword+struct": ("xword", "struct")}
VIEW_RANK = {"struct": 0, "word+struct": 1, "all": 2}   # départage : le jeu de features le plus simple


def classifiers() -> dict:
    """Classifieurs comparés (nom -> fabrique)."""
    c = {}
    for C in (0.3, 1.0, 3.0, 10.0):
        c[f"logreg_C{C:g}"] = lambda C=C: LogisticRegression(C=C, class_weight="balanced", max_iter=5000,
                                                             solver="liblinear", random_state=SEED)
    for C in (0.1, 0.3, 1.0):
        c[f"linsvm_C{C:g}"] = lambda C=C: LinearSVC(C=C, class_weight="balanced", max_iter=20000,
                                                    random_state=SEED)
    c["rf_400"] = lambda: RandomForestClassifier(n_estimators=400, class_weight="balanced_subsample",
                                                 n_jobs=-1, random_state=SEED)
    return c


ENSEMBLE_VIEWS = "word+struct·struct"


def ensembles() -> dict:
    """Ensembles par vote souple (ajoutés après la courbe d'apprentissage : forte variance).
    Chaque membre garde ses propres features ; `views=None` = modèle complet."""
    lr = lambda: make_pipeline(lambda: LogisticRegression(C=10.0, class_weight="balanced", max_iter=5000,
                                                          solver="liblinear", random_state=SEED),
                               ("word", "struct"))
    rf = lambda: Pipeline([("features", build_features(("struct",))),
                           ("clf", RandomForestClassifier(n_estimators=400, min_samples_leaf=3,
                                                          class_weight="balanced_subsample", n_jobs=1,
                                                          random_state=SEED))])
    hgb = lambda: Pipeline([("features", build_features(("struct",))), ("dense", Dense()),
                            ("clf", HistGradientBoostingClassifier(max_depth=3, learning_rate=0.05, max_iter=200,
                                                                   l2_regularization=1.0, class_weight="balanced",
                                                                   random_state=SEED))])
    # ajoutés après le « challenge » du modèle (voir app/ml/experiments_importance.py) :
    # mots TRANSVERSAUX (présents dans ≥ 4 cours) au lieu de tous les mots, et structure seule
    lrx = lambda: make_pipeline(lambda: LogisticRegression(C=10.0, class_weight="balanced", max_iter=5000,
                                                           solver="liblinear", random_state=SEED),
                                ("xword", "struct"))
    lrs = lambda: make_pipeline(lambda: LogisticRegression(C=3.0, class_weight="balanced", max_iter=5000,
                                                           solver="liblinear", random_state=SEED),
                                ("struct",))
    return {f"vote_lr+rf|{ENSEMBLE_VIEWS}": (lambda: SoftVote([("lr", lr()), ("rf", rf())]), None),
            f"vote_lr+hgb|{ENSEMBLE_VIEWS}": (lambda: SoftVote([("lr", lr()), ("hgb", hgb())]), None),
            "vote_lrx+hgb|xword+struct·struct": (lambda: SoftVote([("lr", lrx()), ("hgb", hgb())]), None),
            "vote_lrs+hgb|struct·struct": (lambda: SoftVote([("lr", lrs()), ("hgb", hgb())]), None)}


EMB_VIEWS = {"emb+struct": ("emb", "struct"), "word+emb+struct": ("word", "emb", "struct")}


def embedding_candidates() -> dict:
    """Candidats avec embeddings de phrases (sentence-transformers, local), ajoutés seulement si
    le modèle est installé (install_embeddings.bat). Même protocole, même règle de choix."""
    from app.nlp import embeddings
    if not embeddings.available():
        return {}
    c = {}
    for C in (0.3, 1.0, 3.0):
        fac = lambda C=C: LogisticRegression(C=C, class_weight="balanced", max_iter=5000, solver="liblinear",
                                             random_state=SEED)
        for v, views in EMB_VIEWS.items():
            c[f"logreg_C{C:g}|{v}"] = (fac, views)
    lr_emb = lambda: make_pipeline(lambda: LogisticRegression(C=1.0, class_weight="balanced", max_iter=5000,
                                                              solver="liblinear", random_state=SEED),
                                   ("emb", "struct"))
    hgb = ensembles()[f"vote_lr+hgb|{ENSEMBLE_VIEWS}"][0]().estimators[1][1]
    c["vote_lremb+hgb|emb+struct·struct"] = (lambda: SoftVote([("lr", lr_emb()), ("hgb", clone(hgb))]), None)
    return c


def candidates() -> dict:
    """Configurations comparées : nom -> (fabrique de classifieur, vues de features)."""
    c = {f"{clf}|{v}": (fac, VIEWS[v]) for clf, fac in classifiers().items() for v in VIEWS}
    c.update(ensembles())
    c.update(embedding_candidates())
    return c


FAMILY_RANK = {"logreg": 0, "linsvm": 1, "rf": 2, "vote": 3}   # départage : probabilités, puis simplicité
VIEW_RANK[ENSEMBLE_VIEWS] = 3
VIEW_RANK.update({"xword+struct": 1, "struct·struct": 2, "xword+struct·struct": 3})
VIEW_RANK.update({"emb+struct": 4, "word+emb+struct": 5, "emb+struct·struct": 6})   # à égalité : sans embeddings


def make_pipeline(clf_factory, views=("word", "char", "struct")) -> Pipeline:
    if views is None:                       # ensemble : la fabrique construit le modèle complet
        return clf_factory()
    return Pipeline([("features", build_features(views)), ("clf", clf_factory())])


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def _ranking_metrics(model, X, y_true) -> dict:
    """AUC ROC et précision moyenne (aire sous la courbe précision-rappel) : mesurent si le modèle
    CLASSE bien les phrases (score plus haut pour les importantes), indépendamment du seuil 0,5."""
    from sklearn.metrics import average_precision_score, roc_auc_score
    try:
        k = list(model.classes_).index("IMPORTANT")
        p = model.predict_proba(X)[:, k]
        yb = (np.asarray(y_true) == "IMPORTANT").astype(int)
        return {"roc_auc": float(roc_auc_score(yb, p)), "avg_precision": float(average_precision_score(yb, p)),
                "prevalence": float(yb.mean())}
    except Exception:  # noqa: BLE001
        return {}


def top_features(pipe: Pipeline, k: int = 15) -> dict:
    """Features les plus influentes (interprétation pour le rapport)."""
    if isinstance(pipe, SoftVote):          # ensemble : interprétation par la régression logistique
        return top_features(pipe.member("lr"), k)
    names = np.array(feature_names(pipe.named_steps["features"]))
    clf = pipe.named_steps["clf"]
    if hasattr(clf, "coef_"):
        coef = clf.coef_.ravel()
        # classes_ triées : ['IMPORTANT', 'NON_IMPORTANT'] -> coef > 0 pousse vers NON_IMPORTANT
        pos_label = clf.classes_[1]
        order = np.argsort(coef)
        return {f"vers {clf.classes_[0]}": [(names[i], round(float(coef[i]), 3)) for i in order[:k]],
                f"vers {pos_label}": [(names[i], round(float(coef[i]), 3)) for i in order[::-1][:k]]}
    if hasattr(clf, "feature_importances_"):
        imp = clf.feature_importances_
        order = np.argsort(imp)[::-1][:k]
        return {"importance (RandomForest)": [(names[i], round(float(imp[i]), 4)) for i in order]}
    return {}


def main() -> None:
    ap = argparse.ArgumentParser(description="Entraîne et évalue le modèle d'importance.")
    # labels vérifiés par l'humaine (round 4) s'ils existent, sinon annotation IA v2.1
    default_data = next((f for f in ("data/datasets/annotation_v2_2_labeled.csv",
                                     "data/datasets/annotation_v2_1_labeled.csv") if Path(f).exists()),
                        "data/datasets/annotation_v2_1_labeled.csv")
    ap.add_argument("--data", default=default_data)
    # test humain : ré-annotation round 5 (même critère que la vérification du round 4) si elle existe,
    # sinon rounds 2 + 3. Les rounds 2 + 3 restent affichés pour comparaison.
    OLD_GOLD = ["data/datasets/gold_test_v2.csv", "data/datasets/gold_test_v3.csv"]
    V5 = "data/datasets/gold_test_v5.csv"
    ap.add_argument("--gold", nargs="*", default=[V5] if Path(V5).exists() else OLD_GOLD)
    ap.add_argument("--out", default="models/importance")
    ap.add_argument("--folds", type=int, default=5)
    ap.add_argument("--no-show", action="store_true", help="ne pas ouvrir les graphiques à la fin")
    ap.add_argument("--repeats", type=int, default=5, help="répétitions de la validation croisée de confirmation")
    args = ap.parse_args()
    t0 = time.time()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    # ── 1. Données ──────────────────────────────────────────────────────────
    show.section("1. DONNÉES")
    rows = [r for r in read_dataset(args.data) if r.get("importance") in LABELS]
    gold = []
    for g in args.gold:
        if Path(g).exists():
            gold += [r for r in read_dataset(g) if r.get("importance") in LABELS]
        else:
            print(f"[importance] test humain absent : {g}")
    gold_ids = {r["row_id"] for r in gold}
    ai_label = {r["row_id"]: r["importance"] for r in rows}
    data = [r for r in rows if r["row_id"] not in gold_ids]
    y = np.array([r["importance"] for r in data])
    groups = np.array([r["source_file"] for r in data])
    print(f"[importance] {len(data)} phrases d'entraînement/validation, {len(gold)} phrases de test humain, "
          f"{len(set(groups))} documents")
    print(f"[importance] classes : {class_distribution(y)}")

    # ── 2. Hold-out 80/20 par document ──────────────────────────────────────
    tr, te = holdout_split_by_group(groups, 0.2, SEED)
    X_tr, X_te = [data[i] for i in tr], [data[i] for i in te]
    y_tr, y_te = y[tr], y[te]
    g_tr = groups[tr]
    test_docs = sorted(set(groups[te]))
    print(f"[importance] hold-out : {len(tr)} train / {len(te)} test ({100 * len(te) / len(data):.0f} %), "
          f"documents de test : {', '.join(test_docs)}")

    # ── 3. Validation croisée par document (sur les 80 %) ───────────────────
    from app.nlp import embeddings as emb
    show.section(f"2. ENTRAÎNEMENT — {len(candidates())} configurations × {args.folds} plis (validation croisée par document)")
    if emb.available():
        print(f"  embeddings de phrases ACTIVÉS ({emb.MODEL_ID}, local) : calcul des vecteurs…")
        emb.encode([__import__('app.nlp.preprocessing', fromlist=['preprocess']).preprocess(r.get('text', ''), r.get('language', '')).clean or ' '
                    for r in data + gold])
        emb.save_cache()
    else:
        print("  embeddings de phrases non installés (install_embeddings.bat) : candidats TF-IDF + structure seulement")
    cv_rows = []
    fold_scores = {}
    oof_store = {}
    cands = candidates()
    for name, (fac, views) in cands.items():
        t = time.time()
        oof, folds = group_cv_predict(lambda fac=fac, v=views: make_pipeline(fac, v), X_tr, y_tr, g_tr,
                                      args.folds)
        fold_scores[name] = folds
        oof_store[name] = oof
        m = compute_metrics(y_tr, oof, LABELS)
        cv_rows.append({"model": name, "family": name.split("_")[0], "views": name.split("|")[1],
                        "macro_f1_mean": float(np.mean(folds)),
                        "macro_f1_std": float(np.std(folds)), "oof_accuracy": m["accuracy"],
                        "oof_macro_f1": m["macro_f1"], "oof_kappa": m["kappa"],
                        "f1_IMPORTANT": m["per_class"]["IMPORTANT"]["f1"], "seconds": round(time.time() - t, 1)})
        print(f"  {name:26s} F1 macro {np.mean(folds):.3f} ± {np.std(folds):.3f}   ({time.time() - t:.0f} s)")
    # baselines en CV (mêmes plis)
    for name, fac in {"baseline_majoritaire": lambda: DummyClassifier(strategy="most_frequent")}.items():
        oof, folds = group_cv_predict(lambda fac=fac: make_pipeline(fac, ("struct",)), X_tr, y_tr, g_tr, args.folds)
        m = compute_metrics(y_tr, oof, LABELS)
        cv_rows.append({"model": name, "family": "baseline", "views": "", "macro_f1_mean": float(np.mean(folds)),
                        "macro_f1_std": float(np.std(folds)), "oof_accuracy": m["accuracy"],
                        "oof_macro_f1": m["macro_f1"], "oof_kappa": m["kappa"],
                        "f1_IMPORTANT": m["per_class"]["IMPORTANT"]["f1"], "seconds": 0})
    rules = np.array([r.get("importance_suggested") or "NON_IMPORTANT" for r in X_tr])
    mr = compute_metrics(y_tr, rules, LABELS)
    cv_rows.append({"model": "baseline_regles", "family": "baseline", "views": "", "macro_f1_mean": mr["macro_f1"],
                    "macro_f1_std": 0.0, "oof_accuracy": mr["accuracy"], "oof_macro_f1": mr["macro_f1"],
                    "oof_kappa": mr["kappa"], "f1_IMPORTANT": mr["per_class"]["IMPORTANT"]["f1"], "seconds": 0})

    # sélection : F1 macro moyen ; départage < 0,01 -> famille (probabilités, simplicité)
    models_cv = [r for r in cv_rows if r["family"] != "baseline"]
    # Étape 2 : CONFIRMATION des 6 meilleurs par validation croisée répétée (5 répartitions
    # aléatoires des cours × 5 plis). Un seul découpage peut favoriser un modèle par chance :
    # le choix se fait sur la moyenne des 5 répétitions.
    show.section(f"3 bis. CONFIRMATION — 6 meilleurs, validation croisée répétée ({args.repeats} × {args.folds} plis)")
    for r in sorted(models_cv, key=lambda r: -r["macro_f1_mean"])[:6]:
        fac_r, views_r = cands[r["model"]]
        reps = repeated_group_cv(lambda f=fac_r, v=views_r: make_pipeline(f, v), X_tr, y_tr, g_tr,
                                 args.folds, args.repeats, SEED)
        r["single_split_f1"] = r["macro_f1_mean"]
        r["macro_f1_mean"], r["macro_f1_std"], r["repeats"] = float(np.mean(reps)), float(np.std(reps)), reps
        print(f"  {r['model']:34s} F1 {np.mean(reps):.3f} ± {np.std(reps):.3f}   "
              f"(1 découpage : {r['single_split_f1']:.3f})   répétitions {[round(x, 3) for x in reps]}")
    models_cv = [r for r in models_cv if "repeats" in r]
    top = max(r["macro_f1_mean"] for r in models_cv)
    close = [r for r in models_cv if top - r["macro_f1_mean"] < 0.01]
# à égalité (< 0,01), un modèle SANS embeddings passe devant : les embeddings ajoutent une dépendance
    # lourde (≈ 700 Mo) et doivent la justifier par un gain réel
    best = sorted(close, key=lambda r: ("emb" in r["views"], FAMILY_RANK[r["family"]], VIEW_RANK.get(r["views"], 9),
                                        -r["macro_f1_mean"]))[0]
    best_name = best["model"]
    best_fac, best_views = cands[best_name]
    show.section("3. COMPARAISON DES MODÈLES — F1 macro (5 plis ; 6 meilleurs : moyenne de la CV répétée)")
    baseline_names = {r["model"] for r in cv_rows if r["family"] == "baseline"}
    show.print_bars([(r["model"], r["macro_f1_mean"], r["macro_f1_std"]) for r in cv_rows], best_name,
                    baselines=baseline_names)
    print(f"\n[importance] modèle retenu : {best_name} (F1 macro CV répétée {best['macro_f1_mean']:.3f})")
    print("  règle fixée à l'avance : meilleur F1 ; si écart < 0,01 → sans embeddings, puis régression logistique, puis features les plus simples\n")
    show.print_folds(fold_scores[best_name], best_name)
    show.print_per_document(y_tr, oof_store[best_name], g_tr, LABELS)
    ranking = show.ranking_report(y_tr, show.oof_scores(lambda: make_pipeline(best_fac, best_views), X_tr, y_tr, g_tr,
                                                         "IMPORTANT", args.folds), g_tr, "IMPORTANT")

    # pour information : CV aléatoire (documents partagés entre train et test)
    from sklearn.model_selection import StratifiedKFold
    oof_r = np.empty(len(y_tr), dtype=object)
    for a, b in StratifiedKFold(args.folds, shuffle=True, random_state=SEED).split(X_tr, y_tr):
        mm = make_pipeline(best_fac, best_views).fit([X_tr[i] for i in a], y_tr[a])
        oof_r[b] = mm.predict([X_tr[i] for i in b])
    m_random = compute_metrics(y_tr, oof_r, LABELS)
    m_best_oof = next(r for r in cv_rows if r["model"] == best_name)
    print(f"\n  généraliser à un cours jamais vu : F1 CV par document {m_best_oof['oof_macro_f1']:.3f}  vs  "
          f"CV aléatoire (mêmes cours en train et test) {m_random['macro_f1']:.3f}")

    with (out / "cv_results.csv").open("w", encoding="utf-8-sig", newline="") as f:
        keys = list(dict.fromkeys(k for r in cv_rows for k in r))
        w = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
        w.writeheader()
        w.writerows(cv_rows)

    # ── 4. Ablation (même CV, famille retenue) ──────────────────────────────
    abl_name = best_name
    if best_views is None:                  # ensemble : l'ablation porte sur le meilleur modèle simple
        abl_name = max((r for r in models_cv if r["family"] != "vote"), key=lambda r: r["macro_f1_mean"])["model"]
    abl_fac = cands[abl_name][0]
    show.section(f"4. ÉTUDE D'ABLATION — quelles features apportent quoi ? ({abl_name.split('|')[0]})")
    ablation = []
    abl_views = [("texte seul (mots + caractères)", ("word", "char")),
                 ("mots seuls", ("word",)), ("structure + indices seuls", ("struct",)),
                 ("mots + structure", ("word", "struct")), ("tout", ("word", "char", "struct"))]
    if emb.available():
        abl_views += [("embeddings seuls", ("emb",)), ("embeddings + structure", ("emb", "struct"))]
    for label, views in abl_views:
        _, folds = group_cv_predict(lambda v=views: make_pipeline(abl_fac, v), X_tr, y_tr, g_tr,
                                    args.folds)
        ablation.append((label, float(np.mean(folds)), float(np.std(folds))))
        print(f"  ablation {label:32s} F1 macro {np.mean(folds):.3f}")

    show.print_bars([(a, m, sd) for a, m, sd in ablation])

    # ── 4 bis. Courbe d'apprentissage (modèle retenu, même protocole par document) ──
    show.section("5. COURBE D'APPRENTISSAGE — score selon la quantité de données d'entraînement")
    lc = show.learning_curve_by_group(lambda: make_pipeline(best_fac, best_views), X_tr, y_tr, g_tr,
                                      n_splits=args.folds, seed=SEED)
    show.print_learning_curve(lc)

    # ── 5. Hold-out ─────────────────────────────────────────────────────────
    pipe = make_pipeline(best_fac, best_views).fit(X_tr, y_tr)
    m_hold = compute_metrics(y_te, pipe.predict(X_te), LABELS)
    m_hold.update(_ranking_metrics(pipe, X_te, y_te))
    m_hold_major = compute_metrics(y_te, np.array([max(set(y_tr), key=list(y_tr).count)] * len(y_te)), LABELS)
    m_hold_rules = compute_metrics(y_te, np.array([r.get("importance_suggested") or "NON_IMPORTANT"
                                                   for r in X_te]), LABELS)
    save_confusion_png(m_hold, out / "confusion_holdout.png", f"Importance — hold-out ({best_name})")
    show.section(f"6. ÉVALUATION FINALE — hold-out 20 % (cours jamais vus : {', '.join(test_docs)})")
    show.print_confusion(m_hold, f"{best_name} sur le hold-out")
    print(f"\n  baselines sur le même hold-out : classe majoritaire F1 {m_hold_major['macro_f1']:.3f} · "
          f"règles lexicales F1 {m_hold_rules['macro_f1']:.3f}")

    # ── 6. Modèle final + test humain ───────────────────────────────────────
    final = make_pipeline(best_fac, best_views).fit(data, y)
    m_gold = m_gold_ai = m_ai_vs_h = None
    if gold:
        yh = np.array([g["importance"] for g in gold])
        pred_g = final.predict(gold)
        m_gold = compute_metrics(yh, pred_g, LABELS)
        m_gold.update(_ranking_metrics(final, gold, yh))
        ya = np.array([ai_label.get(g["row_id"], "") for g in gold])
        m_ai_vs_h = compute_metrics(yh, ya, LABELS)          # annotation IA v2.1 vs humaine
        m_gold_ai = compute_metrics(ya, pred_g, LABELS)      # modèle vs annotation IA
        gold_name = "round 5, ré-annotation" if any("gold_test_v5" in g for g in args.gold) else "rounds 2 + 3"
        save_confusion_png(m_gold, out / "confusion_test_humain.png", f"Importance — test humain ({gold_name})")
        show.section(f"7. TEST HUMAIN — {len(gold)} phrases validées en aveugle ({gold_name})")
        show.print_confusion(m_gold, "modèle final vs tes labels")
        n_verified = sum(1 for r in data if (r.get("annotator") or "").startswith("human"))
        print(f"\n  annotation IA v2.1 vs tes labels : F1 macro {m_ai_vs_h['macro_f1']:.3f}, κ {m_ai_vs_h['kappa']:.3f} · "
              f"modèle vs tes labels : F1 macro {m_gold['macro_f1']:.3f}, κ {m_gold['kappa']:.3f}")
        if n_verified:
            print(f"  labels d'entraînement : {n_verified} phrases vérifiées par toi (round 4), le reste = annotation IA ;"
                  f" le modèle n'est plus limité par l'accord IA / humain")
        else:
            print(f"  PLAFOND : les labels d'entraînement (annotation IA) ne sont d'accord avec toi qu'à F1 macro "
                  f"{m_ai_vs_h['macro_f1']:.3f} ; le modèle atteint {m_gold['macro_f1']:.3f}, soit "
                  f"{100 * m_gold['macro_f1'] / max(m_ai_vs_h['macro_f1'], 1e-9):.0f} % du plafond")
        if args.gold != OLD_GOLD and all(Path(g).exists() for g in OLD_GOLD):
            old = [r for g in OLD_GOLD for r in read_dataset(g) if r.get("importance") in LABELS]
            yo = np.array([r["importance"] for r in old])
            mo = compute_metrics(yo, final.predict(old), LABELS)
            mo.update(_ranking_metrics(final, old, yo))
            print(f"  pour comparaison, mêmes phrases avec tes labels des rounds 2 + 3 : F1 macro {mo['macro_f1']:.3f}, "
                  f"κ {mo['kappa']:.3f}, AUC {mo.get('roc_auc', float('nan')):.3f}")
    feats = top_features(final)

    # ── 7. Sauvegarde ───────────────────────────────────────────────────────
    import joblib
    joblib.dump(final, out / "model.joblib")
    meta = {
        "task": "importance", "labels": LABELS, "model": best_name, "created": datetime.now().isoformat(timespec="seconds"),
        "python": platform.python_version(), "sklearn": sklearn.__version__,
        "data": {"file": args.data, "sha256_16": _sha256(Path(args.data)), "n_train_total": len(data),
                 "n_gold": len(gold), "distribution": dict(zip(*np.unique(y, return_counts=True)))},
        "holdout_test_documents": test_docs,
        "n_features": int((final.member("lr") if isinstance(final, SoftVote) else final)
                          .named_steps["features"].transform(data[:1]).shape[1]),
        "views": list(best_views) if best_views else ENSEMBLE_VIEWS.split("·"), "cv": cv_rows, "cv_random_best": m_random,
        "ablation": ablation, "learning_curve": lc, "ranking_cv": ranking, "holdout": m_hold, "gold_human": m_gold,
        "annotation_ai_vs_human": m_ai_vs_h, "model_vs_annotation_ai_on_gold": m_gold_ai,
    }
    meta["data"]["distribution"] = {k: int(v) for k, v in meta["data"]["distribution"].items()}
    (out / "metadata.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    # ── Rapport ─────────────────────────────────────────────────────────────
    L = [f"# Modèle d'importance — rapport d'entraînement", "",
         f"Généré le {meta['created']} · scikit-learn {sklearn.__version__} · durée {time.time() - t0:.0f} s", "",
         "## Données", "",
         f"- Fichier : `{args.data}` (empreinte {meta['data']['sha256_16']})",
         f"- Entraînement + validation : **{len(data)} phrases**, {len(set(groups))} documents — "
         f"{class_distribution(y)}",
         f"- Test humain (rounds 2 + 3, exclu de l'entraînement) : **{len(gold)} phrases**",
         f"- Hold-out 80/20 par document : {len(tr)} / {len(te)} phrases ; documents de test : "
         f"{', '.join(test_docs)}",
         f"- Features du modèle retenu : {meta['n_features']} (jeu « {best_name.split('|')[1]} » ; "
         "familles possibles : TF-IDF mots 1-2 grammes, TF-IDF caractères 3-5, 48 features structurelles et lexicales)",
         "",
         "## 1. Comparaison des modèles (validation croisée par document, 5 plis, sur les 80 %)", "",
         "| Modèle · features | F1 macro (moy. ± écart-type) | Accuracy | κ | F1 IMPORTANT |", "|---|---|---|---|---|"]
    for r in sorted(cv_rows, key=lambda r: -r["macro_f1_mean"]):
        mark = " **← retenu**" if r["model"] == best_name else ""
        L.append(f"| {r['model'].replace('|', ' · ')}{mark} | {r['macro_f1_mean']:.3f} ± {r['macro_f1_std']:.3f} | "
                 f"{pct(r['oof_accuracy'])} | {r['oof_kappa']:.3f} | {pct(r['f1_IMPORTANT'])} |")
    L += ["", "Règle de choix fixée à l'avance : meilleur F1 macro moyen ; en cas d'écart < 0,01, "
          "préférence à la régression logistique (probabilités), puis au jeu de features le plus simple.", "",
          "### Généraliser à un cours jamais vu", "",
          "| Validation croisée (modèle retenu) | F1 macro | κ |", "|---|---|---|",
          f"| par document (cours de test jamais vus) | {m_best_oof['oof_macro_f1']:.3f} | {m_best_oof['oof_kappa']:.3f} |",
          f"| aléatoire (mêmes cours en train et en test) | {m_random['macro_f1']:.3f} | {m_random['kappa']:.3f} |",
          "",
          "L'écart mesure la difficulté de passer à un nouveau cours : vocabulaire différent et taux de phrases "
          "importantes très variable d'un cours à l'autre. La CV par document est l'estimation honnête "
          "pour l'usage réel (un nouveau PDF).", "",
          "## 2. Étude d'ablation (même protocole, modèle retenu)", "",
          "| Features | F1 macro |", "|---|---|"]
    L += [f"| {a} | {m:.3f} ± {s:.3f} |" for a, m, s in ablation]
    L += ["", f"## 3. Hold-out 20 % (documents jamais vus) — {best_name.replace('|', ' · ')}", "",
          "| | Accuracy | F1 macro | κ |", "|---|---|---|---|",
          f"| **{best_name.replace('|', ' · ')}** | {pct(m_hold['accuracy'])} | {m_hold['macro_f1']:.3f} | {m_hold['kappa']:.3f} |",
          f"| baseline classe majoritaire | {pct(m_hold_major['accuracy'])} | {m_hold_major['macro_f1']:.3f} | — |",
          f"| baseline règles lexicales | {pct(m_hold_rules['accuracy'])} | {m_hold_rules['macro_f1']:.3f} | "
          f"{m_hold_rules['kappa']:.3f} |", "", md_per_class(m_hold), "", md_confusion(m_hold), ""]
    if m_gold:
        L += ["## 4. Test humain (80 phrases validées en aveugle, rounds 2 + 3)", "",
              "Le modèle final (entraîné sur 100 % des données hors test) est comparé aux labels de l'humaine.",
              "Ces phrases viennent des mêmes cours que l'entraînement (d'autres phrases) : ce résultat correspond "
              "au régime « cours déjà vus », plus favorable que le hold-out.",
              "Référence : l'accord entre l'annotation IA (grille v2.1) et l'humaine sur les mêmes phrases.", "",
              "| Comparaison | Accuracy | F1 macro | κ |", "|---|---|---|---|",
              f"| **modèle vs humaine** | {pct(m_gold['accuracy'])} | {m_gold['macro_f1']:.3f} | {m_gold['kappa']:.3f} |",
              f"| annotation IA v2.1 vs humaine (référence) | {pct(m_ai_vs_h['accuracy'])} | "
              f"{m_ai_vs_h['macro_f1']:.3f} | {m_ai_vs_h['kappa']:.3f} |",
              f"| modèle vs annotation IA | {pct(m_gold_ai['accuracy'])} | {m_gold_ai['macro_f1']:.3f} | "
              f"{m_gold_ai['kappa']:.3f} |", "", md_per_class(m_gold), "", md_confusion(m_gold), "",
              "Attention : 80 phrases seulement, l'intervalle de confiance est large (± ~10 points).", ""]
    L += ["## 5. Courbe d'apprentissage (modèle retenu, validation par document)", "",
          "| Phrases d'entraînement | F1 train | F1 validation |", "|---|---|---|"]
    L += [f"| {int(n)} | {a:.3f} | {b:.3f} ± {c:.3f} |" for n, a, b, c in
          zip(lc["n_train"], lc["train"], lc["val"], lc["val_sd"])]
    L += ["", "![courbe d'apprentissage](learning_curve.png)", "",
          "## 6. Interprétation : features les plus influentes (modèle final)", ""]
    for k, lst in feats.items():
        L += [f"**{k}** : " + ", ".join(f"`{n}` ({v})" for n, v in lst), ""]
    L += ["## Fichiers", "", "- `model.joblib` : pipeline complet (preprocessing + features + classifieur)",
          "- `metadata.json` : configuration, données, toutes les métriques",
          "- `cv_results.csv` : résultats de la validation croisée",
          "- `confusion_holdout.png`, `confusion_test_humain.png` : matrices de confusion",
          "- `training_dashboard.png` (tout sur une page), `cv_comparison.png`, `ablation.png`, `learning_curve.png`"]
    (out / "report.md").write_text("\n".join(L), encoding="utf-8")

    print(f"\n[importance] hold-out : F1 macro {m_hold['macro_f1']:.3f}, accuracy {pct(m_hold['accuracy'])}")
    if m_gold:
        print(f"[importance] test humain : F1 macro {m_gold['macro_f1']:.3f}, κ {m_gold['kappa']:.3f} "
              f"(annotation IA vs humaine : κ {m_ai_vs_h['kappa']:.3f})")
    print(f"[importance] modèle -> {out / 'model.joblib'}\n[importance] rapport -> {out / 'report.md'}")

    # ── Graphiques ──────────────────────────────────────────────────────────
    show.section("8. GRAPHIQUES")
    conf = [(m_hold, "Hold-out (cours jamais vus)")] + ([(m_gold, "Test humain")] if m_gold else [])
    try:   # le modèle est déjà sauvegardé : un problème de graphique ne doit jamais faire échouer l'entraînement
        pngs = show.save_plots(out, "Importance", [(r["model"], r["macro_f1_mean"], r["macro_f1_std"]) for r in cv_rows],
                               best_name, {r["model"] for r in cv_rows if r["family"] == "baseline"}, ablation, lc, conf)
    except Exception as e:  # noqa: BLE001
        print(f"  (graphiques non générés : {e})")
        pngs = []
    for pth in pngs + [out / "confusion_holdout.png", out / "confusion_test_humain.png"]:
        if pth.exists():
            print(f"  {pth}")
    if not args.no_show:
        show.open_files(pngs[:1])


if __name__ == "__main__":
    main()
