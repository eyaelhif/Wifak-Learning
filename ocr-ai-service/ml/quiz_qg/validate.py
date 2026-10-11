# -*- coding: utf-8 -*-
"""Validation des questions de QCM générées (voie B).

Trois garde-fous, pour ne garder que des questions fiables :

  1. Answerability (round-trip QA) : un modèle de question-answering français lit
     le passage + la question générée et tente de retrouver la bonne réponse. Si
     le recouvrement (F1 de tokens) est suffisant, la question est bien ANCRÉE
     dans le cours (pas hallucinée).
  2. Distracteurs sains : chaque distracteur doit être distinct de la bonne
     réponse, et on écarte ceux que le QA prend en fait pour la vraie réponse.
  3. Déduplication : on élimine les questions quasi identiques (similarité
     d'embedding au-dessus d'un seuil).

Dégradation gracieuse : si le modèle QA ou les embeddings ne sont pas
disponibles, l'étape correspondante est ignorée (la question n'est pas rejetée
faute d'outil).

    from validate import QuizValidator
    v = QuizValidator(device="cpu")
    kept = v.filter_quiz([
        {"question": "...", "answer": "...", "distractors": [...], "context": "..."},
        ...
    ])
"""
from __future__ import annotations

import re


def _tokens(s: str) -> list[str]:
    return re.findall(r"\w+", (s or "").lower())


def f1_tokens(a: str, b: str) -> float:
    """F1 de recouvrement de tokens entre deux chaînes."""
    ta, tb = _tokens(a), _tokens(b)
    if not ta or not tb:
        return 0.0
    pool = list(tb)
    common = 0
    for t in ta:
        if t in pool:
            common += 1
            pool.remove(t)
    if common == 0:
        return 0.0
    prec = common / len(ta)
    rec = common / len(tb)
    return 2 * prec * rec / (prec + rec)


class QuizValidator:
    def __init__(self, device: str = "cpu",
                 qa_model: str = "etalab-ia/camembert-base-squadFR-fquad-piaf",
                 embed_model: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
                 answerable_f1: float = 0.5,
                 dup_threshold: float = 0.85,
                 min_distractors: int = 2):
        self.device = device
        self.qa_model_name = qa_model
        self.embed_model_name = embed_model
        self.answerable_f1 = answerable_f1
        self.dup_threshold = dup_threshold
        self.min_distractors = min_distractors

        self._qa = None
        self._qa_failed = False
        self._embedder = None
        self._embed_failed = False

    # --------------------------------------------------------------- backends
    def _get_qa(self):
        if self._qa is None and not self._qa_failed:
            try:
                from transformers import pipeline
                dev = 0 if self.device == "cuda" else -1
                self._qa = pipeline("question-answering", model=self.qa_model_name,
                                    tokenizer=self.qa_model_name, device=dev)
            except Exception:
                self._qa_failed = True
                self._qa = None
        return self._qa

    def _get_embedder(self):
        if self._embedder is None and not self._embed_failed:
            try:
                from sentence_transformers import SentenceTransformer
                self._embedder = SentenceTransformer(self.embed_model_name, device=self.device)
            except Exception:
                self._embed_failed = True
                self._embedder = None
        return self._embedder

    def _qa_answer(self, question: str, context: str) -> str:
        qa = self._get_qa()
        if qa is None:
            return ""
        try:
            return str(qa(question=question, context=context).get("answer", "")).strip()
        except Exception:
            return ""

    # --------------------------------------------------------------- checks
    def check_answerable(self, question: str, context: str, answer: str) -> dict:
        """Le QA retrouve-t-il la bonne réponse à partir de la question ?"""
        qa = self._get_qa()
        if qa is None:
            # Pas de QA disponible -> on ne rejette pas sur ce critère.
            return {"available": False, "answerable": True, "f1": None, "qa_pred": ""}
        pred = self._qa_answer(question, context)
        f1 = f1_tokens(pred, answer)
        return {"available": True, "answerable": f1 >= self.answerable_f1,
                "f1": round(f1, 3), "qa_pred": pred}

    def clean_distractors(self, distractors: list[str], answer: str,
                          question: str = "", context: str = "") -> list[str]:
        """Retire les distracteurs trop proches de la réponse ou jugés corrects."""
        qa_pred = self._qa_answer(question, context) if (question and context) else ""
        out = []
        for d in distractors:
            d = (d or "").strip()
            if not d:
                continue
            # distinct de la bonne réponse
            if f1_tokens(d, answer) >= 0.8:
                continue
            # le QA le prend-il pour la vraie réponse ? (distracteur en fait correct)
            if qa_pred and f1_tokens(d, qa_pred) >= 0.8 and f1_tokens(answer, qa_pred) < 0.5:
                continue
            out.append(d)
        return out

    # ------------------------------------------------------------- pipeline
    def filter_quiz(self, items: list[dict], check_answerability: bool = True) -> list[dict]:
        """Valide une liste d'items QCM ; renvoie ceux retenus, annotés.

        item attendu : {question, answer, distractors, context}
        item renvoyé : + {answerable, answer_f1, qa_pred, distractors nettoyés}

        check_answerability=False : pour les questions EXTRACTIVES, dont la réponse
        est présente par construction dans le passage -> on saute le round-trip QA
        (inadapté aux 'textes à trous') et on garde dédup + distracteurs sains.
        """
        import numpy as np

        kept: list[dict] = []
        kept_emb: list = []
        embedder = self._get_embedder()

        for it in items:
            q = (it.get("question") or "").strip()
            ans = (it.get("answer") or "").strip()
            ctx = (it.get("context") or "").strip()
            if not q or not ans:
                continue

            # 1) answerability. Sautée pour les questions extractives (types
            #    'cloze'/'factuelle'), ancrées par construction et mal adaptées
            #    au round-trip QA, ou si check_answerability=False globalement.
            extractive = it.get("qtype") in ("cloze", "factuelle")
            if check_answerability and not extractive:
                check = self.check_answerable(q, ctx, ans)
                if not check["answerable"]:
                    continue
            else:
                check = {"answerable": True, "f1": None, "qa_pred": ""}

            # 2) distracteurs sains
            distractors = self.clean_distractors(
                list(it.get("distractors") or []), ans, q, ctx)
            if len(distractors) < self.min_distractors:
                continue

            # 3) déduplication par embedding
            if embedder is not None:
                try:
                    v = embedder.encode([q], convert_to_numpy=True,
                                        normalize_embeddings=True)[0]
                    if any(float(np.dot(v, e)) >= self.dup_threshold for e in kept_emb):
                        continue
                    kept_emb.append(v)
                except Exception:
                    pass

            out = dict(it)
            out["distractors"] = distractors
            out["answerable"] = True
            out["answer_f1"] = check["f1"]
            out["qa_pred"] = check["qa_pred"]
            kept.append(out)

        return kept
