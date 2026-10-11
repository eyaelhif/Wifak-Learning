# -*- coding: utf-8 -*-
"""Fine-tuning d'un modèle seq2seq pour la génération de questions (QG) en français.

Entraîne mT5 ou Barthez sur les exemples answer-aware produits par prepare_data.py
(input_text = contexte avec la réponse surlignée `<hl>`, target_text = question).

Exemple (GPU) :
    python train_qg.py \
        --model moussaKam/barthez \
        --data_dir data_qg \
        --output_dir models/qg-barthez-fr \
        --epochs 4 --train_bs 8 --grad_accum 4 --lr 3e-4 --fp16

Modèles conseillés :
    - moussaKam/barthez        (BART français, léger, ~165M — bon défaut)
    - google/mt5-base          (multilingue, ~580M — plus lourd, robuste)

Nécessite : transformers>=4.46, datasets, sentencepiece, protobuf, evaluate,
sacrebleu, rouge_score, accelerate, torch (GPU).
"""
from __future__ import annotations

import argparse
import os

HL = "<hl>"


def main() -> None:
    ap = argparse.ArgumentParser(description="Fine-tune un modèle QG français.")
    ap.add_argument("--model", default="moussaKam/barthez")
    ap.add_argument("--data_dir", default="data_qg")
    ap.add_argument("--output_dir", default="models/qg-fr")
    ap.add_argument("--epochs", type=float, default=4.0)
    ap.add_argument("--train_bs", type=int, default=8)
    ap.add_argument("--eval_bs", type=int, default=8)
    ap.add_argument("--grad_accum", type=int, default=4)
    ap.add_argument("--lr", type=float, default=3e-4)
    ap.add_argument("--max_source_len", type=int, default=512)
    ap.add_argument("--max_target_len", type=int, default=64)
    ap.add_argument("--num_beams", type=int, default=4)
    ap.add_argument("--fp16", action="store_true")
    ap.add_argument("--bf16", action="store_true")
    ap.add_argument("--max_train_samples", type=int, default=0, help="0 = tout (utile pour un smoke test).")
    ap.add_argument("--max_eval_samples", type=int, default=500,
                    help="Limite d'exemples d'évaluation (la génération est coûteuse). 0 = tout.")
    ap.add_argument("--optim", default="adamw_torch",
                    help="Optimiseur (ex. 'adafactor' pour petit GPU : bien moins de VRAM ; "
                         "'adamw_torch' par défaut).")
    ap.add_argument("--gradient_checkpointing", action="store_true",
                    help="Recalcule les activations au backward : ~2x moins de VRAM, un peu plus lent. "
                         "Recommandé sur <8 Go de VRAM.")
    ap.add_argument("--warmup_ratio", type=float, default=0.0,
                    help="Fraction des étapes en montée progressive du learning rate "
                         "(ex. 0.06). Stabilise le départ et évite le 'collapse' sur mT5.")
    ap.add_argument("--save_steps", type=int, default=0,
                    help="Si >0 : sauvegarde un checkpoint tous les N pas (pour tester la "
                         "qualité TÔT, sans attendre la fin). Désactive l'éval en cours de "
                         "route (trop coûteuse) ; l'éval finale a toujours lieu.")
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    import numpy as np
    import evaluate
    from datasets import load_dataset
    from transformers import (
        AutoTokenizer,
        AutoModelForSeq2SeqLM,
        DataCollatorForSeq2Seq,
        Seq2SeqTrainer,
        Seq2SeqTrainingArguments,
        set_seed,
    )

    set_seed(args.seed)

    data_files = {
        "train": os.path.join(args.data_dir, "train.jsonl"),
        "validation": os.path.join(args.data_dir, "validation.jsonl"),
    }
    ds = load_dataset("json", data_files=data_files)
    if args.max_train_samples > 0:
        ds["train"] = ds["train"].select(range(min(args.max_train_samples, len(ds["train"]))))

    # Barthez : son tokenizer « rapide » plante avec tokenizers 0.23 -> on
    # retombe sur le tokenizer lent (SentencePiece), qui fonctionne.
    try:
        tokenizer = AutoTokenizer.from_pretrained(args.model)
    except Exception:
        tokenizer = AutoTokenizer.from_pretrained(args.model, use_fast=False)
    # Ajoute le marqueur de surlignage comme token spécial (jamais découpé).
    if HL not in tokenizer.get_vocab():
        tokenizer.add_special_tokens({"additional_special_tokens": [HL]})
    # transformers 5.x refuse de charger les poids .bin avec torch < 2.6
    # (CVE-2025-32434) ; on force donc les safetensors (dispo pour mT5, Barthez…).
    try:
        model = AutoModelForSeq2SeqLM.from_pretrained(args.model, use_safetensors=True)
    except Exception:
        model = AutoModelForSeq2SeqLM.from_pretrained(args.model)
    model.resize_token_embeddings(len(tokenizer))
    # Le gradient checkpointing est incompatible avec le cache de génération :
    # on le désactive pendant l'entraînement (réactivé automatiquement pour l'éval).
    if args.gradient_checkpointing:
        model.config.use_cache = False

    def preprocess(batch):
        model_inputs = tokenizer(
            batch["input_text"], max_length=args.max_source_len, truncation=True
        )
        labels = tokenizer(
            text_target=batch["target_text"], max_length=args.max_target_len, truncation=True
        )
        model_inputs["labels"] = labels["input_ids"]
        return model_inputs

    tokenized = ds.map(preprocess, batched=True, remove_columns=ds["train"].column_names)

    collator = DataCollatorForSeq2Seq(tokenizer, model=model)
    bleu = evaluate.load("sacrebleu")
    rouge = evaluate.load("rouge")

    def compute_metrics(eval_preds):
        preds, labels = eval_preds
        if isinstance(preds, tuple):
            preds = preds[0]
        preds = np.where(preds != -100, preds, tokenizer.pad_token_id)
        labels = np.where(labels != -100, labels, tokenizer.pad_token_id)
        dec_preds = tokenizer.batch_decode(preds, skip_special_tokens=True)
        dec_labels = tokenizer.batch_decode(labels, skip_special_tokens=True)
        dec_preds = [p.strip() for p in dec_preds]
        dec_labels = [l.strip() for l in dec_labels]
        b = bleu.compute(predictions=dec_preds, references=[[l] for l in dec_labels])
        r = rouge.compute(predictions=dec_preds, references=dec_labels)
        return {"bleu": round(b["score"], 2), "rougeL": round(r["rougeL"] * 100, 2)}

    # Deux modes de sauvegarde :
    #  - par défaut : à chaque epoch, avec sélection du meilleur modèle (BLEU).
    #  - --save_steps N : checkpoints réguliers pour tester la qualité tôt ;
    #    on coupe l'éval en cours de route (génération coûteuse) -> plus rapide.
    if args.save_steps > 0:
        save_kwargs = dict(
            eval_strategy="no",
            save_strategy="steps",
            save_steps=args.save_steps,
            save_total_limit=2,
            load_best_model_at_end=False,
        )
    else:
        save_kwargs = dict(
            eval_strategy="epoch",
            save_strategy="epoch",
            save_total_limit=1,
            load_best_model_at_end=True,
            metric_for_best_model="bleu",
            greater_is_better=True,
        )

    ta_kwargs = dict(
        output_dir=args.output_dir,
        save_only_model=True,  # pas d'état d'optimiseur (~600 Mo) : inutile ici; c'est cette écriture qui échouait (disque)
        optim=args.optim,
        gradient_checkpointing=args.gradient_checkpointing,
        warmup_ratio=args.warmup_ratio,
        learning_rate=args.lr,
        per_device_train_batch_size=args.train_bs,
        per_device_eval_batch_size=args.eval_bs,
        gradient_accumulation_steps=args.grad_accum,
        weight_decay=0.01,
        num_train_epochs=args.epochs,
        predict_with_generate=True,
        generation_max_length=args.max_target_len,
        generation_num_beams=args.num_beams,
        fp16=args.fp16,
        bf16=args.bf16,
        logging_steps=50,
        report_to="none",
        seed=args.seed,
        **save_kwargs,
    )

    # Robustesse aux versions : certains noms d'arguments changent selon la
    # version de transformers (ex. 'warmup_ratio', 'eval_strategy'...). Plutôt
    # que de planter, on retire automatiquement tout argument non reconnu.
    import re as _re

    def _make_training_args(kw):
        kw = dict(kw)
        for _ in range(len(kw)):
            try:
                return Seq2SeqTrainingArguments(**kw)
            except TypeError as exc:
                m = _re.search(r"unexpected keyword argument '([^']+)'", str(exc))
                if not m or m.group(1) not in kw:
                    raise
                print(f"[train] argument ignoré (non supporté par cette version): {m.group(1)}")
                kw.pop(m.group(1), None)
        return Seq2SeqTrainingArguments(**kw)

    training_args = _make_training_args(ta_kwargs)

    eval_split = tokenized["validation"]
    if args.max_eval_samples > 0:
        eval_split = eval_split.select(range(min(args.max_eval_samples, len(eval_split))))

    trainer = Seq2SeqTrainer(
        model=model,
        args=training_args,
        train_dataset=tokenized["train"],
        eval_dataset=eval_split,
        data_collator=collator,
        processing_class=tokenizer,  # transformers >= 4.46 / 5.x (ex-"tokenizer=")
        compute_metrics=compute_metrics,
    )

    trainer.train()
    trainer.save_model(args.output_dir)
    tokenizer.save_pretrained(args.output_dir)
    metrics = trainer.evaluate()
    print("[train] métriques finales:", metrics)
    print(f"[train] modèle sauvegardé -> {args.output_dir}")


if __name__ == "__main__":
    main()
