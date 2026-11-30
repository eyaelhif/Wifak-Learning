# Modèle d'importance — rapport d'entraînement

Généré le 2026-10-15T15:21:12 · scikit-learn 1.6.1 · durée 193 s

## Données

- Fichier : `data\datasets\annotation_v3_labeled.csv` (empreinte eb6bd635dfb8a76c)
- Entraînement + validation : **2304 phrases**, 20 documents — NON_IMPORTANT 2070 (90 %) · IMPORTANT 234 (10 %)
- Test humain (rounds 2 + 3, exclu de l'entraînement) : **80 phrases**
- Hold-out 80/20 par document : 1843 / 461 phrases ; documents de test : AI_Regulation_Standards_and_Frameworks_Building_Guardrails_for_a_Speeding_Car_mindmap_20260312205325.pdf, Chap1_Introduction_Big_Data.pdf, DevOps 3 - Livraison continue_Docker.pdf, Sequence_Modeling_Part1.pdf
- Features du modèle retenu : 48 (jeu « struct·struct » ; familles possibles : TF-IDF mots 1-2 grammes, TF-IDF caractères 3-5, 48 features structurelles et lexicales)

## 1. Comparaison des modèles (validation croisée par document, 5 plis, sur les 80 %)

| Modèle · features | F1 macro (moy. ± écart-type) | Accuracy | κ | F1 IMPORTANT |
|---|---|---|---|---|
| vote_lrs+hgb · struct·struct **← retenu** | 0.666 ± 0.012 | 82.4 % | 0.366 | 45.1 % |
| logreg_C10 · struct | 0.646 ± 0.015 | 80.5 % | 0.322 | 41.4 % |
| logreg_C3 · struct | 0.641 ± 0.016 | 80.5 % | 0.327 | 41.9 % |
| linsvm_C0.3 · struct | 0.639 ± 0.015 | 80.0 % | 0.321 | 41.5 % |
| linsvm_C1 · struct | 0.633 ± 0.057 | 80.3 % | 0.320 | 41.4 % |
| vote_lr+hgb · word+struct·struct | 0.632 ± 0.017 | 88.6 % | 0.318 | 38.1 % |
| vote_lrx+hgb · xword+struct·struct | 0.632 ± 0.042 | 83.3 % | 0.292 | 37.9 % |
| logreg_C0.3 · word+struct | 0.631 ± 0.047 | 85.0 % | 0.279 | 36.1 % |
| logreg_C1 · word+struct | 0.626 ± 0.013 | 87.7 % | 0.296 | 36.4 % |
| linsvm_C0.1 · struct | 0.621 ± 0.055 | 78.7 % | 0.301 | 39.9 % |
| logreg_C1 · struct | 0.621 ± 0.056 | 78.8 % | 0.300 | 39.8 % |
| vote_lr+rf · word+struct·struct | 0.618 ± 0.049 | 89.5 % | 0.264 | 31.7 % |
| linsvm_C0.1 · word+struct | 0.615 ± 0.052 | 87.7 % | 0.251 | 31.8 % |
| logreg_C3 · word+struct | 0.613 ± 0.041 | 88.2 % | 0.244 | 30.7 % |
| logreg_C10 · xword+struct | 0.609 ± 0.052 | 82.3 % | 0.247 | 34.0 % |
| logreg_C10 · word+struct | 0.607 ± 0.036 | 88.5 % | 0.228 | 28.9 % |
| linsvm_C0.3 · word+struct | 0.605 ± 0.030 | 88.5 % | 0.224 | 28.4 % |
| linsvm_C0.3 · xword+struct | 0.605 ± 0.061 | 81.1 % | 0.239 | 33.6 % |
| linsvm_C1 · xword+struct | 0.602 ± 0.053 | 81.5 % | 0.234 | 33.0 % |
| logreg_C3 · xword+struct | 0.602 ± 0.054 | 81.2 % | 0.233 | 32.9 % |
| linsvm_C0.1 · xword+struct | 0.601 ± 0.058 | 80.1 % | 0.234 | 33.4 % |
| logreg_C1 · xword+struct | 0.600 ± 0.057 | 80.0 % | 0.233 | 33.3 % |
| logreg_C0.3 · struct | 0.596 ± 0.059 | 76.1 % | 0.256 | 36.2 % |
| logreg_C0.3 · xword+struct | 0.589 ± 0.053 | 77.4 % | 0.222 | 32.9 % |
| linsvm_C1 · word+struct | 0.589 ± 0.030 | 88.4 % | 0.194 | 25.3 % |
| logreg_C1 · all | 0.565 ± 0.057 | 88.5 % | 0.143 | 19.7 % |
| logreg_C0.3 · all | 0.564 ± 0.053 | 88.3 % | 0.143 | 20.0 % |
| logreg_C3 · all | 0.553 ± 0.051 | 88.4 % | 0.119 | 17.1 % |
| logreg_C10 · all | 0.544 ± 0.042 | 88.3 % | 0.097 | 15.0 % |
| rf_400 · struct | 0.537 ± 0.079 | 90.2 % | 0.115 | 14.2 % |
| linsvm_C1 · all | 0.537 ± 0.032 | 88.2 % | 0.084 | 13.5 % |
| linsvm_C0.3 · all | 0.529 ± 0.037 | 88.2 % | 0.071 | 12.1 % |
| linsvm_C0.1 · all | 0.527 ± 0.037 | 88.0 % | 0.066 | 11.9 % |
| rf_400 · xword+struct | 0.516 ± 0.063 | 89.9 % | 0.064 | 8.8 % |
| rf_400 · word+struct | 0.504 ± 0.039 | 90.3 % | 0.041 | 5.3 % |
| baseline_majoritaire | 0.474 ± 0.014 | 90.4 % | 0.000 | 0.0 % |
| rf_400 · all | 0.474 ± 0.014 | 90.3 % | -0.001 | 0.0 % |
| baseline_regles | 0.196 ± 0.000 | 19.6 % | 0.018 | 18.8 % |

Règle de choix fixée à l'avance : meilleur F1 macro moyen ; en cas d'écart < 0,01, préférence à la régression logistique (probabilités), puis au jeu de features le plus simple.

### Généraliser à un cours jamais vu

| Validation croisée (modèle retenu) | F1 macro | κ |
|---|---|---|
| par document (cours de test jamais vus) | 0.673 | 0.366 |
| aléatoire (mêmes cours en train et en test) | 0.670 | 0.362 |

L'écart mesure la difficulté de passer à un nouveau cours : vocabulaire différent et taux de phrases importantes très variable d'un cours à l'autre. La CV par document est l'estimation honnête pour l'usage réel (un nouveau PDF).

## 2. Étude d'ablation (même protocole, modèle retenu)

| Features | F1 macro |
|---|---|
| texte seul (mots + caractères) | 0.517 ± 0.022 |
| mots seuls | 0.508 ± 0.021 |
| structure + indices seuls | 0.634 ± 0.057 |
| mots + structure | 0.607 ± 0.036 |
| tout | 0.544 ± 0.042 |

## 3. Hold-out 20 % (documents jamais vus) — vote_lrs+hgb · struct·struct

| | Accuracy | F1 macro | κ |
|---|---|---|---|
| **vote_lrs+hgb · struct·struct** | 83.5 % | 0.715 | 0.441 |
| baseline classe majoritaire | 87.6 % | 0.467 | — |
| baseline règles lexicales | 20.4 % | 0.202 | 0.024 |

| Classe | Précision | Rappel | F1 | Support |
|---|---|---|---|---|
| IMPORTANT | 41.0 % | 75.4 % | 53.1 % | 57 |
| NON_IMPORTANT | 96.1 % | 84.7 % | 90.0 % | 404 |

| réel \ prédit | IMPORTANT | NON_IMPORTANT |
|---|---|---|
| **IMPORTANT** | 43 | 14 |
| **NON_IMPORTANT** | 62 | 342 |

## 4. Test humain (80 phrases validées en aveugle, rounds 2 + 3)

Le modèle final (entraîné sur 100 % des données hors test) est comparé aux labels de l'humaine.
Ces phrases viennent des mêmes cours que l'entraînement (d'autres phrases) : ce résultat correspond au régime « cours déjà vus », plus favorable que le hold-out.
Référence : l'accord entre l'annotation IA (grille v2.1) et l'humaine sur les mêmes phrases.

| Comparaison | Accuracy | F1 macro | κ |
|---|---|---|---|
| **modèle vs humaine** | 81.2 % | 0.768 | 0.536 |
| annotation IA v2.1 vs humaine (référence) | 81.2 % | 0.784 | 0.570 |
| modèle vs annotation IA | 72.5 % | 0.680 | 0.364 |

| Classe | Précision | Rappel | F1 | Support |
|---|---|---|---|---|
| IMPORTANT | 68.2 % | 65.2 % | 66.7 % | 23 |
| NON_IMPORTANT | 86.2 % | 87.7 % | 87.0 % | 57 |

| réel \ prédit | IMPORTANT | NON_IMPORTANT |
|---|---|---|
| **IMPORTANT** | 15 | 8 |
| **NON_IMPORTANT** | 7 | 50 |

Attention : 80 phrases seulement, l'intervalle de confiance est large (± ~10 points).

## 5. Courbe d'apprentissage (modèle retenu, validation par document)

| Phrases d'entraînement | F1 train | F1 validation |
|---|---|---|
| 314 | 0.869 | 0.601 ± 0.049 |
| 673 | 0.791 | 0.640 ± 0.049 |
| 929 | 0.766 | 0.625 ± 0.042 |
| 1234 | 0.737 | 0.641 ± 0.042 |
| 1474 | 0.733 | 0.656 ± 0.063 |

![courbe d'apprentissage](learning_curve.png)

## 6. Interprétation : features les plus influentes (modèle final)

**vers IMPORTANT** : `struct__log_chars` (-6.955), `struct__n_tokens` (-5.059), `struct__cue_definition` (-1.45), `struct__block_definition` (-1.26), `struct__colon_head` (-1.244), `struct__sec_disadvantage` (-0.95), `struct__sec_comparison` (-0.843), `struct__sec_definition` (-0.733), `struct__is_bold` (-0.509), `struct__ratio_content` (-0.498), `struct__cue_disadvantage` (-0.438), `struct__position_in_course` (-0.39), `struct__ends_period` (-0.199), `struct__lang_fr` (-0.16), `struct__starts_upper` (-0.02)

**vers NON_IMPORTANT** : `struct__code_score` (5.303), `struct__ends_colon` (4.441), `struct__starts_pronoun` (3.317), `struct__ends_question` (2.978), `struct__is_title` (2.847), `struct__ratio_upper` (2.626), `struct__block_subchapter_title` (2.083), `struct__block_example` (1.75), `struct__had_url` (1.711), `struct__had_arrow` (1.622), `struct__sec_application` (1.594), `struct__same_as_section` (1.555), `struct__cue_comparison` (1.534), `struct__n_merged_blocks` (1.386), `struct__starts_lower` (1.383)

## Fichiers

- `model.joblib` : pipeline complet (preprocessing + features + classifieur)
- `metadata.json` : configuration, données, toutes les métriques
- `cv_results.csv` : résultats de la validation croisée
- `confusion_holdout.png`, `confusion_test_humain.png` : matrices de confusion
- `training_dashboard.png` (tout sur une page), `cv_comparison.png`, `ablation.png`, `learning_curve.png`