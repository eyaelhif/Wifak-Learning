# Choix du nombre de profils k

Niveau : apprenant (43 points). Même préparation que l'entraînement.

| k | Silhouette ↑ | Davies-Bouldin ↓ | Calinski-Harabasz ↑ | ARI moyen ↑ | ARI min | Plus petit groupe | Kruskal p ↓ |
|---|---|---|---|---|---|---|---|
| 2 | 0.312 | 1.49 | 13.6 | 0.88 | 0.17 | 11 | 0.132 |
| 3 | 0.271 | 1.24 | 14.7 | 0.68 | 0.34 | 10 | 0.232 |
| 4 | 0.325 | 0.99 | 16.2 | 0.74 | 0.46 | 2 | 0.718 |
| 5 | 0.369 | 0.94 | 19.3 | 0.90 | 0.67 | 2 | 0.207 |
| 6 | 0.403 | 0.79 | 20.5 | 0.93 | 0.86 | 2 | 0.404 |

## Profils obtenus

- **k = 2** : Lecteur attentif (32), Survoleur (11)
- **k = 3** : Distrait (autres onglets) (12), Lecteur attentif (21), Survoleur (10)
- **k = 4** : Distrait (autres onglets) (11), Lecteur attentif (22), Survoleur (8), Révision (2)
- **k = 5** : Lecteur attentif (16), Survoleur (7), Inactif (7), Distrait (autres onglets) (11), Révision (2)
- **k = 6** : Distrait (autres onglets) (11), Lecteur attentif 2 (15), Survoleur (7), Lecteur attentif (4), Révision (2), Inactif (4)
