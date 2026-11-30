# -*- coding: utf-8 -*-
"""Étape C/D — construit la base de connaissances de chaque cours et mesure son état (outil d'audit).

Pour chaque cours analysé (dernière analyse de chaque fichier) :
  - data/processed/<course_id>_knowledge.json : TOUTES les unités (UNKNOWN compris), texte original,
    provenance, chemin de titres, identifiants de traçabilité — pour la relecture uniquement ;
  - data/quiz_eval/knowledge_report.json / .md : couverture, UNKNOWN, traçabilité, erreurs, temps,
    et comparaison avec les étiquettes HUMAINES du type de connaissance :
      * cours d'entraînement : lignes annotées par un humain dans annotation_v4_types.csv (jamais les
        pré-annotations IA) ;
      * cours de test (type_test_v7.csv) : mesure finale, sans aucun réglage d'après elle.
Rien n'est branché sur le quiz ; les cours ne sont jamais modifiés.

    .venv\\Scripts\\python -m scripts.build_knowledge
"""
from __future__ import annotations

import csv
import json
import re
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUT = ROOT / "data" / "processed"
REPORT = ROOT / "data" / "quiz_eval"
CLASSIFIED = REPORT / "classified"
TO4 = {"DEFINITION": "DEFINITION", "PROCEDURE": "PROCESS", "PROPERTY": "EVALUATION", "ADVANTAGE": "EVALUATION",
       "DISADVANTAGE": "EVALUATION", "COMPARISON": "FACT", "EXAMPLE": "FACT", "NUMERIC": "FACT", "FACT": "FACT"}
HUMAN4 = {"DEFINITION": "DEFINITION", "FACT": "FACT", "PROCESS": "PROCESS", "ADVANTAGE": "EVALUATION",
          "DISADVANTAGE": "EVALUATION", "COMPARISON": "FACT", "APPLICATION": "FACT"}
LABELS = ["DEFINITION", "FACT", "PROCESS", "EVALUATION"]


def _key(text: str) -> str:
    from app.quiz.distractor_generator import norm
    return " ".join(norm(re.sub(r"^\s*(?:[-•▪o*]|\d{1,2}[.)/])\s*", "", text or "")).split())


def _latest() -> dict[str, dict]:
    """Les mêmes cours que l'évaluation du quiz (dernière analyse de chaque fichier, hors documents
    administratifs), pour que les chiffres soient comparables."""
    from app.quiz.evaluate_quiz import _latest_analyses
    by: dict[str, dict] = {}
    for name, path in _latest_analyses().items():
        d = json.loads(Path(path).read_text(encoding="utf-8"))
        d["course_id"] = d.get("course_id") or Path(path).stem
        by[name] = d
    return by


def _classified() -> dict[str, dict]:
    out = {}
    for p in CLASSIFIED.glob("*.json"):
        c = json.loads(p.read_text(encoding="utf-8"))
        out[c["name"]] = c["classified"]
    return out


def _compare(kbs: dict, rows: list[dict]) -> dict:
    """Unités vs étiquettes humaines (4 classes). UNKNOWN = abstention."""
    index = {}
    for name, kb in kbs.items():
        for u in kb.units:
            index.setdefault((name, _key(u.text)), u)
    pairs, unmatched = [], 0
    for r in rows:
        u = index.get((r["source_file"], _key(r["text"])))
        if u is None:
            unmatched += 1
            continue
        pairs.append((HUMAN4[r["knowledge_type"]], TO4.get(u.kind)))
    decided = [(g, p) for g, p in pairs if p]
    per = {}
    for c in LABELS:
        tp = sum(g == c and p == c for g, p in decided)
        fp = sum(g != c and p == c for g, p in decided)
        fn = sum(g == c and p != c for g, p in decided)
        per[c] = {"precision": round(tp / (tp + fp), 2) if tp + fp else None,
                  "rappel": round(tp / (tp + fn), 2) if tp + fn else None, "n_humain": sum(g == c for g, _ in pairs)}
    return {"lignes_humaines": len(rows), "retrouvees": len(pairs), "non_retrouvees": unmatched,
            "unknown": len(pairs) - len(decided),
            "exactitude_hors_unknown": round(sum(g == p for g, p in decided) / len(decided), 3) if decided else None,
            "par_classe": per}


def main() -> None:
    from app.quiz.knowledge import build_knowledge
    analyses, classified = _latest(), _classified()
    OUT.mkdir(parents=True, exist_ok=True)
    kbs, courses, errors = {}, [], []
    t_all = time.perf_counter()
    for name, d in sorted(analyses.items()):
        try:
            kb = build_knowledge(d, classified.get(name))
        except Exception as exc:  # noqa: BLE001 — une erreur est un résultat de l'audit, pas un arrêt
            errors.append({"cours": name, "erreur": f"{type(exc).__name__}: {exc}"})
            continue
        kbs[name] = kb
        (OUT / f"{kb.course_id}_knowledge.json").write_text(json.dumps(kb.to_dict(), ensure_ascii=False, indent=1),
                                                             encoding="utf-8")
        s = kb.stats
        empty = sum(1 for u in kb.units if not u.text.strip())
        no_trace = sum(1 for u in kb.units if u.source.page is None and not u.source.section_path)
        short_items = sum(1 for u in kb.units if u.source.block_type == "list"
                          and (len(u.text.split()) < 4 or len(u.text) < 25))
        courses.append({"cours": name, "moteur": kb.engine, "raison": kb.engine_reason, **s,
                        "elements_liste_courts": short_items, "unites_vides": empty, "sans_page_ni_section": no_trace})
    total = time.perf_counter() - t_all

    human = []
    with (ROOT / "data" / "datasets" / "annotation_v4_types.csv").open(encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            # étiquette de type posée par un HUMAIN seulement (relecture v4, rounds v6 / v7) ; jamais l'IA
            who = r.get("annotator") or ""
            human_type = ("type:human" in who) or (who.startswith("human") and "type:ai" not in who)
            if human_type and r.get("knowledge_type") in HUMAN4:
                human.append(r)
    with (ROOT / "data" / "datasets" / "type_test_v7.csv").open(encoding="utf-8-sig") as f:
        test = [r for r in csv.DictReader(f) if r.get("knowledge_type") in HUMAN4]

    sum_ = Counter()
    for c in courses:
        for k in ("unites", "unknown", "blocs_texte", "blocs_couverts", "elements_liste_courts", "unites_vides",
                  "sans_page_ni_section"):
            sum_[k] += c[k]
    n = sum_["unites"] or 1
    weights = lambda k: sum(c[k] * c["unites"] for c in courses) / n  # noqa: E731
    report = {
        "cours": len(courses), "erreurs": errors, "secondes_total": round(total, 2),
        "secondes_max_par_cours": max((c["secondes"] for c in courses), default=0),
        "moteurs": dict(Counter(c["moteur"] for c in courses)),
        "unites": sum_["unites"], "unknown": sum_["unknown"], "part_unknown": round(sum_["unknown"] / n, 3),
        "par_categorie": dict(sum((Counter(c["par_categorie"]) for c in courses), Counter()).most_common()),
        "unknown_raisons": dict(sum((Counter(c["unknown_raisons"]) for c in courses), Counter()).most_common()),
        "couverture_blocs": round(sum_["blocs_couverts"] / max(sum_["blocs_texte"], 1), 3),
        "elements_liste_courts_representes": sum_["elements_liste_courts"],
        "trace_page": round(weights("trace_page"), 3), "trace_section": round(weights("trace_section"), 3),
        "trace_texte_exact": round(weights("trace_texte_exact"), 3),
        "trace_phrase_classee": round(weights("trace_phrase_classee"), 3),
        "unites_vides": sum_["unites_vides"], "sans_page_ni_section": sum_["sans_page_ni_section"],
        "comparaison_humaine_entrainement": _compare(kbs, human),
        "comparaison_humaine_TEST": _compare(kbs, test),
        "par_cours": courses,
    }
    REPORT.mkdir(parents=True, exist_ok=True)
    (REPORT / "knowledge_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    keys = ("cours", "erreurs", "secondes_total", "secondes_max_par_cours", "moteurs", "unites", "unknown",
            "part_unknown", "par_categorie", "couverture_blocs", "elements_liste_courts_representes", "trace_page",
            "trace_section", "trace_texte_exact", "trace_phrase_classee", "unites_vides", "sans_page_ni_section",
            "comparaison_humaine_entrainement", "comparaison_humaine_TEST")
    # échantillon fixe de 50 unités tirées au hasard, à RELIRE par un humain (erreurs d'extraction)
    import random
    pool = [(name, u) for name, kb in sorted(kbs.items()) for u in kb.units]
    sample = random.Random(2026).sample(pool, min(50, len(pool)))
    lines = ["# 50 unités tirées au hasard — à relire", "",
             "Pour chaque unité : la catégorie est-elle juste ? le texte et la provenance sont-ils corrects ?", "",
             "| # | cours | page | partie | catégorie | signal | texte | juste ? |", "|---|---|---|---|---|---|---|---|"]
    for i, (name, u) in enumerate(sample, 1):
        cell = lambda t: str(t or "").replace("|", "/").replace("\n", " ")[:160]  # noqa: E731
        lines.append(f"| {i} | {cell(name)[:30]} | {u.source.page} | {cell(' > '.join(u.source.section_path))[-50:]} "
                     f"| {u.kind} | {cell(u.signal)} | {cell(u.text)} | |")
    (REPORT / "knowledge_sample50.md").write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps({k: report[k] for k in keys}, ensure_ascii=False, indent=1))
    print("Rapport :", REPORT / "knowledge_report.json", "| relecture :", OUT / "<course_id>_knowledge.json")


if __name__ == "__main__":
    main()
