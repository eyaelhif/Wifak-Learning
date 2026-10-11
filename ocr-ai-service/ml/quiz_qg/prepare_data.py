# -*- coding: utf-8 -*-
"""Préparation des données pour la génération de questions (QG) en français.

Convertit des jeux de type SQuAD français (PIAF, SQuAD-FR, FQuAD…) en exemples
« answer-aware QG » : on SURLIGNE la réponse dans le contexte avec un marqueur
`<hl>`, et la cible est la question.

Entrée (schéma SQuAD)      : {context, question, answers:{text:[...], answer_start:[...]}}
Sortie (exemple QG)        : {input_text, target_text}
  input_text  = "générer une question: ... <hl> réponse <hl> ..."
  target_text = "Quelle est la question ?"

Usage :
    python prepare_data.py --datasets piaf --out_dir data_qg
    python prepare_data.py --datasets piaf,squad_fr --val_ratio 0.05 --out_dir data_qg
    python prepare_data.py --datasets piaf --local_squad_json fquad_train.json --out_dir data_qg

FQuAD n'est pas librement téléchargeable sur le Hub : si tu l'as en local au
format SQuAD, passe-le via --local_squad_json (un ou plusieurs fichiers séparés
par des virgules).
"""
from __future__ import annotations

import argparse
import json
import os

HL = "<hl>"
PREFIX = "générer une question: "


def _highlight(context: str, answer: str, answer_start: int | None) -> str:
    """Insère `<hl> réponse <hl>` autour de la réponse dans le contexte."""
    s = answer_start if (answer_start is not None and answer_start >= 0) else -1
    e = s + len(answer) if s >= 0 else -1
    # Vérifie que le span pointé correspond bien à la réponse ; sinon, recherche.
    if s < 0 or context[s:e] != answer:
        idx = context.find(answer)
        if idx >= 0:
            s, e = idx, idx + len(answer)
        else:
            # Réponse absente telle quelle du contexte : on la préfixe surlignée.
            return f"{HL} {answer} {HL} {context}".strip()
    return (context[:s] + f"{HL} " + context[s:e] + f" {HL}" + context[e:]).strip()


def _example_from_squad(row: dict) -> dict | None:
    answers = (row.get("answers") or {}).get("text") or []
    starts = (row.get("answers") or {}).get("answer_start") or []
    question = (row.get("question") or "").strip()
    context = (row.get("context") or "").strip()
    if not answers or not question or not context:
        return None
    answer = answers[0].strip()
    start = starts[0] if starts else None
    if not answer:
        return None
    hl_context = _highlight(context, answer, start)
    return {"input_text": PREFIX + hl_context, "target_text": question}


def _load_source(name: str):
    """Charge une source SQuAD-FR depuis le Hub et renvoie un split (train).

    `datasets` 5.x ne charge PLUS les datasets « à script » ni les identifiants
    nus (ex. `piaf`) : il faut un dépôt `namespace/nom` OU la version parquet.
    On essaie donc, dans l'ordre : (1) chargement normal, (2) la branche parquet
    auto-convertie du Hub (`revision="refs/convert/parquet"`, disponible pour la
    plupart des datasets consultables dans le viewer). Tu peux aussi passer
    directement un id `namespace/nom` via --datasets.
    """
    from datasets import load_dataset

    key = name.strip().lower()
    alias = {
        # Agrégat FQuAD + PIAF + SQuAD-FR, format parquet moderne (recommandé).
        "frenchqa": "CATIE-AQ/frenchQA", "catie": "CATIE-AQ/frenchQA",
        # Sources historiques (souvent « à script » -> peuvent échouer en datasets 5.x).
        "piaf": "french-open-data/piaf-le-dataset-francophone-de-questions-reponses",
        "squad_fr": "qwant/squad_fr", "squadfr": "qwant/squad_fr",
        "fquad": "illuin/fquad",
    }
    repo = alias.get(key, name.strip())

    errors = []
    for kwargs in ({}, {"revision": "refs/convert/parquet"}):
        try:
            ds = load_dataset(repo, **kwargs)
            split = "train" if "train" in ds else next(iter(ds.keys()))
            return ds[split]
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{kwargs or 'défaut'} -> {type(exc).__name__}: {exc}")

    raise RuntimeError(
        f"Impossible de charger '{name}' (dépôt '{repo}').\n  " + "\n  ".join(errors) +
        "\nPistes : (a) donne un id de dataset au format parquet 'namespace/nom' "
        "via --datasets ; (b) ou télécharge un JSON SQuAD (PIAF/FQuAD) et passe-le "
        "via --local_squad_json."
    )


def _iter_local_squad(path: str):
    """Itère un fichier SQuAD JSON local (format officiel data->paragraphs->qas)."""
    with open(path, encoding="utf-8") as f:
        raw = json.load(f)
    for article in raw.get("data", []):
        for para in article.get("paragraphs", []):
            context = para.get("context", "")
            for qa in para.get("qas", []):
                if qa.get("is_impossible"):
                    continue
                anss = qa.get("answers", [])
                yield {
                    "context": context,
                    "question": qa.get("question", ""),
                    "answers": {
                        "text": [a.get("text", "") for a in anss],
                        "answer_start": [a.get("answer_start", -1) for a in anss],
                    },
                }


def build(args) -> None:
    examples: list[dict] = []

    for name in [d for d in args.datasets.split(",") if d.strip()]:
        print(f"[data] chargement source: {name}")
        rows = _load_source(name)
        kept = 0
        for row in rows:
            ex = _example_from_squad(row)
            if ex:
                examples.append(ex)
                kept += 1
        print(f"[data]   {kept} exemples QG depuis {name}")

    for path in [p for p in (args.local_squad_json or "").split(",") if p.strip()]:
        print(f"[data] chargement JSON local SQuAD: {path}")
        kept = 0
        for row in _iter_local_squad(path):
            ex = _example_from_squad(row)
            if ex:
                examples.append(ex)
                kept += 1
        print(f"[data]   {kept} exemples QG depuis {path}")

    if not examples:
        raise SystemExit("Aucun exemple produit : vérifie --datasets / --local_squad_json.")

    # Mélange déterministe + split train/val.
    import random
    random.Random(args.seed).shuffle(examples)
    n_val = max(1, int(len(examples) * args.val_ratio))
    val = examples[:n_val]
    train = examples[n_val:]

    os.makedirs(args.out_dir, exist_ok=True)
    for split, data in (("train", train), ("validation", val)):
        out = os.path.join(args.out_dir, f"{split}.jsonl")
        with open(out, "w", encoding="utf-8") as f:
            for ex in data:
                f.write(json.dumps(ex, ensure_ascii=False) + "\n")
        print(f"[data] écrit {len(data):>6} exemples -> {out}")

    print(f"[data] TOTAL {len(examples)} exemples ({len(train)} train / {len(val)} val)")


def main() -> None:
    p = argparse.ArgumentParser(description="Prépare des données answer-aware QG (français).")
    p.add_argument("--datasets", default="CATIE-AQ/frenchQA",
                   help="Sources Hub séparées par des virgules. Défaut: CATIE-AQ/frenchQA "
                        "(alias: frenchqa). Tu peux passer tout id 'namespace/nom'.")
    p.add_argument("--local_squad_json", default="",
                   help="Fichier(s) SQuAD JSON local(aux), séparés par des virgules (ex. FQuAD).")
    p.add_argument("--out_dir", default="data_qg")
    p.add_argument("--val_ratio", type=float, default=0.05)
    p.add_argument("--seed", type=int, default=42)
    build(p.parse_args())


if __name__ == "__main__":
    main()
