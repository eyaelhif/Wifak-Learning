# -*- coding: utf-8 -*-
"""Orchestrateur : d'un texte de cours à un QCM complet (voie B).

Chaîne complète :
    texte du cours
      -> découpage en passages
      -> sélection des réponses candidates (select_answers)
      -> génération des questions (QGModel fine-tuné)
      -> génération des distracteurs (DistractorGenerator)
      -> validation (QuizValidator : answerability, distracteurs sains, dédup)
      -> assemblage du QCM (options mélangées) -> JSON

Par défaut tout tourne sur CPU (sûr sur un GPU de 4 Go). Passe --device cuda si
tu as assez de VRAM.

Usage :
    python build_quiz.py --model_dir models/qg-mt5small-court --course cours.txt \
        --out quiz.json --num_questions 10

    # sans validation ni distracteurs lourds (rapide, pour tester la génération) :
    python build_quiz.py --model_dir models/qg-mt5small-court --course cours.txt \
        --no_validate --no_distractors
"""
from __future__ import annotations

import argparse
import json
import random
import re
import time


def split_passages(text: str, min_chars: int = 120, max_chars: int = 800) -> list[str]:
    """Découpe le cours en passages (paragraphes), filtrés par longueur."""
    text = text.replace("\r\n", "\n")
    blocks = re.split(r"\n\s*\n", text)
    passages: list[str] = []
    for b in blocks:
        b = re.sub(r"\s+", " ", b).strip()
        if len(b) < min_chars:
            continue
        if len(b) <= max_chars:
            passages.append(b)
        else:
            # Paragraphe très long : on le coupe en phrases regroupées.
            sents = re.split(r"(?<=[.!?])\s+", b)
            cur = ""
            for s in sents:
                if len(cur) + len(s) + 1 > max_chars and len(cur) >= min_chars:
                    passages.append(cur.strip())
                    cur = s
                else:
                    cur = (cur + " " + s).strip()
            if len(cur) >= min_chars:
                passages.append(cur.strip())
    return passages


def build_pool(passages: list[str], select_answers, per_passage: int = 5) -> list[str]:
    """Réservoir de termes-clés du cours (pour les distracteurs)."""
    seen, pool = set(), []
    for p in passages:
        for t in select_answers(p, per_passage):
            k = t.lower().strip()
            if k and k not in seen:
                seen.add(k)
                pool.append(t.strip())
    return pool


def main() -> None:
    ap = argparse.ArgumentParser(description="Construit un QCM à partir d'un cours.")
    ap.add_argument("--engine", default="extractive",
                    choices=["extractive", "model", "both"],
                    help="Moteur de génération : 'extractive' (100%% local, ancré, défaut), "
                         "'model' (mt5 fine-tuné, voie B), ou 'both' (comparaison).")
    ap.add_argument("--model_dir", default="", help="Dossier du modèle QG (voie B) si --engine model/both.")
    ap.add_argument("--course", required=True, help="Fichier texte du cours (.txt).")
    ap.add_argument("--out", default="quiz.json", help="Fichier JSON de sortie.")
    ap.add_argument("--num_questions", type=int, default=10, help="Nombre de questions visé.")
    ap.add_argument("--per_passage", type=int, default=2, help="Réponses candidates par passage (voie B).")
    ap.add_argument("--per_sentence", type=int, default=1, help="Questions par phrase (extractif).")
    ap.add_argument("--min_chars", type=int, default=120, help="Longueur mini d'un passage.")
    ap.add_argument("--device", default="cpu", help="cpu (défaut, sûr sur 4 Go) ou cuda.")
    ap.add_argument("--num_beams", type=int, default=2)
    ap.add_argument("--no_distractors", action="store_true", help="Ne pas générer de distracteurs.")
    ap.add_argument("--no_validate", action="store_true", help="Ne pas valider (dédup, distracteurs).")
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    random.seed(args.seed)

    from qg_infer import select_answers

    with open(args.course, encoding="utf-8") as f:
        text = f.read()
    passages = split_passages(text, min_chars=args.min_chars)
    if not passages:
        raise SystemExit("Aucun passage exploitable dans le cours (texte trop court ?).")
    print(f"[quiz] {len(passages)} passage(s) détecté(s). Moteur : {args.engine}.")

    # Modèle QG (voie B) seulement si demandé.
    qg = None
    if args.engine in ("model", "both"):
        if not args.model_dir:
            raise SystemExit("--engine model/both nécessite --model_dir.")
        from qg_infer import QGModel
        print(f"[quiz] chargement du modèle QG ({args.device})...")
        t0 = time.perf_counter()
        qg = QGModel(args.model_dir, device=args.device, num_beams=args.num_beams)
        print(f"[quiz]   chargé en {time.perf_counter() - t0:.1f} s.")

    # Distracteurs (optionnels)
    dg = None
    if not args.no_distractors:
        from distractors import DistractorGenerator
        dg = DistractorGenerator(device=args.device)
        dg.set_pool(build_pool(passages, select_answers))

    def _distract(answer, ctx):
        return dg.generate(answer, ctx, n=3) if dg else []

    # Génération brute.
    raw: list[dict] = []
    if args.engine in ("extractive", "both"):
        from extractive_qg import generate_items
        for p in passages:
            for it in generate_items(p, per_sentence=args.per_sentence):
                it["distractors"] = _distract(it["answer"], it["context"])
                it["engine"] = "extractive"
                raw.append(it)
    if args.engine in ("model", "both"):
        for p in passages:
            for ans in select_answers(p, args.per_passage):
                if not ans.strip():
                    continue
                question = qg.generate_question(p, ans)
                if not question.strip():
                    continue
                raw.append({"question": question, "answer": ans.strip(), "context": p,
                            "qtype": "model", "engine": "model",
                            "distractors": _distract(ans.strip(), p)})
    print(f"[quiz] {len(raw)} question(s) générée(s) avant validation.")

    # Validation (dédup + distracteurs sains ; answerability sautée pour l'extractif).
    if not args.no_validate:
        from validate import QuizValidator
        v = QuizValidator(device=args.device)
        items = v.filter_quiz(raw)
        print(f"[quiz] {len(items)} question(s) retenue(s) après validation.")
    else:
        items = raw

    # Assemblage final : options mélangées + réponse correcte repérée
    quiz = []
    for it in items[: args.num_questions]:
        options = [it["answer"]] + list(it.get("distractors") or [])
        random.shuffle(options)
        idx = options.index(it["answer"])
        quiz.append({
            "question": it["question"],
            "options": options,
            "answer": it["answer"],
            "answer_index": idx,
            "correct_letter": "ABCDEFGH"[idx],
            "type": it.get("qtype"),
            "engine": it.get("engine"),
            "answer_f1": it.get("answer_f1"),
            "context": it["context"][:400],
        })

    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(quiz, f, ensure_ascii=False, indent=2)
    print(f"[quiz] {len(quiz)} question(s) écrite(s) -> {args.out}\n")

    # Aperçu lisible en console
    for i, q in enumerate(quiz, 1):
        print(f"--- Q{i}: {q['question']}")
        for j, opt in enumerate(q["options"]):
            mark = "  <-- bonne réponse" if j == q["answer_index"] else ""
            print(f"    {'ABCDEFGH'[j]}. {opt}{mark}")
        print()


if __name__ == "__main__":
    main()
