# Round 6 — nouveaux cours : ancien vs nouveau modèle sur le MÊME test

Test fixe : **203 phrases** de 3 cours jamais vus par aucun des deux modèles (1.Langage SQL.pdf, Chap2_Hadoop.pdf, DeepLearningIntro.pdf), dont 56 IMPORTANT.

- ancien : `vote_lrs+hgb|struct·struct` entraîné sur 1144 phrases
- nouveau : `vote_lrs+hgb|struct·struct` entraîné sur 2304 phrases

| Mesure | Ancien | Nouveau | Écart |
|---|---|---|---|
| F1 macro | 0.717 | 0.735 | +0.019 |
| F1 IMPORTANT | 0.629 | 0.635 | +0.006 |
| Précision IMPORTANT | 0.524 | 0.571 | +0.048 |
| Rappel IMPORTANT | 0.786 | 0.714 | -0.071 |
| κ de Cohen | 0.445 | 0.474 | +0.029 |
| AUC ROC | 0.828 | 0.812 | -0.016 |
| Précision moyenne (AP) | 0.608 | 0.602 | -0.006 |
| Précision des 5 premières / cours | 0.667 | 0.667 | +0.000 |
| Précision des 10 premières / cours | 0.633 | 0.567 | -0.067 |

Écart de F1 macro, intervalle de confiance à 95 % (bootstrap par cours) : [-0.038 ; +0.077] — écart **non significatif** (l'intervalle contient 0) : plus de cours ou de phrases de test aideraient.

Matrices de confusion (lignes = réel IMPORTANT / NON, colonnes = prédit) : ancien [[44, 12], [40, 107]], nouveau [[40, 16], [30, 117]].