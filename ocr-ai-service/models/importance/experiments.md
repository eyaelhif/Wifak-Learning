# Challenge du modèle d'importance — toutes les pistes, même protocole

Données : `data/datasets/annotation_v2_2_labeled.csv` · 917 phrases d'entraînement (91 IMPORTANT), 8 cours. Validation croisée par cours répétée (5 répartitions aléatoires × 5 plis) ; hold-out et test humain jamais utilisés ici.

| Piste | Configuration | F1 macro (moy. ± é.-t. sur 5 répétitions) | AUC ROC | précision@5 |
|---|---|---|---|---|
| 1. référence | vote rég. log. (mots + structure) + boosting (structure) | 0.597 ± 0.042 | 0.822 | 0.350 |
| 1. référence | rég. log. mots + structure | 0.567 ± 0.028 | 0.700 | 0.400 |
| 2. plongements lexicaux | rég. log. plongements seuls | 0.499 ± 0.015 | 0.373 | 0.125 |
| 2. plongements lexicaux | rég. log. plongements + structure | 0.576 ± 0.039 | 0.542 | 0.300 |
| 2. plongements lexicaux | vote rég. log. (plongements + structure) + boosting | 0.599 ± 0.045 | 0.774 | 0.300 |
| 3. vocabulaire transversal | rég. log. mots transversaux + structure | 0.630 ± 0.019 | 0.760 | 0.425 |
| 3. vocabulaire transversal | vote rég. log. (mots transversaux + structure) + boosting | 0.654 ± 0.029 | 0.821 | 0.425 |
| 4. structure | rég. log. structure seule | 0.627 ± 0.011 | 0.817 | 0.375 |
| 4. structure | boosting structure (profondeur 3) | 0.635 ± 0.027 | 0.829 | 0.425 |
| 4. structure | boosting structure (profondeur 2, 300 arbres) | 0.650 ± 0.029 | 0.821 | 0.400 |
| 4. structure | vote rég. log. (structure) + boosting (structure) | 0.663 ± 0.029 | 0.843 | 0.400 |