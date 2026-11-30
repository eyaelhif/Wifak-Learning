# -*- coding: utf-8 -*-
"""Quiz 1 : aperçu des quiz générés après l'ajout de « Vrai ou faux » et « Remettre dans l'ordre ».

Pour chaque cours analysé (dernière analyse de chaque fichier), refait EXACTEMENT le quiz de
l'étudiant (classification -> génération -> validation -> choix des 8 questions, sans la
reformulation Ollama) et écrit, à relire :
  - le nombre de questions par gabarit dans les quiz, comparé à l'évaluation round 2 ;
  - TOUTES les questions « Vrai ou faux » et « Remettre dans l'ordre » validées (même hors quiz) ;
  - le quiz de chaque cours.
Les cours ne sont jamais modifiés.

    .venv\\Scripts\\python -m scripts.apercu_quiz
Résultat : data/quiz_eval/apercu_quiz1.md
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
NEW = ("true_false", "order_steps")


def show(q: dict) -> list[str]:
    out = [f"- [{q['template']}, p.{q.get('page')}] {q['question'].replace(chr(10), ' ')}"]
    for i, o in enumerate(q["options"]):
        out.append(f"    - {'**✔**' if i == q['answer_index'] else '  '} {o}")
    if q["template"] in NEW:
        out.append(f"    - source : {q.get('explanation', '')[:300]}")
    return out


def main() -> None:
    import os
    os.chdir(ROOT)
    from app.ml.predictor import CoursePredictor
    from app.quiz import quality as qa
    from app.quiz.evaluate_quiz import _latest_analyses
    from app.quiz.question_generator import generate_questions
    from app.quiz.validator import validate_quiz
    from app.services.quiz_service import QuizGenerator

    predictor = CoursePredictor.load()
    before = Counter(it["template"] for it in json.loads(
        (ROOT / "data" / "quiz_eval" / "quiz_eval_items_r2.json").read_text(encoding="utf-8")))
    now, new_all, per_course = Counter(), [], []
    analyses = _latest_analyses()
    for n, (name, path) in enumerate(sorted(analyses.items())):
        print(f"\r{n + 1}/{len(analyses)} {name[:50]:50s}", end="", flush=True)
        d = json.loads(path.read_text(encoding="utf-8"))
        d["course_id"] = d.get("course_id") or path.stem
        try:
            classified = predictor.classify(d)
            generated = generate_questions(classified, d.get("structured_content"))
            sentences = classified.get("sentences", [])
            valid, _report = validate_quiz(generated, course_words=qa.course_word_counts(
                [x.get("text") or "" for x in sentences]), n_sentences=len(sentences))
            chosen = QuizGenerator._pick_spread(valid, 8)
        except Exception as exc:  # noqa: BLE001
            per_course.append((name, [], f"erreur : {exc}"))
            continue
        now.update(q["template"] for q in chosen)
        new_all += [(name, q) for q in valid if q["template"] in NEW]
        per_course.append((name, chosen, ""))
    print()
    md = ["# Quiz 1 : aperçu des quiz (Vrai ou faux, Remettre dans l'ordre)", "",
          f"{len(per_course)} cours. Évaluation round 2 : {sum(before.values())} questions sur 14 cours "
          "(les nombres ne sont pas directement comparables : plus de cours aujourd'hui).", "",
          "| gabarit | round 2 | maintenant |", "|---|---|---|"]
    for t in sorted(set(before) | set(now), key=lambda t: -now[t]):
        md.append(f"| {t} | {before[t]} | {now[t]} |")
    md += ["", f"## Toutes les questions nouvelles validées ({len(new_all)}), à relire", ""]
    for name, q in new_all:
        md.append(f"**{name}**")
        md += show(q)
    md += ["", "## Quiz de chaque cours", ""]
    for name, chosen, err in per_course:
        md.append(f"### {name} ({len(chosen)} questions) {err}")
        for q in chosen:
            md += show(q)
        md.append("")
    target = ROOT / "data" / "quiz_eval" / "apercu_quiz1.md"
    target.write_text("\n".join(md), encoding="utf-8")
    print("\n".join(md[4:6 + len(set(before) | set(now))]))
    print(f"Nouvelles questions validées : {len(new_all)} "
          f"(vrai/faux {sum(q['template'] == 'true_false' for _n, q in new_all)}, "
          f"ordre {sum(q['template'] == 'order_steps' for _n, q in new_all)})")
    print("Détail :", target)


if __name__ == "__main__":
    main()
