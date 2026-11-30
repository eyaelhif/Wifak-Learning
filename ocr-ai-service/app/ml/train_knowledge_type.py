# -*- coding: utf-8 -*-
"""Phase 5 — Modèle du TYPE DE CONNAISSANCE d'une phrase importante.

Même preprocessing, mêmes features et même protocole que le modèle d'importance
(Phase 4). Seules les phrases IMPORTANT sont utilisées : le type n'a de sens que
pour elles, et c'est sur elles que le modèle sera appliqué.

Schéma de classes — règle fixée AVANT l'entraînement :
    une classe est apprise séparément seulement si elle a au moins 15 exemples
    d'entraînement (≈ 3 par pli en validation croisée à 5 plis) ; sinon elle est
    regroupée avec la classe la plus proche.
Sur les 245 phrases d'entraînement : FACT 103, DEFINITION 77, PROCESS 41,
ADVANTAGE 11, DISADVANTAGE 8, COMPARISON 3, APPLICATION 2. D'où :
    ADVANTAGE + DISADVANTAGE      -> EVALUATION (19 : un jugement positif ou négatif)
    COMPARISON, APPLICATION       -> FACT (la classe « tout le reste » de la grille)
    => 4 classes : DEFINITION, FACT, PROCESS, EVALUATION.
Le label fin reste dans le dataset. Pour les questions (Phase 8), une EVALUATION est
redécoupée en avantage / inconvénient par la polarité des indices (app/ml/rules.py).

Candidats comparés (même CV par document) :
  - 24 modèles supervisés (LogReg / LinearSVC / RandomForest × hyperparamètres ×
    jeux de features), comme en Phase 4 ;
  - le **système à règles de la grille v2.1** (app/ml/rules.py), sans apprentissage.
Le candidat qui gagne selon la règle de choix est déployé, même si ce sont les règles :
le choix est fait par les métriques, pas par préférence pour le ML.
Baseline : classe majoritaire.

    python -m app.ml.train_knowledge_type
"""
from __future__ import annotations

import argparse
import csv
import json
import platform
import time
from datetime import datetime
from pathlib import Path

import numpy as np
import sklearn
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedKFold

from app.ml.evaluation import (class_distribution, compute_metrics, group_cv_predict,
                               holdout_split_by_group, md_confusion, md_per_class, pct,
                               save_confusion_png)
from app.ml.rules import FINE_LABELS, GridRuleTypeClassifier, rule_type
from app.ml.train_importance import (FAMILY_RANK, SEED, VIEW_RANK, VIEWS, _sha256, classifiers,
                                     make_pipeline)
from app.nlp.dataset_schema import read_dataset
from app.nlp.feature_extraction import feature_names

SCHEME = {"DEFINITION": "DEFINITION", "FACT": "FACT", "PROCESS": "PROCESS",
          "ADVANTAGE": "EVALUATION", "DISADVANTAGE": "EVALUATION",
          "COMPARISON": "FACT", "APPLICATION": "FACT"}
LABELS = ["DEFINITION", "FACT", "PROCESS", "EVALUATION"]
MIN_EXAMPLES = 15
RULES_NAME = "regles_grille_v2.1"
RANK = {"rules": -1, **FAMILY_RANK}      # départage (< 0,01) : le plus simple d'abord


def classifiers_multiclass() -> dict:
    """Mêmes familles et hyperparamètres que la Phase 4 ; la régression logistique
    passe au solveur lbfgs (multinomial), car liblinear ne gère pas le multiclasse
    dans les versions récentes de scikit-learn."""
    c = classifiers()
    for C in (0.3, 1.0, 3.0, 10.0):
        c[f"logreg_C{C:g}"] = lambda C=C: LogisticRegression(C=C, class_weight="balanced", max_iter=5000,
                                                             solver="lbfgs", random_state=SEED)
    return c


def to_scheme(label: str) -> str:
    return SCHEME.get(label, "")


def top_features_multiclass(pipe, k: int = 8) -> dict:
    names = np.array(feature_names(pipe.named_steps["features"]))
    clf = pipe.named_steps["clf"]
    if hasattr(clf, "coef_"):
        return {c: [(names[i], round(float(clf.coef_[j][i]), 3)) for i in np.argsort(clf.coef_[j])[::-1][:k]]
                for j, c in enumerate(clf.classes_)}
    if hasattr(clf, "feature_importances_"):
        order = np.argsort(clf.feature_importances_)[::-1][:k * 2]
        return {"importance (RandomForest)": [(names[i], round(float(clf.feature_importances_[i]), 4))
                                              for i in order]}
    return {}


def _cv_row(name, family, views, y, oof, folds) -> dict:
    m = compute_metrics(y, oof, LABELS)
    return {"model": name, "family": family, "views": views, "macro_f1_mean": float(np.mean(folds)),
            "macro_f1_std": float(np.std(folds)), "oof_accuracy": m["accuracy"], "oof_macro_f1": m["macro_f1"],
            "oof_kappa": m["kappa"], **{f"f1_{lab}": m["per_class"][lab]["f1"] for lab in LABELS}}


def main() -> None:
    ap = argparse.ArgumentParser(description="Entraîne et évalue le modèle du type de connaissance.")
    # labels vérifiés par l'humaine (round 4) s'ils existent, sinon annotation IA v2.1
    default_data = next((f for f in ("data/datasets/annotation_v2_2_labeled.csv",
                                     "data/datasets/annotation_v2_1_labeled.csv") if Path(f).exists()),
                        "data/datasets/annotation_v2_1_labeled.csv")
    ap.add_argument("--data", default=default_data)
    ap.add_argument("--gold", nargs="*", default=["data/datasets/gold_test_v2.csv",
                                                   "data/datasets/gold_test_v3.csv"])
    ap.add_argument("--out", default="models/knowledge_type")
    ap.add_argument("--folds", type=int, default=5)
    # round 7 : le type ne dépend pas de l'importance -> on peut apprendre / tester sur toutes les
    # phrases typées (app/nlp/type_round7.py). Sans ces options : comportement d'origine.
    ap.add_argument("--train-all-typed", action="store_true", help="entraîner sur toutes les phrases typées")
    ap.add_argument("--gold-all-typed", action="store_true", help="tester sur toutes les phrases typées du test")
    args = ap.parse_args()
    t0 = time.time()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    # ── 1. Données : phrases IMPORTANT, test humain exclu ───────────────────
    rows = read_dataset(args.data)
    gold_all = []
    for g in args.gold:
        if Path(g).exists():
            gold_all += read_dataset(g)
        else:
            print(f"[type] test humain absent : {g}")
    gold_ids = {r["row_id"] for r in gold_all}
    ai = {r["row_id"]: r for r in rows}
    data = [r for r in rows if (args.train_all_typed or r.get("importance") == "IMPORTANT")
            and r.get("knowledge_type") in SCHEME and r["row_id"] not in gold_ids]
    fine = np.array([r["knowledge_type"] for r in data])
    counts = {lab: int((fine == lab).sum()) for lab in FINE_LABELS}
    merged: dict[str, int] = {}
    for lab, n in counts.items():
        merged[SCHEME[lab]] = merged.get(SCHEME[lab], 0) + n
    # le schéma doit respecter la règle des 15 exemples (sinon : arrêt, à revoir)
    assert all(counts[lab] >= MIN_EXAMPLES for lab in FINE_LABELS if SCHEME[lab] == lab), counts
    assert all(n >= MIN_EXAMPLES for n in merged.values()), merged
    y = np.array([to_scheme(v) for v in fine])
    groups = np.array([r["source_file"] for r in data])
    gold = [g for g in gold_all if (args.gold_all_typed or g.get("importance") == "IMPORTANT")
            and g.get("knowledge_type") in SCHEME]
    print(f"[type] {len(data)} phrases IMPORTANT, {len(set(groups))} documents ; {class_distribution(y)}")
    print(f"[type] test humain : {len(gold)} phrases jugées IMPORTANT par l'humaine")

    # ── 2. Hold-out 80/20 par document ──────────────────────────────────────
    tr, te = holdout_split_by_group(groups, 0.2, SEED)
    X_tr, X_te = [data[i] for i in tr], [data[i] for i in te]
    y_tr, y_te, g_tr = y[tr], y[te], groups[tr]
    test_docs = sorted(set(groups[te]))
    print(f"[type] hold-out : {len(tr)} / {len(te)} ; documents de test : {', '.join(test_docs)}")

    # ── 3. CV par document : modèles supervisés + règles ────────────────────
    cands = {f"{c}|{v}": (fac, VIEWS[v]) for c, fac in classifiers_multiclass().items() for v in VIEWS}
    cv_rows = []
    for name, (fac, views) in cands.items():
        oof, folds = group_cv_predict(lambda fac=fac, v=views: make_pipeline(fac, v), X_tr, y_tr, g_tr, args.folds)
        cv_rows.append(_cv_row(name, name.split("_")[0], name.split("|")[1], y_tr, oof, folds))
        print(f"  {name:26s} F1 macro {np.mean(folds):.3f} ± {np.std(folds):.3f}")
    oof, folds = group_cv_predict(lambda: GridRuleTypeClassifier(SCHEME), X_tr, y_tr, g_tr, args.folds)
    cv_rows.append(_cv_row(RULES_NAME, "rules", "", y_tr, oof, folds))
    print(f"  {RULES_NAME:26s} F1 macro {np.mean(folds):.3f} ± {np.std(folds):.3f}")
    major = max(set(y_tr), key=list(y_tr).count)
    oof, folds = group_cv_predict(lambda: _Majority(major), X_tr, y_tr, g_tr, args.folds)
    cv_rows.append(_cv_row("baseline_majoritaire", "baseline", "", y_tr, oof, folds))

    selectable = [r for r in cv_rows if r["family"] != "baseline"]
    top = max(r["macro_f1_mean"] for r in selectable)
    close = [r for r in selectable if top - r["macro_f1_mean"] < 0.01]
    best = sorted(close, key=lambda r: (RANK[r["family"]], VIEW_RANK.get(r["views"], 0), -r["macro_f1_mean"]))[0]
    best_name = best["model"]
    ml_rows = [r for r in selectable if r["family"] != "rules"]
    best_ml = max(ml_rows, key=lambda r: (r["macro_f1_mean"], -RANK[r["family"]]))
    best_ml_name = best_ml["model"]
    ml_fac, ml_views = cands[best_ml_name]
    print(f"[type] candidat retenu : {best_name} (F1 macro CV {best['macro_f1_mean']:.3f}) ; "
          f"meilleur modèle supervisé : {best_ml_name} ({best_ml['macro_f1_mean']:.3f})")
    with (out / "cv_results.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(cv_rows[0].keys()))
        w.writeheader()
        w.writerows(cv_rows)

    def build(name):
        if name == RULES_NAME:
            return GridRuleTypeClassifier(SCHEME)
        fac, views = cands[name]
        return make_pipeline(fac, views)

    # pour information (meilleur modèle supervisé) : schéma fin à 7 classes, CV aléatoire, ablation
    fine_tr = fine[tr]
    oof7, _ = group_cv_predict(lambda: make_pipeline(ml_fac, ml_views), X_tr, fine_tr, g_tr, args.folds)
    m7 = compute_metrics(fine_tr, oof7, FINE_LABELS)
    m7_rules = compute_metrics(fine_tr, np.array([rule_type(r) for r in X_tr]), FINE_LABELS)
    oof_r = np.empty(len(y_tr), dtype=object)
    for a, b in StratifiedKFold(args.folds, shuffle=True, random_state=SEED).split(X_tr, y_tr):
        oof_r[b] = make_pipeline(ml_fac, ml_views).fit([X_tr[i] for i in a], y_tr[a]).predict([X_tr[i] for i in b])
    m_random = compute_metrics(y_tr, oof_r, LABELS)
    ablation = []
    for label, views in [("texte seul (mots + caractères)", ("word", "char")), ("mots seuls", ("word",)),
                         ("structure + indices seuls", ("struct",)), ("mots + structure", ("word", "struct")),
                         ("tout", ("word", "char", "struct"))]:
        _, folds = group_cv_predict(lambda v=views: make_pipeline(ml_fac, v), X_tr, y_tr, g_tr, args.folds)
        ablation.append((label, float(np.mean(folds)), float(np.std(folds))))

    # ── 4. Hold-out : candidat retenu, meilleur supervisé, majoritaire ──────
    hold = {}
    for name in dict.fromkeys([best_name, best_ml_name, RULES_NAME]):
        hold[name] = compute_metrics(y_te, build(name).fit(X_tr, y_tr).predict(X_te), LABELS)
    m_hold_major = compute_metrics(y_te, np.array([major] * len(y_te)), LABELS)
    save_confusion_png(hold[best_name], out / "confusion_holdout.png", f"Type — hold-out ({best_name})")

    # ── 5. Modèle final + test humain ───────────────────────────────────────
    final = build(best_name).fit(data, y)
    final_ml = make_pipeline(ml_fac, ml_views).fit(data, y)
    gold_res, m_ai_vs_h = {}, None
    if gold:
        yh = np.array([to_scheme(g["knowledge_type"]) for g in gold])
        for name, mdl in dict.fromkeys([best_name, best_ml_name, RULES_NAME]).items():
            mdl = final if name == best_name else (final_ml if name == best_ml_name else build(name).fit(data, y))
            gold_res[name] = compute_metrics(yh, mdl.predict(gold), LABELS)
        both = [i for i, g in enumerate(gold) if ai.get(g["row_id"], {}).get("importance") == "IMPORTANT"]
        if both:
            m_ai_vs_h = compute_metrics(yh[both], np.array([to_scheme(ai[gold[i]["row_id"]]["knowledge_type"])
                                                            for i in both]), LABELS)
        save_confusion_png(gold_res[best_name], out / "confusion_test_humain.png", "Type — test humain (rounds 2+3)")
    feats = top_features_multiclass(final_ml)

    # ── 6. Sauvegarde ───────────────────────────────────────────────────────
    import joblib
    joblib.dump(final, out / "model.joblib")
    joblib.dump(final_ml, out / "model_supervise.joblib")
    meta = {"task": "knowledge_type", "labels": LABELS, "scheme": SCHEME, "min_examples_rule": MIN_EXAMPLES,
            "fine_counts": counts, "model": best_name, "best_supervised": best_ml_name,
            "created": datetime.now().isoformat(timespec="seconds"), "python": platform.python_version(),
            "sklearn": sklearn.__version__,
            "data": {"file": args.data, "sha256_16": _sha256(Path(args.data)), "n_train_total": len(data),
                     "n_gold": len(gold)},
            "holdout_test_documents": test_docs, "cv": cv_rows, "cv_random_best_supervised": m_random,
            "cv_fine_7_supervised": m7, "fine_7_rules": m7_rules, "ablation_best_supervised": ablation,
            "holdout": hold, "gold_human": gold_res, "annotation_ai_vs_human": m_ai_vs_h}
    (out / "metadata.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    # ── Rapport ─────────────────────────────────────────────────────────────
    nm = lambda s: s.replace("|", " · ")  # noqa: E731
    L = ["# Modèle du type de connaissance — rapport d'entraînement", "",
         f"Généré le {meta['created']} · scikit-learn {sklearn.__version__} · durée {time.time() - t0:.0f} s", "",
         "## Données et schéma de classes", "",
         f"- Phrases IMPORTANT (grille v2.1), test humain exclu : **{len(data)}**, {len(set(groups))} documents",
         "- Effectifs fins : " + " · ".join(f"{k} {v}" for k, v in counts.items()),
         f"- Règle fixée à l'avance : une classe est apprise seule si elle a ≥ {MIN_EXAMPLES} exemples "
         "(≈ 3 par pli) ; sinon regroupement :",
         "  ADVANTAGE + DISADVANTAGE → **EVALUATION** ; COMPARISON, APPLICATION → **FACT**",
         f"- Classes : {class_distribution(y)}",
         f"- Hold-out 80/20 par document : {len(tr)} / {len(te)} ; documents de test : {', '.join(test_docs)}", "",
         "## 1. Comparaison (CV par document, 5 plis, sur les 80 %)", "",
         "| Candidat | F1 macro (moy. ± écart-type) | Accuracy | κ | " +
         " | ".join(f"F1 {lab}" for lab in LABELS) + " |", "|---" * (4 + len(LABELS)) + "|"]
    for r in sorted(cv_rows, key=lambda r: -r["macro_f1_mean"]):
        mark = " **← retenu**" if r["model"] == best_name else ""
        L.append(f"| {nm(r['model'])}{mark} | {r['macro_f1_mean']:.3f} ± {r['macro_f1_std']:.3f} | "
                 f"{pct(r['oof_accuracy'])} | {r['oof_kappa']:.3f} | " +
                 " | ".join(pct(r[f'f1_{lab}']) for lab in LABELS) + " |")
    L += ["", "Règle de choix fixée à l'avance : meilleur F1 macro moyen ; en cas d'écart < 0,01, le candidat le "
          "plus simple (règles, puis régression logistique, puis jeu de features le plus simple).", "",
          f"### Meilleur modèle supervisé ({nm(best_ml_name)}) : analyses complémentaires", "",
          "| Validation croisée | F1 macro | κ |", "|---|---|---|",
          f"| par document, 4 classes | {best_ml['oof_macro_f1']:.3f} | {best_ml['oof_kappa']:.3f} |",
          f"| aléatoire (mêmes cours), 4 classes | {m_random['macro_f1']:.3f} | {m_random['kappa']:.3f} |",
          f"| par document, schéma fin à 7 classes | {m7['macro_f1']:.3f} | {m7['kappa']:.3f} |",
          f"| règles, schéma fin à 7 classes | {m7_rules['macro_f1']:.3f} | {m7_rules['kappa']:.3f} |", "",
          "Schéma fin (supervisé), F1 par classe : " + " · ".join(
              f"{k} {pct(v['f1'])} (n={v['support']})" for k, v in m7["per_class"].items()), "",
          "Ablation (CV par document) :", "", "| Features | F1 macro |", "|---|---|"]
    L += [f"| {a} | {m:.3f} ± {s:.3f} |" for a, m, s in ablation]
    L += ["", "## 2. Hold-out 20 % (documents jamais vus)", "",
          "| | Accuracy | F1 macro | κ |", "|---|---|---|---|"]
    for name, m in hold.items():
        tag = " **(retenu)**" if name == best_name else ""
        L.append(f"| {nm(name)}{tag} | {pct(m['accuracy'])} | {m['macro_f1']:.3f} | {m['kappa']:.3f} |")
    L += [f"| baseline classe majoritaire | {pct(m_hold_major['accuracy'])} | {m_hold_major['macro_f1']:.3f} | — |",
          "", f"Candidat retenu ({nm(best_name)}) :", "", md_per_class(hold[best_name]), "",
          md_confusion(hold[best_name]), ""]
    if gold_res:
        L += ["## 3. Test humain (phrases jugées IMPORTANT par l'humaine, rounds 2 + 3)", "",
              f"{len(gold)} phrases seulement : résultat indicatif (intervalle de confiance très large).", "",
              "| Comparaison avec l'humaine | n | Accuracy | F1 macro | κ |", "|---|---|---|---|---|"]
        for name, m in gold_res.items():
            tag = " **(retenu)**" if name == best_name else ""
            L.append(f"| {nm(name)}{tag} | {m['n']} | {pct(m['accuracy'])} | {m['macro_f1']:.3f} | {m['kappa']:.3f} |")
        if m_ai_vs_h:
            L.append(f"| annotation IA v2.1 (référence ; phrases IMPORTANT pour l'IA aussi) | {m_ai_vs_h['n']} | "
                     f"{pct(m_ai_vs_h['accuracy'])} | {m_ai_vs_h['macro_f1']:.3f} | {m_ai_vs_h['kappa']:.3f} |")
        L += ["", md_confusion(gold_res[best_name]), ""]
    L += [f"## 4. Interprétation du meilleur modèle supervisé ({nm(best_ml_name)})", ""]
    for k, lst in feats.items():
        L += [f"**{k}** : " + ", ".join(f"`{n}` ({v})" for n, v in lst), ""]
    L += ["## Fichiers", "", f"- `model.joblib` : candidat retenu ({nm(best_name)}), chargé par le prédicteur",
          f"- `model_supervise.joblib` : meilleur modèle supervisé ({nm(best_ml_name)}), pour comparaison",
          "- `metadata.json`, `cv_results.csv`, `confusion_holdout.png`, `confusion_test_humain.png`"]
    (out / "report.md").write_text("\n".join(L), encoding="utf-8")

    print(f"\n[type] hold-out F1 macro : " + ", ".join(f"{nm(k)} {v['macro_f1']:.3f}" for k, v in hold.items()))
    if gold_res:
        print("[type] test humain κ : " + ", ".join(f"{nm(k)} {v['kappa']:.3f}" for k, v in gold_res.items()))
    print(f"[type] retenu : {nm(best_name)} -> {out / 'model.joblib'}\n[type] rapport -> {out / 'report.md'}")


class _Majority:
    """Baseline : prédit toujours la classe majoritaire de l'entraînement."""

    def __init__(self, label):
        self.label = label

    def fit(self, X, y):
        vals, cnt = np.unique(y, return_counts=True)
        self.label = vals[np.argmax(cnt)]
        return self

    def predict(self, X):
        return np.array([self.label] * len(X))


if __name__ == "__main__":
    main()
