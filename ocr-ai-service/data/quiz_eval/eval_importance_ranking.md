# Classement des phrases importantes — mesure de référence (étape 0)

Modèle actuel, inchangé. Aucune étiquette n'est produite par une IA dans la partie A (étiquettes humaines du round 6).

## A. Test fixe du round 6 (203 phrases, 3 cours jamais vus)

| Cours | n | IMPORTANT | hasard | P@5 | P@8 | P@10 | R@8 | NDCG@8 | AP | candidates (précision / rappel) | top 8 : parties d'exemples / parties distinctes |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1.Langage SQL.pdf | 79 | 26 | 0.329 | 0.8 | 0.625 | 0.6 | 0.192 | 0.738 | 0.613 | 33 (0.576 / 0.731) | 0 / 5 |
| Chap2_Hadoop.pdf | 56 | 23 | 0.411 | 0.8 | 0.875 | 0.8 | 0.304 | 0.874 | 0.781 | 21 (0.762 / 0.696) | 0 / 3 |
| DeepLearningIntro.pdf | 68 | 7 | 0.103 | 0.4 | 0.25 | 0.3 | 0.286 | 0.412 | 0.46 | 16 (0.312 / 0.714) | 0 / 4 |
| **moyenne des cours** | | | 0.281 | 0.667 | 0.583 | 0.567 | 0.261 | 0.675 | 0.618 | 70 (0.571 / 0.714) | |

3 cours seulement : pas d'intervalle de confiance fiable ; à lire cours par cours.

## B. Les 31 cours du quiz (sans étiquettes)

1558 phrases candidates ; 87 dans des parties d'exemples ; en moyenne, la partie la plus représentée d'un cours fournit 0.375 de ses candidates.

| Cours | phrases | candidates | IMPORTANT | parties | part max d'une partie | dans des parties d'exemples |
|---|---|---|---|---|---|---|
| 1.Langage SQL.pdf | 80 | 33 | 33 | 9 | 0.273 | 0 |
| AI_Regulation_Standards_and_Frameworks_Buildi | 9 | 8 | 6 | 1 | 1.0 | 0 |
| BackToDeepLearning.pdf | 194 | 48 | 48 | 18 | 0.146 | 5 |
| Capture d'écran 2026-10-10 204102.png | 12 | 8 | 5 | 1 | 1.0 | 0 |
| Capture d'écran 2026-10-10 204305.png | 32 | 15 | 15 | 1 | 1.0 | 0 |
| Capture d'écran 2026-10-21 133124.png | 29 | 9 | 9 | 8 | 0.222 | 0 |
| Capture d'écran 2026-10-30 000816.png | 23 | 8 | 5 | 3 | 0.625 | 0 |
| Chap1_Introduction_Big_Data.pdf | 115 | 26 | 26 | 15 | 0.154 | 3 |
| Chap1GL-Introduction.pdf | 63 | 13 | 13 | 8 | 0.308 | 0 |
| Chap2_Hadoop.pdf | 56 | 21 | 21 | 4 | 0.333 | 0 |
| chap4_MapReduce.pdf | 71 | 31 | 31 | 8 | 0.226 | 1 |
| Chapitre-2-Ingénierie-des-Exigences.pdf | 102 | 28 | 28 | 7 | 0.321 | 0 |
| chapitre4.pdf | 171 | 60 | 60 | 12 | 0.183 | 0 |
| Chapitre 2 - CI-Jenkins.pdf | 120 | 29 | 29 | 9 | 0.207 | 0 |
| Chapitre 3.pdf | 230 | 58 | 58 | 23 | 0.155 | 5 |
| Chapitre 4  Architecture & Conception de logi | 217 | 56 | 56 | 20 | 0.143 | 8 |
| Clustering.pdf | 71 | 12 | 12 | 4 | 0.5 | 0 |
| Convention de Stage.pdf | 29 | 9 | 9 | 8 | 0.222 | 0 |
| data_scannee.jpg | 6 | 5 | 0 | 2 | 0.8 | 0 |
| DeepLearning_WordEmbeddings.pdf | 122 | 27 | 27 | 15 | 0.111 | 0 |
| DeepLearningIntro.pdf | 76 | 16 | 16 | 6 | 0.25 | 0 |
| DevOps 3 - Livraison continue_Docker.pdf | 111 | 36 | 36 | 10 | 0.194 | 0 |
| Evaluation.pdf | 41 | 10 | 10 | 4 | 0.6 | 1 |
| images.jpg | 13 | 8 | 3 | 1 | 1.0 | 0 |
| IT_Control_Objectives_for_Sarbanes-Oxley_2nd_ | 1290 | 776 | 776 | 42 | 0.093 | 57 |
| LectureSentimentAnalysis_HybridMethods.pdf | 218 | 31 | 31 | 16 | 0.161 | 2 |
| LectureSentimentAnalysis_Intro.pdf | 123 | 13 | 13 | 7 | 0.462 | 0 |
| SentimentAnalysis_Data.pdf | 100 | 13 | 13 | 7 | 0.308 | 0 |
| Sequence_Modeling_Part1.pdf | 447 | 55 | 55 | 24 | 0.145 | 0 |
| SonarQube.pdf | 124 | 13 | 13 | 8 | 0.308 | 5 |
| Three-Lines-Model-Updated-French.pdf | 161 | 83 | 83 | 18 | 0.181 | 0 |
