# Modèle du type de connaissance — rapport d'entraînement

Généré le 2026-11-01T00:54:06 · scikit-learn 1.6.1 · durée 45 s

## Données et schéma de classes

- Phrases IMPORTANT (grille v2.1), test humain exclu : **567**, 20 documents
- Effectifs fins : DEFINITION 127 · FACT 220 · PROCESS 104 · COMPARISON 10 · ADVANTAGE 45 · DISADVANTAGE 33 · APPLICATION 28
- Règle fixée à l'avance : une classe est apprise seule si elle a ≥ 15 exemples (≈ 3 par pli) ; sinon regroupement :
  ADVANTAGE + DISADVANTAGE → **EVALUATION** ; COMPARISON, APPLICATION → **FACT**
- Classes : FACT 258 (46 %) · DEFINITION 127 (22 %) · PROCESS 104 (18 %) · EVALUATION 78 (14 %)
- Hold-out 80/20 par document : 454 / 113 ; documents de test : Chap1_Introduction_Big_Data.pdf, Chapitre 3.pdf, SentimentAnalysis_Data.pdf, SonarQube.pdf

## 1. Comparaison (CV par document, 5 plis, sur les 80 %)

| Candidat | F1 macro (moy. ± écart-type) | Accuracy | κ | F1 DEFINITION | F1 FACT | F1 PROCESS | F1 EVALUATION |
|---|---|---|---|---|---|---|---|
| linsvm_C0.1 · struct | 0.491 ± 0.057 | 52.2 % | 0.308 | 59.4 % | 54.9 % | 36.6 % | 48.1 % |
| regles_grille_v2.1 **← retenu** | 0.487 ± 0.071 | 58.8 % | 0.374 | 64.0 % | 64.1 % | 28.6 % | 47.1 % |
| linsvm_C0.3 · struct | 0.486 ± 0.059 | 51.1 % | 0.298 | 58.2 % | 53.7 % | 35.1 % | 50.0 % |
| linsvm_C0.1 · xword+struct | 0.479 ± 0.038 | 50.9 % | 0.288 | 56.1 % | 55.0 % | 33.8 % | 48.4 % |
| linsvm_C0.3 · xword+struct | 0.477 ± 0.051 | 50.4 % | 0.286 | 53.2 % | 54.3 % | 36.7 % | 49.3 % |
| linsvm_C1 · struct | 0.476 ± 0.052 | 50.4 % | 0.289 | 55.3 % | 54.6 % | 34.6 % | 48.5 % |
| logreg_C0.3 · xword+struct | 0.473 ± 0.057 | 47.4 % | 0.285 | 58.9 % | 45.0 % | 37.4 % | 48.2 % |
| logreg_C1 · xword+struct | 0.471 ± 0.060 | 47.6 % | 0.283 | 57.7 % | 47.2 % | 37.6 % | 46.7 % |
| logreg_C0.3 · word+struct | 0.470 ± 0.053 | 49.3 % | 0.288 | 59.2 % | 50.0 % | 41.0 % | 40.6 % |
| linsvm_C1 · xword+struct | 0.460 ± 0.061 | 48.5 % | 0.265 | 52.3 % | 52.0 % | 34.0 % | 48.2 % |
| linsvm_C0.1 · word+struct | 0.455 ± 0.056 | 49.6 % | 0.257 | 56.9 % | 53.2 % | 32.8 % | 41.9 % |
| logreg_C0.3 · struct | 0.455 ± 0.058 | 45.4 % | 0.264 | 59.8 % | 41.4 % | 35.1 % | 45.6 % |
| logreg_C1 · struct | 0.454 ± 0.062 | 45.2 % | 0.257 | 56.4 % | 42.6 % | 36.1 % | 47.1 % |
| logreg_C1 · word+struct | 0.442 ± 0.061 | 46.7 % | 0.231 | 55.6 % | 48.8 % | 35.1 % | 38.2 % |
| logreg_C3 · struct | 0.437 ± 0.058 | 43.6 % | 0.237 | 55.2 % | 41.5 % | 34.3 % | 44.0 % |
| logreg_C3 · xword+struct | 0.436 ± 0.058 | 44.5 % | 0.241 | 54.1 % | 44.3 % | 33.9 % | 44.1 % |
| logreg_C10 · xword+struct | 0.416 ± 0.052 | 41.9 % | 0.210 | 51.9 % | 41.5 % | 30.8 % | 42.7 % |
| logreg_C10 · struct | 0.415 ± 0.060 | 41.0 % | 0.206 | 53.2 % | 38.0 % | 29.8 % | 45.5 % |
| logreg_C3 · word+struct | 0.414 ± 0.054 | 44.3 % | 0.185 | 50.5 % | 48.3 % | 33.1 % | 33.1 % |
| logreg_C10 · word+struct | 0.405 ± 0.050 | 43.6 % | 0.170 | 48.6 % | 48.4 % | 31.0 % | 33.3 % |
| linsvm_C0.3 · word+struct | 0.402 ± 0.044 | 44.1 % | 0.173 | 49.5 % | 49.1 % | 29.2 % | 33.6 % |
| linsvm_C0.1 · all | 0.389 ± 0.047 | 44.7 % | 0.157 | 42.7 % | 52.8 % | 30.2 % | 31.2 % |
| linsvm_C1 · word+struct | 0.389 ± 0.037 | 43.4 % | 0.163 | 48.6 % | 49.4 % | 27.1 % | 31.2 % |
| logreg_C1 · all | 0.382 ± 0.063 | 46.3 % | 0.164 | 47.3 % | 55.0 % | 25.4 % | 27.2 % |
| logreg_C0.3 · all | 0.379 ± 0.053 | 46.0 % | 0.159 | 45.5 % | 55.3 % | 24.1 % | 28.6 % |
| logreg_C10 · all | 0.379 ± 0.055 | 45.2 % | 0.153 | 45.2 % | 53.9 % | 23.3 % | 30.5 % |
| logreg_C3 · all | 0.377 ± 0.065 | 44.9 % | 0.147 | 44.9 % | 53.4 % | 25.2 % | 28.6 % |
| linsvm_C0.3 · all | 0.370 ± 0.046 | 43.0 % | 0.129 | 40.0 % | 51.7 % | 27.2 % | 29.4 % |
| linsvm_C1 · all | 0.361 ± 0.043 | 42.5 % | 0.122 | 40.4 % | 51.4 % | 26.0 % | 27.5 % |
| rf_400 · struct | 0.360 ± 0.051 | 50.4 % | 0.188 | 49.3 % | 60.7 % | 14.3 % | 24.7 % |
| rf_400 · xword+struct | 0.357 ± 0.060 | 51.8 % | 0.203 | 50.5 % | 62.7 % | 12.2 % | 22.8 % |
| rf_400 · word+struct | 0.350 ± 0.067 | 52.4 % | 0.188 | 46.9 % | 64.0 % | 10.8 % | 19.4 % |
| rf_400 · all | 0.297 ± 0.073 | 50.7 % | 0.137 | 38.6 % | 64.4 % | 8.1 % | 8.3 % |
| baseline_majoritaire | 0.156 ± 0.030 | 46.5 % | 0.000 | 0.0 % | 63.5 % | 0.0 % | 0.0 % |

Règle de choix fixée à l'avance : meilleur F1 macro moyen ; en cas d'écart < 0,01, le candidat le plus simple (règles, puis régression logistique, puis jeu de features le plus simple).

### Meilleur modèle supervisé (linsvm_C0.1 · struct) : analyses complémentaires

| Validation croisée | F1 macro | κ |
|---|---|---|
| par document, 4 classes | 0.497 | 0.308 |
| aléatoire (mêmes cours), 4 classes | 0.545 | 0.387 |
| par document, schéma fin à 7 classes | 0.353 | 0.272 |
| règles, schéma fin à 7 classes | 0.422 | 0.370 |

Schéma fin (supervisé), F1 par classe : DEFINITION 58.4 % (n=113) · FACT 45.1 % (n=179) · PROCESS 35.1 % (n=65) · COMPARISON 0.0 % (n=6) · ADVANTAGE 37.1 % (n=37) · DISADVANTAGE 52.9 % (n=28) · APPLICATION 18.2 % (n=26)

Ablation (CV par document) :

| Features | F1 macro |
|---|---|
| texte seul (mots + caractères) | 0.336 ± 0.048 |
| mots seuls | 0.271 ± 0.035 |
| structure + indices seuls | 0.491 ± 0.057 |
| mots + structure | 0.455 ± 0.056 |
| tout | 0.389 ± 0.047 |

## 2. Hold-out 20 % (documents jamais vus)

| | Accuracy | F1 macro | κ |
|---|---|---|---|
| regles_grille_v2.1 **(retenu)** | 44.2 % | 0.382 | 0.185 |
| linsvm_C0.1 · struct | 50.4 % | 0.452 | 0.259 |
| baseline classe majoritaire | 41.6 % | 0.147 | — |

Candidat retenu (regles_grille_v2.1) :

| Classe | Précision | Rappel | F1 | Support |
|---|---|---|---|---|
| DEFINITION | 38.5 % | 71.4 % | 50.0 % | 14 |
| FACT | 46.5 % | 70.2 % | 55.9 % | 47 |
| PROCESS | 60.0 % | 7.7 % | 13.6 % | 39 |
| EVALUATION | 36.4 % | 30.8 % | 33.3 % | 13 |

| réel \ prédit | DEFINITION | FACT | PROCESS | EVALUATION |
|---|---|---|---|---|
| **DEFINITION** | 10 | 4 | 0 | 0 |
| **FACT** | 9 | 33 | 2 | 3 |
| **PROCESS** | 3 | 29 | 3 | 4 |
| **EVALUATION** | 4 | 5 | 0 | 4 |

## 3. Test humain (phrases jugées IMPORTANT par l'humaine, rounds 2 + 3)

124 phrases seulement : résultat indicatif (intervalle de confiance très large).

| Comparaison avec l'humaine | n | Accuracy | F1 macro | κ |
|---|---|---|---|---|
| regles_grille_v2.1 **(retenu)** | 124 | 52.4 % | 0.352 | 0.307 |
| linsvm_C0.1 · struct | 124 | 43.5 % | 0.355 | 0.198 |

| réel \ prédit | DEFINITION | FACT | PROCESS | EVALUATION |
|---|---|---|---|---|
| **DEFINITION** | 24 | 4 | 0 | 0 |
| **FACT** | 5 | 40 | 0 | 1 |
| **PROCESS** | 9 | 24 | 0 | 0 |
| **EVALUATION** | 8 | 8 | 0 | 1 |

## 4. Interprétation du meilleur modèle supervisé (linsvm_C0.1 · struct)

**DEFINITION** : `struct__colon_head` (0.815), `struct__cue_definition` (0.55), `struct__sec_definition` (0.519), `struct__block_definition` (0.305), `struct__had_bullet` (0.287), `struct__had_pictogram` (0.192), `struct__sec_comparison` (0.177), `struct__had_enum` (0.169)

**EVALUATION** : `struct__sec_disadvantage` (0.858), `struct__cue_advantage` (0.847), `struct__sec_advantage` (0.783), `struct__cue_disadvantage` (0.444), `struct__cue_comparison` (0.268), `struct__starts_pronoun` (0.249), `struct__position_in_course` (0.186), `struct__ends_period` (0.061)

**FACT** : `struct__sec_application` (0.465), `struct__ends_colon` (0.373), `struct__position_in_section` (0.282), `struct__had_citation` (0.236), `struct__has_number` (0.224), `struct__n_tokens` (0.22), `struct__cue_application` (0.168), `struct__n_merged_blocks` (0.111)

**PROCESS** : `struct__cue_process` (0.763), `struct__had_url` (0.517), `struct__had_enum` (0.356), `struct__sec_generic` (0.304), `struct__ratio_upper` (0.299), `struct__has_parentheses` (0.238), `struct__had_arrow` (0.208), `struct__ratio_digits` (0.206)

## Fichiers

- `model.joblib` : candidat retenu (regles_grille_v2.1), chargé par le prédicteur
- `model_supervise.joblib` : meilleur modèle supervisé (linsvm_C0.1 · struct), pour comparaison
- `metadata.json`, `cv_results.csv`, `confusion_holdout.png`, `confusion_test_humain.png`