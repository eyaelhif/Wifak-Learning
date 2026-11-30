# Validation externe du modèle de maîtrise par concept (ASSISTments 2009-2010)

Généré le 25/10/2026 16:33 — source : `skill_builder_data_corrected_collapsed.csv`

## Données

- 283105 réponses (premières tentatives) de 4163 élèves, 149 compétences, 17751 questions ; taux de réussite global 0,658.
- Nettoyage : 63755 lignes sans compétence, 0 lignes à `correct` non binaire et 0 doublons (même réponse, même compétence) retirés.
- Séparation par élève : 3330 élèves d'apprentissage (228627 réponses), 833 élèves de test (54478 réponses).

## Prédiction de la réponse suivante (élèves de test)

| Modèle | AUC [IC 95 %] | RMSE | Log-loss | ECE |
|---|---|---|---|---|
| Plateforme, réglé | 0,766 [0,756 ; 0,776] | 0,428 | 0,544 | 0,032 |
| Plateforme, tel quel | 0,746 [0,737 ; 0,756] | 0,439 | 0,568 | 0,055 |
| BKT | 0,733 [0,720 ; 0,748] | 0,437 | 0,565 | 0,009 |
| PFA | 0,721 [0,710 ; 0,734] | 0,443 | 0,581 | 0,023 |
| Taux de réussite lissé de l'élève | 0,710 [0,696 ; 0,726] | 0,459 | 0,608 | 0,111 |
| Moyenne de la compétence | 0,627 [0,616 ; 0,640] | 0,467 | 0,626 | 0,018 |

Différence d'AUC appariée (modèle de la plateforme réglé − autre modèle, mêmes tirages) :

- vs Moyenne de la compétence : +0,138 [+0,123 ; +0,154] → meilleur
- vs Taux de réussite lissé de l'élève : +0,055 [+0,047 ; +0,065] → meilleur
- vs BKT : +0,032 [+0,026 ; +0,038] → meilleur
- vs PFA : +0,044 [+0,038 ; +0,050] → meilleur
- vs Plateforme, tel quel : +0,019 [+0,016 ; +0,022] → meilleur

## Réglage du modèle de la plateforme (élèves d'apprentissage uniquement)

| Paramètre | Plateforme | Réglé |
|---|---|---|
| Hasard g | 0,25 | 0,05 |
| A priori : moyenne | 0,0 | 0,5 |
| A priori : écart-type | 1,00 | 1,50 |
| Oubli (demi-vie) | aucun (14 jours ≈ aucun ici) | 3 réponses |
| Difficulté | 3 niveaux | continue |

## Niveau « maîtrisé » (élèves de test)

Pour chaque série élève × compétence : la règle déclare-t-elle la maîtrise, après combien de réponses, et coïncide-t-elle avec le critère du tuteur ASSISTments (3 bonnes d'affilée, utilisé en classe) ?

| Règle | Séries « maîtrisées » | Réponses nécessaires (médiane) | Accord si le tuteur dit maîtrisé | Maîtrise sans le critère du tuteur | Réussite à la réponse suivante |
|---|---|---|---|---|---|
| Tuteur : 3 bonnes d'affilée | 0,438 | 4 | – | – | 0,802 (n = 10546) |
| Plateforme tel quel (score ≥ 0,80 et ≥ 2 réponses) | 0,013 | 9 | 0,030 | 0,000 | 0,875 (n = 586) |
| Modèle réglé, seuils actuels | 0,168 | 4 | 0,378 | 0,003 | 0,835 (n = 3820) |
| Modèle réglé, score ≥ 0,60 et ≥ 2 réponse(s) | 0,483 | 3 | 0,958 | 0,113 | 0,781 (n = 17999) |

La dernière règle (seuil et nombre minimal de réponses) a été choisie sur les élèves d'apprentissage pour coïncider au mieux avec le critère du tuteur. « Réussite à la réponse suivante » n'existe que si l'élève a continué après la déclaration : peu de cas, à lire avec prudence.

Bonnes réponses d'affilée (questions moyennes, sans erreur) pour atteindre « maîtrisé » : 10 avec la plateforme actuelle, 3 avec le modèle réglé et la règle choisie.

## Limites (à dire à l'oral)

- ASSISTments, ce sont des élèves de collège américains en mathématiques, pas des employés de banque : on valide la MÉTHODE (la formule et son réglage), pas les chiffres de Wifak Learning.
- Pas de date par réponse dans ce fichier : l'oubli est testé en nombre de réponses, pas en jours.
- Dans le tuteur, une série s'arrête souvent après 3 bonnes d'affilée : on observe peu de réponses après la maîtrise, ce qui limite la mesure du taux de réussite « maîtrisé ».
- Une question liée à plusieurs compétences compte une fois par compétence (pratique usuelle).

## Figures

- `figures/maitrise_auc.png`
- `figures/maitrise_calibration.png`
