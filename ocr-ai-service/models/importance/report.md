# Modèle d'importance — rapport d'entraînement

Généré le 2026-09-29T20:32:23 · scikit-learn 1.6.1 · durée 104 s

## Données

- Fichier : `data/datasets/annotation_v2_2_labeled.csv` (empreinte 48eb80e51f6aa1f9)
- Entraînement + validation : **1144 phrases**, 11 documents — NON_IMPORTANT 1025 (90 %) · IMPORTANT 119 (10 %)
- Test humain (rounds 2 + 3, exclu de l'entraînement) : **80 phrases**
- Hold-out 80/20 par document : 917 / 227 phrases ; documents de test : Clustering.pdf, DevOps 3 - Livraison continue_Docker.pdf, SentimentAnalysis_Data.pdf
- Features du modèle retenu : 48 (jeu « struct·struct » ; familles possibles : TF-IDF mots 1-2 grammes, TF-IDF caractères 3-5, 48 features structurelles et lexicales)

## 1. Comparaison des modèles (validation croisée par document, 5 plis, sur les 80 %)

| Modèle · features | F1 macro (moy. ± écart-type) | Accuracy | κ | F1 IMPORTANT |
|---|---|---|---|---|
| vote_lrx+hgb · xword+struct·struct | 0.663 ± 0.024 | 89.5 % | 0.510 | 56.8 % |
| vote_lrs+hgb · struct·struct **← retenu** | 0.659 ± 0.019 | 88.5 % | 0.483 | 54.5 % |
| logreg_C10 · struct | 0.631 ± 0.014 | 85.5 % | 0.415 | 49.0 % |
| linsvm_C1 · xword+struct | 0.626 ± 0.013 | 85.7 % | 0.424 | 49.8 % |
| logreg_C10 · xword+struct | 0.626 ± 0.014 | 85.6 % | 0.404 | 48.0 % |
| vote_lr+hgb · word+struct·struct | 0.620 ± 0.028 | 91.3 % | 0.447 | 49.4 % |
| linsvm_C1 · struct | 0.610 ± 0.111 | 85.1 % | 0.410 | 48.7 % |
| linsvm_C0.3 · struct | 0.602 ± 0.104 | 83.3 % | 0.387 | 47.1 % |
| logreg_C1 · word+struct | 0.601 ± 0.112 | 88.7 % | 0.319 | 38.1 % |
| logreg_C3 · xword+struct | 0.599 ± 0.114 | 84.3 % | 0.373 | 45.5 % |
| linsvm_C0.3 · xword+struct | 0.598 ± 0.121 | 83.6 % | 0.381 | 46.4 % |
| linsvm_C0.1 · word+struct | 0.598 ± 0.105 | 88.9 % | 0.303 | 36.2 % |
| logreg_C3 · struct | 0.598 ± 0.110 | 83.5 % | 0.383 | 46.6 % |
| logreg_C0.3 · word+struct | 0.595 ± 0.105 | 86.0 % | 0.289 | 36.6 % |
| vote_lr+rf · word+struct·struct | 0.592 ± 0.088 | 90.3 % | 0.295 | 34.1 % |
| logreg_C3 · word+struct | 0.588 ± 0.100 | 89.2 % | 0.288 | 34.4 % |
| linsvm_C0.1 · struct | 0.587 ± 0.101 | 81.2 % | 0.351 | 44.2 % |
| logreg_C1 · struct | 0.583 ± 0.115 | 81.1 % | 0.345 | 43.6 % |
| linsvm_C0.3 · word+struct | 0.583 ± 0.069 | 89.1 % | 0.251 | 30.6 % |
| logreg_C1 · xword+struct | 0.582 ± 0.118 | 81.9 % | 0.333 | 42.4 % |
| linsvm_C0.1 · xword+struct | 0.578 ± 0.110 | 81.5 % | 0.321 | 41.4 % |
| logreg_C10 · word+struct | 0.577 ± 0.078 | 89.2 % | 0.254 | 30.8 % |
| logreg_C0.3 · struct | 0.567 ± 0.112 | 78.3 % | 0.306 | 40.6 % |
| logreg_C0.3 · xword+struct | 0.562 ± 0.119 | 78.7 % | 0.283 | 38.5 % |
| linsvm_C1 · word+struct | 0.562 ± 0.057 | 88.9 % | 0.207 | 26.1 % |
| logreg_C0.3 · all | 0.517 ± 0.044 | 88.4 % | 0.085 | 13.1 % |
| logreg_C1 · all | 0.516 ± 0.042 | 88.3 % | 0.083 | 13.0 % |
| logreg_C3 · all | 0.513 ± 0.038 | 88.2 % | 0.080 | 12.9 % |
| logreg_C10 · all | 0.513 ± 0.037 | 88.1 % | 0.078 | 12.8 % |
| linsvm_C0.3 · all | 0.511 ± 0.030 | 87.4 % | 0.075 | 13.4 % |
| linsvm_C0.1 · all | 0.510 ± 0.032 | 88.4 % | 0.072 | 11.7 % |
| linsvm_C1 · all | 0.508 ± 0.032 | 86.8 % | 0.065 | 12.9 % |
| rf_400 · xword+struct | 0.480 ± 0.031 | 90.0 % | 0.015 | 2.1 % |
| rf_400 · all | 0.472 ± 0.026 | 90.1 % | 0.000 | 0.0 % |
| rf_400 · word+struct | 0.472 ± 0.026 | 90.1 % | 0.000 | 0.0 % |
| baseline_majoritaire | 0.472 ± 0.026 | 90.1 % | 0.000 | 0.0 % |
| rf_400 · struct | 0.471 ± 0.026 | 90.0 % | -0.002 | 0.0 % |
| baseline_regles | 0.203 ± 0.000 | 20.3 % | 0.017 | 19.2 % |

Règle de choix fixée à l'avance : meilleur F1 macro moyen ; en cas d'écart < 0,01, préférence à la régression logistique (probabilités), puis au jeu de features le plus simple.

### Généraliser à un cours jamais vu

| Validation croisée (modèle retenu) | F1 macro | κ |
|---|---|---|
| par document (cours de test jamais vus) | 0.740 | 0.483 |
| aléatoire (mêmes cours en train et en test) | 0.741 | 0.490 |

L'écart mesure la difficulté de passer à un nouveau cours : vocabulaire différent et taux de phrases importantes très variable d'un cours à l'autre. La CV par document est l'estimation honnête pour l'usage réel (un nouveau PDF).

## 2. Étude d'ablation (même protocole, modèle retenu)

| Features | F1 macro |
|---|---|
| texte seul (mots + caractères) | 0.511 ± 0.032 |
| mots seuls | 0.484 ± 0.009 |
| structure + indices seuls | 0.615 ± 0.111 |
| mots + structure | 0.577 ± 0.078 |
| tout | 0.513 ± 0.037 |

## 3. Hold-out 20 % (documents jamais vus) — vote_lrs+hgb · struct·struct

| | Accuracy | F1 macro | κ |
|---|---|---|---|
| **vote_lrs+hgb · struct·struct** | 83.3 % | 0.679 | 0.363 |
| baseline classe majoritaire | 87.7 % | 0.467 | — |
| baseline règles lexicales | 26.9 % | 0.268 | 0.047 |

| Classe | Précision | Rappel | F1 | Support |
|---|---|---|---|---|
| IMPORTANT | 38.1 % | 57.1 % | 45.7 % | 28 |
| NON_IMPORTANT | 93.5 % | 86.9 % | 90.1 % | 199 |

| réel \ prédit | IMPORTANT | NON_IMPORTANT |
|---|---|---|
| **IMPORTANT** | 16 | 12 |
| **NON_IMPORTANT** | 26 | 173 |

## 4. Test humain (80 phrases validées en aveugle, rounds 2 + 3)

Le modèle final (entraîné sur 100 % des données hors test) est comparé aux labels de l'humaine.
Ces phrases viennent des mêmes cours que l'entraînement (d'autres phrases) : ce résultat correspond au régime « cours déjà vus », plus favorable que le hold-out.
Référence : l'accord entre l'annotation IA (grille v2.1) et l'humaine sur les mêmes phrases.

| Comparaison | Accuracy | F1 macro | κ |
|---|---|---|---|
| **modèle vs humaine** | 86.2 % | 0.834 | 0.669 |
| annotation IA v2.1 vs humaine (référence) | 81.2 % | 0.784 | 0.570 |
| modèle vs annotation IA | 77.5 % | 0.744 | 0.489 |

| Classe | Précision | Rappel | F1 | Support |
|---|---|---|---|---|
| IMPORTANT | 75.0 % | 78.3 % | 76.6 % | 23 |
| NON_IMPORTANT | 91.1 % | 89.5 % | 90.3 % | 57 |

| réel \ prédit | IMPORTANT | NON_IMPORTANT |
|---|---|---|
| **IMPORTANT** | 18 | 5 |
| **NON_IMPORTANT** | 6 | 51 |

Attention : 80 phrases seulement, l'intervalle de confiance est large (± ~10 points).

## 5. Courbe d'apprentissage (modèle retenu, validation par document)

| Phrases d'entraînement | F1 train | F1 validation |
|---|---|---|
| 233 | 0.868 | 0.582 ± 0.118 |
| 320 | 0.873 | 0.547 ± 0.094 |
| 507 | 0.840 | 0.573 ± 0.130 |
| 638 | 0.825 | 0.626 ± 0.141 |
| 733 | 0.831 | 0.636 ± 0.146 |

![courbe d'apprentissage](learning_curve.png)

## 6. Interprétation : features les plus influentes (modèle final)

**vers IMPORTANT** : `struct__n_tokens` (-5.718), `struct__log_chars` (-4.858), `struct__cue_definition` (-1.336), `struct__block_definition` (-1.289), `struct__ratio_content` (-1.205), `struct__colon_head` (-1.205), `struct__lang_fr` (-1.046), `struct__sec_comparison` (-0.893), `struct__position_in_course` (-0.822), `struct__sec_disadvantage` (-0.631), `struct__ends_period` (-0.594), `struct__starts_upper` (-0.347), `struct__sec_definition` (-0.343), `struct__cue_disadvantage` (-0.286), `struct__is_bold` (-0.148)

**vers NON_IMPORTANT** : `struct__code_score` (5.209), `struct__ends_colon` (3.508), `struct__ratio_upper` (2.948), `struct__starts_pronoun` (2.59), `struct__is_title` (2.426), `struct__ends_question` (2.358), `struct__same_as_section` (2.048), `struct__sec_application` (1.776), `struct__had_enum` (1.739), `struct__cue_comparison` (1.605), `struct__block_subchapter_title` (1.462), `struct__block_example` (1.429), `struct__had_arrow` (1.402), `struct__had_url` (1.377), `struct__block_paragraph` (1.35)

## Fichiers

- `model.joblib` : pipeline complet (preprocessing + features + classifieur)
- `metadata.json` : configuration, données, toutes les métriques
- `cv_results.csv` : résultats de la validation croisée
- `confusion_holdout.png`, `confusion_test_humain.png` : matrices de confusion
- `training_dashboard.png` (tout sur une page), `cv_comparison.png`, `ablation.png`, `learning_curve.png`