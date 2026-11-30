# Engagement des apprenants — rapport (2026-11-15T18:46:02)

Source : **mysql**

5193 événements · 289 séances · 47 apprenants · 33 cours · 2633 diapositives vues.

## Attention diapositive par diapositive (HMM)

États (5) : attentif, autre onglet, autre onglet, survol, inactif.

| États | 2 | 3 | 4 | 5 |
|---|---|---|---|---|
| BIC (plus bas = meilleur) | 4764 | -13493 | -15070 | -15652 |

Matrice de transition (ligne = état actuel, colonne = état suivant) :

| | attentif | autre onglet | autre onglet | survol | inactif |
|---|---|---|---|---|---|
| **attentif** | 0.82 | 0.06 | 0.00 | 0.07 | 0.05 |
| **autre onglet** | 0.28 | 0.49 | 0.00 | 0.16 | 0.07 |
| **autre onglet** | 0.00 | 0.00 | 0.00 | 1.00 | 0.00 |
| **survol** | 0.11 | 0.06 | 0.00 | 0.80 | 0.02 |
| **inactif** | 0.32 | 0.22 | 0.00 | 0.27 | 0.19 |

Concentration moyenne des séances : 55.1 % ; séances avec un décrochage détecté : 52 %.

Diapositives qui font le plus décrocher (au moins 5 vues) :

| Cours | Diapositive | Part distraite | Mots | Vues |
|---|---|---|---|---|
| 146 | 12 | 100 % | 68 | 5 |
| 146 | 2 | 100 % | 15 | 5 |
| 141 | 22 | 100 % | 45 | 5 |
| 146 | 4 | 100 % | 36 | 5 |
| 141 | 19 | 100 % | 84 | 5 |

## Profils d'apprenants (K-means)

Niveau : **apprenants** (47 points) ; k = **2** (silhouette 0.341) — profils : Profil mixte, Lecture superficielle.

Stabilité bootstrap hors sac (ARI, 100 tirages) : moyenne 0.79, minimum 0.79.
Taille des groupes : Profil mixte 28, Lecture superficielle 10.
Variables (7, plafonnées au 5e / 95e percentile) : part_survol, ratio_median, part_hors_page, part_inactif, couverture, taux_retour, seances_par_semaine.

**Version 2** : k = 2 (règle : 2) ; profils formés sur 38 apprenants d'au moins 3 séances (confirmes).

| k | silhouette | Davies-Bouldin | Calinski-Harabasz | stabilité | plus petit | admissible |
|---|---|---|---|---|---|---|
| 2 | 0.341 | 1.31 | 16.0 | 0.79 | 10 | oui |
| 3 | 0.322 | 0.94 | 14.1 | 0.63 | 4 | oui |
| 4 | 0.329 | 1.09 | 15.1 | 0.53 | 4 | non |
| 5 | 0.328 | 1.03 | 16.6 | 0.67 | 4 | oui |
| 6 | 0.352 | 0.90 | 16.9 | 0.78 | 2 | non |
| 7 | 0.383 | 0.83 | 16.9 | 0.79 | 2 | non |
| 8 | 0.379 | 0.84 | 17.1 | 0.78 | 2 | non |

| Profil | Preuve | Composition | Alerte |
|---|---|---|---|
| Profil mixte | aucun comportement ne concerne au moins 60% des apprenants du profil (lecture superficielle 0%, attention dispersée 36%, peu actif 14% ; actif 36%) | demonstration 100% |  |
| Lecture superficielle | survole 45% des diapositives (moyenne 16%) — vrai pour 100% des apprenants du profil | reel 54%, demonstration 46% |  |
Scores au quiz selon le profil : Kruskal-Wallis H = 6.0, p = 0.015.

| Profil | Score moyen au quiz | Apprenants avec quiz |
|---|---|---|
| Lecture superficielle | 0.53 | 11 |
| Profil mixte | 0.73 | 29 |


## Graphiques

![profils_choix_k.png](figures/profils_choix_k.png)
![profils_acp.png](figures/profils_acp.png)
![profils_centres.png](figures/profils_centres.png)
![attention_seance.png](figures/attention_seance.png)
![attention_carte_cours.png](figures/attention_carte_cours.png)