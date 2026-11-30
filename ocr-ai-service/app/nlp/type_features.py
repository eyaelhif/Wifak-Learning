# -*- coding: utf-8 -*-
"""Indices linguistiques propres au TYPE DE CONNAISSANCE (classificateur hybride, novembre 2026).

Complète `app/nlp/feature_extraction.StructuralFeatures` sans le modifier : le modèle d'importance
enregistré utilise cette classe telle quelle. Toutes les features sont explicables et calculées
seulement à partir du texte, du titre de section et de la structure du bloc (jamais à partir des
colonnes `*_suggested` ni des étiquettes) : aucune fuite possible.

Familles (consigne de la mission) : négation, verbes d'action, connecteurs temporels, connecteurs
logiques, deux-points, numérotation, indices de définition, de comparaison, d'avantage /
d'inconvénient, structure de la phrase et de la section.
"""
from __future__ import annotations

import re

import numpy as np
from scipy import sparse
from sklearn.base import BaseEstimator, TransformerMixin

try:
    from app.ml.rules import _DEF_HEAD_COPULA, _LABEL_HEAD, _STEP_PREFIX, starts_with_action
    from app.nlp.feature_extraction import CUES, SECTION_CUES
    from app.nlp.preprocessing import preprocess
except Exception:  # noqa: BLE001
    raise

_RX = lambda words: re.compile(r"(?i)(?<!\w)(?:" + "|".join(words) + r")(?!\w)")  # noqa: E731
NEGATION = _RX([r"ne\b[\w\s'’-]{0,30}?\b(?:pas|plus|jamais|aucun|aucune|rien|guère)", r"n['’]\w+",
                r"sans", r"aucune?", r"jamais", r"not", r"no", r"never", r"none", r"cannot", r"\w+n['’]t",
                r"without", r"neither", r"nor"])
TEMPORAL = _RX([r"d['’]abord", r"ensuite", r"puis", r"enfin", r"après", r"avant", r"lorsque", r"quand",
                r"une fois", r"jusqu['’]à", r"premièrement", r"deuxièmement", r"finalement", r"first(?:ly)?",
                r"then", r"next", r"finally", r"after(?:wards)?", r"before", r"once", r"until", r"when",
                r"while", r"second(?:ly)?", r"lastly", r"step"])
LOGICAL = _RX([r"donc", r"car", r"parce que", r"puisque", r"cependant", r"mais", r"toutefois", r"pourtant",
               r"ainsi", r"alors", r"en effet", r"par conséquent", r"c['’]est pourquoi", r"therefore",
               r"because", r"however", r"thus", r"hence", r"since", r"but", r"although", r"so that",
               r"consequently"])
COMPARISON_EXTRA = _RX([r"comme", r"tandis que", r"au lieu de", r"compared to", r"rather than", r"instead of",
                        r"differs?", r"diffère", r"différence", r"mieux que", r"pire que", r"same", r"like"])
_ENUM_INLINE = re.compile(r"^\s*(?:[-•▪►➢o*]\s*)?(?:\d{1,2}|[a-zA-Z]|[ivxIVX]{1,4})\s*[.)/]\s+\S")
_IMPERATIVE_EN = re.compile(r"^\s*(?:please\s+)?(?:do not|don't|never)\s+\w+", re.I)
_QUESTION = re.compile(r"\?\s*$")


def _first_word(t: str) -> str:
    w = re.findall(r"[A-Za-zÀ-ÿ'’-]+", t)
    return w[0].lower() if w else ""


class TypeCueFeatures(BaseEstimator, TransformerMixin):
    """Indices du type de connaissance (0/1 ou petits nombres), une ligne = un dict du dataset."""

    def fit(self, X, y=None):
        return self

    def _row(self, r: dict) -> dict:
        raw = r.get("text", "") or ""
        t = preprocess(raw, r.get("language", "")).clean
        sec = r.get("section_title", "") or ""
        colon = t.find(":")
        head = t[:colon].strip() if colon > 0 else ""
        after = t[colon + 1:] if 0 < colon <= 40 else ""
        adv = bool(CUES["cue_advantage"].search(t))
        dis = bool(CUES["cue_disadvantage"].search(t))
        return {
            "neg_any": float(bool(NEGATION.search(t))),
            "neg_count": float(min(len(NEGATION.findall(t)), 3)),
            "action_start": float(starts_with_action(raw) or starts_with_action(t)),
            "action_after_label": float(bool(after) and starts_with_action(after)),
            "imperative_negative": float(bool(_IMPERATIVE_EN.match(t))),
            "temporal_any": float(bool(TEMPORAL.search(t))),
            "temporal_start": float(bool(TEMPORAL.match(t.lstrip()))),
            "logical_any": float(bool(LOGICAL.search(t))),
            "logical_count": float(min(len(LOGICAL.findall(t)), 3)),
            "colon_any": float(colon >= 0),
            "colon_pos": float(colon) / max(len(t), 1) if colon >= 0 else -1.0,
            "colon_head_words": float(len(head.split())) if head else 0.0,
            "colon_head_label": float(bool(head) and bool(_LABEL_HEAD.match(head))),
            "numbered_step": float(bool(_STEP_PREFIX.match(raw))),
            "numbered_inline": float(bool(_ENUM_INLINE.match(raw))),
            "def_copula_head": float(bool(_DEF_HEAD_COPULA.match(t))),
            "def_cue": float(bool(CUES["cue_definition"].search(t))),
            "def_section": float(bool(SECTION_CUES["sec_definition"].search(sec))),
            "cmp_cue": float(bool(CUES["cue_comparison"].search(t))),
            "cmp_extra": float(bool(COMPARISON_EXTRA.search(t))),
            "process_cue": float(bool(CUES["cue_process"].search(t))),
            "adv_cue": float(adv),
            "dis_cue": float(dis),
            "adv_and_dis": float(adv and dis),         # avantage ET inconvénient dans la même phrase
            "adv_section": float(bool(SECTION_CUES["sec_advantage"].search(sec))),
            "dis_section": float(bool(SECTION_CUES["sec_disadvantage"].search(sec))),
            "app_cue": float(bool(CUES["cue_application"].search(t))),
            "question": float(bool(_QUESTION.search(t))),
            "first_word_len": float(min(len(_first_word(t)), 15)),
            "n_words_log": float(np.log1p(len(t.split()))),
            "n_commas": float(min(t.count(","), 6)),
            "is_list_block": float("list" in (r.get("block_type") or "").lower()),
            "section_words": float(min(len(sec.split()), 12)),
        }

    def transform(self, X):
        return sparse.csr_matrix(np.array([list(self._row(r).values()) for r in X], dtype=float))

    def get_feature_names_out(self, input_features=None):
        return np.array(list(self._row({"text": "x"}).keys()), dtype=object)


_RULE_IDS = ["T1_copula", "T1_colon", "T1_section", "T2_comparison", "T3_cue", "T3_action", "T4_text",
             "T4_section", "T5_text", "T5_section", "T6_text", "T6_section", "T7_default"]
_COARSE4 = ["DEFINITION", "FACT", "PROCESS", "EVALUATION"]


class RuleOutputFeatures(BaseEstimator, TransformerMixin):
    """Sortie des règles v2 comme indices du ML (variante du système hybride, choisie ou non par la
    validation) : classe des règles, test qui décide, tests déclenchés, contradiction. Le ML apprend ainsi
    QUAND les règles se trompent, au lieu de les ignorer."""

    def fit(self, X, y=None):
        return self

    def _row(self, r: dict) -> dict:
        from app.ml.rules import rule_decision
        d = rule_decision(r, v2=True)
        return {**{f"rule_class_{c}": float(d["coarse"] == c) for c in _COARSE4},
                **{f"rule_decides_{i}": float(d["rule_id"] == i) for i in _RULE_IDS},
                **{f"rule_fired_{i}": float(i in d["fired"]) for i in _RULE_IDS},
                "rule_contradiction": float(d["contradiction"])}

    def transform(self, X):
        return sparse.csr_matrix(np.array([list(self._row(r).values()) for r in X], dtype=float))

    def get_feature_names_out(self, input_features=None):
        return np.array(list(self._row({"text": "x"}).keys()), dtype=object)
