# -*- coding: utf-8 -*-
"""Évaluation du modèle QG fine-tuné.

- Métriques de génération : BLEU-4 (sacrebleu) et ROUGE-L, sur le split validation.
- Métrique aval (option) : answerability « round-trip » — un modèle QA extractif
  français répond à la question générée à partir du passage ; on mesure le taux
  où la réponse retrouvée recouvre la réponse visée (F1 de tokens >= seuil).

Usage :
    python evaluate_qg.py --model_dir models/qg-barthez-fr --data_dir data_qg
    python evaluate_qg.py --model_dir models/qg-barthez-fr --data_dir data_qg \
        --qa_model etalab-ia/camembert-base-squadFR-fquad-piaf --answerability
"""
from __future__ import annotations

import argparse
import json
import os
import re

HL = "<hl>"


def _read_jsonl(path: str) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def _f1(a: str, b: str) -> float:
    ta = re.findall(r"\w+", a.lower())
    tb = re.findall(r"\w+", b.lower())
    if not ta or not tb:
        return 0.0
    common = 0
    tb_pool = list(tb)
    for t in ta:
        if t in tb_pool:
            common += 1
            tb_pool.remove(t)
    if common == 0:
        return 0.0
    prec = common / len(ta)
    rec = common / len(tb)
    return 2 * prec * rec / (prec + rec)


def main() -> None:
    ap = argparse.ArgumentParser(description="Évalue un modèle QG français.")
    ap.add_argument("--model_dir", required=True)
    ap.add_argument("--data_dir", default="data_qg")
    ap.add_argument("--split", default="validation")
    ap.add_argument("--limit", type=int, default=500, help="Nombre d'exemples évalués (0 = tout).")
    ap.add_argument("--num_beams", type=int, default=4)
    ap.add_argument("--answerability", action="store_true",
                    help="Active la métrique aval round-trip QA.")
    ap.add_argument("--qa_model", default="etalab-ia/camembert-base-squadFR-fquad-piaf")
    ap.add_argument("--answerable_f1", type=float, default=0.5)
    args = ap.parse_args()

    import evaluate
    from qg_infer import QGModel

    rows = _read_jsonl(os.path.join(args.data_dir, f"{args.split}.jsonl"))
    if args.limit > 0:
        rows = rows[: args.limit]

    qg = QGModel(args.model_dir, num_beams=args.num_beams)

    # Reconstruit (contexte, réponse) depuis l'input surligné pour l'inférence
    # et le round-trip QA.
    def parse_input(input_text: str):
        body = input_text.split("générer une question:", 1)[-1]
        m = re.search(re.escape(HL) + r"(.*?)" + re.escape(HL), body, flags=re.S)
        answer = m.group(1).strip() if m else ""
        context = body.replace(HL, "").strip()
        return context, answer

    preds, refs, ctx_ans = [], [], []
    for r in rows:
        context, answer = parse_input(r["input_text"])
        q = qg.generate_question(context, answer) if answer else ""
        preds.append(q)
        refs.append(r["target_text"])
        ctx_ans.append((context, answer, q))

    bleu = evaluate.load("sacrebleu").compute(
        predictions=preds, references=[[x] for x in refs]
    )
    rouge = evaluate.load("rouge").compute(predictions=preds, references=refs)
    print(f"[eval] n={len(preds)}  BLEU={bleu['score']:.2f}  ROUGE-L={rouge['rougeL']*100:.2f}")

    if args.answerability:
        from transformers import pipeline
        qa = pipeline("question-answering", model=args.qa_model, tokenizer=args.qa_model)
        ok = 0
        n = 0
        for context, answer, q in ctx_ans:
            if not q or not answer:
                continue
            n += 1
            try:
                pred = qa(question=q, context=context).get("answer", "")
            except Exception:
                pred = ""
            if _f1(pred, answer) >= args.answerable_f1:
                ok += 1
        rate = (ok / n * 100) if n else 0.0
        print(f"[eval] answerability (round-trip QA) = {rate:.1f}%  ({ok}/{n})")


if __name__ == "__main__":
    main()
