# -*- coding: utf-8 -*-
"""Plongements lexicaux (word embeddings) pré-entraînés, 100 % locaux — vue « wv ».

Source : les vecteurs des modèles spaCy `fr_core_news_md` et `en_core_web_md` (v3.8.0,
licence MIT ; 300 dimensions, 20 000 vecteurs appris sur de grands corpus web, ~400 000 mots
français et ~340 000 mots anglais rattachés). Ils ont été extraits UNE fois des archives
officielles publiées sur GitHub (explosion/spacy-models) dans `models/embeddings/wordvec_*.npz` :
à l'usage, seul numpy est nécessaire (pas de spaCy, pas de réseau, aucune donnée envoyée).

Pourquoi : le TF-IDF ne connaît que les mots vus dans NOS cours (« conteneur » et « machine
virtuelle » n'ont rien en commun pour lui). Ces vecteurs viennent d'un apprentissage sur des
milliards de mots : des mots de sens proche ont des vecteurs proches, ce qui aide à
généraliser à un cours dont le vocabulaire n'a jamais été vu.

Représentation d'une phrase (600 dimensions) : moyenne des vecteurs FRANÇAIS de ses mots
(300) et moyenne de leurs vecteurs ANGLAIS (300). Les deux espaces ne sont pas alignés, d'où
deux moitiés ; les cours mélangent souvent les deux langues (termes techniques anglais dans un
cours français), un mot présent dans les deux vocabulaires contribue aux deux moitiés.
Ce n'est pas un modèle génératif : on ne fait que moyenner des vecteurs fixes.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
from sklearn.base import BaseEstimator, TransformerMixin

ROOT = Path(__file__).resolve().parents[2]
DIR = ROOT / "models" / "embeddings"
DIM = 300
_tables: dict[str, tuple[dict, np.ndarray]] = {}


def available() -> bool:
    return all((DIR / f"wordvec_{lang}.npz").exists() for lang in ("fr", "en"))


def _table(lang: str) -> tuple[dict, np.ndarray]:
    if lang not in _tables:
        z = np.load(DIR / f"wordvec_{lang}.npz")
        words = str(z["words"]).split("\n")
        rows = z["rows"]
        vec = z["vectors"].astype(np.float32)
        _tables[lang] = ({w: int(r) for w, r in zip(words, rows)}, vec)
    return _tables[lang]


def sentence_vector(tokens: list[str]) -> np.ndarray:
    out = np.zeros(2 * DIM, dtype=np.float32)
    for k, lang in enumerate(("fr", "en")):
        idx, vec = _table(lang)
        rows = [idx[t] for t in tokens if t in idx]
        if rows:
            v = vec[rows].mean(axis=0)
            n = np.linalg.norm(v)
            out[k * DIM:(k + 1) * DIM] = v / n if n else v
    return out


def coverage(tokens: list[str]) -> float:
    idx_fr, _ = _table("fr")
    idx_en, _ = _table("en")
    return sum(1 for t in tokens if t in idx_fr or t in idx_en) / max(len(tokens), 1)


class WordVectorFeatures(BaseEstimator, TransformerMixin):
    """Vue « wv » pour `build_features` : 600 nombres par phrase (mots pleins, en minuscules)."""

    def fit(self, X, y=None):
        return self

    def transform(self, X):
        from app.nlp.preprocessing import preprocess
        out = np.zeros((len(X), 2 * DIM), dtype=np.float32)
        for i, r in enumerate(X):
            p = preprocess(r.get("text", "") or "", r.get("language", ""))
            toks = [t.lower() for t in (p.content or p.tokens) if t.isalpha()]
            out[i] = sentence_vector(toks)
        return out

    def get_feature_names_out(self, input_features=None):
        return np.array([f"fr{i}" for i in range(DIM)] + [f"en{i}" for i in range(DIM)], dtype=object)
