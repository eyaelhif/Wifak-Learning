# -*- coding: utf-8 -*-
"""Mauvaises réponses du quiz : avant / après l'ajout de la proximité de SENS (outil de dev).

1. Paires de termes de tes cours : similarité selon les vecteurs spaCy et selon le modèle
   d'embeddings d'Ollama (il faut qu'Ollama tourne et que le modèle soit installé :
   `ollama pull paraphrase-multilingual`).
2. Pour chaque cours analysé : les questions sont générées trois fois (réglage
   `quiz_distractors_semantic` = off, spacy, ollama) et on liste, à relire, les questions dont
   les mauvaises réponses changent. Les cours ne sont jamais modifiés.

    .venv\\Scripts\\python -m scripts.apercu_distracteurs
Résultat : data/quiz_eval/apercu_distracteurs.md
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
MODES = ("off", "spacy", "ollama")
PAIRS = [("Jenkins", "Travis-CI"), ("Jenkins", "Maven"), ("Jenkins", "intégration continue"),
         ("Docker", "Kubernetes"), ("Docker", "Maven"), ("conteneur", "machine virtuelle"),
         ("machine virtuelle", "VM"), ("SonarQube", "Kubernetes"), ("RNN", "LSTM"),
         ("clustering", "classification"), ("HDFS", "MapReduce"), ("Scrum", "Processus unifié")]
TERM_TEMPLATES = ("definition_term", "cloze_term", "statement_true", "association", "true_false")


def main() -> None:
    os.chdir(ROOT)
    import numpy as np
    from app.core.config import settings
    from app.ml.predictor import CoursePredictor
    from app.quiz.distractor_generator import CourseVocabulary
    from app.quiz.evaluate_quiz import _latest_analyses
    from app.quiz.question_generator import generate_questions

    old = settings.quiz_distractors_semantic
    md = ["# Mauvaises réponses : proximité de sens (avant / après)", "", "## 1. Paires de termes", "",
          "| terme | candidat | spaCy | Ollama |", "|---|---|---|---|"]
    sims = {}
    for mode in ("spacy", "ollama"):
        settings.quiz_distractors_semantic = mode
        v = CourseVocabulary([{"text": f"{a} et {b}", "language": "fr"} for a, b in PAIRS])
        v.terms = {x: x for a, b in PAIRS for x in (a, b)}   # tous les termes à vectoriser
        v._sem = None
        engine = None
        for a, b in PAIRS:
            s = v._semantic_sim(a, b)
            engine = v.semantic_engine
            sims[(mode, a, b)] = None if s is None else round(s, 2)
        md.insert(3, f"- moteur demandé « {mode} » -> utilisé : **{engine}**")
    for a, b in PAIRS:
        md.append(f"| {a} | {b} | {sims[('spacy', a, b)]} | {sims[('ollama', a, b)]} |")

    predictor = CoursePredictor.load()
    analyses = _latest_analyses()
    changed, total, blocks = {m: 0 for m in MODES[1:]}, 0, []
    for n, (name, path) in enumerate(sorted(analyses.items())):
        print(f"\r{n + 1}/{len(analyses)} {name[:50]:50s}", end="", flush=True)
        d = json.loads(path.read_text(encoding="utf-8"))
        d["course_id"] = d.get("course_id") or path.stem
        try:
            classified = predictor.classify(d)
            runs = {}
            for mode in MODES:
                settings.quiz_distractors_semantic = mode
                runs[mode] = {q["question_id"]: q for q in generate_questions(classified, d.get("structured_content"))
                              if q["template"].startswith(TERM_TEMPLATES)}
        except Exception as exc:  # noqa: BLE001
            blocks.append(f"- {name} : erreur {exc}")
            continue
        for qid, q in runs["off"].items():
            total += 1
            opts = {m: [o for o in runs[m][qid]["options"] if o != runs[m][qid]["answer"]] if qid in runs[m] else None
                    for m in MODES}
            diff = [m for m in MODES[1:] if opts[m] is not None and sorted(opts[m]) != sorted(opts["off"])]
            for m in diff:
                changed[m] += 1
            if diff:
                blocks.append(f"**{name}** p.{q.get('page')} [{q['template']}] {q['question'].replace(chr(10), ' ')[:180]}")
                blocks.append(f"  - bonne réponse : **{q['answer'][:120]}**")
                for m in MODES:
                    if opts[m] is not None:
                        blocks.append(f"  - {m:6s} : " + " · ".join(o[:80] for o in opts[m]))
    print()
    settings.quiz_distractors_semantic = old
    md += ["", "## 2. Questions dont les mauvaises réponses changent", "",
           f"{total} questions à réponse « terme » sur {len(analyses)} cours ; changées avec spaCy : "
           f"{changed['spacy']}, avec Ollama : {changed['ollama']}.", ""] + blocks
    target = ROOT / "data" / "quiz_eval" / "apercu_distracteurs.md"
    target.write_text("\n".join(md), encoding="utf-8")
    print("\n".join(md[:6 + len(PAIRS) + 2]))
    print(f"Questions changées : spaCy {changed['spacy']} · Ollama {changed['ollama']} (sur {total})")
    print("Détail :", target)


if __name__ == "__main__":
    main()
