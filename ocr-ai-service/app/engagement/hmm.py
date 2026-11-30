# -*- coding: utf-8 -*-
"""Modèle de Markov caché (HMM) à émissions gaussiennes (covariance diagonale), écrit en numpy.

Pourquoi le réécrire plutôt qu'utiliser hmmlearn : aucune dépendance de plus, et chaque étape
s'explique en quelques lignes (soutenance). Les calculs sont faits en LOG (log-sum-exp) pour éviter
que les probabilités deviennent trop petites, et VECTORISÉS sur toutes les séances à la fois
(les séquences sont alignées sur la plus longue ; les pas en trop sont masqués).

Paramètres :
  startprob  π[k]     probabilité de commencer une séance dans l'état k
  transmat   A[i, j]  probabilité de passer de l'état i à l'état j d'une diapositive à la suivante
  means, covars       gaussienne (moyenne, variance par variable) des observations dans chaque état

Algorithmes :
  fit           Baum-Welch (EM) : E = forward-backward, M = nouvelles estimations pondérées
  predict_proba forward-backward : P(état k | toute la séance) pour chaque diapositive
  predict       Viterbi : la suite d'états la plus probable
  bic           -2 log L + nb_paramètres × log(N) : pour choisir le nombre d'états
"""
from __future__ import annotations

import numpy as np

LOG_2PI = np.log(2 * np.pi)


def _logsumexp(a: np.ndarray, axis: int) -> np.ndarray:
    m = np.max(a, axis=axis, keepdims=True)
    m = np.where(np.isfinite(m), m, 0.0)
    return np.squeeze(m, axis=axis) + np.log(np.sum(np.exp(a - m), axis=axis))


def _pad(X: np.ndarray, lengths) -> tuple[np.ndarray, np.ndarray]:
    lengths = np.asarray(lengths, dtype=int)
    T, S, d = int(lengths.max()), len(lengths), X.shape[1]
    P = np.zeros((S, T, d))
    M = np.zeros((S, T), dtype=bool)
    pos = 0
    for s, n in enumerate(lengths):
        P[s, :n] = X[pos:pos + n]
        M[s, :n] = True
        pos += n
    return P, M


class GaussianHMM:
    def __init__(self, n_states: int = 2, n_iter: int = 200, tol: float = 1e-4, n_init: int = 3,
                 min_covar: float = 1e-3, seed: int = 42):
        self.n_states, self.n_iter, self.tol, self.n_init = n_states, n_iter, tol, n_init
        self.min_covar, self.seed = min_covar, seed
        self.loglik_history: list[float] = []

    # ── émissions ──────────────────────────────────────────────────────────────
    def _log_emission(self, P: np.ndarray) -> np.ndarray:
        """log N(x | µ_k, σ²_k) pour chaque séance, chaque pas, chaque état : (S, T, K)."""
        diff = P[:, :, None, :] - self.means_[None, None]
        return -0.5 * (np.sum(diff ** 2 / self.covars_[None, None], axis=-1)
                       + np.sum(np.log(self.covars_), axis=-1)[None, None] + P.shape[-1] * LOG_2PI)

    # ── forward-backward ───────────────────────────────────────────────────────
    def _forward_backward(self, P: np.ndarray, M: np.ndarray):
        S, T, _ = P.shape
        K = self.n_states
        logA, logpi = np.log(self.transmat_), np.log(self.startprob_)
        B = self._log_emission(P)
        alpha = np.zeros((S, T, K))
        alpha[:, 0] = logpi[None] + B[:, 0]
        for t in range(1, T):
            new = _logsumexp(alpha[:, t - 1, :, None] + logA[None], axis=1) + B[:, t]
            alpha[:, t] = np.where(M[:, t, None], new, alpha[:, t - 1])       # pas en trop : on recopie
        loglik = _logsumexp(alpha[:, T - 1], axis=1)
        beta = np.zeros((S, T, K))
        for t in range(T - 2, -1, -1):
            new = _logsumexp(logA[None] + (B[:, t + 1] + beta[:, t + 1])[:, None, :], axis=2)
            beta[:, t] = np.where(M[:, t + 1, None], new, 0.0)
        log_gamma = alpha + beta - loglik[:, None, None]
        gamma = np.exp(log_gamma) * M[:, :, None]
        return B, alpha, beta, loglik, gamma

    def _init_params(self, X: np.ndarray, rng: np.random.Generator) -> None:
        from sklearn.cluster import KMeans
        K = self.n_states
        km = KMeans(n_clusters=K, n_init=4, random_state=int(rng.integers(1_000_000))).fit(X)
        self.means_ = km.cluster_centers_.copy()
        var = X.var(axis=0) + self.min_covar
        self.covars_ = np.array([X[km.labels_ == k].var(axis=0) + self.min_covar
                                 if np.sum(km.labels_ == k) > 1 else var for k in range(K)])
        self.startprob_ = np.full(K, 1.0 / K)
        A = np.full((K, K), 0.2 / max(K - 1, 1))
        np.fill_diagonal(A, 0.8)
        self.transmat_ = A

    def fit(self, X: np.ndarray, lengths) -> "GaussianHMM":
        X = np.asarray(X, dtype=float)
        P, M = _pad(X, lengths)
        rng = np.random.default_rng(self.seed)
        best = None
        for _ in range(self.n_init):
            self._init_params(X, rng)
            history = []
            for _ in range(self.n_iter):
                B, alpha, beta, loglik, gamma = self._forward_backward(P, M)
                history.append(float(loglik.sum()))
                # M-step : départ, transitions, gaussiennes
                logA = np.log(self.transmat_)
                xi = np.zeros((self.n_states, self.n_states))
                for t in range(P.shape[1] - 1):
                    lx = (alpha[:, t, :, None] + logA[None] + (B[:, t + 1] + beta[:, t + 1])[:, None, :]
                          - loglik[:, None, None])
                    xi += np.sum(np.exp(lx) * M[:, t + 1, None, None], axis=0)
                self.startprob_ = np.clip(gamma[:, 0].sum(axis=0) / gamma[:, 0].sum(), 1e-6, None)
                self.startprob_ /= self.startprob_.sum()
                self.transmat_ = np.clip(xi / np.maximum(xi.sum(axis=1, keepdims=True), 1e-12), 1e-6, None)
                self.transmat_ /= self.transmat_.sum(axis=1, keepdims=True)
                w = gamma.reshape(-1, self.n_states)
                flat = P.reshape(-1, P.shape[-1])
                tot = np.maximum(w.sum(axis=0), 1e-12)
                self.means_ = (w.T @ flat) / tot[:, None]
                self.covars_ = np.array([(w[:, k, None] * (flat - self.means_[k]) ** 2).sum(axis=0) / tot[k]
                                         for k in range(self.n_states)]) + self.min_covar
                if len(history) > 1 and abs(history[-1] - history[-2]) < self.tol * max(1.0, abs(history[-2])):
                    break
            final = float(self._forward_backward(P, M)[3].sum())
            if best is None or final > best[0]:
                best = (final, self.startprob_.copy(), self.transmat_.copy(), self.means_.copy(),
                        self.covars_.copy(), history)
        _, self.startprob_, self.transmat_, self.means_, self.covars_, self.loglik_history = best
        self.n_obs_ = len(X)
        return self

    # ── utilisation ────────────────────────────────────────────────────────────
    def score(self, X: np.ndarray, lengths) -> float:
        P, M = _pad(np.asarray(X, dtype=float), lengths)
        return float(self._forward_backward(P, M)[3].sum())

    def predict_proba(self, X: np.ndarray, lengths) -> np.ndarray:
        P, M = _pad(np.asarray(X, dtype=float), lengths)
        gamma = self._forward_backward(P, M)[4]
        return gamma[M]                                   # remis à plat dans l'ordre d'origine

    def predict(self, X: np.ndarray, lengths) -> np.ndarray:
        """Viterbi : meilleure suite d'états de chaque séance."""
        P, M = _pad(np.asarray(X, dtype=float), lengths)
        S, T, _ = P.shape
        logA, B = np.log(self.transmat_), self._log_emission(P)
        delta = np.log(self.startprob_)[None] + B[:, 0]
        back = np.zeros((S, T, self.n_states), dtype=int)
        for t in range(1, T):
            cand = delta[:, :, None] + logA[None]
            back[:, t] = np.argmax(cand, axis=1)
            new = np.max(cand, axis=1) + B[:, t]
            delta = np.where(M[:, t, None], new, delta)
        out = []
        for s, n in enumerate(M.sum(axis=1)):
            path = np.zeros(n, dtype=int)
            path[-1] = int(np.argmax(delta[s]))
            for t in range(n - 1, 0, -1):
                path[t - 1] = back[s, t, path[t]]
            out.append(path)
        return np.concatenate(out) if out else np.array([], dtype=int)

    def n_parameters(self) -> int:
        K, d = self.means_.shape
        return (K - 1) + K * (K - 1) + 2 * K * d

    def bic(self, X: np.ndarray, lengths) -> float:
        return -2.0 * self.score(X, lengths) + self.n_parameters() * np.log(len(X))

    def to_dict(self) -> dict:
        return {"n_states": self.n_states, "startprob": self.startprob_.tolist(),
                "transmat": self.transmat_.tolist(), "means": self.means_.tolist(), "covars": self.covars_.tolist()}

    @classmethod
    def from_dict(cls, d: dict) -> "GaussianHMM":
        m = cls(n_states=d["n_states"])
        m.startprob_, m.transmat_ = np.array(d["startprob"]), np.array(d["transmat"])
        m.means_, m.covars_ = np.array(d["means"]), np.array(d["covars"])
        return m
