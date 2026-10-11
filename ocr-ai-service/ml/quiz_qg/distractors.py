# -*- coding: utf-8 -*-
"""Génération de distracteurs (mauvaises réponses plausibles) pour un QCM.

Deux sources combinées, avec dégradation gracieuse si une dépendance manque :

  1. Masked-LM (CamemBERT « fill-mask ») : on masque la réponse dans sa phrase
     et on récupère les mots que le modèle propose à la place → plausibles et
     grammaticalement corrects.
  2. Embeddings (sentence-transformers) : parmi les termes-clés du cours (le
     « pool »), on garde ceux dont la similarité avec la bonne réponse est dans
     une bande « ni trop proche, ni trop loin » → distracteurs sur le même thème
     mais distincts.

Les candidats sont filtrés (≠ réponse, hors mots vides), dédupliqués, et on
renvoie au plus `n` distracteurs. Si aucune dépendance n'est disponible, on
retombe sur des termes du pool différents de la réponse.

    from distractors import DistractorGenerator
    dg = DistractorGenerator(device="cpu")
    dg.set_pool(["TCP", "UDP", "HTTP", "IP", "DNS"])   # termes du cours
    dg.generate(answer="UDP", context="Le protocole UDP est rapide...", n=3)
    # -> ["TCP", "HTTP", "IP"]
"""
from __future__ import annotations

import re

_STOP = set(
    "le la les un une des du de d au aux et ou mais donc or ni car ce cet cette ces "
    "que qui quoi dont où ou a à en dans par pour sur sous avec sans est sont être ont "
    "il elle ils elles nous vous se sa son ses leur leurs ne pas plus moins comme on "
    "the of and to in a is are for".split()
)


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip()


def _key(s: str) -> str:
    return _norm(s).lower()


def _is_trivial(s: str) -> bool:
    s = _norm(s)
    if len(s) < 2:
        return True
    words = s.lower().split()
    return all(w in _STOP for w in words)


def _too_similar_strings(a: str, b: str) -> bool:
    """Vrai si a et b se recouvrent trop (l'un contient l'autre)."""
    ka, kb = _key(a), _key(b)
    if not ka or not kb:
        return True
    return ka == kb or ka in kb or kb in ka


class DistractorGenerator:
    def __init__(self, device: str = "cpu",
                 embed_model: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
                 mlm_model: str = "camembert-base",
                 sim_low: float = 0.30, sim_high: float = 0.92,
                 mlm_top_k: int = 12):
        self.device = device
        self.embed_model_name = embed_model
        self.mlm_model_name = mlm_model
        self.sim_low = sim_low
        self.sim_high = sim_high
        self.mlm_top_k = mlm_top_k

        self._embedder = None       # sentence-transformers (chargé à la demande)
        self._fill_mask = None      # pipeline transformers (chargé à la demande)
        self._embed_failed = False
        self._mlm_failed = False

        self._pool: list[str] = []
        self._pool_emb = None       # embeddings du pool (numpy) alignés sur _pool

    # ------------------------------------------------------------------ pool
    def set_pool(self, terms: list[str]) -> None:
        """Définit les termes-clés du cours servant de réservoir de distracteurs."""
        seen, clean = set(), []
        for t in terms:
            t = _norm(t)
            if not t or _is_trivial(t):
                continue
            k = _key(t)
            if k in seen:
                continue
            seen.add(k)
            clean.append(t)
        self._pool = clean
        self._pool_emb = None
        if clean:
            emb = self._embed(clean)
            if emb is not None:
                self._pool_emb = emb

    # --------------------------------------------------------------- backends
    def _get_embedder(self):
        if self._embedder is None and not self._embed_failed:
            try:
                from sentence_transformers import SentenceTransformer
                self._embedder = SentenceTransformer(self.embed_model_name, device=self.device)
            except Exception:
                self._embed_failed = True
                self._embedder = None
        return self._embedder

    def _embed(self, texts: list[str]):
        emb = self._get_embedder()
        if emb is None:
            return None
        try:
            import numpy as np
            vecs = emb.encode(texts, convert_to_numpy=True, normalize_embeddings=True)
            return np.asarray(vecs, dtype="float32")
        except Exception:
            self._embed_failed = True
            return None

    def _get_fill_mask(self):
        if self._fill_mask is None and not self._mlm_failed:
            try:
                from transformers import pipeline
                dev = 0 if self.device == "cuda" else -1
                self._fill_mask = pipeline("fill-mask", model=self.mlm_model_name,
                                           tokenizer=self.mlm_model_name, device=dev,
                                           top_k=self.mlm_top_k)
            except Exception:
                self._mlm_failed = True
                self._fill_mask = None
        return self._fill_mask

    # ----------------------------------------------------------- candidates
    def _mlm_candidates(self, answer: str, context: str) -> list[str]:
        fm = self._get_fill_mask()
        if fm is None:
            return []
        idx = context.find(answer)
        if idx < 0:
            return []
        mask = getattr(fm.tokenizer, "mask_token", "<mask>") or "<mask>"
        masked = context[:idx] + mask + context[idx + len(answer):]
        # Garde une fenêtre raisonnable autour du masque (perf + pertinence).
        masked = masked[max(0, idx - 300): idx + 300]
        if mask not in masked:
            return []
        try:
            preds = fm(masked)
        except Exception:
            return []
        # pipeline peut renvoyer une liste de listes si plusieurs masques.
        if preds and isinstance(preds[0], list):
            preds = preds[0]
        out = []
        for p in preds:
            tok = _norm(str(p.get("token_str", "")))
            if tok:
                out.append(tok)
        return out

    def _embedding_candidates(self, answer: str) -> list[str]:
        if not self._pool or self._pool_emb is None:
            return []
        a = self._embed([answer])
        if a is None:
            return []
        try:
            import numpy as np
            sims = (self._pool_emb @ a[0])  # embeddings normalisés -> cosinus
            order = np.argsort(-sims)
            out = []
            for i in order:
                s = float(sims[i])
                if s > self.sim_high or s < self.sim_low:
                    continue
                out.append(self._pool[int(i)])
            return out
        except Exception:
            return []

    # ----------------------------------------------------- numeric answers
    @staticmethod
    def _numeric_distractors(answer: str, n: int) -> list[str]:
        """Distracteurs pour une réponse numérique (ex. '32 bits' -> '64 bits')."""
        m = re.search(r"(\d+(?:[.,]\d+)?)", answer)
        if not m:
            return []
        num_str = m.group(1)
        unit = (answer[:m.start()] + answer[m.end():]).strip()
        try:
            val = float(num_str.replace(",", "."))
        except ValueError:
            return []
        is_int = "." not in num_str and "," not in num_str
        cands, seen = [], {answer.strip().lower()}
        for factor in (2, 0.5, 4, 0.25, 3):
            v = val * factor
            if v <= 0:
                continue
            token = str(int(v)) if is_int and v == int(v) else f"{v:.2f}".rstrip("0").rstrip(".")
            out = f"{token} {unit}".strip()
            if out.lower() not in seen:
                seen.add(out.lower())
                cands.append(out)
            if len(cands) >= n:
                break
        return cands

    # -------------------------------------------------------------- generate
    def generate(self, answer: str, context: str = "", n: int = 3) -> list[str]:
        answer = _norm(answer)
        # Réponse numérique : distracteurs numériques dédiés (plus pertinents).
        if any(ch.isdigit() for ch in answer):
            nums = self._numeric_distractors(answer, n)
            if len(nums) >= n:
                return nums
        candidates: list[str] = []
        # 1) masked-LM (plausibles, dans le contexte)
        candidates += self._mlm_candidates(answer, context)
        # 2) embeddings sur le pool (sur le thème du cours)
        candidates += self._embedding_candidates(answer)
        # 3) filtrage + déduplication
        chosen: list[str] = []
        seen = {_key(answer)}
        for c in candidates:
            c = _norm(c)
            if _is_trivial(c):
                continue
            k = _key(c)
            if k in seen:
                continue
            if _too_similar_strings(c, answer):
                continue
            if any(_too_similar_strings(c, x) for x in chosen):
                continue
            chosen.append(c)
            seen.add(k)
            if len(chosen) >= n:
                return chosen
        # 4) filet de secours : compléter avec des termes du pool distincts.
        for t in self._pool:
            if len(chosen) >= n:
                break
            k = _key(t)
            if k in seen or _too_similar_strings(t, answer):
                continue
            if any(_too_similar_strings(t, x) for x in chosen):
                continue
            chosen.append(t)
            seen.add(k)
        return chosen
