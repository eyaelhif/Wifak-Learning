# -*- coding: utf-8 -*-
"""Ensemble par vote souple (moyenne des probabilités) de modèles complets.

Pourquoi : la courbe d'apprentissage montre une forte VARIANCE (score d'entraînement ≈ 1,
validation ≈ 0,63, écarts importants d'un cours à l'autre). Un ensemble de modèles de
natures différentes réduit la variance : la régression logistique sur mots + structure et
une forêt aléatoire (ou un gradient boosting) sur la structure seule ne se trompent pas sur
les mêmes phrases (en validation croisée, pas sur les mêmes cours).

Les essais qui n'ont PAS amélioré le F1 macro en validation croisée par document sont
consignés dans le rapport (régularisation plus forte, L1, seuil de décision optimisé,
features de contexte, gradient boosting seul) : on ne garde que ce qui est mesuré utile.
"""
from __future__ import annotations

import numpy as np
from sklearn.base import BaseEstimator, ClassifierMixin, TransformerMixin, clone


class Dense(BaseEstimator, TransformerMixin):
    """Matrice creuse -> dense (HistGradientBoosting n'accepte pas le creux)."""

    def fit(self, X, y=None):
        return self

    def transform(self, X):
        return X.toarray() if hasattr(X, "toarray") else np.asarray(X)


class SoftVote(BaseEstimator, ClassifierMixin):
    """Vote souple : chaque modèle (pipeline complet, avec ses propres features) donne des
    probabilités, on en fait la moyenne (pondérée). Même interface qu'un classifieur sklearn."""

    def __init__(self, estimators: list, weights: list | None = None):
        self.estimators = estimators
        self.weights = weights

    def fit(self, X, y):
        self.models_ = [(name, clone(est).fit(X, y)) for name, est in self.estimators]
        self.classes_ = self.models_[0][1].classes_
        return self

    def predict_proba(self, X):
        w = self.weights or [1.0] * len(self.models_)
        return sum(wi * m.predict_proba(X) for wi, (_, m) in zip(w, self.models_)) / sum(w)

    def predict(self, X):
        return self.classes_[np.argmax(self.predict_proba(X), axis=1)]

    def member(self, name: str):
        return dict(self.models_)[name]
