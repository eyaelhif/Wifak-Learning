# Round 7 — type de connaissance : plus d'exemples

## Accord IA / humaine sur 50 témoins (tirés avant l'annotation, en aveugle)

- 4 classes (schéma du modèle) : accord 42 %, κ = 0.22 (passable)
- 7 classes (grille) : κ = 0.22 (passable)

| IA \ humain | DEFINITION | FACT | PROCESS | EVALUATION | AUCUN |
|---|---|---|---|---|---|
| **DEFINITION** | 0 | 3 | 1 | 0 | 2 |
| **FACT** | 0 | 7 | 2 | 2 | 2 |
| **PROCESS** | 0 | 0 | 5 | 0 | 2 |
| **EVALUATION** | 1 | 1 | 2 | 0 | 0 |
| **AUCUN** | 0 | 6 | 3 | 2 | 9 |

## Données

- nouvelles phrases typées (NON_IMPORTANT) : 305 {'PROCESS': 75, 'ADVANTAGE': 20, 'DEFINITION': 27, 'FACT': 135, 'APPLICATION': 23, 'DISADVANTAGE': 22, 'COMPARISON': 3}
- entraînement, toutes phrases typées : {'PROCESS': 104, 'EVALUATION': 78, 'DEFINITION': 127, 'FACT': 258} -> data/datasets/annotation_v4_types.csv
- test (3 cours jamais utilisés, humain) : 124 phrases {'FACT': 46, 'DEFINITION': 28, 'PROCESS': 33, 'EVALUATION': 17} -> data/datasets/type_test_v7.csv