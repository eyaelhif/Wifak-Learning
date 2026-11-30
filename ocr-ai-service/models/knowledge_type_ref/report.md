# Modèle du type de connaissance — rapport d'entraînement

Généré le 2026-11-01T00:54:59 · scikit-learn 1.6.1 · durée 25 s

## Données et schéma de classes

- Phrases IMPORTANT (grille v2.1), test humain exclu : **147**, 11 documents
- Effectifs fins : DEFINITION 59 · FACT 38 · PROCESS 18 · COMPARISON 7 · ADVANTAGE 15 · DISADVANTAGE 7 · APPLICATION 3
- Règle fixée à l'avance : une classe est apprise seule si elle a ≥ 15 exemples (≈ 3 par pli) ; sinon regroupement :
  ADVANTAGE + DISADVANTAGE → **EVALUATION** ; COMPARISON, APPLICATION → **FACT**
- Classes : DEFINITION 59 (40 %) · FACT 48 (33 %) · EVALUATION 22 (15 %) · PROCESS 18 (12 %)
- Hold-out 80/20 par document : 118 / 29 ; documents de test : Chapitre 2 - CI-Jenkins.pdf, SentimentAnalysis_Data.pdf, SonarQube.pdf

## 1. Comparaison (CV par document, 5 plis, sur les 80 %)

| Candidat | F1 macro (moy. ± écart-type) | Accuracy | κ | F1 DEFINITION | F1 FACT | F1 PROCESS | F1 EVALUATION |
|---|---|---|---|---|---|---|---|
| linsvm_C0.1 · all | 0.440 ± 0.209 | 45.8 % | 0.160 | 62.9 % | 25.0 % | 22.2 % | 33.3 % |
| linsvm_C0.3 · all | 0.437 ± 0.205 | 44.9 % | 0.148 | 61.8 % | 24.6 % | 22.2 % | 33.3 % |
| linsvm_C1 · all | 0.437 ± 0.205 | 44.9 % | 0.148 | 61.8 % | 24.6 % | 22.2 % | 33.3 % |
| logreg_C3 · all **← retenu** | 0.435 ± 0.221 | 44.9 % | 0.137 | 62.1 % | 14.3 % | 12.5 % | 43.8 % |
| logreg_C10 · all | 0.433 ± 0.221 | 44.1 % | 0.129 | 61.4 % | 16.4 % | 12.5 % | 43.8 % |
| regles_grille_v2.1 | 0.410 ± 0.107 | 62.7 % | 0.424 | 82.7 % | 55.6 % | 16.7 % | 33.3 % |
| logreg_C1 · all | 0.408 ± 0.238 | 44.1 % | 0.119 | 60.7 % | 11.1 % | 12.5 % | 45.2 % |
| logreg_C0.3 · all | 0.405 ± 0.237 | 44.1 % | 0.115 | 60.7 % | 14.3 % | 12.5 % | 41.4 % |
| linsvm_C0.1 · struct | 0.393 ± 0.133 | 61.9 % | 0.438 | 83.3 % | 57.5 % | 44.4 % | 15.4 % |
| logreg_C10 · struct | 0.392 ± 0.139 | 50.8 % | 0.308 | 81.2 % | 45.7 % | 9.8 % | 20.7 % |
| linsvm_C0.3 · struct | 0.388 ± 0.114 | 59.3 % | 0.407 | 83.0 % | 54.1 % | 27.6 % | 28.6 % |
| logreg_C3 · word+struct | 0.383 ± 0.070 | 60.2 % | 0.413 | 83.0 % | 59.1 % | 25.0 % | 20.0 % |
| linsvm_C0.3 · word+struct | 0.378 ± 0.061 | 61.0 % | 0.418 | 82.1 % | 60.9 % | 19.0 % | 21.4 % |
| logreg_C10 · word+struct | 0.377 ± 0.081 | 61.0 % | 0.418 | 82.1 % | 63.0 % | 18.2 % | 14.8 % |
| logreg_C1 · word+struct | 0.374 ± 0.094 | 60.2 % | 0.412 | 81.2 % | 58.1 % | 25.0 % | 26.7 % |
| linsvm_C1 · struct | 0.366 ± 0.060 | 50.0 % | 0.290 | 79.6 % | 42.1 % | 11.8 % | 24.2 % |
| logreg_C0.3 · struct | 0.358 ± 0.093 | 60.2 % | 0.418 | 81.2 % | 60.2 % | 41.4 % | 7.1 % |
| logreg_C1 · struct | 0.357 ± 0.100 | 58.5 % | 0.399 | 81.7 % | 60.2 % | 27.6 % | 12.9 % |
| linsvm_C1 · word+struct | 0.356 ± 0.068 | 58.5 % | 0.372 | 77.9 % | 60.4 % | 11.8 % | 14.3 % |
| linsvm_C0.1 · word+struct | 0.350 ± 0.082 | 59.3 % | 0.391 | 80.8 % | 56.8 % | 26.1 % | 15.4 % |
| logreg_C3 · struct | 0.336 ± 0.095 | 55.1 % | 0.357 | 81.7 % | 55.0 % | 17.6 % | 13.8 % |
| logreg_C0.3 · word+struct | 0.321 ± 0.064 | 57.6 % | 0.370 | 78.4 % | 59.3 % | 24.0 % | 7.1 % |
| logreg_C10 · xword+struct | 0.318 ± 0.043 | 53.4 % | 0.320 | 79.3 % | 53.1 % | 5.3 % | 8.7 % |
| linsvm_C1 · xword+struct | 0.306 ± 0.051 | 51.7 % | 0.297 | 80.0 % | 41.3 % | 5.6 % | 22.2 % |
| logreg_C0.3 · xword+struct | 0.306 ± 0.042 | 61.0 % | 0.400 | 80.0 % | 62.7 % | 9.5 % | 9.1 % |
| linsvm_C0.1 · xword+struct | 0.301 ± 0.046 | 60.2 % | 0.387 | 78.9 % | 61.2 % | 9.5 % | 9.5 % |
| logreg_C1 · xword+struct | 0.294 ± 0.052 | 58.5 % | 0.368 | 78.9 % | 59.3 % | 8.3 % | 9.1 % |
| linsvm_C0.3 · xword+struct | 0.290 ± 0.022 | 57.6 % | 0.364 | 78.9 % | 55.3 % | 7.1 % | 26.1 % |
| logreg_C3 · xword+struct | 0.289 ± 0.059 | 55.9 % | 0.346 | 78.9 % | 58.3 % | 6.5 % | 8.3 % |
| rf_400 · struct | 0.276 ± 0.128 | 37.3 % | -0.011 | 56.3 % | 7.4 % | 23.5 % | 0.0 % |
| rf_400 · word+struct | 0.246 ± 0.159 | 37.3 % | -0.039 | 54.7 % | 7.7 % | 15.4 % | 0.0 % |
| rf_400 · xword+struct | 0.204 ± 0.098 | 36.4 % | -0.048 | 54.3 % | 8.2 % | 0.0 % | 0.0 % |
| rf_400 · all | 0.191 ± 0.098 | 40.7 % | -0.008 | 58.0 % | 4.5 % | 0.0 % | 0.0 % |
| baseline_majoritaire | 0.122 ± 0.097 | 28.8 % | -0.190 | 45.9 % | 0.0 % | 0.0 % | 0.0 % |

Règle de choix fixée à l'avance : meilleur F1 macro moyen ; en cas d'écart < 0,01, le candidat le plus simple (règles, puis régression logistique, puis jeu de features le plus simple).

### Meilleur modèle supervisé (linsvm_C0.1 · all) : analyses complémentaires

| Validation croisée | F1 macro | κ |
|---|---|---|
| par document, 4 classes | 0.359 | 0.160 |
| aléatoire (mêmes cours), 4 classes | 0.496 | 0.425 |
| par document, schéma fin à 7 classes | 0.232 | 0.117 |
| règles, schéma fin à 7 classes | 0.363 | 0.438 |

Schéma fin (supervisé), F1 par classe : DEFINITION 61.7 % (n=49) · FACT 12.0 % (n=34) · PROCESS 22.2 % (n=11) · COMPARISON 0.0 % (n=5) · ADVANTAGE 11.8 % (n=12) · DISADVANTAGE 54.5 % (n=7) · APPLICATION 0.0 % (n=0)

Ablation (CV par document) :

| Features | F1 macro |
|---|---|
| texte seul (mots + caractères) | 0.404 ± 0.194 |
| mots seuls | 0.195 ± 0.087 |
| structure + indices seuls | 0.393 ± 0.133 |
| mots + structure | 0.350 ± 0.082 |
| tout | 0.440 ± 0.209 |

## 2. Hold-out 20 % (documents jamais vus)

| | Accuracy | F1 macro | κ |
|---|---|---|---|
| logreg_C3 · all **(retenu)** | 44.8 % | 0.285 | 0.199 |
| linsvm_C0.1 · all | 44.8 % | 0.280 | 0.182 |
| regles_grille_v2.1 | 58.6 % | 0.465 | 0.389 |
| baseline classe majoritaire | 34.5 % | 0.128 | — |

Candidat retenu (logreg_C3 · all) :

| Classe | Précision | Rappel | F1 | Support |
|---|---|---|---|---|
| DEFINITION | 53.3 % | 80.0 % | 64.0 % | 10 |
| FACT | 45.5 % | 55.6 % | 50.0 % | 9 |
| PROCESS | 0.0 % | 0.0 % | 0.0 % | 7 |
| EVALUATION | 0.0 % | 0.0 % | 0.0 % | 3 |

| réel \ prédit | DEFINITION | FACT | PROCESS | EVALUATION |
|---|---|---|---|---|
| **DEFINITION** | 8 | 2 | 0 | 0 |
| **FACT** | 2 | 5 | 1 | 1 |
| **PROCESS** | 4 | 2 | 0 | 1 |
| **EVALUATION** | 1 | 2 | 0 | 0 |

## 3. Test humain (phrases jugées IMPORTANT par l'humaine, rounds 2 + 3)

124 phrases seulement : résultat indicatif (intervalle de confiance très large).

| Comparaison avec l'humaine | n | Accuracy | F1 macro | κ |
|---|---|---|---|---|
| logreg_C3 · all **(retenu)** | 124 | 33.9 % | 0.271 | 0.079 |
| linsvm_C0.1 · all | 124 | 33.1 % | 0.286 | 0.078 |
| regles_grille_v2.1 | 124 | 52.4 % | 0.352 | 0.307 |

| réel \ prédit | DEFINITION | FACT | PROCESS | EVALUATION |
|---|---|---|---|---|
| **DEFINITION** | 18 | 7 | 1 | 2 |
| **FACT** | 22 | 20 | 1 | 3 |
| **PROCESS** | 13 | 16 | 2 | 2 |
| **EVALUATION** | 5 | 9 | 1 | 2 |

## 4. Interprétation du meilleur modèle supervisé (linsvm_C0.1 · all)

**DEFINITION** : `struct__colon_head` (0.261), `char__ : ` (0.142), `struct__is_bold` (0.098), `char__ing` (0.073), `char__ing ` (0.062), `char__ng ` (0.062), `struct__block_list` (0.058), `char__ning ` (0.056)

**EVALUATION** : `char__ffic` (0.055), `char__ffi` (0.055), `char__diffi` (0.055), `char__iffic` (0.055), `char__iffi` (0.055), `char__ques` (0.054), `char__iques` (0.054), `struct__cue_advantage` (0.051)

**FACT** : `char__in ` (0.071), `char__ur ` (0.067), `char__ger ` (0.062), `char__ger` (0.062), `char__ra ` (0.06), `char__s, ` (0.058), `char__que ` (0.058), `char__neur ` (0.055)

**PROCESS** : `struct__has_parentheses` (0.096), `char__and` (0.071), `char__rée` (0.064), `char__ and ` (0.063), `char__ and` (0.063), `char__and ` (0.061), `char__nt ` (0.06), `word__build` (0.058)

## Fichiers

- `model.joblib` : candidat retenu (logreg_C3 · all), chargé par le prédicteur
- `model_supervise.joblib` : meilleur modèle supervisé (linsvm_C0.1 · all), pour comparaison
- `metadata.json`, `cv_results.csv`, `confusion_holdout.png`, `confusion_test_humain.png`