# Évaluation du chatbot du cours

36 cours. Recherche : LlamaIndex · paraphrase-multilingual · chunks « section » · hybride_adaptatif α=0.3 · top 3. Réponse **extractive** (phrases exactes du cours), seuils hors cours actuels : couverture ≥ 0.5, score ≥ 0.5.

**Jeu MANUEL « mise_au_point » (écrit pendant la mise au point : optimiste)** — 61 questions dans le cours, 24 hors cours

| Mesure | Valeur [IC 95 %] |
|---|---|
| Dans le cours : a répondu | 98 % [91–100] (60/61) |
| Dans le cours : bonne page en 1re source (hit@1) | 92 % [82–96] (56/61) |
| Dans le cours : bonne page dans les 3 premières (hit@3) | 98 % [91–100] (60/61) |
| Réponses données : page citée correcte | 97 % [89–99] (58/60) |
| Hors cours : refus correct | 83 % [64–93] (20/24) |
| Exactitude équilibrée | 0.908 |

**Jeu MANUEL « paraphrase » (questions jamais vues pendant le développement)** — 30 questions dans le cours, 0 hors cours

| Mesure | Valeur [IC 95 %] |
|---|---|
| Dans le cours : a répondu | 77 % [59–88] (23/30) |
| Dans le cours : bonne page en 1re source (hit@1) | 83 % [66–93] (25/30) |
| Dans le cours : bonne page dans les 3 premières (hit@3) | 90 % [74–97] (27/30) |
| Réponses données : page citée correcte | 87 % [68–95] (20/23) |
| Hors cours : refus correct | – |
| Exactitude équilibrée | 0.383 |

**Jeu AUTOMATIQUE (définitions du cours / termes d'autres cours)** — 546 questions dans le cours, 422 hors cours

| Mesure | Valeur [IC 95 %] |
|---|---|
| Dans le cours : a répondu | 95 % [93–96] (518/546) |
| Dans le cours : bonne page en 1re source (hit@1) | 90 % [87–92] (491/546) |
| Dans le cours : bonne page dans les 3 premières (hit@3) | 96 % [94–97] (522/546) |
| Réponses données : page citée correcte | 97 % [95–98] (503/518) |
| Hors cours : refus correct | 98 % [96–99] (414/422) |
| Exactitude équilibrée | 0.965 |

Détail du jeu automatique : auto_definition : 340 · auto_lien : 206 · auto_neg_difficile : 206 · auto_neg_facile : 216.

## Réglage des seuils « hors cours » (balayage sur le jeu automatique)

Règle : parmi les réglages à moins de 0,01 du meilleur, le plus prudent (couverture puis score les plus hauts).

| Couverture min. | Score min. | Exactitude équilibrée |
|---|---|---|
| 0.4 | 0.4 | 0.980 |
| 0.3 | 0.4 | 0.980 |
| 0.5 | 0.5 | 0.965 |
| 0.5 | 0.4 | 0.965 |
| 0.4 | 0.5 | 0.965 |
| 0.3 | 0.5 | 0.965 |
| 0.3 | 0.3 | 0.963 |
| 0.4 | 0.3 | 0.961 |

Meilleur réglage : couverture ≥ 0.4, score ≥ 0.4. Sur le jeu manuel, ce réglage donne une exactitude équilibrée de 0.837.

## Questions du jeu manuel (réponse extractive)

| Cours | Question | Attendu | Réponse | Pages sources |
|---|---|---|---|---|
| DevOps 3 - Livraison continu | Qu'est-ce qu'un conteneur ? | p. 10,15 | Voici ce que dit le cours :
- →Un conteneur est une instance d’une image exécutée (p. 15)
- Conteneur : Image exécutable d’un environnement complet incluant code, librairies, outils et configuration. (p. 15) | [15, 12, 10] |
| DevOps 3 - Livraison continu | Quelles sont les limites des machines virtuelles ? | p. 8 | Voici ce que dit le cours :
- Machine invité (machine virtuelle) Conteneur (p. 12)
- Exécution sous forme de VM : Ces machines virtuelles (VM) s'exécutent sur un serveur. (p. 6)
- Architecture virtuelle grâce à l'émergen | [12, 6, 4] |
| DevOps 3 - Livraison continu | Qui a créé Docker ? | p. 13 | Voici ce que dit le cours :
- Docker est un logiciel créé par Solomon Hykes et développé par Docker, Inc. (p. 13) | [13, 20, 16] |
| DevOps 3 - Livraison continu | Quelles éditions de Docker existent ? | p. 14 | Voici ce que dit le cours :
- Docker propose deux éditions distinctes, qui offrent des fonctionnalités adaptées à différents besoins : Version Communauté (Community Edition : CE) : Pour les utilisateurs individuels et le | [14, 16, 13] |
| DevOps 3 - Livraison continu | Quels sont les inconvénients de Docker ? | p. 19 | Voici ce que dit le cours :
- Docker présente quelques inconvénients parmi lesquelles nous pouvons citer : La difficulté de gérer plusieurs conteneurs simultanément
- Possible failles de sécurité (conteneurs partagent le | [19, 20, 16] |
| DevOps 3 - Livraison continu | Quel est le rôle du Docker Engine ? | p. 20 | Voici ce que dit le cours :
- Docker Engine est le cœur de Docker, responsable de l'exécution des conteneurs.
- Docker Daemon : Le service en arrière-plan qui gère les opérations de conteneurisation sur le système hôte.
 | [20, 13, 16] |
| DevOps 3 - Livraison continu | Qu'est-ce que Kubernetes ? | refus | Je ne trouve pas cette information dans ce cours. |  |
| DevOps 3 - Livraison continu | Comment configurer un job Jenkins ? | refus | Je ne trouve pas cette information dans ce cours. |  |
| Chapitre 2 - CI-Jenkins.pdf | Qu'est-ce que Jenkins ? | p. 5 | Voici ce que dit le cours :
- Jenkins : Un serveur open source écrit en Java qui automatise l'intégration continue. (p. 5) | [5, 2, 2] |
| Chapitre 2 - CI-Jenkins.pdf | Pourquoi a-t-on besoin de l'intégration continue ? | p. 4 | Voici ce que dit le cours :
- Détecter les problèmes ou les bugs le plus tôt possible dans le cycle de développement. Intégrer l'ensemble de la base de code, la construire et la tester en permanence pour attraper les err | [4, 29, 3] |
| Chapitre 2 - CI-Jenkins.pdf | Qu'est-ce qu'un pipeline Jenkins ? | p. 7,21 | Voici ce que dit le cours :
- Un Pipeline est une combinaison de plugins qui permettent de soutenir l'intégration et la mise en place de pipelines de livraison continue en utilisant Jenkins. (p. 7)
- Le pipeline Jenkins  | [7, 21, 23] |
| Chapitre 2 - CI-Jenkins.pdf | À quoi sert un job dans Jenkins ? | p. 11,13 | Voici ce que dit le cours :
- Un projet dans Jenkins est symbolisé par un "job" qui englobe plusieurs étapes du processus de build. (p. 11)
- Tous les projets dans Jenkins suivent ces trois étapes : 1. Création du job.
- | [11, 2, 12] |
| Chapitre 2 - CI-Jenkins.pdf | Quels sont les déclencheurs du build ? | p. 17 | Voici ce que dit le cours :
- Déclencheurs du build : cette section permet de configurer l’élément déclencheur de construction. (p. 17) | [17, 11, 18] |
| Chapitre 2 - CI-Jenkins.pdf | Qu'est-ce qu'un Dockerfile ? | refus | Je ne trouve pas cette information dans ce cours. |  |
| Chapitre 2 - CI-Jenkins.pdf | Comment fonctionne le protocole TCP ? | refus | Je ne trouve pas cette information dans ce cours. |  |
| Clustering.pdf | What is the difference between clustering and classification? | p. 3 | Here is what the course says:
- Classification is a form of supervised learning (p. 3) | [3, 5, 4] |
| Clustering.pdf | Which distances are used in NLP? | p. 9 | Here is what the course says:
- Some distances used in NLP: Euclidean distance
- Distance / similarity cosine (seen previously in this lecture)
- Distance from Jaccard
- Word Mover Distance using word embeddings represen | [9, 12, 10] |
| Clustering.pdf | What is the Word Mover Distance? | p. 10 | Here is what the course says:
- Some distances used in NLP: Euclidean distance
- Distance / similarity cosine (seen previously in this lecture)
- Distance from Jaccard
- Word Mover Distance using word embeddings represen | [9, 10, 12] |
| Clustering.pdf | How does k-means work? | p. 12,13,14 | Here is what the course says:
- Distance measure : Objective function to minimize
- Intra-cluster inertia :
- ex: average squared Euclidean distance of documents from their cluster centers μk
- Intra-cluster inertia : ex | [12, 16, 15] |
| Clustering.pdf | What is Latent Semantic Analysis? | p. 18 | Here is what the course says:
- Principle: decomposition of matrices (here term/document matrix) according to their eigen (or singular) directions to retain a maximum of information on a minimum number of dimensions.
- m | [18, 6, 3] |
| Clustering.pdf | What is a random forest? | refus | I cannot find this information in this course. |  |
| Clustering.pdf | What is backpropagation? | refus | I cannot find this information in this course. |  |
| BackToDeepLearning.pdf | What is multi-task learning? | p. 13 | Here is what the course says:
- "learning tasks in parallel while using a shared representation ; what is learned for each task can help other tasks be learned better." from Caruana, R., 1997. (p. 13)
- Ten tasks : quest | [13, 16, 17] |
| BackToDeepLearning.pdf | What is the drawback of fine-tuning? | p. 12 | Here is what the course says:
- Drawback of fine-tuning : Illustration for sentiment analysis Pretrained word vectors for words in the test set Word vectors fine-tuned for sentiment analysis during the training for words | [12, 6, 6] |
| BackToDeepLearning.pdf | When should we use pre-trained word vectors? | p. 3 | Here is what the course says:
- Use pre-trained word vectors and learn a NN classifier (p. 3)
- Use pre-trained word vectors as input to learn a NN classifier on your data/task (p. 3)
- pre-trained word vectors : represe | [3, 5, 12] |
| BackToDeepLearning.pdf | What are recurrent neural networks? | p. 26 | Here is what the course says:
- Read inputs xt to accumulate state ht and predict outputs yt.
- Variants : LSTM networks (Long Short Term Memory Networks) in order to better control the flow of information2, RNN using ga | [26, 19, 27] |
| BackToDeepLearning.pdf | What is k-means clustering? | refus | I cannot find this information in this course. |  |
| SentimentAnalysis_Data.pdf | How to build a labelled dataset? | p. 5 | Here is what the course says:
- The two steps
- Importance of data
- Quality of models learned <= sufficient quantity and quality of data and annotations (p. 5)
- Provide reliable labelled datasets for machine learning ( | [5, 28, 1] |
| SentimentAnalysis_Data.pdf | How can we measure the reliability of annotations? | p. 23,24,25,26,27 | Here is what the course says:
- Opinion/Emotion phenomenon = subjective phenomenon
- We do not all have the same perception of an opinion expressed by the other
- TODO: Multiple annotators
- Assess the degree of reliabil | [23, 27, 24] |
| SentimentAnalysis_Data.pdf | What is GATE? | p. 21 | Here is what the course says:
- Ex. of annotation tools : Gate, ELAN (sometimes you will have to develop your own tool) (p. 22)
- Fine-grained annotation at the span level for sequence labelling tasks (p. 21) | [22, 21, 17] |
| SentimentAnalysis_Data.pdf | Which datasets exist for sentiment analysis? | p. 2,3,4 | Here is what the course says:
- For basic sentiment classification
- polarity (positive negative)
- IMDB (see Tutorial/Lab) : movie reviews
- SILICONE : conversations (p. 2) | [2, 1, 4] |
| SentimentAnalysis_Data.pdf | What is a convolutional neural network? | refus | Here is what the course says:
- "Adaptive recursive neural network for target-dependent twitter sentiment classification." (p. 4) | [4, 7, 13] |
| DeepLearning_WordEmbeddings. | What is distributional semantics? | p. 4 | Here is what the course says:
- Hypothesis : 2 words occurring in a same context have a semantic proximity (p. 4) | [4, 5, 3] |
| DeepLearning_WordEmbeddings. | What is the main idea of word2vec? | p. 14 | Here is what the course says:
- Directly learn low-dimensional dense word vectors from a large corpus of text
- Instead of computing cooccurrence counts → predict surrounding words of every word of the corpus (Inspired f | [14, 17, 22] |
| DeepLearning_WordEmbeddings. | What are the limitations of word2vec? | p. 38 | Here is what the course says:
- We don’t have representations for words that did not appear in the training data. Representations of polysemous words include all senses in one vector
- Apple, Orange, etc. Power (EDF) vs. | [38, 17, 22] |
| DeepLearning_WordEmbeddings. | What is FastText? | p. 39 | Here is what the course says:
- Mikolov, Enriching Word Vectors with Subword Information
- In order to obtain representations for words that did not appear in the training data. skipgram model, where each word is represe | [39, 20, 13] |
| DeepLearning_WordEmbeddings. | What is Doc2vec? | p. 41 | Here is what the course says:
- Doc2vec : represents each document by a dense vector which is trained to predict words in the document (p. 41) | [41, 17, 22] |
| DeepLearning_WordEmbeddings. | What is the drawback of SVD? | p. 13 | Here is what the course says:
- Bad for millions of words or documents
- Hard to incorporate new words or documents (p. 13) | [13, 11, 22] |
| DeepLearning_WordEmbeddings. | What is cosine similarity? | refus | I cannot find this information in this course. |  |
| DeepLearning_WordEmbeddings. | How does a hidden Markov model work? | refus | Here is what the course says:
- Neural feedforward probabilistic models: the information moves in only one direction, forward, from the input nodes, through the hidden nodes and to the output nodes. There are no cycles o | [15, 31, 39] |
| LectureSentimentAnalysis_Int | How is the course evaluated? | p. 10 | Here is what the course says:
- Appraisal theory [Martin and White, 2005]: an appraisal expression is a source who evaluates a target -> 3 components.
- Je suis satisfait des contacts
- Source analysis: Je
- Target analy | [21, 10, 13] |
| LectureSentimentAnalysis_Int | What is the difference between machine learning and rule-based approaches? | p. 30 | Here is what the course says:
- require a labelled dataset (big dataset for deep learning approaches) while: annotating data in opinions is a difficult task
- difficult interpretation of trained models
- difficult to tra | [30, 27, 26] |
| LectureSentimentAnalysis_Int | What is a source-target sentiment model? | p. 21 | Here is what the course says:
- Linguistics can help ! Comes from systemic functional linguistics
- Appraisal theory [Martin and White, 2005]: an appraisal expression is a source who evaluates a target -> 3 components.
- | [21, 26, 22] |
| LectureSentimentAnalysis_Int | How to choose sentiment categories? | p. 16 | Here is what the course says:
- Positive/negative classes are too vague: Negative emotion? « I am sad»
- Negative opinion? « I like this plot »
- Negative mood? « I am in a bad mood, today»
- Emotion, mood, attitude, are | [16, 15, 19] |
| LectureSentimentAnalysis_Int | What is the perplexity of a language model? | refus | I cannot find this information in this course. |  |
| LectureSentimentAnalysis_Hyb | What is SentiWordNet? | p. 13,17 | Here is what the course says:
- Principle : add to each synset a positive score, a negative score AND an objective score between 0 and 1
- [estimable(J,3)] “may be computed or estimated” Pos 0 Neg 0 Obj 1
- [estimable(J, | [17, 12, 13] |
| LectureSentimentAnalysis_Hyb | What is LIWC? | p. 20 | Here is what the course says:
- LIWC (Linguistic Inquiry and Word Count) - Pennebaker, J.W., Booth, R.J., & Francis, M.E. 2300 mots, >70 classes (p. 20)
- Words in category (p. 21) | [20, 21, 46] |
| LectureSentimentAnalysis_Hyb | What is hedging? | p. 29 | Here is what the course says:
- Hedging appropriately is a pragmatic competence. (p. 29) | [29, 36, 46] |
| LectureSentimentAnalysis_Hyb | What is part of speech tagging? | p. 34 | Here is what the course says:
- Task for the attribution of grammatical categories (p. 34)
- Syntactic categories (parts of speech) : « #PREP_DE » « #NEG » (p. 24) | [34, 24, 46] |
| LectureSentimentAnalysis_Hyb | What is the chunking task? | p. 35 | Here is what the course says:
- [John] [talked] [to the children][about drugs]
- Detection of syntactic components : Noun phrase (groupe nominal), verbal phrase (noyau verbal), etc.
- Borderline detection
- Phrase labell | [35, 36, 43] |
| LectureSentimentAnalysis_Hyb | What is Docker? | refus | I cannot find this information in this course. |  |
| Evaluation.pdf | What is the Rand index? | p. 10 | Here is what the course says:
- RandIndex: a sort of percentage of agreement between the two clustering. (p. 10) | [10, 9, 11] |
| Evaluation.pdf | What does performance depend on? | p. 2 | Here is what the course says:
- Performance depends on : the type of task :
- Ex: target identification, polarity classification
- the number and type of classes
- positive vs. negative
- multi-class
- fear vs. anger mor | [2, 3, 11] |
| Evaluation.pdf | What is recall? | p. 6 | Here is what the course says:
- Recall for class c (p. 6)
- F-score : harmonic mean between recall and precision (p. 8)
- A system that tends to infrequently assign class c (high system silence for class c) will have a l | [6, 8, 4] |
| Evaluation.pdf | What is a word embedding? | refus | I cannot find this information in this course. |  |
| Chap2_Hadoop.pdf | Quels sont les atouts de Hadoop ? | p. 6 | Voici ce que dit le cours :
- La gestion des défaillances : que ce soit au niveau du stockage ou traitement, les nœuds responsables de ces opérations durant le processus de Hadoop sont automatiquement gérés en cas de déf | [6, 13, 10] |
| Chap2_Hadoop.pdf | Quels sont les inconvénients de Hadoop ? | p. 7 | Voici ce que dit le cours :
- Les Distributions Hadoop vise a résoudre les problèmes d’incompatibilité des versions. (p. 13)
- Packager les produits Hadoop dans divers format d’installation (p. 13)
- Le coût réduit : Had | [13, 6, 7] |
| Chap2_Hadoop.pdf | Qu'est-ce qu'une distribution Hadoop ? | p. 13 | Voici ce que dit le cours :
- Les Distributions Hadoop vise a résoudre les problèmes d’incompatibilité des versions.
- Les vendeurs des distributions vont : Intégrer un jeu de test du produit Hadoop
- Packager les produi | [13, 14, 10] |
| Chap2_Hadoop.pdf | Quels sont les principaux composants de Hadoop ? | p. 10 | Voici ce que dit le cours :
- Au début, Hadoop a été connu par ses deux principaux composants (p. 10)
- Aujourd'hui, en plus de HDFS et MapReduce, on trouve plusieurs autres composants : HBase: base de données Hadoop ori | [10, 8, 6] |
| Chap2_Hadoop.pdf | Quel est le rôle du NameNode ? | refus | Je ne trouve pas cette information dans ce cours. |  |
| Chap2_Hadoop.pdf | Qu'est-ce que Docker ? | refus | Je ne trouve pas cette information dans ce cours. |  |
| DeepLearningIntro.pdf | What is the difference between classical machine learning and deep learning? | p. 4,5,7 | Here is what the course says:
- Could language processing be seen as a linear problem ?
- NLP requirements : Input-output functions should solve the selectivity-invariance dilemma
- insensitive to irrelevant variations o | [4, 2, 5] |
| DeepLearningIntro.pdf | What are the objectives of the course? | p. 2 | Here is what the course says:
- you will be able
- to explain the "philosophy" of deep learning vs. classical machine learning approaches
- to cite other neural network architectures for NLP tasks and explain their under | [2, 3, 11] |
| DeepLearningIntro.pdf | What is Hadoop? | refus | I cannot find this information in this course. |  |
| Chap1_Introduction_Big_Data. | Qu'est-ce que le Big Data ? | p. 17 | Voici ce que dit le cours :
- Le Big Data est devenu un centre d’intérêt majeur pour le monde IT. En général, ce terme renvoie à des types de données relativement nouveaux (vidéo, images, son, etc.) qui génèrent des fich | [17, 34, 21] |
| Chap1_Introduction_Big_Data. | Quelles compétences doit avoir un data scientist ? | p. 22 | Voici ce que dit le cours :
- On associe trois compétences fortes chez un data scientist : les méthodes mathématiques et statistiques,
- la programmation
- la compréhension des enjeux métier. (p. 22)
- Le Big Data exige  | [22, 38, 21] |
| Chap1_Introduction_Big_Data. | Qu'est-ce que la science des données ? | p. 21 | Voici ce que dit le cours :
- Science de données :extraction intelligentes et efficace des connaissances à partir des big data (p. 21) | [21, 22, 17] |
| Chap1_Introduction_Big_Data. | Quels sont les défis du Big Data pour l'entreprise ? | p. 38 | Voici ce que dit le cours :
- La croissance des données entraîne en particulier une hausse des coûts du matériel, du logiciel, de la maintenance associée, de l’administration et des services. Le Big Data exige un nouvel  | [38, 5, 25] |
| Chap1_Introduction_Big_Data. | Quels sont les 3V du Big Data ? | refus | Voici ce que dit le cours :
- Le Big Data est devenu un centre d’intérêt majeur pour le monde IT. (p. 17)
- Le plus souvent, ces Big Data connaissent une croissance rapide et certains ensembles de données modestes seront | [17, 32, 35] |
| Chap1_Introduction_Big_Data. | C'est quoi NoSQL ? | refus | Je ne trouve pas cette information dans ce cours. |  |
| Sequence_Modeling_Part1.pdf | What is a language model? | p. 4 | Here is what the course says:
- A Language Model (LM) estimates the probabilities of text sequences. (p. 4)
- Extensions of recurrent neural network language model, (Mikolov et al, 2011) (p. 150)
- P(What is language mod | [4, 150, 30] |
| Sequence_Modeling_Part1.pdf | What is the Markov assumption? | p. 27 | Here is what the course says:
- We use the simplifying Markov assumption: the probability → depends upon a ﬁxed number of words (the order). (Order 1) P(modeling∣What is language) ≈ P(modeling∣language)
- (Order 2) P(mod | [27, 28, 85] |
| Sequence_Modeling_Part1.pdf | What is perplexity? | p. 44,45,46 | Here is what the course says:
- Intrinsic evaluation - Perplexity: A measure of uncertainty: how surprised is the model by the data ? (p. 45)
- We want it to give low perplexity to new (testing) data ! (p. 47)
- Can be i | [45, 47, 51] |
| Sequence_Modeling_Part1.pdf | What is smoothing? | p. 54 | Here is what the course says:
- To avoid unseen -grams having a zero probability, we use → n smoothing: the idea is to 'steal' a little of probability mass from observed events and distribute it among the unseen ones. (p | [54, 58, 63] |
| Sequence_Modeling_Part1.pdf | What are subword models? | p. 192 | Here is what the course says:
- Common issues with word-based models: The vocabulary is closed - especially an issue when spelling varies We are missing a lot of information linking words (p. 192)
- Fastext (Word2Vec + s | [192, 201, 196] |
| Sequence_Modeling_Part1.pdf | What is SentiWordNet? | refus | I cannot find this information in this course. |  |
| SonarQube.pdf | C'est quoi SonarQube ? | p. * | Voici ce que dit le cours :
- SonarQube dit : "Supprime oldMethod(), personne ne l'utilise !" (p. 2) | [2, 1, 8] |
| SonarQube.pdf | Qu'est-ce que Kubernetes ? | refus | Je ne trouve pas cette information dans ce cours. |  |
| DevOps 3 - Livraison continu | Quel est le prix de la version Entreprise de Docker ? | refus | Voici ce que dit le cours :
- Docker propose deux éditions distinctes, qui offrent des fonctionnalités adaptées à différents besoins : Version Communauté (Community Edition : CE) : Pour les utilisateurs individuels et le | [14, 16, 20] |
| DevOps 3 - Livraison continu | En quelle année Docker a-t-il été créé ? | refus | Je ne trouve pas cette information dans ce cours. |  |
| Chap2_Hadoop.pdf | Qui a créé Hadoop ? | refus | Je ne trouve pas cette information dans ce cours. |  |
| DeepLearning_WordEmbeddings. | Who invented BERT? | refus | I cannot find this information in this course. |  |
| Chapitre 2 - CI-Jenkins.pdf | En quel langage Jenkins est-il écrit ? | p. 5 | Je ne trouve pas cette information dans ce cours. |  |
| Chap1_Introduction_Big_Data. | Quel pourcentage des données du monde a été créé au cours des deux dernières années ? | p. 7 | Voici ce que dit le cours :
- 90% des données dans le monde ont été créées au cours des deux dernières années. (p. 7)
- Plus de données créées dans les trois dernières années que dans les 100 années qui les ont précédé ( | [7, 4, 17] |
| Chap1_Introduction_Big_Data. | De combien le vol de véhicules a-t-il chuté à Memphis ? | p. 35 | Voici ce que dit le cours :
- Le vol de véhicules motorisés a chuté de 55% ! (p. 35) | [35, 9, 7] |
| DevOps 3 - Livraison continu | Quels sont les points faibles de Docker ? | p. 19 | Voici ce que dit le cours :
- Docker présente quelques inconvénients parmi lesquelles nous pouvons citer : La difficulté de gérer plusieurs conteneurs simultanément
- Possible failles de sécurité (conteneurs partagent le | [19, 20, 16] |
| DevOps 3 - Livraison continu | Pourquoi choisir Docker, quels bénéfices apporte-t-il ? | p. 18 | Je ne trouve pas cette information dans ce cours. |  |
| DevOps 3 - Livraison continu | Quels problèmes posent les VMs ? | p. 8 | Voici ce que dit le cours :
- En augmentant les VMs, on demande plus de (Disque), RAM ,Un OS invité) ressources : →Gaspillage Portabilité d’application n’est pas garantie Chaque OS invité alloue ses propres ressources (p | [8, 7, 11] |
| DevOps 3 - Livraison continu | En quoi un conteneur diffère-t-il d'une machine virtuelle ? | p. 9,11,12 | Voici ce que dit le cours :
- Plusieurs conteneurs peuvent partager le même système d'exploitation pour différentes tâches. (p. 11)
- Machine invité (machine virtuelle) Conteneur (p. 12)
- Exécution sous forme de VM : Ce | [11, 12, 6] |
| DevOps 3 - Livraison continu | Quel élément de Docker fait tourner les conteneurs ? | p. 20 | Voici ce que dit le cours :
- Docker Engine est le cœur de Docker, responsable de l'exécution des conteneurs. (p. 20)
- Docker CLI (Command Line Interface) : L'interface en ligne de commande permettant aux utilisateurs d | [20, 19, 13] |
| Chapitre 2 - CI-Jenkins.pdf | Pourquoi fusionner souvent le code des développeurs ? | p. 3,4 | Voici ce que dit le cours :
- Si la construction échoue, les développeurs code à un référentiel partagé. construction sera déclenchée automatiquement. seront immédiatement notifiés. (p. 3)
- Les développeurs soumettent r | [3, 4, 20] |
| Chapitre 2 - CI-Jenkins.pdf | Comment lancer une construction automatiquement à intervalles réguliers ? | p. 17 | Voici ce que dit le cours :
- Si la construction échoue, les développeurs code à un référentiel partagé. construction sera déclenchée automatiquement. seront immédiatement notifiés. (p. 3) | [3, 23, 4] |
| Chapitre 2 - CI-Jenkins.pdf | Quel serveur open source automatise l'intégration du code ? | p. 5 | Voici ce que dit le cours :
- Jenkins : Un serveur open source écrit en Java qui automatise l'intégration continue. (p. 5) | [5, 16, 3] |
| Chap2_Hadoop.pdf | Quels sont les avantages de Hadoop ? | p. 6 | Voici ce que dit le cours :
- La gestion des défaillances : que ce soit au niveau du stockage ou traitement, les nœuds responsables de ces opérations durant le processus de Hadoop sont automatiquement gérés en cas de déf | [6, 13, 7] |
| Chap2_Hadoop.pdf | Hadoop convient-il aux requêtes en temps réel ? | p. 7 | Voici ce que dit le cours :
- Hadoop n’est pas conçu pour des requêtes temps réel ou de faible latence. (p. 7) | [7, 6, 10] |
| Chap2_Hadoop.pdf | Quels outils complètent HDFS et MapReduce ? | p. 10,11,12 | Voici ce que dit le cours :
- Connexion du HDFS à partir d’outils externes (p. 12)
- Aujourd'hui, en plus de HDFS et MapReduce, on trouve plusieurs autres composants : HBase: base de données Hadoop orientée colonne; supp | [12, 10, 8] |
| Chap1_Introduction_Big_Data. | Quels sont les défis du Big Data pour les entreprises ? | p. 38 | Voici ce que dit le cours :
- La croissance des données entraîne en particulier une hausse des coûts du matériel, du logiciel, de la maintenance associée, de l’administration et des services. Le Big Data exige un nouvel  | [38, 5, 25] |
| Chap1_Introduction_Big_Data. | Quel nouveau métier est apparu avec le Big Data ? | p. 21,22 | Voici ce que dit le cours :
- un nouveau métier caractéristique du Big Data, (p. 21)
- On associe trois compétences fortes chez un data scientist : les méthodes mathématiques et statistiques,
- la programmation
- la comp | [21, 22, 4] |
| Chap1_Introduction_Big_Data. | Quels risques le Big Data pose-t-il pour la vie privée ? | p. 39,40,41 | Voici ce que dit le cours :
- Le Big Data est devenu un centre d’intérêt majeur pour le monde IT. (p. 17)
- Le plus souvent, ces Big Data connaissent une croissance rapide et certains ensembles de données modestes seront | [17, 32, 35] |
| Clustering.pdf | How can we group documents when we have no labels? | p. 2,3 | I cannot find this information in this course. |  |
| Clustering.pdf | Which measures can compare two documents? | p. 6,9,10 | I cannot find this information in this course. |  |
| DeepLearning_WordEmbeddings. | How can we obtain short dense vectors instead of huge count matrices? | p. 11,14 | Here is what the course says:
- Instead of computing cooccurrence counts → predict surrounding words of every word of the corpus (Inspired from neural probabilistic language models) (p. 14)
- I word vector = the rows of  | [14, 11, 8] |
| DeepLearning_WordEmbeddings. | How to get vectors for words never seen during training? | p. 38,39 | Here is what the course says:
- In order to obtain representations for words that did not appear in the training data. (p. 39)
- Mikolov, Enriching Word Vectors with Subword Information (p. 39)
- 1. one hot input vector  | [39, 36, 14] |
| DeepLearning_WordEmbeddings. | Which model gives a word a different vector depending on its context? | p. 40 | Here is what the course says:
- polysemous words have different representations depending on their contexts (p. 40) | [40, 3, 21] |
| LectureSentimentAnalysis_Int | How are students graded in this course? | p. 10 | I cannot find this information in this course. |  |
| LectureSentimentAnalysis_Hyb | Which dictionaries of opinion words can be used? | p. 13,17,19,20,21,23 | Here is what the course says:
- LIWC (Linguistic Inquiry and Word Count) - Pennebaker, J.W., Booth, R.J., & Francis, M.E. (p. 20)
- Words in category (p. 21)
- Retrieve information on word meaning/sense (p. 14) | [20, 21, 14] |
| LectureSentimentAnalysis_Hyb | How can we detect cautious or softened statements? | p. 29 | I cannot find this information in this course. |  |
| Evaluation.pdf | How do we measure agreement between two groupings of documents? | p. 10 | I cannot find this information in this course. |  |
| Evaluation.pdf | Which metric is misleading when classes are unbalanced? | p. 5 | I cannot find this information in this course. |  |
| Sequence_Modeling_Part1.pdf | How do we avoid giving zero probability to n-grams never seen? | p. 54,58,61 | Here is what the course says:
- To avoid unseen -grams having a zero probability, we use → n smoothing: the idea is to 'steal' a little of probability mass from observed events and distribute it among the unseen ones. (p | [54, 52, 61] |
| Sequence_Modeling_Part1.pdf | How do we measure how surprised a language model is by the data? | p. 44,45,46 | Here is what the course says:
- Intrinsic evaluation - Perplexity: A measure of uncertainty: how surprised is the model by the data ? (p. 45) | [45, 42, 4] |
| BackToDeepLearning.pdf | How can pre-trained vectors be adapted to sentiment analysis? | p. 7,11,12 | Here is what the course says:
- Drawback of fine-tuning : Illustration for sentiment analysis Pretrained word vectors for words in the test set Word vectors fine-tuned for sentiment analysis during the training for words | [12, 3, 4] |
| BackToDeepLearning.pdf | What is it called when one network learns several tasks at the same time? | p. 13 | Here is what the course says:
- use of a multitask question answering network (MQAN) that jointly learns all tasks without any task-specific modules or parameters. (p. 17)
- learn to generalize beyond the specific domain | [17, 13, 19] |
| SentimentAnalysis_Data.pdf | How do we check that annotators agree with each other? | p. 23,24,25,26,27 | Here is what the course says:
- When annotators agree as much as chance (p. 25)
- When the annotators agree totally (p. 25) | [25, 23, 22] |
| DeepLearningIntro.pdf | Why learn representations automatically instead of designing features by hand? | p. 4,5,7 | Here is what the course says:
- With this option, the challenge is on the design of hand- engineered features (p. 6)
- do not use linguistic expertise and build general purpose learning procedures to automatically learn  | [6, 7, 5] |

## Mode hybride (Ollama) sur le jeu manuel

Modèle : `llama3.2:latest`.

| Mesure | Valeur |
|---|---|
| Dans le cours : réponse rédigée ACCEPTÉE par la vérification | 63 % [52–72] (57/91) |
| Dans le cours : réponse rédigée REJETÉE (non fondée) -> phrases du cours | 37 % [28–48] (34/91) |
| Dans le cours : le modèle a dit « je ne trouve pas » | 0 % [0–4] (0/91) |
| Ollama indisponible / délai dépassé | 0 % [0–4] (0/91) |
| Hors cours : refus correct | 79 % [60–91] (19/24) |
| Temps de réponse médian / max | 5.7 s / 15.6 s |

| Question | Mode | Réponse | Réponse rejetée (si non fondée) |
|---|---|---|---|
| Qu'est-ce qu'un conteneur ? | llm (ok) | Un conteneur est une instance d'une image exécutée Docker (p. 10). Il s'agit d'une enveloppe standardisée des applications et de leurs dépendances (p. 10). Chaque conteneur est isolé des autres pour éviter les conflits (p. 10). Le conteneur partage le noyau OS |  |
| Quelles sont les limites des machines virtuelles ? | llm (ok) | Voici les limites des machines virtuelles :
- Gaspillage de ressources (p. 3)
- Manque de flexibilité (p. 3)
- Complexité de la gestion (p. 3)
- Redondance insuffisante (p. 3)
- Coûts élevés (p. 3)
- Difficultés de mise à l'échelle (p. 3)
- Partage du même sys |  |
| Qui a créé Docker ? | llm (ok) | Solomon Hykes a créé Docker (p. 13). |  |
| Quelles éditions de Docker existent ? | llm (ok) | Docker propose deux éditions distinctes, qui offrent des fonctionnalités adaptées à différents besoins : la Version Communauté (Community Edition : CE) (p. 14) et la Version Entreprise (Entreprise Edition : EE) (p. 14). La Version Communauté est destinée aux u |  |
| Quels sont les inconvénients de Docker ? | llm (ok) | Les inconvénients de Docker sont les suivants :
- La difficulté de gérer plusieurs conteneurs simultanément (p. 19)
- Les failles de sécurité possibles, car les conteneurs partagent le même système d’exploitation (p. 19)
- La nécessité d'un système d'exploitat |  |
| Quel est le rôle du Docker Engine ? | llm (ok) | Le Docker Engine est le cœur de Docker, responsable de l'exécution des conteneurs (p. 20). Il gère les opérations de conteneurisation sur le système hôte, ce qui signifie qu'il est responsable de la création, de la gestion et de l'exécution des conteneurs (p.  |  |
| Qu'est-ce que Kubernetes ? | not_found (-) | Je ne trouve pas cette information dans ce cours. |  |
| Comment configurer un job Jenkins ? | not_found (-) | Je ne trouve pas cette information dans ce cours. |  |
| Qu'est-ce que Jenkins ? | llm (ok) | Jenkins est un serveur open source écrit en Java qui automatise l'intégration continue (p. 5). Il fournit une interface web conviviale pour gérer les projets et les builds (p. 5). Jenkins permet aux développeurs d'intégrer rapidement des modifications au proje |  |
| Pourquoi a-t-on besoin de l'intégration continue ? | llm (ok) | L'intégration continue est nécessaire pour détecter les problèmes ou les bugs le plus tôt possible dans le cycle de développement, ce qui permet d'attraper les erreurs potentielles plus tôt et de les corriger avant que le produit ne soit livré (p. 4). Cela per |  |
| Qu'est-ce qu'un pipeline Jenkins ? | llm (ok) | Un pipeline Jenkins est une combinaison de plugins qui permettent de soutenir l'intégration et la mise en place de pipelines de livraison continue en utilisant Jenkins (p. 7). Il s'agit d'un code qui permet à plusieurs utilisateurs de modifier et d'exécuter un |  |
| À quoi sert un job dans Jenkins ? | llm (ok) | Un job dans Jenkins sert à assurer la construction d'un projet (p. 11). Il englobe plusieurs étapes du processus de build et suit les trois étapes de création du job, de configuration du job et de lancement du build (p. 11). Les jobs sont gérés directement grâ |  |
| Quels sont les déclencheurs du build ? | llm (ok) | Un build est programmé toutes les 5 minutes (p. 17). |  |
| Qu'est-ce qu'un Dockerfile ? | not_found (-) | Je ne trouve pas cette information dans ce cours. |  |
| Comment fonctionne le protocole TCP ? | not_found (-) | Je ne trouve pas cette information dans ce cours. |  |
| What is the difference between clustering and classification? | extractive (ungrounded) | Here is what the course says:
- Classification is a form of supervised learning (p. 3) |  |
| Which distances are used in NLP? | llm (ok) | In NLP, the following distances are used:
- Euclidean distance (p. 9)
- Cosine (p. 9)
- Jaccard (p. 9)
- Word Mover Distance using word embeddings representation (p. 10) |  |
| What is the Word Mover Distance? | extractive (ungrounded) | Here is what the course says:
- Some distances used in NLP: Euclidean distance
- Distance / similarity cosine (seen previously in this lecture)
- Distance from Jaccard
- Word Mover Distance using word embeddings representation (p. 9)
- distance (doc 1, doc2) = | Le Word Mover Distance est une mesure de distance utilisée pour comparer les documents en termes de contenu lexical [2]. Il s'agit d'un problème d'optimal trans |
| How does k-means work? | extractive (ungrounded) | Here is what the course says:
- Distance measure : Objective function to minimize
- Intra-cluster inertia :
- ex: average squared Euclidean distance of documents from their cluster centers μk
- Intra-cluster inertia : ex: average squared Euclidean distance of  |  |
| What is Latent Semantic Analysis? | extractive (ungrounded) | Here is what the course says:
- Principle: decomposition of matrices (here term/document matrix) according to their eigen (or singular) directions to retain a maximum of information on a minimum number of dimensions.
- makes it possible to obtain dominant them |  |
| What is a random forest? | not_found (refused) | I cannot find this information in this course. |  |
| What is backpropagation? | not_found (-) | I cannot find this information in this course. |  |
| What is multi-task learning? | extractive (ungrounded) | Here is what the course says:
- "learning tasks in parallel while using a shared representation ; what is learned for each task can help other tasks be learned better." from Caruana, R., 1997. (p. 13)
- Ten tasks : question answering, machine translation, summ |  |
| What is the drawback of fine-tuning? | extractive (ungrounded) | Here is what the course says:
- Drawback of fine-tuning : Illustration for sentiment analysis Pretrained word vectors for words in the test set Word vectors fine-tuned for sentiment analysis during the training for words in the test set Pre-trained vectors for |  |
| When should we use pre-trained word vectors? | llm (ok) | We should use pre-trained word vectors when we have a small training dataset (p. 3). Pre-trained word vectors can be used as input to learn a NN classifier on our data/task (p. 3). This approach can be considered a basic transfer learning (p. 3). Pre-trained m |  |
| What are recurrent neural networks? | extractive (ungrounded) | Here is what the course says:
- Read inputs xt to accumulate state ht and predict outputs yt.
- Variants : LSTM networks (Long Short Term Memory Networks) in order to better control the flow of information2, RNN using gating mechanisms such as GRU (Gated Recur |  |
| What is k-means clustering? | not_found (-) | I cannot find this information in this course. |  |
| How to build a labelled dataset? | llm (ok) | This involves two main steps: data collection and data annotation. The quality of the data and annotations is crucial for the performance of machine learning models (p. 5). It's also important to define the types and categories of emotions or opinions that wil |  |
| How can we measure the reliability of annotations? | llm (ok) | To measure the reliability of annotations, we can use various statistical measures, including Cohen's kappa [Carletta, 1996] (p. 24). This measure corrects for chance agreement and provides an agreement score between 0 and 1, where 1 indicates perfect agreemen |  |
| What is GATE? | extractive (ungrounded) | Here is what the course says:
- Ex. of annotation tools : Gate, ELAN (sometimes you will have to develop your own tool) (p. 22)
- Fine-grained annotation at the span level for sequence labelling tasks (p. 21) |  |
| Which datasets exist for sentiment analysis? | llm (ok) | For basic sentiment classification, some datasets exist, including IMDB (p. 2) for movie reviews and Emotion categories (p. 2) for conversations. Additionally, ABSA product reviews (p. 4) are another example of datasets for sentiment analysis. |  |
| What is a convolutional neural network? | extractive (ungrounded) | Here is what the course says:
- "Adaptive recursive neural network for target-dependent twitter sentiment classification." (p. 4) |  |
| What is distributional semantics? | extractive (ungrounded) | Here is what the course says:
- Hypothesis : 2 words occurring in a same context have a semantic proximity (p. 4) |  |
| What is the main idea of word2vec? | llm (ok) | The main idea of word2vec is to directly learn low-dimensional dense word vectors from a large corpus of text (p. 14). This approach is inspired by neural probabilistic language models and allows for faster computation compared to traditional methods of comput |  |
| What are the limitations of word2vec? | llm (ok) | - We don’t have representations for words that did not appear in the training data (p. 38).
- Representations of polysemous words include all senses in one vector (p. 38).
- If we want to have a representation at the document level we need to average the repre |  |
| What is FastText? | extractive (ungrounded) | Here is what the course says:
- Mikolov, Enriching Word Vectors with Subword Information
- In order to obtain representations for words that did not appear in the training data. skipgram model, where each word is represented as a bag of character n-grams
- int |  |
| What is Doc2vec? | extractive (ungrounded) | Here is what the course says:
- Doc2vec : represents each document by a dense vector which is trained to predict words in the document (p. 41) |  |
| What is the drawback of SVD? | extractive (ungrounded) | Here is what the course says:
- Bad for millions of words or documents
- Hard to incorporate new words or documents (p. 13) | - Computational cost [1] : SVD peut être coûteux pour les millions de mots ou de documents.
- Hard to incorporate new words ou documents [1] : Il est difficile  |
| What is cosine similarity? | not_found (ungrounded) | I cannot find this information in this course. |  |
| How does a hidden Markov model work? | extractive (ungrounded) | Here is what the course says:
- Neural feedforward probabilistic models: the information moves in only one direction, forward, from the input nodes, through the hidden nodes and to the output nodes. There are no cycles or loops in the network such as in RNN.
- |  |
| How is the course evaluated? | llm (ok) | The course evaluation is based on two main components: Practical session reports and Reading notes of a research paper (p. 10). The practical sessions account for 50% of the evaluation, while the reading notes of a research paper account for 50% (p. 10). |  |
| What is the difference between machine learning and rule-based approaches? | llm (ok) | Machine learning and rule-based approaches differ in several ways (p. 30). Machine learning approaches require few linguistic expertise to build the model from the annotated data (p. 30). On the other hand, rule-based approaches explicitly model sentiment know |  |
| What is a source-target sentiment model? | llm (ok) | A source-target sentiment model est un type de modèle utilisé pour analyser les sentiments dans un texte (p. 21). La source est l'expression ou le mot qui évalue le cible (p. 21). Le modèle source-target sentiment model est basé sur l'apparition théorie (p. 21 |  |
| How to choose sentiment categories? | llm (ok) | Choosing sentiment categories is a crucial step in sentiment analysis. Here are some key considerations:
- It's essential to consider the context in which the text is being analyzed, such as the type of document (e.g., tweet, newspaper article) and the applica |  |
| What is the perplexity of a language model? | not_found (ungrounded) | I cannot find this information in this course. |  |
| What is SentiWordNet? | llm (ok) | SentiWordNet est un lexique de sentiments qui ajoute des scores positifs, négatifs et objectifs à chaque synset (p. 17). Il est utilisé pour analyser les sentiments dans les textes (p. 12). SentiWordNet est basé sur le lexique Wordnet et fournit des scores pou |  |
| What is LIWC? | extractive (ungrounded) | Here is what the course says:
- LIWC (Linguistic Inquiry and Word Count) - Pennebaker, J.W., Booth, R.J., & Francis, M.E. 2300 mots, >70 classes (p. 20)
- Words in category (p. 21) |  |
| What is hedging? | extractive (ungrounded) | Here is what the course says:
- Hedging appropriately is a pragmatic competence. (p. 29) |  |
| What is part of speech tagging? | extractive (ungrounded) | Here is what the course says:
- Task for the attribution of grammatical categories (p. 34)
- Syntactic categories (parts of speech) : « #PREP_DE » « #NEG » (p. 24) |  |
| What is the chunking task? | extractive (ungrounded) | Here is what the course says:
- [John] [talked] [to the children][about drugs]
- Detection of syntactic components : Noun phrase (groupe nominal), verbal phrase (noyau verbal), etc.
- Borderline detection
- Phrase labelling 23/04/2019 (p. 35) |  |
| What is Docker? | not_found (-) | I cannot find this information in this course. |  |
| What is the Rand index? | llm (ok) | The Rand index is a measure of agreement between two clustering (p. 10). It is a sort of percentage of agreement between the two clustering. If one clustering is the ground truth partition, the Rand index is the accuracy (p. 10). |  |
| What does performance depend on? | llm (ok) | Performance depends on the type of task (p. 2), such as target identification or polarity classification. Additionally, the number and type of classes, including positive vs. negative classes, and the complexity of the task, like distinguishing between fear an |  |
| What is recall? | extractive (ungrounded) | Here is what the course says:
- Recall for class c (p. 6)
- F-score : harmonic mean between recall and precision (p. 8)
- A system that tends to infrequently assign class c (high system silence for class c) will have a low recall (p. 6) |  |
| What is a word embedding? | not_found (-) | I cannot find this information in this course. |  |
| Quels sont les atouts de Hadoop ? | llm (ok) | Voici les atouts de Hadoop :
- La gestion des défaillances : que ce soit au niveau du stockage ou traitement, les nœuds responsables de ces opérations durant le processus de Hadoop sont automatiquement gérés en cas de défaillance (p. 6).
- La sécurité et persi |  |
| Quels sont les inconvénients de Hadoop ? | llm (ok) | Voici les inconvénients de Hadoop :
- Hadoop n’est pas conçu pour des requêtes temps réel ou de faible latence (p. 7)
- Les SGBDNR sont meilleures pour les transactions en ligne et de faible latence (p. 7)
- Hadoop n’est pas conçu pour des requêtes temps réel  |  |
| Qu'est-ce qu'une distribution Hadoop ? | llm (ok) | Une distribution Hadoop est une version spécifique de Hadoop qui est fournie par un vendeur, avec des fonctionnalités et des bugs corrigés ajoutés par ce vendeur (p. 14). Les distributions Hadoop visent à résoudre les problèmes d'incompatibilité des versions e |  |
| Quels sont les principaux composants de Hadoop ? | llm (ok) | Voici les principaux composants de Hadoop :
- HDFS (Hadoop Distributed File System) (p. 10)
- MapReduce (p. 10)
- HBase : base de données Hadoop orientée colonne (p. 10)
- Oozie : planificateur et manager du workflow (p. 10)
- Pig : langage de traitement de do |  |
| Quel est le rôle du NameNode ? | not_found (-) | Je ne trouve pas cette information dans ce cours. |  |
| Qu'est-ce que Docker ? | not_found (-) | Je ne trouve pas cette information dans ce cours. |  |
| What is the difference between classical machine learning and deep learning? | extractive (ungrounded) | Here is what the course says:
- Could language processing be seen as a linear problem ?
- NLP requirements : Input-output functions should solve the selectivity-invariance dilemma
- insensitive to irrelevant variations of the inputs
- very sensitive to particu |  |
| What are the objectives of the course? | llm (ok) | The objectives of the course are:
- to explain the "philosophy" of deep learning vs. classical machine learning approaches (p. 2)
- to cite other neural network architectures for NLP tasks and explain their underlying principles (p. 2)
- to master the ML NN ar |  |
| What is Hadoop? | not_found (-) | I cannot find this information in this course. |  |
| Qu'est-ce que le Big Data ? | llm (ok) | Le Big Data est un ensemble de données volumineuses et variées qui prennent leur sens lorsqu'elles sont combinées (p. 17). Il désigne également des grands ensembles de petits volumes de données qui sont générés par des sources telles que les réseaux sociaux, l |  |
| Quelles compétences doit avoir un data scientist ? | llm (ok) | Un data scientist doit avoir trois compétences fortes : les méthodes mathématiques et statistiques, la programmation et la compréhension des enjeux métier (p. 22). Ces compétences sont essentielles pour définir la plateforme technique et les solutions logiciel |  |
| Qu'est-ce que la science des données ? | llm (ok) | La science des données est une discipline qui permet d'exploiter les données dans tous les domaines, en utilisant des activités, outils et méthodes pour extraire des connaissances intelligentes et efficaces (p. 21). Elle englobe les activités, outils et méthod |  |
| Quels sont les défis du Big Data pour l'entreprise ? | llm (ok) | Les défis du Big Data pour l'entreprise sont les suivants :
- Une hausse des coûts du matériel, du logiciel, de la maintenance associée, de l’administration et des services (p. 38)
- La nécessité d'équipes multidisciplinaires (p. 38)
- La nécessité d'une colla |  |
| Quels sont les 3V du Big Data ? | llm (ok) | Les 3V du Big Data sont :
- Volume (p. 17) : Il désigne des types de données relativement nouveaux (vidéo, images, son, etc.) qui génèrent des fichiers volumineux.
- Valeur (p. 17) : Il désigne aussi de grands ensembles de petits volumes de données (commentair |  |
| C'est quoi NoSQL ? | not_found (-) | Je ne trouve pas cette information dans ce cours. |  |
| What is a language model? | extractive (ungrounded) | Here is what the course says:
- A Language Model (LM) estimates the probabilities of text sequences. (p. 4)
- Extensions of recurrent neural network language model, (Mikolov et al, 2011) (p. 150)
- P(What is language modeling) ≈P(What) × P(is / What) (p. 30) |  |
| What is the Markov assumption? | llm (ok) | The Markov assumption is a simplifying assumption used in language modeling, which states that the probability of a word sequence depends only on the previous word (p. 27). The Markov assumption is used to simplify the complex probability distributions of lang |  |
| What is perplexity? | extractive (ungrounded) | Here is what the course says:
- Intrinsic evaluation - Perplexity: A measure of uncertainty: how surprised is the model by the data ? (p. 45)
- We want it to give low perplexity to new (testing) data ! (p. 47)
- Can be interpreted as a branching factor But is  |  |
| What is smoothing? | extractive (ungrounded) | Here is what the course says:
- To avoid unseen -grams having a zero probability, we use → n smoothing: the idea is to 'steal' a little of probability mass from observed events and distribute it among the unseen ones. (p. 54)
- possible count ! This is also ca |  |
| What are subword models? | extractive (ungrounded) | Here is what the course says:
- Common issues with word-based models: The vocabulary is closed - especially an issue when spelling varies We are missing a lot of information linking words (p. 192)
- Fastext (Word2Vec + subwords): Enriching Word Vectors with Su |  |
| What is SentiWordNet? | not_found (-) | I cannot find this information in this course. |  |
| C'est quoi SonarQube ? | llm (ok) | SonarQube est un outil qui corrige ton code avant que tu ne le déploies (p. 2). Il est comme un correcteur orthographique pour ton code Word, mais pour les fautes de code (p. 2). SonarQube te demande de changer le mot de passe lors de ta première connexion (p. |  |
| Qu'est-ce que Kubernetes ? | not_found (-) | Je ne trouve pas cette information dans ce cours. |  |
| Quel est le prix de la version Entreprise de Docker ? | extractive (refused) | Le cours ne le dit pas directement ; voici le passage le plus proche :
- Docker propose deux éditions distinctes, qui offrent des fonctionnalités adaptées à différents besoins : Version Communauté (Community Edition : CE) : Pour les utilisateurs individuels et |  |
| En quelle année Docker a-t-il été créé ? | llm (ok) | Docker a été créé par Solomon Hykes (p. 13). |  |
| Qui a créé Hadoop ? | not_found (refused) | Je ne trouve pas cette information dans ce cours. |  |
| Who invented BERT? | not_found (ungrounded) | I cannot find this information in this course. |  |
| En quel langage Jenkins est-il écrit ? | llm (ok) | Jenkins est écrit en Java (p. 5). La programmation en Java est également utilisée pour créer les plugins de Jenkins, qui permettent d'automatiser les tâches de construction, de tests et de déploiement. |  |
| Quel pourcentage des données du monde a été créé au cours des deux dernières années ? | llm (ok) | 90% des données dans le monde ont été créées au cours des deux dernières années (p. 7). |  |
| De combien le vol de véhicules a-t-il chuté à Memphis ? | llm (ok) | Le vol de véhicules motorisés a chuté de 55% à Memphis (p. 35). |  |
| Quels sont les points faibles de Docker ? | llm (ok) | Docker présente quelques inconvénients parmi lesquels nous pouvons citer :
- La difficulté de gérer plusieurs conteneurs simultanément (p. 19)
- Possible failles de sécurité (conteneurs partagent le même système d’exploitation) (p. 19) |  |
| Pourquoi choisir Docker, quels bénéfices apporte-t-il ? | llm (ok) | - Flexible : Même les applications les plus complexes peuvent être conteneurisées (p. 18).
- Léger : Les conteneurs exploitent et partagent l’OS hôte, ce qui les rend beaucoup plus efficaces en termes de ressources système que les machines virtuelles (p. 18).
 |  |
| Quels problèmes posent les VMs ? | llm (ok) | Les VMs posent les problèmes suivants :
- Gaspillage de ressources (p. 8) : Chaque VM a besoin des ressources (CPU, Stockage, Disque, RAM, OS invité) qui peuvent entraîner un gaspillage de ressources.
- Portabilité d’application n’est pas garantie (p. 8) : Cha |  |
| En quoi un conteneur diffère-t-il d'une machine virtuelle ? | llm (ok) | Un conteneur est une application isolée qui partage le même système d'exploitation que l'ordinateur hôte, tandis qu'une machine virtuelle est une machine entière qui exécute son propre système d'exploitation (p. 11). Les conteneurs sont plus légers et efficace |  |
| Quel élément de Docker fait tourner les conteneurs ? | llm (ok) | Le Docker Engine est le cœur de Docker, responsable de l'exécution des conteneurs (p. 20). Le Docker Daemon est le service en arrière-plan qui gère les opérations de conteneurisation sur le système hôte (p. 20). Le Docker CLI (Command Line Interface) permet au |  |
| Pourquoi fusionner souvent le code des développeurs ? | llm (ok) | - Pour détecter les problèmes ou les bugs le plus tôt possible dans le cycle de développement (p. 4).
- Pour intégrer l'ensemble de la base de code, la construire et la tester en permanence pour attraper les erreurs potentielles plus tôt dans le cycle de vie,  |  |
| Comment lancer une construction automatiquement à intervalles réguliers ? | llm (ok) | Pour lancer une construction automatiquement à intervalles réguliers, il faut configurer le déclencheur du build (p. 17). Ce déclencheur permet de configurer l'élément déclencheur de construction, qui peut être configuré pour se déclencher toutes les 5 minutes |  |
| Quel serveur open source automatise l'intégration du code ? | llm (ok) | Jenkins est un serveur open source écrit en Java qui automatise l'intégration continue (p. 5). Il utilise un serveur web (comme Apache-Tomcat ou Jetty) pour fournir une interface web conviviale (p. 5). |  |
| Quels sont les avantages de Hadoop ? | llm (ok) | Voici les avantages de Hadoop :
- La gestion des défaillances : que ce soit au niveau du stockage ou traitement, les nœuds responsables de ces opérations durant le processus de Hadoop sont automatiquement gérés en cas de défaillance (p. 6).
- La sécurité et pe |  |
| Hadoop convient-il aux requêtes en temps réel ? | llm (ok) | Non, Hadoop n'est pas conçu pour des requêtes en temps réel ou de faible latence (p. 7). Il est censé traiter des batch hors ligne d'un grand volume de données. Les SGBDNR (Systèmes de Gestion de Base de Données Relational) sont mieux adaptés aux transactions  |  |
| Quels outils complètent HDFS et MapReduce ? | llm (ok) | Voici la liste des outils qui complètent HDFS et MapReduce :
- HBase (p. 10), une base de données Hadoop orientée colonne qui supporte batch et lecture aléatoire.
- Oozie (p. 10), un planificateur et manager du workflow Hadoop.
- Pig (p. 10), un langage de tra |  |
| Quels sont les défis du Big Data pour les entreprises ? | llm (ok) | Les défis du Big Data pour les entreprises sont les suivants :
- Une hausse des coûts du matériel, du logiciel, de la maintenance associée, de l’administration et des services (p. 38)
- La nécessité d’équipes multidisciplinaires et de collaboration active entr |  |
| Quel nouveau métier est apparu avec le Big Data ? | llm (ok) | Le nouveau métier qui a apparu avec le Big Data est le Data Scientist (p. 21). Ce métier est caractéristique du Big Data et est considéré comme l'un des plus sexy du 21e siècle, selon une publication de la Harvard Business Review (p. 21). Le Data Scientist pos |  |
| Quels risques le Big Data pose-t-il pour la vie privée ? | extractive (ungrounded) | Voici ce que dit le cours :
- L’Open Data Santé : rendre publiques les données de la sécurité sociale
- Détection localisation et recherche web
- Détection transaction bancaire (p. 41) | Le Big Data pose plusieurs risques pour la vie privée, notamment :
- La détection de localisation et de recherche web pour suivre les activités des individus [1 |
| How can we group documents when we have no labels? | llm (ok) | Les principes clés de ce type d'apprentissage incluent les méthodes de regroupement de documents similaires et le problème de partitionnement des documents (p. 2). Les différents types de méthodes de regroupement incluent la hiérarchique (p. 5) et les méthodes |  |
| Which measures can compare two documents? | not_found (ungrounded) | I cannot find this information in this course. |  |
| How can we obtain short dense vectors instead of huge count matrices? | extractive (ungrounded) | Here is what the course says:
- How to reduce the dimensionality ? Store most of the important information in a fixed, small number of dimensions : a dense vector (usually 25-1000 dimensions)
- use SVD – Singular Value Decomposition of cooccurrence matrix
- SV |  |
| How to get vectors for words never seen during training? | extractive (ungrounded) | Here is what the course says:
- Mikolov, Enriching Word Vectors with Subword Information
- In order to obtain representations for words that did not appear in the training data. skipgram model, where each word is represented as a bag of character n-grams
- int |  |
| Which model gives a word a different vector depending on its context? | llm (ok) | The BERT model is a state-of-the-art model that provides contextualized word embeddings, meaning that polysemous words have different representations depending on their contexts (p. 40). This is achieved through the use of pre-trained models available on the H |  |
| How are students graded in this course? | not_found (ungrounded) | I cannot find this information in this course. |  |
| Which dictionaries of opinion words can be used? | llm (ok) | LIWC (Linguistic Inquiry and Word Count) (p. 20) et WordNet Libre du Français (WOLF) (p. 14) sont deux dictionnaires qui peuvent être utilisés pour analyser les mots d'opinion. |  |
| How can we detect cautious or softened statements? | not_found (ungrounded) | I cannot find this information in this course. |  |
| How do we measure agreement between two groupings of documents? | not_found (ungrounded) | I cannot find this information in this course. |  |
| Which metric is misleading when classes are unbalanced? | not_found (ungrounded) | I cannot find this information in this course. |  |
| How do we avoid giving zero probability to n-grams never seen? | llm (ok) | To avoid giving zero probability to n-grams never seen, we use n smoothing (p. 54). This technique involves 'stealing' a little of probability mass from observed events and distributing it among the unseen ones. The goal is to assign a small positive probabili |  |
| How do we measure how surprised a language model is by the data? | extractive (ungrounded) | Here is what the course says:
- Intrinsic evaluation - Perplexity: A measure of uncertainty: how surprised is the model by the data ? (p. 45) |  |
| How can pre-trained vectors be adapted to sentiment analysis? | extractive (ungrounded) | Here is what the course says:
- Drawback of fine-tuning : Illustration for sentiment analysis Pretrained word vectors for words in the test set Word vectors fine-tuned for sentiment analysis during the training for words in the test set Pre-trained vectors for |  |
| What is it called when one network learns several tasks at the same time? | extractive (ungrounded) | Here is what the course says:
- use of a multitask question answering network (MQAN) that jointly learns all tasks without any task-specific modules or parameters.
- Inputs : question and context ;
- Output : answer
- learn to generalize beyond the specific do |  |
| How do we check that annotators agree with each other? | extractive (ungrounded) | Here is what the course says:
- Kappa values ? When annotators agree as much as chance
- When the annotators agree totally
- 50 text sequences annotated by 2 people (Ann1 / Ann2) in 2 categories positive / negative
- Calculating kappa between the two annotator |  |
| Why learn representations automatically instead of designing features by hand? | llm (ok) | Learning representations automatically instead of designing features by hand allows for the solution of the selectivity-invariance dilemma (p. 6). This dilemma arises when trying to build feature extractors that are selective to the important aspects of the te |  |
