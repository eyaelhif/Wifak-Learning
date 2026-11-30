# Attention (HMM) : correction de la lecture lente sans souris

Jeu de test étiqueté (`demo_dataset.py`) : 40 apprenants, 1 775 diapositives sur les vrais cours, 35 % distraites.
Le HMM et la règle simple sont entraînés sur la simulation, jamais sur ce jeu de test.

## Le problème

Le navigateur signale « inactif » après 60 s sans souris ni clavier. Un apprenant qui lit lentement une longue
diapositive était donc compté inactif, alors qu'il lisait : le HMM ne classait correctement que **1 %** de ces diapositives.

## La correction (sessions.py, common.py)

Au début de chaque diapositive, l'inactivité n'est pas comptée pendant
`max(1,5 ; 1,5 × vitesse habituelle de l'apprenant) × temps de lecture attendu`.
La vitesse habituelle est mesurée sur les visites de l'apprenant sans onglet ni inactivité.
Un lecteur moyen a droit à 1,5 fois le temps attendu, un lecteur 2 fois plus lent à 3 fois.

## Résultats (classe « distrait »)

| Version | HMM F1 | HMM exactitude | Règle simple F1 | Règle exactitude |
|---|---|---|---|---|
| Avant (toute inactivité comptée) | 0,893 | 91,8 % | 0,884 | 91,5 % |
| Tolérance fixe de 2,5 × le temps attendu | 0,932 | 95,1 % | 0,934 | 95,6 % |
| **Tolérance selon le rythme personnel (retenue)** | **0,954** | **96,7 %** | 0,952 | 96,7 % |
| Les deux combinées (minimum 2,5) | 0,945 | 96,1 % | 0,937 | 95,8 % |

Diapositives bien classées selon le comportement réel :

| Comportement | Vérité | HMM avant | HMM après | Règle avant | Règle après |
|---|---|---|---|---|---|
| Lecture normale | attentif | 96 % | 96 % | 99 % | 99 % |
| **Lecture lente sans souris** | attentif | **1 %** | **91 %** | 6 % | 100 % |
| Inactif | distrait | 100 % | 97 % | 87 % | 84 % |
| Autre onglet | distrait | 100 % | 100 % | 93 % | 93 % |
| Survol | distrait | 98 % | 98 % | 94 % | 94 % |

Sur la simulation d'entraînement, rien ne change (HMM F1 0,983 avant et après ; règle 0,910).

## Ce qu'il faut dire honnêtement

- Le gain vient de la **correction des données** (une meilleure mesure de l'inactivité), dont profitent le HMM ET la règle :
  après correction, les deux sont au même niveau (F1 0,954 contre 0,952).
- Le HMM reste meilleur pour repérer les vraies distractions (inactivité 97 % contre 84 %, autre onglet 100 % contre 93 %),
  la règle pour ne pas accuser à tort les lecteurs.
- Quatre réglages ont été comparés sur ce même jeu de test : le choix retenu (rythme personnel) est le plus logique,
  mais il a aussi été vu sur ces données. Un nouveau jeu de test le confirmerait.
