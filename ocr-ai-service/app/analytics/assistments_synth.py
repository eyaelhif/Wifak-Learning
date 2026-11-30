# -*- coding: utf-8 -*-
"""Données INVENTÉES au format ASSISTments 2009-2010 « skill builder ».

Sert uniquement à vérifier que `validate_assistments.py` tourne de bout en bout quand le
vrai fichier n'est pas encore téléchargé. Les scores obtenus sur ces données n'ont
AUCUNE valeur : ne jamais les présenter comme des résultats.

Mécanisme simulé (proche de BKT, avec niveau propre à l'élève et difficulté des questions) :
l'élève connaît ou non la compétence ; il peut l'apprendre après chaque réponse ;
s'il la connaît il réussit sauf étourderie, sinon il peut deviner ; la difficulté de la
question et le niveau de l'élève modulent ces probabilités. Comme dans le tuteur réel,
une série de compétences s'arrête après 3 bonnes réponses d'affilée (ou 10 à 40 questions).
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def _sig(x):
    return 1 / (1 + np.exp(-x))


def make_synthetic(n_students: int = 800, n_skills: int = 20, seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    skills = [f"Competence {i + 1}" for i in range(n_skills)]
    p_init = rng.uniform(0.1, 0.6, n_skills)
    p_learn = rng.uniform(0.05, 0.3, n_skills)
    problems = {s: rng.normal(0, 1, 25) for s in range(n_skills)}
    rows, order = [], 1_000_000
    for u in range(n_students):
        ability = rng.normal(0, 1)
        for s in rng.choice(n_skills, size=int(rng.integers(2, 9)), replace=False):
            known = rng.random() < _sig(np.log(p_init[s] / (1 - p_init[s])) + 0.8 * ability)
            streak, limit = 0, int(rng.integers(10, 41))
            for _ in range(limit):
                pid = int(rng.integers(25))
                b = problems[s][pid]
                if known:
                    p = 1 - _sig(-2.5 + 0.6 * b - 0.3 * ability)        # étourderie
                else:
                    p = _sig(-1.2 - 0.6 * b + 0.4 * ability)             # deviner
                c = int(rng.random() < p)
                order += int(rng.integers(1, 5))
                rows.append((order, u + 70_000, 900_000 + s * 100 + pid, s + 1, skills[s], c, 1,
                             "choose_1" if pid % 3 == 0 else "algebra"))
                streak = streak + 1 if c else 0
                if streak >= 3:
                    break
                if not known and rng.random() < p_learn[s] * (1 + 0.3 * ability):
                    known = True
    df = pd.DataFrame(rows, columns=["order_id", "user_id", "problem_id", "skill_id", "skill_name",
                                     "correct", "original", "answer_type"])
    # comme le fichier réel : une partie des lignes est dupliquée (questions à plusieurs compétences)
    dup = df.sample(frac=0.03, random_state=seed)
    return pd.concat([df, dup]).sort_values("order_id").reset_index(drop=True)
