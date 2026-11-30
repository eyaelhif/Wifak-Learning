# -*- coding: utf-8 -*-
"""Classificateur HYBRIDE du type de connaissance : règles expertes + régression logistique.

Même interface que les autres modèles du projet (`predict(rows)` -> 4 classes), plus `explain(rows)`
qui donne la trace de chaque décision. Les règles (`app/ml/rules.py`) ne sont pas modifiées : le moteur
lit leur décision détaillée (`rule_decision`).

Décision (seuils choisis sur la validation, jamais sur le test) :
  1. règle FORTE (précision mesurée ≥ `strong_precision` sur les lignes humaines d'entraînement) et
     sans contradiction :
       - le ML est d'accord                      -> RULES ;
       - désaccord, confiance ML ≥ `tau_override` -> MACHINE_LEARNING, à vérifier ;
       - désaccord, ML moins sûr                 -> RULES, à vérifier ;
  2. règle faible, par défaut (FACT par élimination) ou contradictoire :
       - confiance ML ≥ `tau_ml`                 -> MACHINE_LEARNING ;
       - sinon ABSTENTION : la classe des règles est gardée (le quiz a toujours une classe), marquée
         « à vérifier ».
La confiance ML n'est pas `predict_proba` brut : les scores sont recalibrés par une température
apprise sur des prédictions hors pli (par document).
"""
from __future__ import annotations

import numpy as np
from sklearn.base import BaseEstimator, ClassifierMixin
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.preprocessing import MaxAbsScaler

from app.ml.rules import COARSE, rule_decision
from app.nlp.feature_extraction import StructuralFeatures, TextView
from app.nlp.type_features import RuleOutputFeatures, TypeCueFeatures

LABELS = ["DEFINITION", "FACT", "PROCESS", "EVALUATION"]
DEFAULT_ML = {"word_ngram": (1, 2), "word_min_df": 2, "char_ngram": (3, 5), "char_min_df": 2,
              "w_word": 1.0, "w_char": 1.0, "rule_feats": False, "C": 1.0, "class_weight": "balanced"}
SEED = 42


def build_ml(params: dict | None = None) -> Pipeline:
    """TF-IDF mots + TF-IDF caractères + indices (structure, type) -> régression logistique multiclasse."""
    p = {**DEFAULT_ML, **(params or {})}
    feats = FeatureUnion([
        ("word", Pipeline([("view", TextView("content")),
                           ("tfidf", TfidfVectorizer(token_pattern=r"[^ ]+", ngram_range=tuple(p["word_ngram"]),
                                                     min_df=p["word_min_df"], sublinear_tf=True, lowercase=False))])),
        ("char", Pipeline([("view", TextView("norm")),
                           ("tfidf", TfidfVectorizer(analyzer="char_wb", ngram_range=tuple(p["char_ngram"]),
                                                     min_df=p["char_min_df"], sublinear_tf=True,
                                                     max_features=20000, lowercase=False))])),
        ("struct", StructuralFeatures()),
        ("cues", TypeCueFeatures()),
        *([("rules", RuleOutputFeatures())] if p["rule_feats"] else []),
    ], transformer_weights={"word": p["w_word"], "char": p["w_char"], "struct": 1.0, "cues": 1.0,
                            **({"rules": 1.0} if p["rule_feats"] else {})})
    # poids des blocs TF-IDF : réglés sur la validation (les 20 000 n-grammes de caractères pèsent
    # sinon beaucoup plus que les ~80 indices explicables pour ~500 phrases d'entraînement)
    clf = LogisticRegression(C=p["C"], class_weight=p["class_weight"], max_iter=5000, solver="lbfgs",
                             random_state=SEED)
    return Pipeline([("features", feats), ("scale", MaxAbsScaler()), ("clf", clf)])


def softmax(z: np.ndarray, temperature: float = 1.0) -> np.ndarray:
    z = np.asarray(z, dtype=float) / max(temperature, 1e-6)
    z = z - z.max(axis=1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(axis=1, keepdims=True)


def fit_temperature(logits: np.ndarray, y: list[str], classes: list[str]) -> float:
    """Température qui minimise la log-vraisemblance négative des prédictions hors pli."""
    idx = np.array([classes.index(v) for v in y])
    grid = np.exp(np.linspace(np.log(0.25), np.log(8.0), 61))
    nll = [-np.mean(np.log(softmax(logits, T)[np.arange(len(idx)), idx] + 1e-12)) for T in grid]
    return float(grid[int(np.argmin(nll))])


def rule_precisions(rows: list[dict], y: list[str], v2: bool = True) -> dict:
    """Précision de chaque test des règles (identifiant -> (précision, n)) sur des lignes étiquetées."""
    acc: dict[str, list[int]] = {}
    for r, lab in zip(rows, y):
        d = rule_decision(r, v2=v2)
        acc.setdefault(d["rule_id"], []).append(int(d["coarse"] == lab))
    return {k: (float(np.mean(v)), len(v)) for k, v in acc.items()}


def decide(rule: dict, ml_label: str, conf: float, strong_rules: set, tau_ml: float, tau_override: float) -> dict:
    strong = rule["rule_id"] in strong_rules and not rule["contradiction"]
    base = {"rule_id": rule["rule_id"], "rule_label": rule["coarse"], "rule_strong": strong,
            "rule_contradiction": rule["contradiction"], "ml_label": ml_label, "ml_confidence": round(conf, 3)}
    if strong:
        if ml_label == rule["coarse"]:
            return {**base, "label": rule["coarse"], "source": "RULES", "abstained": False, "needs_review": False,
                    "reason": "règle fiable, ML d'accord"}
        if conf >= tau_override:
            return {**base, "label": ml_label, "source": "MACHINE_LEARNING", "abstained": False,
                    "needs_review": True, "reason": "désaccord avec une règle fiable, ML très confiant"}
        return {**base, "label": rule["coarse"], "source": "RULES", "abstained": False, "needs_review": True,
                "reason": "désaccord, ML pas assez confiant : règle gardée"}
    if conf >= tau_ml:
        return {**base, "label": ml_label, "source": "MACHINE_LEARNING", "abstained": False,
                "needs_review": False, "reason": "règle faible, absente ou contradictoire : ML confiant"}
    return {**base, "label": rule["coarse"], "source": "RULES", "abstained": True, "needs_review": True,
            "reason": "abstention : règle faible et ML incertain, classe des règles gardée"}


class HybridTypeClassifier(BaseEstimator, ClassifierMixin):
    """Règles + régression logistique. Les réglages (`ml_params`, seuils, température, tests forts) sont
    fixés par `app/ml/train_type_hybrid.py` à partir de la validation ; `fit` n'entraîne que le ML."""

    def __init__(self, ml_params: dict | None = None, ia_weight: float = 0.0, temperature: float = 1.0,
                 strong_rules: tuple = (), tau_ml: float = 0.5, tau_override: float = 1.01, rules_v2: bool = True):
        self.ml_params = ml_params
        self.ia_weight = ia_weight
        self.temperature = temperature
        self.strong_rules = strong_rules
        self.tau_ml = tau_ml
        self.tau_override = tau_override
        self.rules_v2 = rules_v2

    def fit(self, X, y, sources=None):
        X, y = list(X), list(y)
        w = np.ones(len(y)) if sources is None else np.array([1.0 if s == "humain" else self.ia_weight
                                                              for s in sources])
        keep = w > 0
        self.ml_ = build_ml(self.ml_params)
        self.ml_.fit([x for x, k in zip(X, keep) if k], [v for v, k in zip(y, keep) if k],
                     clf__sample_weight=w[keep])
        self.classes_ = np.array(LABELS)
        return self

    def ml_scores(self, X) -> tuple[list[str], np.ndarray]:
        logits = self.ml_.decision_function(list(X))
        classes = [str(c) for c in self.ml_.classes_]
        return classes, softmax(logits, self.temperature)

    def explain(self, X) -> list[dict]:
        X = list(X)
        if not X:
            return []
        classes, proba = self.ml_scores(X)
        out = []
        for r, p in zip(X, proba):
            k = int(np.argmax(p))
            rd = rule_decision(r, v2=self.rules_v2)
            d = decide(rd, str(classes[k]), float(p[k]), set(self.strong_rules), self.tau_ml, self.tau_override)
            fine = rd["label"]
            d["subtype"] = fine if COARSE.get(fine) == d["label"] and fine != d["label"] else None
            out.append(d)
        return out

    def predict(self, X):
        return np.array([d["label"] for d in self.explain(X)], dtype=object)
