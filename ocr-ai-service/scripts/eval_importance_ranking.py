# -*- coding: utf-8 -*-
"""Étape 0 — mesure du CLASSEMENT des phrases par le modèle d'importance actuel (aucun réentraînement,
aucune modification du modèle ni des données).

A. Test fixe du round 6 (data/datasets/test_cours_v6.csv : 203 phrases de 3 cours jamais vus, étiquettes
   HUMAINES) — nécessite le modèle (models/importance/model.joblib), donc le .venv du PC :
     par cours : Precision@5/8/10, Rappel@8, NDCG@8, précision moyenne (AP) ; moyenne sur les cours ;
     ensemble des candidates du service (IMPORTANT prédit ∪ top max(TOP_MIN, 10 %) éligibles, comme
     predictor.classify) : précision et rappel ; référence « hasard » = part d'IMPORTANT du cours.
B. Les 31 cours du quiz (data/quiz_eval/classified, scores déjà calculés par le prédicteur ; sans
   étiquettes) : concentration des candidates par partie, part des candidates dans des parties
   d'exemples, par cours.

    .venv\\Scripts\\python -m scripts.eval_importance_ranking          # A + B
    .venv\\Scripts\\python -m scripts.eval_importance_ranking --no-model   # B seulement
Résultats : data/quiz_eval/eval_importance_ranking.json et .md
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
EVAL = ROOT / "data" / "quiz_eval"
TEST = ROOT / "data" / "datasets" / "test_cours_v6.csv"
MODEL = ROOT / "models" / "importance" / "model.joblib"
EXAMPLE_SECTION = re.compile(r"(?i)\b(?:exemples?|examples?|e\.g\.|cas d['’]usage|use cases?|illustrations?|"
                             r"autres exemples|other examples|application)\b")


# ── métriques de classement (étiquettes binaires) ─────────────────────────────────────────────
def precision_at(labels: list[int], k: int) -> float | None:
    if not labels:
        return None
    top = labels[:k]
    return sum(top) / len(top)


def recall_at(labels: list[int], k: int) -> float | None:
    pos = sum(labels)
    return sum(labels[:k]) / pos if pos else None


def ndcg_at(labels: list[int], k: int) -> float | None:
    dcg = sum(l / math.log2(i + 2) for i, l in enumerate(labels[:k]))
    ideal = sum(l / math.log2(i + 2) for i, l in enumerate(sorted(labels, reverse=True)[:k]))
    return dcg / ideal if ideal else None


def average_precision(labels: list[int]) -> float | None:
    hits, s = 0, 0.0
    for i, l in enumerate(labels, 1):
        if l:
            hits += 1
            s += hits / i
    return s / hits if hits else None


def ranking_metrics(scored: list[tuple[float, int]]) -> dict:
    """`scored` : (score du modèle, 1 si IMPORTANT humain) ; classement par score décroissant, ex aequo stables."""
    labels = [l for _s, l in sorted(scored, key=lambda x: -x[0])]
    r = lambda x: None if x is None else round(x, 3)  # noqa: E731
    return {"n": len(labels), "important": sum(labels), "hasard": r(sum(labels) / len(labels)) if labels else None,
            "p@5": r(precision_at(labels, 5)), "p@8": r(precision_at(labels, 8)), "p@10": r(precision_at(labels, 10)),
            "r@8": r(recall_at(labels, 8)), "ndcg@8": r(ndcg_at(labels, 8)), "ap": r(average_precision(labels))}


def _mean(xs):
    xs = [x for x in xs if x is not None]
    return round(sum(xs) / len(xs), 3) if xs else None


# ── A. test fixe (modèle) ────────────────────────────────────────────────────────────────────
def part_a() -> dict:
    import joblib
    from app.ml.predictor import _META_SECTION, _META_SENTENCE, TOP_MIN, TOP_SHARE
    from app.nlp.dataset_schema import read_dataset
    model = joblib.load(MODEL)
    rows = [r for r in read_dataset(TEST) if r.get("importance") in ("IMPORTANT", "NON_IMPORTANT")]
    k = list(model.classes_).index("IMPORTANT")
    proba = model.predict_proba(rows)
    pred = model.predict(rows)
    by_course = defaultdict(list)
    for r, p, y in zip(rows, proba, pred):
        by_course[r["source_file"]].append((r, float(p[k]), str(y)))
    per, cand_tot = {}, Counter()
    for course, items in sorted(by_course.items()):
        m = ranking_metrics([(s, int(r["importance"] == "IMPORTANT")) for r, s, _ in items])
        # candidates du service (predictor.classify) : IMPORTANT prédit hors méta ∪ top-k éligibles
        meta = [bool(_META_SECTION.search(r.get("section_title") or "") or _META_SENTENCE.match(r.get("text") or ""))
                for r, _s, _y in items]
        imp = {i for i, (r, _s, y) in enumerate(items) if y == "IMPORTANT" and not meta[i]}
        elig = [i for i, (r, _s, _y) in enumerate(items)
                if not meta[i] and str(r.get("is_title")) not in ("1", "True", "true")
                and "title" not in (r.get("block_type") or "") and not (r.get("text") or "").rstrip().endswith("?")
                and len((r.get("text") or "").split()) >= 5]
        top = sorted(elig, key=lambda i: -items[i][1])[:max(TOP_MIN, round(TOP_SHARE * len(items)))]
        cand = imp | set(top)
        tp = sum(items[i][0]["importance"] == "IMPORTANT" for i in cand)
        pos = sum(r["importance"] == "IMPORTANT" for r, _s, _y in items)
        m["candidates"] = len(cand)
        m["candidates_precision"] = round(tp / len(cand), 3) if cand else None
        m["candidates_rappel"] = round(tp / pos, 3) if pos else None
        top8 = sorted(range(len(items)), key=lambda i: -items[i][1])[:8]
        m["top8_parties_exemples"] = sum(bool(EXAMPLE_SECTION.search(items[i][0].get("section_title") or "")) for i in top8)
        m["top8_parties_distinctes"] = len({items[i][0].get("section_title") for i in top8})
        per[course] = m
        cand_tot.update(tp=tp, cand=len(cand), pos=pos)
    keys = ("p@5", "p@8", "p@10", "r@8", "ndcg@8", "ap", "hasard")
    return {"phrases": len(rows), "par_cours": per, "moyenne_cours": {k: _mean([m[k] for m in per.values()]) for k in keys},
            "candidates_global": {"precision": round(cand_tot["tp"] / cand_tot["cand"], 3) if cand_tot["cand"] else None,
                                  "rappel": round(cand_tot["tp"] / cand_tot["pos"], 3) if cand_tot["pos"] else None,
                                  "n": cand_tot["cand"]},
            "note": "3 cours seulement : pas d'intervalle de confiance fiable ; à lire cours par cours."}


# ── B. 31 cours (scores du prédicteur déjà enregistrés) ─────────────────────────────────────
def part_b() -> dict:
    out = {}
    for p in sorted((EVAL / "classified").glob("*.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        sents = d["classified"].get("sentences", [])
        cand = [s for s in sents if s.get("quiz_candidate") or s.get("importance") == "IMPORTANT"]
        if not cand:
            out[d["name"]] = {"phrases": len(sents), "candidates": 0}
            continue
        by_sec = Counter(s.get("section_title") or "" for s in cand)
        out[d["name"]] = {"phrases": len(sents), "candidates": len(cand), "important": sum(s.get("importance") == "IMPORTANT" for s in cand),
                          "parties": len(by_sec), "part_max_une_partie": round(max(by_sec.values()) / len(cand), 3),
                          "candidates_parties_exemples": sum(bool(EXAMPLE_SECTION.search(s.get("section_title") or "")) for s in cand)}
    tot = [v for v in out.values() if v.get("candidates")]
    return {"par_cours": out,
            "global": {"cours": len(out), "candidates": sum(v["candidates"] for v in tot),
                       "dans_parties_exemples": sum(v["candidates_parties_exemples"] for v in tot),
                       "part_max_une_partie_moyenne": _mean([v["part_max_une_partie"] for v in tot])}}


def report_md(res: dict) -> str:
    L = ["# Classement des phrases importantes — mesure de référence (étape 0)", "",
         "Modèle actuel, inchangé. Aucune étiquette n'est produite par une IA dans la partie A (étiquettes humaines du round 6).", ""]
    a = res.get("A")
    if a:
        L += [f"## A. Test fixe du round 6 ({a['phrases']} phrases, 3 cours jamais vus)", "",
              "| Cours | n | IMPORTANT | hasard | P@5 | P@8 | P@10 | R@8 | NDCG@8 | AP | candidates (précision / rappel) | top 8 : parties d'exemples / parties distinctes |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for c, m in a["par_cours"].items():
            L.append(f"| {c} | {m['n']} | {m['important']} | {m['hasard']} | {m['p@5']} | {m['p@8']} | {m['p@10']} | {m['r@8']} | "
                     f"{m['ndcg@8']} | {m['ap']} | {m['candidates']} ({m['candidates_precision']} / {m['candidates_rappel']}) | "
                     f"{m['top8_parties_exemples']} / {m['top8_parties_distinctes']} |")
        mc = a["moyenne_cours"]
        L += [f"| **moyenne des cours** | | | {mc['hasard']} | {mc['p@5']} | {mc['p@8']} | {mc['p@10']} | {mc['r@8']} | "
              f"{mc['ndcg@8']} | {mc['ap']} | {a['candidates_global']['n']} ({a['candidates_global']['precision']} / "
              f"{a['candidates_global']['rappel']}) | |", "", a["note"], ""]
    b = res["B"]
    g = b["global"]
    L += ["## B. Les 31 cours du quiz (sans étiquettes)", "",
          f"{g['candidates']} phrases candidates ; {g['dans_parties_exemples']} dans des parties d'exemples ; "
          f"en moyenne, la partie la plus représentée d'un cours fournit {g['part_max_une_partie_moyenne']} de ses candidates.", "",
          "| Cours | phrases | candidates | IMPORTANT | parties | part max d'une partie | dans des parties d'exemples |",
          "|---|---|---|---|---|---|---|"]
    for c, v in b["par_cours"].items():
        L.append(f"| {c[:45]} | {v['phrases']} | {v['candidates']} | {v.get('important', 0)} | {v.get('parties', 0)} | "
                 f"{v.get('part_max_une_partie', '')} | {v.get('candidates_parties_exemples', 0)} |")
    return "\n".join(L) + "\n"


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="Mesure du classement d'importance (aucune modification).")
    ap.add_argument("--no-model", action="store_true", help="partie B seulement (sans charger le modèle)")
    a = ap.parse_args(argv)
    res = {"B": part_b()}
    if not a.no_model:
        res["A"] = part_a()
    (EVAL / "eval_importance_ranking.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    (EVAL / "eval_importance_ranking.md").write_text(report_md(res), encoding="utf-8")
    if "A" in res:
        print(json.dumps({"moyenne_cours": res["A"]["moyenne_cours"], "candidates": res["A"]["candidates_global"]},
                         ensure_ascii=False, indent=1))
    print(json.dumps(res["B"]["global"], ensure_ascii=False, indent=1))
    print("Rapport :", EVAL / "eval_importance_ranking.md")


if __name__ == "__main__":
    main()
