# Classificateur hybride du type de connaissance — rapport

Généré le 2026-11-06T20:24:05 · scikit-learn 1.6.1 · durée 668 s

## Données

- Entraînement : 539 phrases typées, 20 documents (267 types humains, 272 types IA). Exclues : 0 phrases des documents du test humain v7, 28 phrases de l'ancien test humain.
- Scores calculés sur les **lignes humaines** seulement ; les lignes IA ne servent qu'à apprendre (poids choisi par la validation).
- Test final : test humain v7 (3 cours jamais vus), ouvert une seule fois, après tous les réglages.

## 1. Validation croisée imbriquée par document (5 plis externes, lignes humaines)

| Approche | F1 macro | Accuracy | κ | Couverture | Risque sélectif | F1 DEFINITION | F1 FACT | F1 PROCESS | F1 EVALUATION |
|---|---|---|---|---|---|---|---|---|---|
| Règles v1 | 0.403 | 54.3 % | 0.307 | — | — | 71 % | 54 % | 18 % | 19 % |
| Règles v2 (déployées) | 0.472 | 57.3 % | 0.372 | — | — | 78 % | 58 % | 28 % | 25 % |
| Régression logistique seule | 0.415 | 49.8 % | 0.267 | — | — | 66 % | 49 % | 36 % | 15 % |
| Hybride | 0.466 | 56.6 % | 0.367 | 68.9 % | 0.435 | 76 % | 58 % | 32 % | 21 % |

F1 macro par pli (moyenne ± écart-type) : Règles v1 0.381 ± 0.072 · Règles v2 (déployées) 0.441 ± 0.037 · Régression logistique seule 0.391 ± 0.060 · Hybride 0.433 ± 0.040
Part des décisions du ML dans l'hybride : 51 %.

Hybride (validation croisée) :

| Classe | Précision | Rappel | F1 | Support |
|---|---|---|---|---|
| DEFINITION | 73.5 % | 79.1 % | 76.2 % | 91 |
| FACT | 57.0 % | 58.1 % | 57.5 % | 105 |
| PROCESS | 33.3 % | 30.8 % | 32.0 % | 39 |
| EVALUATION | 23.1 % | 18.8 % | 20.7 % | 32 |

| réel \ prédit | DEFINITION | FACT | PROCESS | EVALUATION |
|---|---|---|---|---|
| **DEFINITION** | 72 | 9 | 7 | 3 |
| **FACT** | 18 | 61 | 13 | 13 |
| **PROCESS** | 5 | 18 | 12 | 4 |
| **EVALUATION** | 3 | 19 | 4 | 6 |

## 2. Test humain v7 — phrases toutes (n = 124)

| Approche | F1 macro | Accuracy | κ | Couverture | Risque sélectif | F1 DEFINITION | F1 FACT | F1 PROCESS | F1 EVALUATION |
|---|---|---|---|---|---|---|---|---|---|
| Règles v1 | 0.352 | 52.4 % | 0.307 | — | — | 65 % | 66 % | 0 % | 11 % |
| Règles v2 (déployées) | 0.422 | 48.4 % | 0.242 | — | — | 69 % | 54 % | 27 % | 19 % |
| Régression logistique seule | 0.426 | 54.8 % | 0.336 | — | — | 71 % | 62 % | 38 % | 0 % |
| Hybride | 0.426 | 54.8 % | 0.336 | 100.0 % | 0.452 | 71 % | 62 % | 38 % | 0 % |

## 2. Test humain v7 — phrases importantes (n = 56)

| Approche | F1 macro | Accuracy | κ | Couverture | Risque sélectif | F1 DEFINITION | F1 FACT | F1 PROCESS | F1 EVALUATION |
|---|---|---|---|---|---|---|---|---|---|
| Règles v1 | 0.334 | 57.1 % | 0.308 | — | — | 71 % | 62 % | 0 % | 0 % |
| Règles v2 (déployées) | 0.300 | 44.6 % | 0.198 | — | — | 71 % | 36 % | 0 % | 13 % |
| Régression logistique seule | 0.394 | 53.6 % | 0.304 | — | — | 74 % | 47 % | 36 % | 0 % |
| Hybride | 0.394 | 53.6 % | 0.304 | 100.0 % | 0.464 | 74 % | 47 % | 36 % | 0 % |

Hybride, test humain (toutes) :

| Classe | Précision | Rappel | F1 | Support |
|---|---|---|---|---|
| DEFINITION | 67.7 % | 75.0 % | 71.2 % | 28 |
| FACT | 49.4 % | 82.6 % | 61.8 % | 46 |
| PROCESS | 60.0 % | 27.3 % | 37.5 % | 33 |
| EVALUATION | 0.0 % | 0.0 % | 0.0 % | 17 |

| réel \ prédit | DEFINITION | FACT | PROCESS | EVALUATION |
|---|---|---|---|---|
| **DEFINITION** | 21 | 7 | 0 | 0 |
| **FACT** | 2 | 38 | 5 | 1 |
| **PROCESS** | 2 | 22 | 9 | 0 |
| **EVALUATION** | 6 | 10 | 1 | 0 |

Régression logistique seule, test humain (toutes) :

| réel \ prédit | DEFINITION | FACT | PROCESS | EVALUATION |
|---|---|---|---|---|
| **DEFINITION** | 21 | 7 | 0 | 0 |
| **FACT** | 2 | 38 | 5 | 1 |
| **PROCESS** | 2 | 22 | 9 | 0 |
| **EVALUATION** | 6 | 10 | 1 | 0 |

Règles v2, test humain (toutes) :

| réel \ prédit | DEFINITION | FACT | PROCESS | EVALUATION |
|---|---|---|---|---|
| **DEFINITION** | 18 | 9 | 0 | 1 |
| **FACT** | 2 | 33 | 10 | 1 |
| **PROCESS** | 0 | 26 | 7 | 0 |
| **EVALUATION** | 4 | 9 | 2 | 2 |

Sources des décisions : {'RULES': 23, 'MACHINE_LEARNING': 101} ; à vérifier : 0.

## 3. Réglages du modèle final (choisis sur la validation)

- Régression logistique seule : {'word_ngram': [1, 1], 'word_min_df': 2, 'char_ngram': [3, 5], 'char_min_df': 2, 'w_word': 1.0, 'w_char': 0.0, 'rule_feats': False, 'C': 0.3, 'class_weight': None} ; poids des lignes IA : 0.5 (F1 validation 0.460)
- ML du système hybride : {'word_ngram': [1, 1], 'word_min_df': 2, 'char_ngram': [3, 5], 'char_min_df': 2, 'w_word': 1.0, 'w_char': 0.0, 'rule_feats': False, 'C': 0.3, 'class_weight': None} ; poids des lignes IA : 0.5 (F1 validation 0.460)
- Température de calibration : 1.12 (ECE 0.097 -> 0.084, hors pli)
- Règles fortes (précision ≥ 0.7) : T1_colon, T1_copula
- Seuil ML (règle faible) : 0.0 ; seuil pour contredire une règle forte : 1.01
- Précision de chaque test des règles (lignes humaines d'entraînement) : {'T1_colon': [0.776, 76], 'T1_copula': [0.923, 13], 'T1_section': [0.0, 2], 'T2_comparison': [0.5, 2], 'T3_action': [0.222, 27], 'T3_cue': [0.667, 6], 'T4_section': [0.167, 6], 'T4_text': [0.375, 8], 'T5_section': [0.667, 3], 'T5_text': [0.143, 7], 'T6_section': [0.75, 4], 'T6_text': [0.571, 7], 'T7_default': [0.538, 106]}
