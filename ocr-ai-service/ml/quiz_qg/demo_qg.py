# -*- coding: utf-8 -*-
"""Démo rapide du modèle QG fine-tuné (voie B).

Charge le modèle une seule fois, puis génère une question pour quelques
passages d'exemple (style cours) et affiche le temps de génération.

Usage :
    python demo_qg.py --model_dir models/qg-mt5small-court
    python demo_qg.py --model_dir models/qg-mt5small-court \
        --context "Ton passage de cours..." --answer "le terme a deviner"
"""
from __future__ import annotations

import argparse
import time

# Passages d'exemple (style cours FR). Si --answer n'est pas donné, on choisit
# une réponse candidate automatiquement avec select_answers.
EXEMPLES = [
    ("Docker propose deux éditions : la Community Edition, gratuite et destinée "
     "aux particuliers et petites équipes, et l'Enterprise Edition, payante et "
     "conçue pour les grandes organisations.", "Community Edition"),
    ("Le protocole TCP garantit la livraison des paquets dans l'ordre et sans "
     "perte, tandis que le protocole UDP est plus rapide mais ne garantit ni "
     "l'ordre ni la livraison.", "UDP"),
    ("En apprentissage supervisé, le modèle apprend à partir de données "
     "étiquetées : chaque exemple est associé à sa sortie attendue, appelée "
     "label.", "label"),
]


def main() -> None:
    ap = argparse.ArgumentParser(description="Démo du modèle QG (voie B).")
    ap.add_argument("--model_dir", default="models/qg-mt5small-court")
    ap.add_argument("--context", default="", help="Passage de cours (optionnel).")
    ap.add_argument("--answer", default="", help="Réponse à faire deviner (optionnel).")
    ap.add_argument("--num_beams", type=int, default=2)
    args = ap.parse_args()

    from qg_infer import QGModel, select_answers

    print("Chargement du modèle...")
    t0 = time.perf_counter()
    qg = QGModel(args.model_dir, num_beams=args.num_beams)
    print(f"  chargé en {time.perf_counter() - t0:.1f} s  (device: {qg.device})\n")

    if args.context:
        pairs = [(args.context, args.answer or (select_answers(args.context, 1) or [""])[0])]
    else:
        pairs = EXEMPLES

    for i, (context, answer) in enumerate(pairs, 1):
        t = time.perf_counter()
        question = qg.generate_question(context, answer)
        dt = time.perf_counter() - t
        print(f"===== EXEMPLE {i} =====")
        print(f"Passage  : {context}")
        print(f"Réponse  : {answer}")
        print(f"Question : {question}")
        print(f"(généré en {dt:.2f} s)\n")


if __name__ == "__main__":
    main()
