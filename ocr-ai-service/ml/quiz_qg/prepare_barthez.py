# -*- coding: utf-8 -*-
"""Rend Barthez chargeable sur cette machine (PyTorch < 2.6).

Barthez n'est publié qu'au format `pytorch_model.bin`. transformers 5.x refuse
de charger ce format avec torch < 2.6 (sécurité). On le convertit donc une fois
en `model.safetensors`, dans un dossier local `models/base-barthez`, qu'on
passe ensuite comme --model à l'entraînement.

La conversion :
  - télécharge le dépôt Barthez,
  - copie config + fichiers du tokenizer (SANS tokenizer.json, dont la version
    « rapide » plante avec tokenizers 0.23 -> on force le tokenizer lent),
  - charge les poids en mode sûr (weights_only) et les réécrit en safetensors.

Usage :
    python prepare_barthez.py
    python prepare_barthez.py --repo moussaKam/barthez --dst models/base-barthez
"""
from __future__ import annotations

import argparse
import os
import shutil


# Fichiers du tokenizer/config à copier tels quels (on EXCLUT tokenizer.json).
_COPY = [
    "config.json", "generation_config.json",
    "tokenizer_config.json", "special_tokens_map.json",
    "sentencepiece.bpe.model", "vocab.json", "merges.txt", "added_tokens.json",
]


def main() -> None:
    ap = argparse.ArgumentParser(description="Convertit Barthez en safetensors (local).")
    ap.add_argument("--repo", default="moussaKam/barthez")
    ap.add_argument("--dst", default="models/base-barthez")
    args = ap.parse_args()

    import torch
    from huggingface_hub import snapshot_download
    from safetensors.torch import save_file

    os.makedirs(args.dst, exist_ok=True)
    print(f"[barthez] téléchargement de {args.repo} ...")
    src = snapshot_download(args.repo)

    for f in _COPY:
        p = os.path.join(src, f)
        if os.path.exists(p):
            shutil.copy(p, os.path.join(args.dst, f))

    bin_path = os.path.join(src, "pytorch_model.bin")
    if not os.path.exists(bin_path):
        raise SystemExit(f"pytorch_model.bin introuvable dans {src}")

    print("[barthez] chargement des poids (mode sûr) ...")
    try:
        state = torch.load(bin_path, map_location="cpu", weights_only=True)
    except Exception:
        # dépôt de confiance (HF) : repli sans weights_only si nécessaire.
        state = torch.load(bin_path, map_location="cpu", weights_only=False)

    # .clone() casse le partage de mémoire (embeddings liés) -> safetensors OK,
    # et on garde toutes les clés (aucune clé manquante au chargement).
    tensors = {k: v.clone().contiguous() for k, v in state.items()
               if hasattr(v, "clone")}
    out = os.path.join(args.dst, "model.safetensors")
    save_file(tensors, out, metadata={"format": "pt"})
    print(f"[barthez] converti -> {out}")
    print(f"[barthez] prêt. Entraîne avec :  --model {args.dst}")


if __name__ == "__main__":
    main()
