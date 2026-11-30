# Évaluation du chatbot du cours

14 cours. Recherche : lexicale (BM25 + n-grammes). Réponse **extractive** (phrases exactes du cours), seuils hors cours actuels : couverture ≥ 0.5, score ≥ 0.5.

**Jeu MANUEL « mise_au_point » (écrit pendant la mise au point : optimiste)** — 61 questions dans le cours, 24 hors cours

| Mesure | Valeur [IC 95 %] |
|---|---|
| Dans le cours : a répondu | 97 % [89–99] (59/61) |
| Dans le cours : bonne page en 1re source (hit@1) | 89 % [78–94] (54/61) |
| Dans le cours : bonne page dans les 3 premières (hit@3) | 98 % [91–100] (60/61) |
| Réponses données : page citée correcte | 95 % [86–98] (56/59) |
| Hors cours : refus correct | 88 % [69–96] (21/24) |
| Exactitude équilibrée | 0.921 |

**Jeu MANUEL « paraphrase » (questions jamais vues pendant le développement)** — 30 questions dans le cours, 0 hors cours

| Mesure | Valeur [IC 95 %] |
|---|---|
| Dans le cours : a répondu | 27 % [14–44] (8/30) |
| Dans le cours : bonne page en 1re source (hit@1) | 60 % [42–75] (18/30) |
| Dans le cours : bonne page dans les 3 premières (hit@3) | 77 % [59–88] (23/30) |
| Réponses données : page citée correcte | 88 % [53–98] (7/8) |
| Hors cours : refus correct | – |
| Exactitude équilibrée | 0.133 |

**Jeu AUTOMATIQUE (définitions du cours / termes d'autres cours)** — 269 questions dans le cours, 168 hors cours

| Mesure | Valeur [IC 95 %] |
|---|---|
| Dans le cours : a répondu | 99 % [97–100] (267/269) |
| Dans le cours : bonne page en 1re source (hit@1) | 96 % [92–97] (257/269) |
| Dans le cours : bonne page dans les 3 premières (hit@3) | 99 % [97–100] (266/269) |
| Réponses données : page citée correcte | 99 % [97–100] (265/267) |
| Hors cours : refus correct | 98 % [95–99] (165/168) |
| Exactitude équilibrée | 0.987 |

Détail du jeu automatique : auto_definition : 185 · auto_lien : 84 · auto_neg_difficile : 84 · auto_neg_facile : 84.

## Réglage des seuils « hors cours » (balayage sur le jeu automatique)

Règle : parmi les réglages à moins de 0,01 du meilleur, le plus prudent (couverture puis score les plus hauts).

| Couverture min. | Score min. | Exactitude équilibrée |
|---|---|---|
| 0.4 | 0.4 | 0.989 |
| 0.3 | 0.4 | 0.989 |
| 0.5 | 0.5 | 0.987 |
| 0.5 | 0.4 | 0.987 |
| 0.4 | 0.5 | 0.987 |
| 0.3 | 0.5 | 0.987 |
| 0.4 | 0.3 | 0.936 |
| 0.3 | 0.3 | 0.936 |

Meilleur réglage : couverture ≥ 0.5, score ≥ 0.5. Sur le jeu manuel, ce réglage donne une exactitude équilibrée de 0.806.

## Questions du jeu manuel (réponse extractive)

| Cours | Question | Attendu | Réponse | Pages sources |
|---|---|---|---|---|
| DevOps 3 - Livraison continu | Qu'est-ce qu'un conteneur ? | p. 10,15 | D'après le cours : « →Un conteneur est une instance d’une image exécutée » (p. 15, « Docker - Lexique ») « Conteneur : Image exécutable d’un environnement complet incluant code, librairies, outils et configuration. » (p. | [15, 12, 12] |
| DevOps 3 - Livraison continu | Quelles sont les limites des machines virtuelles ? | p. 8 | D'après le cours : « Exécution sous forme de VM : Ces machines virtuelles (VM) s'exécutent sur un serveur. » (p. 6, « La Virtualisation lourde ») « Limites : Gaspillage de ressources • Manque de flexibilité • Complexité  | [6, 3, 12] |
| DevOps 3 - Livraison continu | Qui a créé Docker ? | p. 13 | D'après le cours : « Docker est un logiciel créé par Solomon Hykes et développé par Docker, Inc. » (p. 13, « Docker - Définition ») | [13, 20, 16] |
| DevOps 3 - Livraison continu | Quelles éditions de Docker existent ? | p. 14 | D'après le cours : « Docker propose deux éditions distinctes, qui offrent des fonctionnalités adaptées à différents besoins : Version Communauté (Community Edition : CE) : Pour les utilisateurs individuels et les petites | [14, 19, 20] |
| DevOps 3 - Livraison continu | Quels sont les inconvénients de Docker ? | p. 19 | D'après le cours : « Docker présente quelques inconvénients parmi lesquelles nous pouvons citer : La difficulté de gérer plusieurs conteneurs simultanément • Possible failles de sécurité (conteneurs partagent le même sys | [19, 2, 13] |
| DevOps 3 - Livraison continu | Quel est le rôle du Docker Engine ? | p. 20 | D'après le cours : « Docker Engine est le cœur de Docker, responsable de l'exécution des conteneurs. Docker Daemon : Le service en arrière-plan qui gère les opérations de conteneurisation sur le système hôte. Docker CLI  | [20, 13, 2] |
| DevOps 3 - Livraison continu | Qu'est-ce que Kubernetes ? | refus | Je ne trouve pas cette information dans ce cours. |  |
| DevOps 3 - Livraison continu | Comment configurer un job Jenkins ? | refus | Je ne trouve pas cette information dans ce cours. |  |
| Chapitre 2 - CI-Jenkins.pdf | Qu'est-ce que Jenkins ? | p. 5 | D'après le cours : « Jenkins : Un serveur open source écrit en Java qui automatise l'intégration continue. » (p. 5, « Jenkins - Définition ») | [5, 2, 8] |
| Chapitre 2 - CI-Jenkins.pdf | Pourquoi a-t-on besoin de l'intégration continue ? | p. 4 | D'après le cours : « Détecter les problèmes ou les bugs le plus tôt possible dans le cycle de développement. Intégrer l'ensemble de la base de code, la construire et la tester en permanence pour attraper les erreurs pote | [4, 6, 2] |
| Chapitre 2 - CI-Jenkins.pdf | Qu'est-ce qu'un pipeline Jenkins ? | p. 7,21 | D'après le cours : « Un Pipeline est une combinaison de plugins qui permettent de soutenir l'intégration et la mise en place de pipelines de livraison continue en utilisant Jenkins. » (p. 7, « Jenkins - Pipeline ») « Le  | [7, 21, 23] |
| Chapitre 2 - CI-Jenkins.pdf | À quoi sert un job dans Jenkins ? | p. 11,13 | D'après le cours : « Un projet dans Jenkins est symbolisé par un "job" qui englobe plusieurs étapes du processus de build. » (p. 11, « Création d’un projet - Job Jenkins ») « Tous les projets dans Jenkins suivent ces tro | [11, 26, 12] |
| Chapitre 2 - CI-Jenkins.pdf | Quels sont les déclencheurs du build ? | p. 17 | D'après le cours : « Déclencheurs du build : cette section permet de configurer l’élément déclencheur de construction. » (p. 17, « Configuration d’un projet - Freestyle ») « La configuration d’un projet Pipeline comporte | [17, 22, 26] |
| Chapitre 2 - CI-Jenkins.pdf | Qu'est-ce qu'un Dockerfile ? | refus | Je ne trouve pas cette information dans ce cours. |  |
| Chapitre 2 - CI-Jenkins.pdf | Comment fonctionne le protocole TCP ? | refus | Je ne trouve pas cette information dans ce cours. |  |
| Clustering.pdf | What is the difference between clustering and classification? | p. 3 | According to the course: « Classification is a form of supervised learning » (p. 3, « Clustering vs. classification ») | [3, 7, 6] |
| Clustering.pdf | Which distances are used in NLP? | p. 9 | According to the course: « Some distances used in NLP: Euclidean distance • Distance / similarity cosine (seen previously in this lecture) • Distance from Jaccard • Word Mover Distance using word embeddings representatio | [9, 12, 10] |
| Clustering.pdf | What is the Word Mover Distance? | p. 10 | According to the course: « Some distances used in NLP: Euclidean distance • Distance / similarity cosine (seen previously in this lecture) • Distance from Jaccard • Word Mover Distance using word embeddings representatio | [9, 10, 12] |
| Clustering.pdf | How does k-means work? | p. 12,13,14 | According to the course: « Distance measure : Objective function to minimize • Intra-cluster inertia : • ex: average squared Euclidean distance of documents from their cluster centers μk • Intra-cluster inertia : ex: ave | [12, 16, 15] |
| Clustering.pdf | What is Latent Semantic Analysis? | p. 18 | According to the course: « Principle: decomposition of matrices (here term/document matrix) according to their eigen (or singular) directions to retain a maximum of information on a minimum number of dimensions. • makes  | [18, 6, 7] |
| Clustering.pdf | What is a random forest? | refus | I cannot find this information in this course. |  |
| Clustering.pdf | What is backpropagation? | refus | I cannot find this information in this course. |  |
| BackToDeepLearning.pdf | What is multi-task learning? | p. 13 | According to the course: « "learning tasks in parallel while using a shared representation ; what is learned for each task can help other tasks be learned better." from Caruana, R., 1997. » (p. 13, « Multi-task learning  | [13, 16, 18] |
| BackToDeepLearning.pdf | What is the drawback of fine-tuning? | p. 12 | According to the course: « Drawback of fine-tuning : Illustration for sentiment analysis Pretrained word vectors for words in the test set Word vectors fine-tuned for sentiment analysis during the training for words in t | [12, 18, 11] |
| BackToDeepLearning.pdf | When should we use pre-trained word vectors? | p. 3 | According to the course: « Use pre-trained word vectors as input to learn a NN classifier on your data/task » (p. 3, « Use pre-trained word vectors and learn a NN classifier ») « pre-trained word vectors : representation | [3, 5, 12] |
| BackToDeepLearning.pdf | What are recurrent neural networks? | p. 26 | According to the course: « Read inputs xt to accumulate state ht and predict outputs yt. Variants : LSTM networks (Long Short Term Memory Networks) in order to better control the flow of information2, RNN using gating me | [26, 19, 27] |
| BackToDeepLearning.pdf | What is k-means clustering? | refus | I cannot find this information in this course. |  |
| SentimentAnalysis_Data.pdf | How to build a labelled dataset? | p. 5 | According to the course: « - The two steps • - Data collection • - Data annotation • - Importance of data • - Quality of models learned <= sufficient quantity and quality of data and annotations » (p. 5, « How to build a | [5, 1, 28] |
| SentimentAnalysis_Data.pdf | How can we measure the reliability of annotations? | p. 23,24,25,26,27 | According to the course: « - Opinion/Emotion phenomenon = subjective phenomenon ─We do not all have the same perception of an opinion expressed by the other • - TODO: - Multiple annotators • - Assess the degree of reliab | [23, 27, 24] |
| SentimentAnalysis_Data.pdf | What is GATE? | p. 21 | According to the course: « Fine-grained annotation at the span level for sequence labelling tasks » (p. 21, « Other Example of Annotation Tool: GATE ») | [21, 22, 17] |
| SentimentAnalysis_Data.pdf | Which datasets exist for sentiment analysis? | p. 2,3,4 | According to the course: « - For basic sentiment classification • - polarity (positive negative) • ─IMDB (see Tutorial/Lab) : movie reviews • - Emotion categories ─SILICONE : conversations ─GoEmotions » (p. 2, « Examples | [2, 1, 4] |
| SentimentAnalysis_Data.pdf | What is a convolutional neural network? | refus | According to the course: « "Adaptive recursive neural network for target-dependent twitter sentiment classification." » (p. 4, « Examples of datasets for sentiment analysis ») | [4, 13, 7] |
| DeepLearning_WordEmbeddings. | What is distributional semantics? | p. 4 | According to the course: « Hypothesis : 2 words occurring in a same context have a semantic proximity » (p. 4, « Distributional semantics ») | [4, 5, 3] |
| DeepLearning_WordEmbeddings. | What is the main idea of word2vec? | p. 14 | According to the course: « Directly learn low-dimensional dense word vectors from a large corpus of text • Instead of computing cooccurrence counts → predict surrounding words of every word of the corpus (Inspired from n | [14, 17, 22] |
| DeepLearning_WordEmbeddings. | What are the limitations of word2vec? | p. 38 | According to the course: « We don’t have representations for words that did not appear in the training data. Representations of polysemous words include all senses in one vector • Apple, Orange, etc. Power (EDF) vs. grap | [38, 17, 22] |
| DeepLearning_WordEmbeddings. | What is FastText? | p. 39 | According to the course: « Mikolov, Enriching Word Vectors with Subword Information • In order to obtain representations for words that did not appear in the training data. skipgram model, where each word is represented  | [39, 18, 35] |
| DeepLearning_WordEmbeddings. | What is Doc2vec? | p. 41 | According to the course: « Doc2vec : represents each document by a dense vector which is trained to predict words in the document » (p. 41, « Document level specific representations ») | [41, 18, 17] |
| DeepLearning_WordEmbeddings. | What is the drawback of SVD? | p. 13 | According to the course: « Bad for millions of words or documents • Hard to incorporate new words or documents » (p. 13, « SVD drawback ») | [13, 11, 18] |
| DeepLearning_WordEmbeddings. | What is cosine similarity? | refus | I cannot find this information in this course. |  |
| DeepLearning_WordEmbeddings. | How does a hidden Markov model work? | refus | According to the course: « Neural feedforward probabilistic models: the information moves in only one direction, forward, from the input nodes, through the hidden nodes and to the output nodes. There are no cycles or loo | [15, 31, 40] |
| LectureSentimentAnalysis_Int | How is the course evaluated? | p. 10 | According to the course: « Appraisal theory [Martin and White, 2005]: an appraisal expression is a source who evaluates a target -> 3 components. • Je suis satisfait des contacts • Source analysis: Je • Target analysis:  | [21, 13, 10] |
| LectureSentimentAnalysis_Int | What is the difference between machine learning and rule-based approaches? | p. 30 | According to the course: « require a labelled dataset (big dataset for deep learning approaches) while: annotating data in opinions is a difficult task • difficult interpretation of trained models • difficult to transfer | [30, 27, 26] |
| LectureSentimentAnalysis_Int | What is a source-target sentiment model? | p. 21 | According to the course: « Linguistics can help ! Comes from systemic functional linguistics • Appraisal theory [Martin and White, 2005]: an appraisal expression is a source who evaluates a target -> 3 components. • Je s | [21, 26, 22] |
| LectureSentimentAnalysis_Int | How to choose sentiment categories? | p. 16 | According to the course: « Positive/negative classes are too vague: Negative emotion? « I am sad» • Negative opinion? « I like this plot » • Negative mood? « I am in a bad mood, today» • Emotion, mood, attitude, are diff | [16, 15, 18] |
| LectureSentimentAnalysis_Int | What is the perplexity of a language model? | refus | I cannot find this information in this course. |  |
| LectureSentimentAnalysis_Hyb | What is SentiWordNet? | p. 13,17 | According to the course: « Principle : add to each synset a positive score, a negative score AND an objective score between 0 and 1 • [estimable(J,3)] “may be computed or estimated” Pos 0 Neg 0 Obj 1 • [estimable(J,1)] “ | [17, 12, 13] |
| LectureSentimentAnalysis_Hyb | What is LIWC? | p. 20 | According to the course: « LIWC (Linguistic Inquiry and Word Count) - Pennebaker, J.W., Booth, R.J., & Francis, M.E. 2300 mots, >70 classes » (p. 20, « LIWC ») « Words in category » (p. 21, « English LIWC ») | [20, 21, 46] |
| LectureSentimentAnalysis_Hyb | What is hedging? | p. 29 | According to the course: « Hedging appropriately is a pragmatic competence. » (p. 29, « Ex: hedging detection ») | [29, 46, 6] |
| LectureSentimentAnalysis_Hyb | What is part of speech tagging? | p. 34 | According to the course: « Task for the attribution of grammatical categories » (p. 34, « Part of Speech tagging ») « Syntactic categories (parts of speech) : « #PREP_DE » « #NEG » » (p. 24, « Rules for knowledge-driven  | [34, 24, 46] |
| LectureSentimentAnalysis_Hyb | What is the chunking task? | p. 35 | According to the course: « [John] [talked] [to the children][about drugs] • Detection of syntactic components : Noun phrase (groupe nominal), verbal phrase (noyau verbal), etc. • Borderline detection • Phrase labelling 2 | [35, 38, 36] |
| LectureSentimentAnalysis_Hyb | What is Docker? | refus | I cannot find this information in this course. |  |
| Evaluation.pdf | What is the Rand index? | p. 10 | According to the course: « RandIndex is the accuracy » (p. 10, « Comparing two clustering ») « RandIndex: a sort of percentage of agreement between the two clustering. » (p. 10, « Comparing two clustering ») | [10, 9, 12] |
| Evaluation.pdf | What does performance depend on? | p. 2 | According to the course: « Performance depends on : the type of task : • Ex: target identification, polarity classification • the number and type of classes • positive vs. negative • multi-class • fear vs. anger more sub | [2, 11, 3] |
| Evaluation.pdf | What is recall? | p. 6 | According to the course: « F-score : harmonic mean between recall and precision » (p. 8, « Introduction ») « Recall for class c » (p. 6, « Introduction ») | [8, 6, 4] |
| Evaluation.pdf | What is a word embedding? | refus | I cannot find this information in this course. |  |
| Chap2_Hadoop.pdf | Quels sont les atouts de Hadoop ? | p. 6 | D'après le cours : « La gestion des défaillances : que ce soit au niveau du stockage ou traitement, les nœuds responsables de ces opérations durant le processus de Hadoop sont automatiquement gérés en cas de défaillance. | [6, 3, 13] |
| Chap2_Hadoop.pdf | Quels sont les inconvénients de Hadoop ? | p. 7 | D'après le cours : « Les Distributions Hadoop vise a résoudre les problèmes d’incompatibilité des versions. » (p. 13, « Distribution Hadoop ») « Packager les produits Hadoop dans divers format d’installation » (p. 13, «  | [13, 3, 7] |
| Chap2_Hadoop.pdf | Qu'est-ce qu'une distribution Hadoop ? | p. 13 | D'après le cours : « Les Distributions Hadoop vise a résoudre les problèmes d’incompatibilité des versions. Les vendeurs des distributions vont : Intégrer un jeu de test du produit Hadoop • Packager les produits Hadoop d | [13, 14, 3] |
| Chap2_Hadoop.pdf | Quels sont les principaux composants de Hadoop ? | p. 10 | D'après le cours : « Au début, Hadoop a été connu par ses deux principaux composants » (p. 10, « Ecosystème Hadoop ») « Aujourd'hui, en plus de HDFS et MapReduce, on trouve plusieurs autres composants : HBase: base de do | [10, 8, 13] |
| Chap2_Hadoop.pdf | Quel est le rôle du NameNode ? | refus | Je ne trouve pas cette information dans ce cours. |  |
| Chap2_Hadoop.pdf | Qu'est-ce que Docker ? | refus | Je ne trouve pas cette information dans ce cours. |  |
| DeepLearningIntro.pdf | What is the difference between classical machine learning and deep learning? | p. 4,5,7 | According to the course: « Could language processing be seen as a linear problem ? NLP requirements : Input-output functions should solve the selectivity-invariance dilemma • insensitive to irrelevant variations of the i | [4, 2, 5] |
| DeepLearningIntro.pdf | What are the objectives of the course? | p. 2 | According to the course: « you will be able • to explain the "philosophy" of deep learning vs. classical machine learning approaches • to cite other neural network architectures for NLP tasks and explain their underlying | [2, 8, 6] |
| DeepLearningIntro.pdf | What is Hadoop? | refus | I cannot find this information in this course. |  |
| Chap1_Introduction_Big_Data. | Qu'est-ce que le Big Data ? | p. 17 | D'après le cours : « Le Big Data est devenu un centre d’intérêt majeur pour le monde IT. En général, ce terme renvoie à des types de données relativement nouveaux (vidéo, images, son, etc.) qui génèrent des fichiers volu | [17, 3, 34] |
| Chap1_Introduction_Big_Data. | Quelles compétences doit avoir un data scientist ? | p. 22 | D'après le cours : « On associe trois compétences fortes chez un data scientist : les méthodes mathématiques et statistiques, • la programmation • la compréhension des enjeux métier. » (p. 22, « Un nouveau métier : le Da | [22, 38, 3] |
| Chap1_Introduction_Big_Data. | Qu'est-ce que la science des données ? | p. 21 | D'après le cours : « Science de données :extraction intelligentes et efficace des connaissances à partir des big data » (p. 21, « La science de données ») | [21, 25, 7] |
| Chap1_Introduction_Big_Data. | Quels sont les défis du Big Data pour l'entreprise ? | p. 38 | Je ne trouve pas cette information dans ce cours. |  |
| Chap1_Introduction_Big_Data. | Quels sont les 3V du Big Data ? | refus | Je ne trouve pas cette information dans ce cours. |  |
| Chap1_Introduction_Big_Data. | C'est quoi NoSQL ? | refus | Je ne trouve pas cette information dans ce cours. |  |
| Sequence_Modeling_Part1.pdf | What is a language model? | p. 4 | According to the course: « A Language Model (LM) estimates the probabilities of text sequences. » (p. 4, « What is language modeling ? ») « Extensions of recurrent neural network language model, (Mikolov et al, 2011) » ( | [4, 150, 30] |
| Sequence_Modeling_Part1.pdf | What is the Markov assumption? | p. 27 | According to the course: « We use the simplifying Markov assumption: the probability → depends upon a ﬁxed number of words (the order). (Order 1) P(modeling∣What is language) ≈ P(modeling∣language) • (Order 2) P(modeling | [27, 28, 5] |
| Sequence_Modeling_Part1.pdf | What is perplexity? | p. 44,45,46 | According to the course: « We want it to give low perplexity to new (testing) data ! » (p. 47, « N-gram models: Evaluation ») « Intrinsic evaluation - Perplexity: A measure of uncertainty: how surprised is the model by t | [47, 45, 46] |
| Sequence_Modeling_Part1.pdf | What is smoothing? | p. 54 | According to the course: « This is also called Laplace Smoothing: » (p. 58, « N-gram models: Add-1 smoothing ») « To avoid unseen -grams having a zero probability, we use → n smoothing: the idea is to 'steal' a little of | [58, 54, 64] |
| Sequence_Modeling_Part1.pdf | What are subword models? | p. 192 | According to the course: « Common issues with word-based models: The vocabulary is closed - especially an issue when spelling varies We are missing a lot of information linking words » (p. 192, « Subwords models ») « Fas | [192, 201, 194] |
| Sequence_Modeling_Part1.pdf | What is SentiWordNet? | refus | I cannot find this information in this course. |  |
| SonarQube.pdf | C'est quoi SonarQube ? | p. * | D'après le cours : « SonarQube = Le professeur qui corrige ton code avant que tu ne le déploies ! » « SonarQube — Analyse la qualité » | [None, None, None] |
| SonarQube.pdf | Qu'est-ce que Kubernetes ? | refus | Je ne trouve pas cette information dans ce cours. |  |
| DevOps 3 - Livraison continu | Quel est le prix de la version Entreprise de Docker ? | refus | D'après le cours : « Docker propose deux éditions distinctes, qui offrent des fonctionnalités adaptées à différents besoins : Version Communauté (Community Edition : CE) : Pour les utilisateurs individuels et les petites | [14, 2, 13] |
| DevOps 3 - Livraison continu | En quelle année Docker a-t-il été créé ? | refus | Je ne trouve pas cette information dans ce cours. |  |
| Chap2_Hadoop.pdf | Qui a créé Hadoop ? | refus | Je ne trouve pas cette information dans ce cours. |  |
| DeepLearning_WordEmbeddings. | Who invented BERT? | refus | I cannot find this information in this course. |  |
| Chapitre 2 - CI-Jenkins.pdf | En quel langage Jenkins est-il écrit ? | p. 5 | Je ne trouve pas cette information dans ce cours. |  |
| Chap1_Introduction_Big_Data. | Quel pourcentage des données du monde a été créé au cours des deux dernières années ? | p. 7 | D'après le cours : « 90% des données dans le monde ont été créées au cours des deux dernières années. » (p. 7, « Expansion volume de données ») « Plus de données créées dans les trois dernières années que dans les 100 an | [7, 4, 17] |
| Chap1_Introduction_Big_Data. | De combien le vol de véhicules a-t-il chuté à Memphis ? | p. 35 | D'après le cours : « Le vol de véhicules motorisés a chuté de 55% ! » (p. 35, « Big Data et crime ») | [35, 17, 7] |
| DevOps 3 - Livraison continu | Quels sont les points faibles de Docker ? | p. 19 | Je ne trouve pas cette information dans ce cours. |  |
| DevOps 3 - Livraison continu | Pourquoi choisir Docker, quels bénéfices apporte-t-il ? | p. 18 | Je ne trouve pas cette information dans ce cours. |  |
| DevOps 3 - Livraison continu | Quels problèmes posent les VMs ? | p. 8 | Je ne trouve pas cette information dans ce cours. |  |
| DevOps 3 - Livraison continu | En quoi un conteneur diffère-t-il d'une machine virtuelle ? | p. 9,11,12 | D'après le cours : « Plusieurs conteneurs peuvent partager le même système d'exploitation pour différentes tâches. » (p. 11, « Machines Virtuelles (VMs) : ») « Léger : Les conteneurs exploitent et partagent l’OS hôte, ce | [11, 18, 12] |
| DevOps 3 - Livraison continu | Quel élément de Docker fait tourner les conteneurs ? | p. 20 | Je ne trouve pas cette information dans ce cours. |  |
| Chapitre 2 - CI-Jenkins.pdf | Pourquoi fusionner souvent le code des développeurs ? | p. 3,4 | Je ne trouve pas cette information dans ce cours. |  |
| Chapitre 2 - CI-Jenkins.pdf | Comment lancer une construction automatiquement à intervalles réguliers ? | p. 17 | Je ne trouve pas cette information dans ce cours. |  |
| Chapitre 2 - CI-Jenkins.pdf | Quel serveur open source automatise l'intégration du code ? | p. 5 | D'après le cours : « Jenkins : Un serveur open source écrit en Java qui automatise l'intégration continue. » (p. 5, « Jenkins - Définition ») | [5, 6, 9] |
| Chap2_Hadoop.pdf | Quels sont les avantages de Hadoop ? | p. 6 | Je ne trouve pas cette information dans ce cours. |  |
| Chap2_Hadoop.pdf | Hadoop convient-il aux requêtes en temps réel ? | p. 7 | I cannot find this information in this course. |  |
| Chap2_Hadoop.pdf | Quels outils complètent HDFS et MapReduce ? | p. 10,11,12 | Je ne trouve pas cette information dans ce cours. |  |
| Chap1_Introduction_Big_Data. | Quels sont les défis du Big Data pour les entreprises ? | p. 38 | Je ne trouve pas cette information dans ce cours. |  |
| Chap1_Introduction_Big_Data. | Quel nouveau métier est apparu avec le Big Data ? | p. 21,22 | D'après le cours : « un nouveau métier caractéristique du Big Data, » (p. 21, « Data Scientist : ») « On associe trois compétences fortes chez un data scientist : les méthodes mathématiques et statistiques, • la programm | [21, 22, 4] |
| Chap1_Introduction_Big_Data. | Quels risques le Big Data pose-t-il pour la vie privée ? | p. 39,40,41 | Je ne trouve pas cette information dans ce cours. |  |
| Clustering.pdf | How can we group documents when we have no labels? | p. 2,3 | I cannot find this information in this course. |  |
| Clustering.pdf | Which measures can compare two documents? | p. 6,9,10 | I cannot find this information in this course. |  |
| DeepLearning_WordEmbeddings. | How can we obtain short dense vectors instead of huge count matrices? | p. 11,14 | I cannot find this information in this course. |  |
| DeepLearning_WordEmbeddings. | How to get vectors for words never seen during training? | p. 38,39 | I cannot find this information in this course. |  |
| DeepLearning_WordEmbeddings. | Which model gives a word a different vector depending on its context? | p. 40 | According to the course: « polysemous words have different representations depending on their contexts » (p. 40, « BERT ») | [40, 21, 42] |
| LectureSentimentAnalysis_Int | How are students graded in this course? | p. 10 | I cannot find this information in this course. |  |
| LectureSentimentAnalysis_Hyb | Which dictionaries of opinion words can be used? | p. 13,17,19,20,21,23 | According to the course: « LIWC (Linguistic Inquiry and Word Count) - Pennebaker, J.W., Booth, R.J., & Francis, M.E. » (p. 20, « LIWC ») « Highlight the expressions corresponding to the expression of an opinion. » (p. 2, | [20, 2, 14] |
| LectureSentimentAnalysis_Hyb | How can we detect cautious or softened statements? | p. 29 | I cannot find this information in this course. |  |
| Evaluation.pdf | How do we measure agreement between two groupings of documents? | p. 10 | I cannot find this information in this course. |  |
| Evaluation.pdf | Which metric is misleading when classes are unbalanced? | p. 5 | I cannot find this information in this course. |  |
| Sequence_Modeling_Part1.pdf | How do we avoid giving zero probability to n-grams never seen? | p. 54,58,61 | I cannot find this information in this course. |  |
| Sequence_Modeling_Part1.pdf | How do we measure how surprised a language model is by the data? | p. 44,45,46 | According to the course: « Intrinsic evaluation - Perplexity: A measure of uncertainty: how surprised is the model by the data ? » (p. 45, « N-gram models: Evaluation ») | [45, 100, 47] |
| BackToDeepLearning.pdf | How can pre-trained vectors be adapted to sentiment analysis? | p. 7,11,12 | According to the course: « Drawback of fine-tuning : Illustration for sentiment analysis Pretrained word vectors for words in the test set Word vectors fine-tuned for sentiment analysis during the training for words in t | [12, 3, 5] |
| BackToDeepLearning.pdf | What is it called when one network learns several tasks at the same time? | p. 13 | I cannot find this information in this course. |  |
| SentimentAnalysis_Data.pdf | How do we check that annotators agree with each other? | p. 23,24,25,26,27 | I cannot find this information in this course. |  |
| DeepLearningIntro.pdf | Why learn representations automatically instead of designing features by hand? | p. 4,5,7 | According to the course: « With this option, the challenge is on the design of hand- engineered features » (p. 6, « First option :Classical machine learning ») « STEP 2 : The features computed by the deep layers of the n | [6, 13, 7] |
