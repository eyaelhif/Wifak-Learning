# -*- coding: utf-8 -*-
"""Classificateur hybride du type de connaissance : réglage, évaluation comparative, modèle final.

Protocole (fixé avant les mesures) :
  * données : app/ml/type_data (sans les documents du test humain v7, sans l'ancien test humain) ;
  * ÉVALUATION : validation croisée IMBRIQUÉE par document. Plis externes (5, GroupKFold) = mesure ;
    dans chaque pli externe, plis internes (4, GroupKFold) = choix des réglages du ML, température et
    seuils du moteur hybride. Un pli externe ne sert jamais à régler ;
  * scores calculés sur les lignes dont le type est HUMAIN (les lignes IA peuvent servir à apprendre,
    avec un poids choisi par la validation, jamais à mesurer) ;
  * règle de choix : meilleur F1 macro ; à moins de 0,01 : le plus simple (moins de poids IA, C plus
    petit, n-grammes plus courts ; pour les seuils : la plus grande couverture) ;
  * TEST FINAL : type_test_v7 (124 phrases, 3 cours jamais vus), une seule fois, après tout le reste.

    python -m app.ml.train_type_hybrid                 # complet (sur le PC : scikit-learn 1.6.1)
    python -m app.ml.train_type_hybrid --quick         # grille réduite (essai rapide)
"""
from __future__ import annotations

import argparse
import itertools
import json
import platform
import time
from datetime import datetime
from pathlib import Path

import numpy as np
import sklearn
from sklearn.model_selection import GroupKFold

from app.ml.evaluation import compute_metrics, md_confusion, md_per_class
from app.ml.hybrid_type import (DEFAULT_ML, LABELS, HybridTypeClassifier, build_ml, decide, fit_temperature,
                                rule_precisions, softmax)
from app.ml.rules import rule_decision
from app.ml.type_data import TEST_FILE, TRAIN_FILE, load_test, load_train

OUT = Path(__file__).resolve().parents[2] / "models" / "knowledge_type_hybrid"
TIE = 0.01


def _f1(y, p) -> float:
    return compute_metrics(list(y), list(p), LABELS)["macro_f1"] if len(y) else 0.0


def _human(rows):
    return np.array([r["source"] == "humain" for r in rows])


def _oof_ml(rows, params, ia_weight, n_splits):
    """Logits hors pli (par document) d'un réglage du ML, + classes."""
    y = np.array([r["y"] for r in rows])
    groups = np.array([r["group"] for r in rows])
    logits = np.zeros((len(rows), len(LABELS)))
    for tr, te in GroupKFold(n_splits=min(n_splits, len(set(groups)))).split(rows, y, groups):
        m = HybridTypeClassifier(ml_params=params, ia_weight=ia_weight)
        m.fit([rows[i] for i in tr], y[tr], [rows[i]["source"] for i in tr])
        z = m.ml_.decision_function([rows[i] for i in te])
        cls = list(m.ml_.classes_)
        for j, lab in enumerate(LABELS):           # une classe absente d'un pli : score très bas
            logits[te, j] = z[:, cls.index(lab)] if lab in cls else -1e3
    return logits


def _grid(quick: bool):
    """Étape A : représentation (n-grammes, poids des blocs TF-IDF) ; étape B : régularisation, poids des
    classes, poids des lignes IA. Le poids 0 d'un bloc revient à ne pas l'utiliser."""
    a = [dict(w_char=0.0, word_ngram=wn, word_min_df=md) for wn in ((1, 1), (1, 2)) for md in (1, 2)]
    a += [dict(w_char=wc, word_ngram=wn, word_min_df=md, char_ngram=cn) for wc in (0.25, 0.5, 1.0)
          for wn in ((1, 1), (1, 2)) for md in (1, 2) for cn in ((2, 4), (3, 5))]
    b = [dict(C=C, class_weight=cw, ia_weight=w) for C in (0.1, 0.3, 1.0, 3.0, 10.0)
         for cw in (None, "balanced") for w in (0.0, 0.5, 1.0)]
    if quick:
        a = [dict(w_char=wc, word_ngram=(1, 2), word_min_df=2) for wc in (0.0, 0.5, 1.0)]
        b = [dict(C=C, class_weight="balanced", ia_weight=w) for C in (0.3, 1.0, 3.0) for w in (0.0, 1.0)]
    return a, b


def _simplicity(c: dict) -> tuple:
    return (c.get("ia_weight", 1.0), c.get("w_char", 1.0), tuple(c.get("word_ngram", (1, 2)))[1],
            tuple(c.get("char_ngram", (3, 5)))[1], -c.get("word_min_df", 2), c.get("C", 1.0),
            c.get("class_weight") is not None)


def select_ml(rows, n_inner, quick, log=None):
    """Réglages du ML par validation interne (F1 macro sur les lignes humaines). Étape A : C, poids des
    classes, poids des lignes IA ; étape B : n-grammes, à partir du meilleur réglage A."""
    hum = _human(rows)
    y = np.array([r["y"] for r in rows])
    grid_a, grid_b = _grid(quick)

    def score(cfg):
        params = {**DEFAULT_ML, **{k: v for k, v in cfg.items() if k != "ia_weight"}}
        pred = np.array(LABELS)[_oof_ml(rows, params, cfg.get("ia_weight", 1.0), n_inner).argmax(1)]
        return _f1(y[hum], pred[hum])

    def pick(scored):
        top = max(f for _, f in scored)
        return sorted([cf for cf in scored if top - cf[1] <= TIE], key=lambda cf: _simplicity(cf[0]))[0]

    scored_a = [(cfg, score(cfg)) for cfg in grid_a]
    cfg_a, f_a = pick(scored_a)
    scored_b = [(cfg_a, f_a)] + [({**cfg_a, **extra}, score({**cfg_a, **extra})) for extra in grid_b]
    best_cfg, best_f = pick(scored_b)
    best_cfg = {"ia_weight": 1.0, **best_cfg}
    # étape C (ML du système hybride seulement) : la sortie des règles comme indices supplémentaires,
    # gardée seulement si elle gagne en validation (à moins de 0,01 : sans, plus simple)
    cs = (0.3, 1.0, 3.0) if quick else (0.1, 0.3, 1.0, 3.0, 10.0)
    scored_c = [({**best_cfg, "rule_feats": True, "C": C}, score({**best_cfg, "rule_feats": True, "C": C}))
                for C in cs]
    top_c = max(f for _, f in scored_c)
    hyb_cfg, hyb_f = (sorted([cf for cf in scored_c if top_c - cf[1] <= TIE], key=lambda cf: _simplicity(cf[0]))[0]
                      if top_c > best_f + TIE else (best_cfg, best_f))
    to_params = lambda c: {**DEFAULT_ML, **{k: v for k, v in c.items() if k != "ia_weight"}}  # noqa: E731
    if log is not None:
        log.append({"lr": best_cfg, "f1_lr": round(best_f, 4), "hybride_ml": hyb_cfg, "f1_hybride_ml": round(hyb_f, 4)})
    return (to_params(best_cfg), best_cfg["ia_weight"], best_f), (to_params(hyb_cfg), hyb_cfg["ia_weight"], hyb_f)


PI_GRID = (0.6, 0.7, 0.8, 0.9, 1.01)          # 1,01 = aucune règle « forte »
TAU_ML_GRID = (0.0, 0.4, 0.5, 0.6, 0.7, 0.8)
TAU_OV_GRID = (0.7, 0.8, 0.9, 1.01)            # 1,01 = le ML ne contredit jamais une règle forte


def select_thresholds(rows, logits, temperature, prec):
    """Seuils du moteur hybride sur des prédictions HORS PLI (validation)."""
    hum = _human(rows)
    y = np.array([r["y"] for r in rows])
    proba = softmax(logits, temperature)
    ml_lab = np.array(LABELS)[proba.argmax(1)]
    conf = proba.max(1)
    rules = [rule_decision(r, v2=True) for r in rows]
    res = []
    for pi, t1, t2 in itertools.product(PI_GRID, TAU_ML_GRID, TAU_OV_GRID):
        strong = {k for k, (p, n) in prec.items() if p >= pi and n >= 5 and k != "T7_default"}
        ds = [decide(rd, ml_lab[i], conf[i], strong, t1, t2) for i, rd in enumerate(rules)]
        lab = np.array([d["label"] for d in ds])
        cov = 1 - np.mean([d["abstained"] for d in np.array(ds)[hum]])
        res.append((_f1(y[hum], lab[hum]), cov, pi, t1, t2, strong))
    top = max(r[0] for r in res)
    best = sorted([r for r in res if top - r[0] <= TIE], key=lambda r: (-r[1], -r[2], r[3], -r[4]))[0]
    return {"f1_validation": best[0], "coverage_validation": best[1], "strong_precision": best[2],
            "tau_ml": best[3], "tau_override": best[4], "strong_rules": sorted(best[5])}


def fit_full(rows, n_inner=4, quick=False, log=None):
    """Toute la procédure de réglage sur `rows` -> (hybride entraîné, régression logistique seule, détail)."""
    (p_lr, ia_lr, f_lr), (params, ia_w, f_ml) = select_ml(rows, n_inner, quick, log)
    lr = HybridTypeClassifier(ml_params=p_lr, ia_weight=ia_lr).fit(rows, [r["y"] for r in rows],
                                                                   [r["source"] for r in rows])
    logits = _oof_ml(rows, params, ia_w, n_inner)
    hum = _human(rows)
    y = [r["y"] for r in rows]
    temp = fit_temperature(logits[hum], [v for v, h in zip(y, hum) if h], LABELS)
    prec = rule_precisions([r for r, h in zip(rows, hum) if h], [v for v, h in zip(y, hum) if h])
    th = select_thresholds(rows, logits, temp, prec)
    model = HybridTypeClassifier(ml_params=params, ia_weight=ia_w, temperature=temp,
                                 strong_rules=tuple(th["strong_rules"]), tau_ml=th["tau_ml"],
                                 tau_override=th["tau_override"]).fit(rows, y, [r["source"] for r in rows])
    js = lambda d: {k: (list(v) if isinstance(v, tuple) else v) for k, v in d.items()}  # noqa: E731
    detail = {"lr_params": js(p_lr), "lr_ia_weight": ia_lr, "f1_validation_lr": f_lr,
              "ml_params": js(params), "ia_weight": ia_w, "f1_validation_ml": f_ml, "temperature": temp,
              "ece_brut": ece(softmax(logits[hum], 1.0), [v for v, h in zip(y, hum) if h]),
              "ece_calibre": ece(softmax(logits[hum], temp), [v for v, h in zip(y, hum) if h]),
              "rule_precision": {k: [round(p, 3), n] for k, (p, n) in sorted(prec.items())}, **th}
    return model, lr, detail


def ece(proba, y, bins=10) -> float:
    """Erreur de calibration attendue (confiance max contre exactitude, 10 tranches)."""
    proba = np.asarray(proba)
    conf, pred = proba.max(1), np.array(LABELS)[proba.argmax(1)]
    ok = pred == np.asarray(y)
    e = 0.0
    for lo in np.linspace(0, 1, bins, endpoint=False):
        m = (conf > lo) & (conf <= lo + 1 / bins)
        if m.any():
            e += m.mean() * abs(ok[m].mean() - conf[m].mean())
    return round(float(e), 4)


def evaluate(y, pred, abstained=None) -> dict:
    m = compute_metrics(list(y), list(pred), LABELS)
    if abstained is not None:
        ab = np.asarray(abstained, dtype=bool)
        m["coverage"] = float(1 - ab.mean())
        cov = ~ab
        m["selective_risk"] = float(np.mean(np.asarray(pred)[cov] != np.asarray(y)[cov])) if cov.any() else float("nan")
        m["n_abstained"] = int(ab.sum())
    return m


def rules_predict(rows, v2):
    return np.array([rule_decision(r, v2=v2)["coarse"] for r in rows])


def main() -> None:
    ap = argparse.ArgumentParser(description="Classificateur hybride du type de connaissance.")
    ap.add_argument("--quick", action="store_true", help="grille réduite (essai)")
    ap.add_argument("--outer", type=int, default=5)
    ap.add_argument("--inner", type=int, default=4)
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--skip-test", action="store_true", help="ne pas ouvrir le test humain v7")
    ap.add_argument("--test-file", default=None, help="autre fichier de test (vérification du code seulement)")
    a = ap.parse_args()
    t0 = time.time()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    rows, info = load_train()
    y = np.array([r["y"] for r in rows])
    groups = np.array([r["group"] for r in rows])
    hum = _human(rows)
    print(f"[hybride] {info}")

    # ── 1. Validation croisée imbriquée par document ───────────────────────────────────────
    preds = {k: np.empty(len(rows), dtype=object) for k in ("regles_v1", "regles_v2", "regression_logistique",
                                                             "hybride")}
    abst = np.zeros(len(rows), dtype=bool)
    src = np.empty(len(rows), dtype=object)
    folds, choices = [], []
    for k, (tr, te) in enumerate(GroupKFold(n_splits=a.outer).split(rows, y, groups)):
        tr_rows, te_rows = [rows[i] for i in tr], [rows[i] for i in te]
        model, lr, detail = fit_full(tr_rows, a.inner, a.quick)
        ex = model.explain(te_rows)
        classes, proba = lr.ml_scores(te_rows)
        preds["regression_logistique"][te] = np.array(classes)[proba.argmax(1)]
        preds["hybride"][te] = [d["label"] for d in ex]
        abst[te] = [d["abstained"] for d in ex]
        src[te] = [d["source"] for d in ex]
        preds["regles_v1"][te] = rules_predict(te_rows, False)
        preds["regles_v2"][te] = rules_predict(te_rows, True)
        f = {n: _f1(y[te][hum[te]], p[te][hum[te]]) for n, p in preds.items()}
        folds.append(f)
        choices.append({"pli": k + 1, "documents_test": sorted(set(groups[te])), **detail})
        print(f"  pli {k + 1} : " + " · ".join(f"{n} {v:.3f}" for n, v in f.items()))
    cv = {n: evaluate(y[hum], p[hum], abst[hum] if n == "hybride" else None) for n, p in preds.items()}
    for n in cv:
        vals = [f[n] for f in folds]
        cv[n]["f1_plis_moyenne"], cv[n]["f1_plis_ecart_type"] = float(np.mean(vals)), float(np.std(vals))
    cv["hybride"]["part_ml"] = float(np.mean(src[hum] == "MACHINE_LEARNING"))

    # ── 2. Modèle final (toutes les données d'entraînement) ────────────────────────────────
    final, final_lr, final_detail = fit_full(rows, a.inner, a.quick)
    import joblib
    joblib.dump(final, out / "model.joblib")
    joblib.dump(final_lr, out / "model_regression_logistique.joblib")

    # ── 3. Test humain v7 : une seule fois ────────────────────────────────────────────────
    test = {}
    if not a.skip_test:
        te_rows = load_test(Path(a.test_file)) if a.test_file else load_test()
        yt = np.array([r["y"] for r in te_rows])
        ex = final.explain(te_rows)
        classes, proba = final_lr.ml_scores(te_rows)
        imp = np.array([r.get("importance") == "IMPORTANT" for r in te_rows])
        tp = {"regles_v1": rules_predict(te_rows, False), "regles_v2": rules_predict(te_rows, True),
              "regression_logistique": np.array(classes)[proba.argmax(1)],
              "hybride": np.array([d["label"] for d in ex])}
        ab = np.array([d["abstained"] for d in ex])
        for subset, mask in (("toutes", np.ones(len(te_rows), bool)), ("importantes", imp)):
            test[subset] = {n: evaluate(yt[mask], p[mask], ab[mask] if n == "hybride" else None)
                            for n, p in tp.items()}
        test["sources_hybride"] = {s: int(sum(d["source"] == s for d in ex)) for s in ("RULES", "MACHINE_LEARNING")}
        test["a_verifier"] = int(sum(d["needs_review"] for d in ex))
        test["erreurs_hybride"] = [{"texte": r["text"][:160], "vrai": r["y"], "predit": d["label"],
                                    "source": d["source"], "regle": d["rule_id"], "confiance_ml": d["ml_confidence"]}
                                   for r, d in zip(te_rows, ex) if d["label"] != r["y"]]

    meta = {"task": "knowledge_type_hybrid", "labels": LABELS, "created": datetime.now().isoformat(timespec="seconds"),
            "python": platform.python_version(), "sklearn": sklearn.__version__, "quick": a.quick,
            "data": {"train": str(TRAIN_FILE.name), "test": str(Path(a.test_file).name if a.test_file else TEST_FILE.name),
                     **info},
            "cv_imbrique": cv, "choix_par_pli": choices, "modele_final": final_detail, "test_humain_v7": test,
            "duree_s": round(time.time() - t0)}
    (out / "metadata.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    (out / "report.md").write_text(report(meta), encoding="utf-8")
    print(f"[hybride] terminé en {meta['duree_s']} s -> {out / 'report.md'}")


def _row(name, m, hyb=False):
    extra = f" | {m['coverage'] * 100:.1f} % | {m['selective_risk']:.3f}" if hyb else " | — | —"
    return (f"| {name} | {m['macro_f1']:.3f} | {m['accuracy'] * 100:.1f} % | {m['kappa']:.3f}" + extra + " | "
            + " | ".join(f"{m['per_class'][c]['f1'] * 100:.0f} %" for c in LABELS) + " |")


def report(meta: dict) -> str:
    names = {"regles_v1": "Règles v1", "regles_v2": "Règles v2 (déployées)", "regression_logistique":
             "Régression logistique seule", "hybride": "Hybride"}
    head = ("| Approche | F1 macro | Accuracy | κ | Couverture | Risque sélectif | " +
            " | ".join(f"F1 {c}" for c in LABELS) + " |\n|---" * 1 + "|---" * (5 + len(LABELS)) + "|")
    d, fd = meta["data"], meta["modele_final"]
    L = ["# Classificateur hybride du type de connaissance — rapport", "",
         f"Généré le {meta['created']} · scikit-learn {meta['sklearn']} · durée {meta['duree_s']} s"
         + (" · **grille réduite (essai)**" if meta["quick"] else ""), "",
         "## Données", "",
         f"- Entraînement : {d['kept']} phrases typées, {d['documents']} documents ({d['human']} types humains, "
         f"{d['ai']} types IA). Exclues : {d['excluded_test_docs']} phrases des documents du test humain v7, "
         f"{d['excluded_old_gold']} phrases de l'ancien test humain.",
         "- Scores calculés sur les **lignes humaines** seulement ; les lignes IA ne servent qu'à apprendre (poids choisi par la validation).",
         "- Test final : test humain v7 (3 cours jamais vus), ouvert une seule fois, après tous les réglages.", "",
         "## 1. Validation croisée imbriquée par document (5 plis externes, lignes humaines)", "", head]
    for k, m in meta["cv_imbrique"].items():
        L.append(_row(names[k], m, k == "hybride"))
    L += ["", "F1 macro par pli (moyenne ± écart-type) : " + " · ".join(
        f"{names[k]} {m['f1_plis_moyenne']:.3f} ± {m['f1_plis_ecart_type']:.3f}" for k, m in meta["cv_imbrique"].items()),
          f"Part des décisions du ML dans l'hybride : {meta['cv_imbrique']['hybride']['part_ml'] * 100:.0f} %.", "",
          "Hybride (validation croisée) :", "", md_per_class(meta["cv_imbrique"]["hybride"]), "",
          md_confusion(meta["cv_imbrique"]["hybride"]), ""]
    t = meta.get("test_humain_v7") or {}
    if t:
        for subset in ("toutes", "importantes"):
            n = next(iter(t[subset].values()))["n"]
            L += [f"## 2. Test humain v7 — phrases {subset} (n = {n})", "", head]
            for k, m in t[subset].items():
                L.append(_row(names[k], m, k == "hybride"))
            L += [""]
        L += ["Hybride, test humain (toutes) :", "", md_per_class(t["toutes"]["hybride"]), "",
              md_confusion(t["toutes"]["hybride"]), "",
              "Régression logistique seule, test humain (toutes) :", "", md_confusion(t["toutes"]["regression_logistique"]), "",
              "Règles v2, test humain (toutes) :", "", md_confusion(t["toutes"]["regles_v2"]), "",
              f"Sources des décisions : {t['sources_hybride']} ; à vérifier : {t['a_verifier']}.", ""]
    L += ["## 3. Réglages du modèle final (choisis sur la validation)", "",
          f"- Régression logistique seule : {fd['lr_params']} ; poids des lignes IA : {fd['lr_ia_weight']} "
          f"(F1 validation {fd['f1_validation_lr']:.3f})",
          f"- ML du système hybride : {fd['ml_params']} ; poids des lignes IA : {fd['ia_weight']} "
          f"(F1 validation {fd['f1_validation_ml']:.3f})",
          f"- Température de calibration : {fd['temperature']:.2f} (ECE {fd['ece_brut']:.3f} -> {fd['ece_calibre']:.3f}, hors pli)",
          f"- Règles fortes (précision ≥ {fd['strong_precision']}) : {', '.join(fd['strong_rules']) or 'aucune'}",
          f"- Seuil ML (règle faible) : {fd['tau_ml']} ; seuil pour contredire une règle forte : {fd['tau_override']}",
          f"- Précision de chaque test des règles (lignes humaines d'entraînement) : {fd['rule_precision']}", ""]
    return "\n".join(L)


if __name__ == "__main__":
    main()
