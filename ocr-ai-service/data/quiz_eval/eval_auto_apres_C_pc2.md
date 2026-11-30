# Évaluation automatique — apres_C_pc2

Modèle simulé : `llama3.2:latest` · embeddings : `paraphrase-multilingual` · 4 ordre(s) des options par question · 118 questions · 247.3 s · réponses illisibles : 0/1376.

**Ces résultats sont des signaux d'un petit modèle, pas une vérité.** Ils ne valent que dans la mesure où ils s'accordent avec l'évaluation humaine (section Calibration).

## Taux de bonnes réponses du modèle

| Condition | questions | bonnes réponses | hasard |
|---|---|---|---|
| options_seules | 111 | 0.277 | 0.25 |
| sans_cours | 118 | 0.581 | 0.256 |
| avec_source | 118 | 0.864 | 0.256 |

## Signaux

* options qui trahissent la réponse (trouvée sans l'énoncé dans ≥ 75% des ordres) : **19**
* question qui se devine sans le cours (≥ 75%) : **66**
* question suspecte (≤ 50% de bonnes réponses AVEC la phrase du cours) : **17**

| Gabarit | n | options trahissent | se devine | suspecte |
|---|---|---|---|---|
| definition_term | 52 | 7 | 35 | 3 |
| cloze_term | 16 | 3 | 10 | 1 |
| definition_meaning | 16 | 3 | 8 | 2 |
| association_category | 6 | 2 | 3 | 2 |
| cloze_number | 5 | 2 | 2 | 0 |
| evaluation_advantage | 4 | 0 | 0 | 2 |
| statement_true | 4 | 1 | 1 | 0 |
| order_steps | 4 | 0 | 1 | 3 |
| true_false | 3 | 0 | 2 | 0 |
| evaluation_disadvantage | 3 | 0 | 1 | 1 |
| evaluation_not_advantage | 3 | 1 | 2 | 2 |
| evaluation_not_disadvantage | 2 | 0 | 1 | 1 |

## Similarité mauvaise réponse / bonne réponse

330 mauvaises réponses · 10 % sous 0.183 · médiane 0.368 · 10 % au-dessus de 0.671.
Aucun seuil n'est fixé tant que la calibration humaine n'a pas montré que ce cosinus sépare les bons et les mauvais distracteurs.

## Calibration

### Contre l'évaluation humain (référence)

Pas d'étiquettes disponibles pour ces questions.

### Contre l'évaluation pré-annotation IA (pas une vérité)

118 questions communes.

| Signal automatique | étiquette | signal | étiquette | les deux | accord | κ |
|---|---|---|---|---|---|---|
| se_devine | evidente | 66 | 42 | 30 | 0.593 | 0.213 |
| options_trahissent | evidente | 19 | 42 | 4 | 0.551 | -0.116 |
| suspecte | probleme | 17 | 22 | 10 | 0.839 | 0.418 |

Cosinus moyen par code de mauvaise réponse : b 0.366 (n=28), g 0.443 (n=16), n 0.307 (n=116), o 0.431 (n=152), p 0.666 (n=5), v 0.548 (n=13)
AUC « correcte » contre « non crédible / bruit » : 0.662 (0,5 = le cosinus ne les distingue pas) · AUC « trop proche / pourrait être juste » contre « correcte » : 0.716

## Questions signalées

| cours | p. | gabarit | signaux | question |
|---|---|---|---|---|
| 1.Langage SQL.pdf | 2 | definition_term | options_trahissent, se_devine | Quel terme correspond à cette description : « Synonyme d'un nom de table ou de colonne. » ? |
| 1.Langage SQL.pdf | 2 | cloze_term | se_devine | Complétez (« Projection ») : « Les colonnes sont données après la clause _____. » |
| 1.Langage SQL.pdf | 3 | cloze_term | suspecte | Complétez : « Les opérations de projection et de sélection peuvent évidemment être utilisées dans la même requ |
| 1.Langage SQL.pdf | 3 | cloze_term | se_devine | Complétez : « Il faut alors utiliser la fonction de conversion de données "_____" et l'on peut alors faire des |
| AI_Regulation_Standards_and_Fr | 1 | evaluation_advantage | suspecte | Which of these is a benefit? |
| AI_Regulation_Standards_and_Fr | 1 | definition_term | se_devine | What is the name for: “Standardized documentation for machine learning models (intended use, training data, pe |
| BackToDeepLearning.pdf | 15 | definition_term | se_devine | Which term matches this description: “Learning generalized emotion representation by multitask training.”? |
| BackToDeepLearning.pdf | 21 | definition_meaning | se_devine | What is the role of “Pooling layer”? |
| BackToDeepLearning.pdf | 21 | definition_term | se_devine | What is the name for: “result of moving a sliding window over a sentence each layer and then applying the same |
| BackToDeepLearning.pdf | 22 | definition_term | se_devine | Which term matches this description: “matrix representing a sentence”? |
| BackToDeepLearning.pdf | 39 | definition_term | se_devine | What is the name for: “contextualized word embeddings”? |
| BackToDeepLearning.pdf | 43 | definition_term | se_devine | What is the name for: “analyzing attention mechanisms to highlight the salient moments and their content in te |
| Chap1_Introduction_Big_Data.pd | 13 | definition_term | options_trahissent, se_devine | Quel terme complète cette définition : « … est une table avec des lignes et des colonnes » ? |
| Chap1_Introduction_Big_Data.pd | 24 | definition_meaning | suspecte | Que désigne « Marketing » ? |
| Chap1_Introduction_Big_Data.pd | 24 | definition_term | se_devine | Quel terme correspond à cette description : « des prévisions basées sur des données et des probabilités. » ? |
| Chap1_Introduction_Big_Data.pd | 41 | definition_meaning | se_devine | Quelle est la définition de « L’Open Data Santé » ? |
| Chap1GL-Introduction.pdf | 16 | definition_term | se_devine | Quel terme désigne : « N’importe quel outil utilisé lors du développement logiciel. » ? |
| Chap2_Hadoop.pdf | 6 | definition_term | suspecte | Quel terme désigne : « capacité d'analyse et de traitement des données à grande échelle. » ? |
| Chap2_Hadoop.pdf | 6 | definition_term | se_devine | Quel terme correspond à cette description : « que ce soit au niveau du stockage ou traitement, les noeuds resp |
| Chap2_Hadoop.pdf | 10 | definition_term | se_devine | Comment appelle-t-on : « Data warehouse avec interface SQL. » ? |
| Chap2_Hadoop.pdf | 10 | true_false | se_devine | Vrai ou faux (partie « Ecosystème Hadoop » du cours) ? « MapReduce : framework de traitement des données distr |
| Chap2_Hadoop.pdf | 10 | definition_meaning | options_trahissent, se_devine | Quelle est la définition de « HBase » ? |
| chap4_MapReduce.pdf | 5 | definition_term | se_devine | Quel terme désigne : « le développeur définit une fonction de mappage dont le but sera d'analyser les données  |
| chap4_MapReduce.pdf | 6 | definition_meaning | options_trahissent, se_devine | Quelle est la définition de « Mélange » ? |
| chap4_MapReduce.pdf | 7 | definition_term | se_devine | Quel terme désigne : « Calculer le nombre d’occurrences des mots constituant le texte. » ? |
| Chapitre-2-Ingénierie-des-Exig | 19 | definition_term | se_devine | Quel terme désigne : « le développement, l'exploitation (ops) et d'autres parties prenantes. » ? |
| chapitre4.pdf | 1 | definition_term | se_devine | Quel terme correspond à cette description : « Messages courts, faciles à traiter par le navigateur et le serve |
| chapitre4.pdf | 1 | definition_meaning | se_devine | Qu'est-ce que « Auto-descriptif » ? |
| chapitre4.pdf | 1 | true_false | se_devine | Vrai ou faux ? « Stateless : Aucune information de session stockée côté serveur, réduisant la consommation de  |
| chapitre4.pdf | 5 | cloze_term | options_trahissent | Complétez : « Ces annotations sont utilisées pour associer des méthodes Java à des méthodes _____ spécifiques. |
| chapitre4.pdf | 5 | definition_meaning | se_devine | Quel est le rôle de « PUT » ? |
| chapitre4.pdf | 7 | definition_term | se_devine | Quel terme désigne : « @Path est utilisée pour définir le chemin d'accès relatif de la ressource. » ? |
| chapitre4.pdf | 8 | cloze_term | se_devine | Complétez : « Les requêtes _____ sont généralement utilisées pour mettre à jour une ressource existante sur le |
| chapitre4.pdf | 9 | cloze_term | se_devine | Complétez (« Paramètres des requêtes ») : « Utilisé pour extraire des valeurs à partir de l'_____ du chemin. » |
| Chapitre 2 - CI-Jenkins.pdf | 5 | definition_term | se_devine | Quel terme désigne : « Un serveur open source écrit en Java qui automatise l'intégration continue. » ? |
| Chapitre 2 - CI-Jenkins.pdf | 7 | definition_term | options_trahissent, se_devine | Quel terme complète cette définition : « … est une combinaison de plugins qui permettent de soutenir l'intégra |
| Chapitre 2 - CI-Jenkins.pdf | 11 | order_steps | suspecte | Remettez dans l'ordre les étapes de « Création d’un projet - Job Jenkins » : (A) Lancement du build ; (B) Créa |
| Chapitre 2 - CI-Jenkins.pdf | 13 | order_steps | suspecte | Remettez dans l'ordre les étapes de « Configuration d’un projet - Job Jenkins » : (A) Exécution des tests unit |
| Chapitre 2 - CI-Jenkins.pdf | 21 | definition_term | se_devine | Quel terme complète cette définition : « … est un code qui permet à plusieurs utilisateurs de modifier et d'ex |
| Chapitre 3.pdf | 9 | evaluation_disadvantage | se_devine | Quel est un inconvénient de Modèle de cycle ? |
| Chapitre 3.pdf | 9 | evaluation_not_advantage | se_devine, suspecte | Lequel de ces éléments n'est PAS un avantage de Modèle de cycle ? |
| Chapitre 3.pdf | 20 | order_steps | se_devine, suspecte | Remettez dans l'ordre les étapes de « Modèle de cycle de vie en Spirale (2/3) » : (A) Vérification, Validation |
| Chapitre 3.pdf | 32 | definition_term | se_devine | Quel terme complète cette définition : « … est une instance / implémentation de UP. » ? |
| Chapitre 3.pdf | 47 | cloze_term | se_devine | Complétez : « Un projet utilisant _____ est composé d'une suite d'itérations courtes de l'ordre de 3 à 6 semai |
| Chapitre 4  Architecture & Con | 6 | cloze_term | se_devine | Complétez cette étape : « Réutiliser le code (code source ou _____) produit par d'autres afin de réduire le te |
| Chapitre 4  Architecture & Con | 27 | evaluation_not_advantage | options_trahissent, suspecte | Lequel de ces éléments n'est PAS un avantage ? |
| Chapitre 4  Architecture & Con | 27 | evaluation_disadvantage | suspecte | Quel est un inconvénient ? |
| Chapitre 4  Architecture & Con | 28 | definition_term | options_trahissent | Quel terme correspond à cette description : « le plus connu des patrons d’architecture. » ? |
| Chapitre 4  Architecture & Con | 32 | evaluation_not_disadvantage | suspecte | Lequel de ces éléments n'est PAS un inconvénient de MVC ? |
| Chapitre 4  Architecture & Con | 32 | evaluation_advantage | suspecte | Parmi ces propositions, laquelle est un atout de MVC ? |
| Clustering.pdf | 2 | definition_term | se_devine | What is the name for: “no labelling based on human expertise”? |
| Clustering.pdf | 5 | definition_term | se_devine | What is the name for: “creates a hierarchy of clusters”? |
| Clustering.pdf | 5 | definition_term | se_devine | Which term matches this description: “creates a flat set of clusters without any explicit structure that would |
| DeepLearning_WordEmbeddings.pd | 34 | definition_meaning | suspecte | Which definition matches “CBOW Model”? |
| DeepLearning_WordEmbeddings.pd | 41 | definition_term | se_devine | What is the name for: “represents each document by a dense vector which is trained to predict words in the doc |
| DeepLearningIntro.pdf | 14 | definition_term | se_devine | Which term matches this description: “representations learned on big unlabelled dataset, but not specific neit |
| DevOps 3 - Livraison continue_ | 6 | definition_term | options_trahissent, se_devine | Quel terme désigne : « Chaque VM intègre son propre système » ? |
| DevOps 3 - Livraison continue_ | 8 | evaluation_not_advantage | se_devine | Lequel de ces éléments n'est PAS un avantage de VMs ? |
| DevOps 3 - Livraison continue_ | 9 | definition_meaning | options_trahissent | Qu'est-ce que « conteneurisation » ? |
| DevOps 3 - Livraison continue_ | 9 | definition_meaning | se_devine | Quel est le rôle de « Isolation au niveau des conteneurs » ? |
| DevOps 3 - Livraison continue_ | 15 | definition_term | se_devine | Quel terme complète cette définition : « … est une instance d’une image exécutée » ? |
| DevOps 3 - Livraison continue_ | 16 | definition_term | se_devine | Comment appelle-t-on : « Dépôt privé d’images Docker » ? |
| DevOps 3 - Livraison continue_ | 18 | statement_true | options_trahissent, se_devine | Quelle affirmation est vraie ? |
| Evaluation.pdf | 5 | definition_term | se_devine | Which term is defined as: “percentage of correctly predicted”? |
| Evaluation.pdf | 8 | definition_meaning | se_devine | What is “F-score”? |
| Evaluation.pdf | 10 | definition_term | se_devine | Which term is defined as: “a sort of percentage of agreement between the two clustering.”? |
| IT_Control_Objectives_for_Sarb | 12 | cloze_term | options_trahissent, se_devine | Fill in the blank: “Such systems, whether _____ or otherwise, are deeply integrated in initiating, authorizing |
| IT_Control_Objectives_for_Sarb | 16 | definition_term | options_trahissent | Which term completes this definition: “… are required to align IT with business requirements.”? |
| IT_Control_Objectives_for_Sarb | 22 | cloze_term | se_devine | Fill in the blank: “The sections that follow provide further insight into _____ and its implications for IT.” |
| IT_Control_Objectives_for_Sarb | 32 | association_category | se_devine | In “2.Assess IT Risk”, which term is associated with “Nature of technology”? |
| IT_Control_Objectives_for_Sarb | 49 | cloze_number | options_trahissent, se_devine | Complete this step: “Furthermore, nonaccelerated filers have until 15 December _____ provide an auditors attes |
| LectureSentimentAnalysis_Hybri | 15 | definition_term | se_devine | Which term matches this description: “words that are interchangeable in some context without changing the trut |
| LectureSentimentAnalysis_Hybri | 28 | definition_term | suspecte | Which term is defined as: “ex: « would”? |
| LectureSentimentAnalysis_Hybri | 32 | cloze_term | se_devine | Fill in the blank: ““_____” is a transitive verb and the target (Iphone) is its object” |
| LectureSentimentAnalysis_Hybri | 40 | definition_term | se_devine | Which term matches this description: “first-order markov chain (the probability of a particular state depends  |
| LectureSentimentAnalysis_Hybri | 52 | definition_term | se_devine | Which term matches this description: “social or ethical appraisal of other’s behavior”? |
| LectureSentimentAnalysis_Intro | 17 | definition_term | options_trahissent, se_devine | What is the name for: “enduring, affectively colored beliefs, dispositions towards objects or persons”? |
| LectureSentimentAnalysis_Intro | 18 | association_category | se_devine | In “Various types of sentiment categories”, which category does “Condescension” belong to? |
| LectureSentimentAnalysis_Intro | 18 | association_category | options_trahissent, se_devine | In “Various types of sentiment categories”, which category does “Likes and dislikes” belong to? |
| LectureSentimentAnalysis_Intro | 29 | cloze_term | options_trahissent | Fill in the blank (“Machine/deep learning”): “OTE (Opinion Target Extraction), with _____ annotations” |
| LectureSentimentAnalysis_Intro | 30 | evaluation_not_disadvantage | se_devine | Which of these is NOT a drawback of ML? |
| SentimentAnalysis_Data.pdf | 26 | cloze_number | options_trahissent, se_devine | Fill in the blank (“Measure the reliability of annotations”): “Ann1 uses positive label _____ of the time” |
| SonarQube.pdf | 1 | association_category | options_trahissent, suspecte | Dans « Tests Dynamiques vs Tests Statiques », à quelle catégorie appartient « Tests Dynamiques » ? |
| SonarQube.pdf | 1 | association_category | suspecte | Dans « Tests Dynamiques vs Tests Statiques », quel terme est associé à « Tests Statiques » ? |
| SonarQube.pdf | 5 | definition_term | suspecte | Comment appelle-t-on : « Code à vérifier manuellement » ? |
| Three-Lines-Model-Updated-Fren | 7 | cloze_term | se_devine | Complétez cette étape : « Instaure les structures et les processus de _____, y compris les comités auxiliaires |
