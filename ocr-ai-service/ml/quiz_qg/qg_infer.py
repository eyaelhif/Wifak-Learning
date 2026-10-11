# -*- coding: utf-8 -*-
"""Inférence : générer une question à partir d'un passage et d'une réponse.

Classe `QGModel` prête à être importée par le service quiz (voie B).

    from qg_infer import QGModel
    qg = QGModel("models/qg-barthez-fr")
    q = qg.generate_question(context="Docker propose deux éditions...",
                             answer="Community Edition")
    # -> "Comment s'appelle l'édition de Docker destinée aux particuliers ?"

Fournit aussi une sélection de réponses candidates (`select_answers`) pour un
usage bout-en-bout quand on n'a pas de réponse « or » : par défaut une méthode
légère (n-grams fréquents non vides de mots) ; si KeyBERT est installé, on
l'utilise pour de meilleurs candidats.
"""
from __future__ import annotations

import re

HL = "<hl>"
PREFIX = "générer une question: "


def highlight(context: str, answer: str) -> str:
    idx = context.find(answer)
    if idx < 0:
        return f"{HL} {answer} {HL} {context}".strip()
    return (context[:idx] + f"{HL} " + answer + f" {HL}" + context[idx + len(answer):]).strip()


class QGModel:
    def __init__(self, model_dir: str, device: str | None = None,
                 max_source_len: int = 512, max_target_len: int = 64,
                 num_beams: int = 4, repetition_penalty: float = 2.0,
                 no_repeat_ngram_size: int = 2):
        import torch
        from transformers import AutoTokenizer, AutoModelForSeq2SeqLM

        try:
            self.tokenizer = AutoTokenizer.from_pretrained(model_dir)
        except Exception:
            # Barthez : tokenizer rapide incompatible -> tokenizer lent.
            self.tokenizer = AutoTokenizer.from_pretrained(model_dir, use_fast=False)
        self.model = AutoModelForSeq2SeqLM.from_pretrained(model_dir)
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.model.to(self.device)
        self.model.eval()
        self.max_source_len = max_source_len
        self.max_target_len = max_target_len
        self.num_beams = num_beams
        # Anti-radotage : pénalise la répétition de tokens (repetition_penalty)
        # et interdit tout n-gramme répété (no_repeat_ngram_size). Corrige les
        # boucles « mot mot mot » fréquentes quand le modèle est encore jeune.
        self.repetition_penalty = repetition_penalty
        self.no_repeat_ngram_size = no_repeat_ngram_size

    def _gen_kwargs(self) -> dict:
        return dict(
            max_length=self.max_target_len,
            num_beams=self.num_beams,
            no_repeat_ngram_size=self.no_repeat_ngram_size,
            repetition_penalty=self.repetition_penalty,
            early_stopping=True,
        )

    def generate_question(self, context: str, answer: str) -> str:
        import torch
        text = PREFIX + highlight(context, answer)
        enc = self.tokenizer(text, max_length=self.max_source_len, truncation=True,
                             return_tensors="pt").to(self.device)
        with torch.no_grad():
            out = self.model.generate(**enc, **self._gen_kwargs())
        return self.tokenizer.decode(out[0], skip_special_tokens=True).strip()

    def generate_batch(self, pairs: list[tuple[str, str]]) -> list[str]:
        """pairs = [(context, answer), ...] -> [question, ...]"""
        import torch
        texts = [PREFIX + highlight(c, a) for c, a in pairs]
        enc = self.tokenizer(texts, max_length=self.max_source_len, truncation=True,
                             padding=True, return_tensors="pt").to(self.device)
        with torch.no_grad():
            out = self.model.generate(**enc, **self._gen_kwargs())
        return [self.tokenizer.decode(o, skip_special_tokens=True).strip() for o in out]


_STOP_FR = set(
    "le la les un une des du de d au aux et ou mais donc or ni car ce cet cette ces "
    "que qui quoi dont ou a à en dans par pour sur sous avec sans est sont être ont "
    "il elle ils elles nous vous se sa son ses leur leurs ne pas plus moins comme".split()
)


def select_answers(context: str, top_k: int = 3) -> list[str]:
    """Sélection légère de réponses candidates (fallback sans dépendance lourde).

    Essaie KeyBERT si disponible (meilleurs candidats), sinon retient les groupes
    de mots « capitalisés / longs » les plus fréquents. À remplacer, à terme, par
    l'extraction de mots-clés du pipeline (KeyBERT + embeddings du cours).
    """
    try:
        from keybert import KeyBERT  # type: ignore
        kw = KeyBERT()
        cands = kw.extract_keywords(context, keyphrase_ngram_range=(1, 3),
                                    stop_words=None, top_n=top_k)
        return [c for c, _ in cands]
    except Exception:
        pass
    # Fallback : n-grams (1-3) hors mots vides, triés par fréquence puis longueur.
    tokens = re.findall(r"[A-Za-zÀ-ÿ0-9\-]+", context)
    grams: dict[str, int] = {}
    for n in (3, 2, 1):
        for i in range(len(tokens) - n + 1):
            gram = " ".join(tokens[i:i + n])
            words = gram.split()
            if all(w.lower() in _STOP_FR for w in words):
                continue
            if len(gram) < 4:
                continue
            grams[gram] = grams.get(gram, 0) + 1
    ranked = sorted(grams.items(), key=lambda kv: (kv[1], len(kv[0])), reverse=True)
    seen, out = set(), []
    for gram, _ in ranked:
        low = gram.lower()
        if low in seen:
            continue
        seen.add(low)
        out.append(gram)
        if len(out) >= top_k:
            break
    return out


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="Démo de génération de question.")
    ap.add_argument("--model_dir", required=True)
    ap.add_argument("--context", required=True)
    ap.add_argument("--answer", default="")
    a = ap.parse_args()
    qg = QGModel(a.model_dir)
    ans = a.answer or (select_answers(a.context, 1) or [""])[0]
    print("Réponse choisie :", ans)
    print("Question générée :", qg.generate_question(a.context, ans))
