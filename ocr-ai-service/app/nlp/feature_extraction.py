# -*- coding: utf-8 -*-
"""Phase 3 — Feature engineering (modulaire, réutilisé tel quel à l'inférence).

Une phrase du cours est décrite par trois familles de features, combinées dans un
seul objet scikit-learn (`FeatureUnion`) :

1. **Texte — mots** : TF-IDF sur les mots sans mots vides, unigrammes + bigrammes
   (ce dont parle la phrase : « docker », « loss », « word2vec »…).
2. **Texte — caractères** : TF-IDF sur les n-grammes de 3 à 5 caractères du texte
   normalisé (morphologie FR/EN sans lemmatiseur, robuste aux fautes d'OCR, garde
   les petits mots-indices comme « est un », « vs », « is a »).
3. **Structure + surface + indices lexicaux** : ~45 features explicables issues du
   TextBlock de l'OCR (titre, gras, liste, niveau, position…), de la forme du texte
   (longueur, « : » final, « ? », puce, code, URL…) et des indices de la grille
   d'annotation v2.1 (marqueurs de définition, comparaison, étape, avantage,
   inconvénient, usage ; indices du titre de section).

Chaque famille peut être activée/désactivée (`views`) pour l'étude d'ablation du
rapport : texte seul, structure seule, tout.

L'entrée est une liste de dictionnaires (lignes du dataset, ou blocs d'un nouveau
cours transformés par `row_from_block`) : aucune dépendance à pandas.

Usage :
    from app.nlp.feature_extraction import build_features
    feats = build_features(views=("word", "char", "struct"))
    X = feats.fit_transform(rows)          # matrice creuse (n_phrases × n_features)
    feats.get_feature_names_out()          # noms lisibles (interprétation)
"""
from __future__ import annotations

import math
import re

import numpy as np
from scipy import sparse
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.preprocessing import MaxAbsScaler

try:
    from app.nlp.preprocessing import preprocess
except Exception:  # noqa: BLE001
    from preprocessing import preprocess  # type: ignore


# ── Vues texte ───────────────────────────────────────────────────────────────
class TextView(BaseEstimator, TransformerMixin):
    """Extrait une vue texte prétraitée de chaque ligne.

    kind="content" : mots sans mots vides (pour le TF-IDF mots)
    kind="norm"    : texte normalisé complet (pour le TF-IDF caractères)
    """

    def __init__(self, kind: str = "content"):
        self.kind = kind

    def fit(self, X, y=None):
        return self

    def transform(self, X):
        out = []
        for r in X:
            p = preprocess(r.get("text", ""), r.get("language", ""))
            out.append(" ".join(p.content) if self.kind == "content" else p.norm)
        return out


class CrossCourseTfidf(BaseEstimator, TransformerMixin):
    """TF-IDF mots (1-2 grammes) limité au vocabulaire TRANSVERSAL : les mots présents dans au
    moins `min_courses` cours différents de l'entraînement (« définition », « permet », « étape »,
    « exemple »…). Les mots propres à un seul sujet (« docker », « word2vec ») sont écartés :
    ils font apprendre le THÈME d'un cours, pas ce qui rend une phrase importante, et
    n'aident pas sur un cours jamais vu (validation croisée par cours : F1 0,577 → 0,619)."""

    def __init__(self, min_courses: int = 4):
        self.min_courses = min_courses

    def fit(self, X, y=None):
        from collections import defaultdict
        texts = TextView("content").transform(X)
        analyzer = TfidfVectorizer(token_pattern=r"[^ ]+", ngram_range=(1, 2), lowercase=False).build_analyzer()
        courses = defaultdict(set)
        for r, t in zip(X, texts):
            for w in set(analyzer(t)):
                courses[w].add(r.get("source_file") or r.get("course_id") or "")
        vocab = sorted(w for w, c in courses.items() if len(c) >= self.min_courses)
        self.vectorizer_ = TfidfVectorizer(token_pattern=r"[^ ]+", ngram_range=(1, 2), lowercase=False,
                                           sublinear_tf=True, vocabulary=vocab or None).fit(texts)
        return self

    def transform(self, X):
        return self.vectorizer_.transform(TextView("content").transform(X))

    def get_feature_names_out(self, input_features=None):
        return self.vectorizer_.get_feature_names_out()


# ── Indices lexicaux (dérivés de la grille d'annotation v2.1, FR + EN) ──────
def _rx(words: list[str]) -> re.Pattern:
    return re.compile(r"(?:^|\W)(?:" + "|".join(words) + r")(?=$|\W)", re.I)


CUES = {
    "cue_definition": _rx([r"is an?", r"are", r"means", r"refers to", r"is defined as", r"est une?", r"sont",
                           r"désigne", r"consiste", r"signifie", r"permet de", r"sert à", r"a pour (?:rôle|mission)"]),
    "cue_comparison": _rx([r"vs\.?", r"versus", r"unlike", r"whereas", r"more than", r"less than", r"similar",
                           r"same as", r"contrairement", r"alors que", r"plus que", r"moins que", r"similaire",
                           r"par rapport"]),
    "cue_process": _rx([r"first", r"then", r"next", r"finally", r"step", r"stop when", r"d'abord", r"ensuite",
                        r"puis", r"enfin", r"étape", r"to compute", r"pour calculer"]),
    "cue_disadvantage": _rx([r"drawbacks?", r"limitations?", r"disadvantages?", r"problems?", r"risks?",
                             r"hard to", r"difficult", r"not appropriate", r"inconvénients?", r"limites?",
                             r"problèmes?", r"risques?", r"difficile", r"pas garanti", r"contre-productif"]),
    "cue_advantage": _rx([r"advantages?", r"benefits?", r"best", r"better", r"easier", r"effective", r"improves?",
                          r"avantages?", r"meilleure?", r"améliore", r"renforce", r"évite", r"réduit", r"efficace"]),
    "cue_application": _rx([r"used for", r"used in", r"applied to", r"applications?", r"use cases?",
                            r"utilisée? pour", r"utilisée? dans", r"appliquée? à", r"cas d'usage"]),
}
SECTION_CUES = {
    "sec_advantage": _rx([r"advantages?", r"avantages?", r"benefits?"]),
    "sec_disadvantage": _rx([r"drawbacks?", r"limit(?:e|ation)s?", r"inconvénients?", r"disadvantages?"]),
    "sec_application": _rx([r"applications?", r"usages?", r"use cases?"]),
    "sec_comparison": _rx([r"vs\.?", r"versus", r"comparison", r"comparaison"]),
    "sec_definition": _rx([r"what is", r"qu'est[- ]ce", r"définition", r"definition", r"lexique"]),
    "sec_generic": _rx([r"introduction", r"conclusion", r"remarks?", r"example", r"exemple", r"plan",
                        r"méthode", r"method", r"principle"]),
}
_PRONOUN_START = re.compile(r"^(?:il|elle|ils|elles|cela|ceci|ce|cette|ces|it|they|this|these|those)\b", re.I)
_CODE_CHARS = re.compile(r"[{};=<>]|\(\)|//|::")
BLOCK_TYPES = ["paragraph", "list", "chapter_title", "subchapter_title", "example", "definition"]


def _f(r: dict, key: str, default: float = 0.0) -> float:
    try:
        return float(r.get(key, default) or default)
    except (TypeError, ValueError):
        return default


class StructuralFeatures(BaseEstimator, TransformerMixin):
    """Features structurelles, de surface et lexicales (toutes explicables)."""

    def fit(self, X, y=None):
        return self

    def _row(self, r: dict) -> dict:
        raw = r.get("text", "") or ""
        p = preprocess(raw, r.get("language", ""))
        t = p.clean
        sec = r.get("section_title", "") or ""
        bt = (r.get("block_type") or "").lower()
        n = max(len(t), 1)
        colon = t.find(":")
        first = t.lstrip()[:1]
        feats = {
            # structure (TextBlock OCR)
            "is_title": _f(r, "is_title") or float("title" in bt),
            "is_bold": _f(r, "is_bold"),
            "indent_level": _f(r, "indent_level"),
            "position_in_section": _f(r, "position_in_section"),
            "position_in_course": _f(r, "position_in_course"),
            "n_merged_blocks": _f(r, "n_merged_blocks", 1.0),
            **{f"block_{b}": float(bt == b) for b in BLOCK_TYPES},
            "lang_fr": float((r.get("language") or "") == "fr"),
            # surface
            "log_chars": math.log1p(len(t)),
            "n_tokens": float(len(p.tokens)),
            "ratio_content": len(p.content) / max(len(p.tokens), 1),
            "ends_colon": float(t.rstrip().endswith(":")),
            "ends_question": float(t.rstrip().endswith("?")),
            "ends_period": float(t.rstrip().endswith((".", "!", ";"))),
            "starts_upper": float(first.isupper()),
            "starts_lower": float(first.islower()),
            "starts_pronoun": float(bool(_PRONOUN_START.match(t))),
            "colon_head": float(0 < colon <= 40),          # forme « X : explication »
            "has_number": float(any(c.isdigit() for c in t)),
            "ratio_digits": sum(c.isdigit() for c in t) / n,
            "ratio_upper": sum(c.isupper() for c in t) / n,
            "has_parentheses": float("(" in t),
            "code_score": float(len(_CODE_CHARS.findall(t))),
            **{f"had_{k[4:]}": float(v) for k, v in p.flags.items()},
            # indices lexicaux (grille v2.1)
            **{k: float(bool(rx.search(t))) for k, rx in CUES.items()},
            **{k: float(bool(rx.search(sec))) for k, rx in SECTION_CUES.items()},
            "section_empty": float(not sec.strip()),
            "same_as_section": float(t.strip().lower() == sec.strip().lower()),
        }
        return feats

    def transform(self, X):
        return sparse.csr_matrix(np.array([list(self._row(r).values()) for r in X], dtype=float))

    def get_feature_names_out(self, input_features=None):
        # les noms sont les clés de _row (ordre stable) : calculés sur une ligne factice
        return np.array(list(self._row({"text": "x"}).keys()), dtype=object)


# ── Assemblage ──────────────────────────────────────────────────────────────
def build_features(views: tuple[str, ...] = ("word", "char", "struct")) -> Pipeline:
    """Construit l'extracteur de features.

    views : sous-ensemble de {"word", "char", "struct"} (étude d'ablation).
    Le MaxAbsScaler final met toutes les colonnes sur [-1, 1] sans casser la
    matrice creuse (nécessaire pour LogReg / SVM, sans effet pour RandomForest).
    """
    parts = []
    if "word" in views:
        parts.append(("word", Pipeline([
            ("view", TextView("content")),
            ("tfidf", TfidfVectorizer(token_pattern=r"[^ ]+", ngram_range=(1, 2), min_df=2,
                                      sublinear_tf=True, lowercase=False)),
        ])))
    if "char" in views:
        parts.append(("char", Pipeline([
            ("view", TextView("norm")),
            ("tfidf", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=2,
                                      sublinear_tf=True, max_features=20000, lowercase=False)),
        ])))
    if "xword" in views:                    # mots transversaux (présents dans ≥ 4 cours)
        parts.append(("xword", CrossCourseTfidf()))
    if "struct" in views:
        parts.append(("struct", StructuralFeatures()))
    if "wv" in views:                       # plongements lexicaux pré-entraînés, locaux (app/nlp/wordvectors.py)
        from app.nlp.wordvectors import WordVectorFeatures
        parts.append(("wv", WordVectorFeatures()))
    if "emb" in views:                      # embeddings de phrases locaux (app/nlp/embeddings.py)
        from app.nlp.embeddings import EmbeddingFeatures
        parts.append(("emb", EmbeddingFeatures()))
    if not parts:
        raise ValueError("views vide")
    return Pipeline([("union", FeatureUnion(parts)), ("scale", MaxAbsScaler())])


def feature_names(features: Pipeline) -> list[str]:
    """Noms lisibles des colonnes, préfixés par la famille (word__, char__, struct__)."""
    union: FeatureUnion = features.named_steps["union"]
    names: list[str] = []
    for name, tr in union.transformer_list:
        if isinstance(tr, Pipeline):
            voc = tr.named_steps["tfidf"].get_feature_names_out()
            names += [f"{name}__{v}" for v in voc]
        else:
            names += [f"{name}__{v}" for v in tr.get_feature_names_out()]
    return names


def row_from_block(block: dict, *, language: str = "", section_title: str = "",
                   position_in_section: float = 0.0, position_in_course: float = 0.0) -> dict:
    """Adapte un TextBlock de l'OCR (structured_content) au format d'une ligne du dataset,
    pour classer un NOUVEAU cours avec exactement les mêmes features (Phase 7)."""
    bt = str(block.get("type") or block.get("block_type") or "paragraph")
    return {
        "text": block.get("text") or block.get("content") or "",
        "language": language,
        "section_title": section_title,
        "block_type": bt,
        "is_title": "1" if "title" in bt else "0",
        "is_bold": "1" if block.get("is_bold") or block.get("bold") else "0",
        "indent_level": block.get("level") or block.get("indent_level") or 0,
        "position_in_section": position_in_section,
        "position_in_course": position_in_course,
        "n_merged_blocks": 1,
    }
