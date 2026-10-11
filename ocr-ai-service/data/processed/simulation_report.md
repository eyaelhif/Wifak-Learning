# Évaluation par simulation — maîtrise (Phase 10) et quiz adaptatif (Phase 11)

**Données SIMULÉES** (aucun vrai apprenant). Hypothèses : voir `app/analytics/simulate.py` (Rasch + 25 % de hasard, apprentissage +0,15 après une erreur corrigée, +0,05 après une réussite).
150 apprenants simulés, 6 sessions de 8 questions ; moyenne ± écart-type sur 5 répétitions (graines 1 à 5) : un seul tirage ne suffit pas, les écarts entre politiques sont de l'ordre du bruit d'un tirage à l'autre.

## banque réelle (25 questions validées, 24 concepts)

| Mesure | Quiz adaptatif | Quiz aléatoire |
|---|---|---|
| Part des questions sur des concepts réellement faibles | 46.0 % ± 0.6 | 43.8 % ± 1.0 |
| Spearman maîtrise estimée (Rasch) ↔ vraie maîtrise | 0.365 ± 0.025 | 0.418 ± 0.017 |
| Spearman v1 (réussite lissée + récence, sans difficulté) | 0.352 ± 0.024 | 0.404 ± 0.014 |
| Spearman taux de réussite brut (référence) | 0.357 ± 0.024 | 0.389 ± 0.015 |
| Détection des concepts faibles : précision | 55.8 % ± 1.1 | 60.1 % ± 1.1 |
| Détection des concepts faibles : rappel | 52.3 % ± 2.8 | 57.8 % ± 1.5 |
| Gain de maîtrise sur les concepts initialement faibles (θ) | +0.186 ± 0.004 | +0.176 ± 0.003 |
| Concepts initialement faibles encore faibles à la fin | 88.2 % ± 0.6 | 89.2 % ± 1.0 |

## banque synthétique (20 concepts × 6 questions)

| Mesure | Quiz adaptatif | Quiz aléatoire |
|---|---|---|
| Part des questions sur des concepts réellement faibles | 41.2 % ± 2.8 | 41.3 % ± 2.6 |
| Spearman maîtrise estimée (Rasch) ↔ vraie maîtrise | 0.369 ± 0.027 | 0.404 ± 0.023 |
| Spearman v1 (réussite lissée + récence, sans difficulté) | 0.373 ± 0.022 | 0.387 ± 0.021 |
| Spearman taux de réussite brut (référence) | 0.342 ± 0.029 | 0.351 ± 0.024 |
| Détection des concepts faibles : précision | 49.2 % ± 2.5 | 51.9 % ± 1.2 |
| Détection des concepts faibles : rappel | 61.7 % ± 3.6 | 59.9 % ± 0.8 |
| Gain de maîtrise sur les concepts initialement faibles (θ) | +0.255 ± 0.006 | +0.239 ± 0.002 |
| Concepts initialement faibles encore faibles à la fin | 83.0 % ± 1.5 | 83.1 % ± 0.6 |

## Lecture

- Le ciblage et la qualité d'estimation ne dépendent pas de l'hypothèse d'apprentissage ;
  le gain de maîtrise, lui, en dépend (il est donc indicatif).
- Un écart plus petit que les écarts-types n'est pas une différence démontrée.
- À refaire sur de vraies réponses dès que l'application sera utilisée (les mêmes fonctions lisent la base `storage/analytics/answers.sqlite`).