# Mauvaises réponses : proximité de sens (avant / après)

## 1. Paires de termes
- moteur demandé « ollama » -> utilisé : **ollama:paraphrase-multilingual**
- moteur demandé « spacy » -> utilisé : **spacy**

| terme | candidat | spaCy | Ollama |
|---|---|---|---|
| Jenkins | Travis-CI | 0.28 | 0.3 |
| Jenkins | Maven | 0.09 | 0.23 |
| Jenkins | intégration continue | -0.01 | 0.14 |
| Docker | Kubernetes | 0.29 | 0.33 |
| Docker | Maven | 0.42 | 0.25 |
| conteneur | machine virtuelle | 0.31 | 0.38 |
| machine virtuelle | VM | 0.25 | 0.67 |
| SonarQube | Kubernetes | 0.41 | 0.45 |
| RNN | LSTM | None | 0.42 |
| clustering | classification | 0.4 | 0.51 |
| HDFS | MapReduce | 0.51 | 0.16 |
| Scrum | Processus unifié | 0.12 | 0.34 |

## 2. Questions dont les mauvaises réponses changent

219 questions à réponse « terme » sur 31 cours ; changées avec spaCy : 145, avec Ollama : 156.

**1.Langage SQL.pdf** p.2 [definition_term] Quel terme correspond à cette description : « Synonyme d'un nom de table ou de colonne. » ?
  - bonne réponse : **Alias**
  - off    : CAST · Projection · Sélection
  - spacy  : SQL · Projection · Sélection
  - ollama : ORACLE · Sélection · Projection
**1.Langage SQL.pdf** p.2 [cloze_term] Complétez (« Projection ») : « Les colonnes sont données après la clause _____. »
  - bonne réponse : **SELECT**
  - off    : ORDER · GROUP · SQL
  - spacy  : ORDER · COUNT · MAX
  - ollama : ORDER · DESC · GROUP
**1.Langage SQL.pdf** p.3 [cloze_term] Complétez : « Les opérations de projection et de sélection peuvent évidemment être utilisées dans la même requête _____. »
  - bonne réponse : **SQL**
  - off    : CAST · ACCESS · ORACLE
  - spacy  : SELECT · ORACLE · ACCESS
  - ollama : ORACLE · ACCESS · SELECT
**1.Langage SQL.pdf** p.3 [statement_true] Laquelle de ces affirmations est exacte ?
  - bonne réponse : **Il faut alors utiliser la fonction de conversion de données "CAST" et l'on peut alors faire des calculs.**
  - off    : Il faut alors utiliser la fonction de conversion de données "SQL" et l'on peut a · Il faut alors utiliser la fonction de conversion de données "SELECT" et l'on peu · Il faut alors utiliser la fonction de conversion de données "GROUP" et l'on peut
  - spacy  : Il faut alors utiliser la fonction de conversion de données "GROUP" et l'on peut · Il faut alors utiliser la fonction de conversion de données "SQL" et l'on peut a · Il faut alors utiliser la fonction de conversion de données "SELECT" et l'on peu
  - ollama : Il faut alors utiliser la fonction de conversion de données "DESC" et l'on peut  · Il faut alors utiliser la fonction de conversion de données "GROUP" et l'on peut · Il faut alors utiliser la fonction de conversion de données "SELECT" et l'on peu
**BackToDeepLearning.pdf** p.14 [definition_term] What is the name for: “Optimize the prediction of language model score (probability of the n-gram)”?
  - bonne réponse : **Syntactic**
  - off    : NN · Emo2Vec · Sentiment
  - spacy  : Social cues · Emo2Vec · Sentiment
  - ollama : Temporal explainability · Emo2Vec · Sentiment
**BackToDeepLearning.pdf** p.15 [definition_term] Which term matches this description: “Learning generalized emotion representation by multitask training.”?
  - bonne réponse : **Emo2Vec**
  - off    : Pooling layer · Syntactic · Sentiment
  - spacy  : NN · Syntactic · Sentiment
  - ollama : EDF · Syntactic · Sentiment
**BackToDeepLearning.pdf** p.21 [definition_term] What is the name for: “result of moving a sliding window over a sentence each layer and then applying the same convolution filter to each window”?
  - bonne réponse : **Convolution Layer**
  - off    : Social cues · Labelled data · Pooling layer
  - spacy  : Bert representation · Temporal explainability · Pooling layer
  - ollama : Temporal explainability · Labelled data · Pooling layer
**BackToDeepLearning.pdf** p.22 [definition_term] Which term matches this description: “matrix representing a sentence”?
  - bonne réponse : **CNN input for NLP**
  - off    : Pooling layer · Convolution Layer · Bert representation
  - spacy  : Method for explainability · Bert representation · Pooling layer
  - ollama : Pooling layer · Convolution Layer · Bert representation
**BackToDeepLearning.pdf** p.39 [definition_term] What is the name for: “contextualized word embeddings”?
  - bonne réponse : **Bert representation**
  - off    : Emo2Vec · Pooling layer · Labelled data
  - spacy  : Convolution Layer · Labelled data · Temporal explainability
  - ollama : Temporal explainability · Labelled data · Pooling layer
**BackToDeepLearning.pdf** p.43 [definition_term] What is the name for: “analyzing attention mechanisms to highlight the salient moments and their content in terms of social cues during the job interview”?
  - bonne réponse : **Method for explainability**
  - off    : Temporal explainability · Labelled data · Convolution Layer
  - spacy  : CNN input for NLP · Temporal explainability · Labelled data
  - ollama : Temporal explainability · Convolution Layer · Bert representation
**BackToDeepLearning.pdf** p.43 [definition_term] What is the name for: “Attention slices tend to occur at the beginning and at the end of an answer”?
  - bonne réponse : **Temporal explainability**
  - off    : Method for explainability · Social cues · Convolution Layer
  - spacy  : Convolution Layer · Social cues · Bert representation
  - ollama : Social cues · Method for explainability · Convolution Layer
**BackToDeepLearning.pdf** p.44 [definition_term] What is the name for: “features characterizing the attention slices”?
  - bonne réponse : **Social cues**
  - off    : Method for explainability · Convolution Layer · Temporal explainability
  - spacy  : Bert representation · Convolution Layer · Temporal explainability
**BackToDeepLearning.pdf** p.23 [cloze_term] Fill in the blank (“Convolutional Neural Networks for NLP”): “+ _____ can model semantic clues in contextual windows”
  - bonne réponse : **CNN**
  - off    : ICASSP · EMNLP · BERT
  - spacy  : GRU · EMNLP · BERT
  - ollama : GRU · EMNLP · BERT
**Chap1GL-Introduction.pdf** p.16 [definition_term] Quel terme désigne : « N’importe quel outil utilisé lors du développement logiciel. » ?
  - bonne réponse : **Outils de développement**
  - off    : Norme qualité · Ateliers de génie logiciel (AGL) · Facteurs de qualité
  - spacy  : Norme qualité · Ateliers de génie logiciel (AGL) · Eléments clés
  - ollama : Norme qualité · Ateliers de génie logiciel (AGL) · Facteurs de qualité
**Chap1_Introduction_Big_Data.pdf** p.13 [definition_term] Quel terme complète cette définition : « … est une table avec des lignes et des colonnes » ?
  - bonne réponse : **relation**
  - off    : BD · Département d’énergie · Marketing
  - spacy  : L’Open Data Santé · Département d’énergie · Marketing
  - ollama : Entreprise · Département d’énergie · Marketing
**Chap2_Hadoop.pdf** p.6 [definition_term] Quel terme désigne : « capacité d'analyse et de traitement des données à grande échelle. » ?
  - bonne réponse : **complexité réduite**
  - off    : MapReduce · Stockage des données · gestion des défaillances
  - spacy  : montée en charge · Stockage des données · gestion des défaillances
  - ollama : montée en charge · Stockage des données · gestion des défaillances
**Chap2_Hadoop.pdf** p.12 [cloze_term] Complétez : « Prend les données à partir d’une base de données traditionnelle, et les met dans _____, comme étant des fichiers délimités, pour être traitées avec d’autres données d
  - bonne réponse : **HDFS**
  - off    : SQL · CDH · BD
  - spacy  : BDNR · CDH · SQL
  - ollama : CDH · HDP · SGBDNR
**Chap2_Hadoop.pdf** p.12 [cloze_term] Complétez (« Ecosystème Hadoop ») : « Connexion du _____ à partir d’outils externes »
  - bonne réponse : **HDFS**
  - off    : SQL · CDH · BD
  - spacy  : BD · CDH · SQL
  - ollama : HDP · SGBDNR · CDH
**Chapitre 2 - CI-Jenkins.pdf** p.7 [definition_term] Quel terme complète cette définition : « … est une combinaison de plugins qui permettent de soutenir l'intégration » ?
  - bonne réponse : **Pipeline**
  - off    : Actions pré-build · Jenkins · Amélioration Continue
  - spacy  : Actions pré-build · Jenkins · Amélioration Continue
  - ollama : Environnement du build · Jenkins · Étapes du build
**Chapitre 2 - CI-Jenkins.pdf** p.11 [cloze_term] Complétez (« Création d’un projet - Job Jenkins ») : « La construction (build) d’un projet est assurée par un Job dans _____. »
  - bonne réponse : **Jenkins**
  - off    : Pipeline · MAVEN · Actions pré-build
  - spacy  : Pipeline · MAVEN · CI
  - ollama : Pipeline · MAVEN · ESPRIT
**Chapitre 2 - CI-Jenkins.pdf** p.11 [cloze_term] Complétez : « Un projet dans _____ est symbolisé par un "job" qui englobe plusieurs étapes du processus de build. »
  - bonne réponse : **Jenkins**
  - off    : MAVEN · Pipeline · Étapes du build
  - spacy  : CI · Pipeline · MAVEN
  - ollama : ESPRIT · Pipeline · MAVEN
**Chapitre 2 - CI-Jenkins.pdf** p.14 [definition_term] Comment appelle-t-on : « Vous pouvez configurer le projet en utilisant un formulaire à remplir. » ?
  - bonne réponse : **Méthode formulaire (freestyle)**
  - off    : Environnement du build · Étapes du build · Méthode pipeline
  - spacy  : Gestion de code source · Étapes du build · Méthode pipeline
  - ollama : Étapes du build · Environnement du build · Méthode pipeline
**Chapitre 2 - CI-Jenkins.pdf** p.14 [definition_term] Quel terme désigne : « L'alternative est d'utiliser un pipeline, qui configure le projet à l'aide de scripts (en utilisant Groovy). » ?
  - bonne réponse : **Méthode pipeline**
  - off    : pipeline Jenkins · Méthode formulaire (freestyle) · Interface Web
  - spacy  : pipeline Jenkins · Méthode formulaire (freestyle) · Amélioration Continue
  - ollama : pipeline Jenkins · Méthode formulaire (freestyle) · Étapes du build
**Chapitre 2 - CI-Jenkins.pdf** p.19 [definition_term] Comment appelle-t-on : « permet de gérer nombreux outils de build pour plusieurs langages » ?
  - bonne réponse : **Étapes du build**
  - off    : Actions pré-build · Environnement du build · pipeline Jenkins
  - spacy  : Environnement du build · Actions pré-build · Gestion de code source
  - ollama : Environnement du build · Actions pré-build · Actions post-build
**Chapitre 2 - CI-Jenkins.pdf** p.20 [definition_term] Quel terme désigne : « configurer les actions à la suite du build. » ?
  - bonne réponse : **Actions post-build**
  - off    : Actions pré-build · Étapes du build · Environnement du build
  - spacy  : Actions pré-build · Amélioration Continue · Étapes du build
  - ollama : Actions pré-build · Étapes du build · Environnement du build
**Chapitre 2 - CI-Jenkins.pdf** p.21 [definition_term] Quel terme complète cette définition : « … est un code qui permet à plusieurs utilisateurs de modifier et d'exécuter un processus de manière collaborative. » ?
  - bonne réponse : **pipeline Jenkins**
  - off    : Amélioration Continue · Méthode pipeline · Actions pré-build
  - spacy  : Amélioration Continue · Méthode pipeline · Actions pré-build
  - ollama : Amélioration Continue · Méthode pipeline · Étapes du build
**Chapitre 3.pdf** p.32 [definition_term] Quel terme complète cette définition : « … est une instance / implémentation de UP. » ?
  - bonne réponse : **RUP**
  - off    : Scrum · GL · UML
  - spacy  : Scrum · UML · GL
  - ollama : Scrum · UML · TESTER
**Chapitre 3.pdf** p.32 [definition_term] Quel terme complète cette définition : « … est une démarche de développement qui est souvent utilisé conjointement au langage UML. » ?
  - bonne réponse : **RUP**
  - off    : GL · Scrum · TESTER
  - spacy  : GL · Scrum · II
  - ollama : TESTER · Scrum · II
**Chapitre 3.pdf** p.22 [cloze_term] Complétez (« Objectifs du Chapitre 3 Partie 2 ») : « Explorer les instances du processus unifié 2TUP et _____. »
  - bonne réponse : **RUP**
  - off    : UML · TESTER · GL
  - spacy  : II · UML · GL
  - ollama : II · UML · TESTER
**Chapitre 4  Architecture & Conception de logiciels.pdf** p.6 [cloze_term] Complétez : « Réutiliser le code (code source ou _____) produit par d'autres afin de réduire le temps de développement et minimiser la complexité de l’application »
  - bonne réponse : **API**
  - off    : IHM · SQL · GL
  - spacy  : SQL · MVC · IHM
  - ollama : SQL · IHM · MVC
**Chapitre 4  Architecture & Conception de logiciels.pdf** p.28 [definition_term] Quel terme correspond à cette description : « le plus connu des patrons d’architecture. » ?
  - bonne réponse : **MVC**
  - off    : GL · API · IHM
  - spacy  : couche Métier · API · SQL
  - ollama : GL · API · IHM
**Chapitre 4  Architecture & Conception de logiciels.pdf** p.29 [definition_term] Quel terme complète cette définition : « … sont des observateurs » ?
  - bonne réponse : **contrôleur et la vue**
  - off    : couche Métier · Critères de qualité · Patrons de conception
  - spacy  : couche Métier · Patrons de conception · Critères de qualité
  - ollama : couche Métier · Modèle en 3 · Patrons de conception
**Chapitre 4  Architecture & Conception de logiciels.pdf** p.30 [cloze_term] Complétez (« Patron d’architecture : MVC ») : « Ne connait ni l’_____ du contrôleur, ni le modèle. »
  - bonne réponse : **API**
  - off    : GL · SQL · IHM
  - spacy  : MVC · SQL · GL
  - ollama : IHM · SQL · MVC
**Chapitre 4  Architecture & Conception de logiciels.pdf** p.23 [cloze_term] Complétez (« Découpage en couches – Modèle en 5 couches ») : « Sollicitée la plupart du temps par l’_____. »
  - bonne réponse : **IHM**
  - off    : BD · MVC · API
  - spacy  : API · BD · GL
  - ollama : GL · MVC · BD
**Chapitre 4  Architecture & Conception de logiciels.pdf** p.22 [cloze_term] Complétez (« Découpage en couches – Modèle en 5 couches ») : « La couche _____ (Présentation) : Gérer le dialogue Humainmachine : »
  - bonne réponse : **IHM**
  - off    : SQL · API · GL
  - spacy  : GL · SQL · BD
  - ollama : BD · GL · MVC
**Chapitre-2-Ingénierie-des-Exigences.pdf** p.12 [definition_term] Quel terme désigne : « Sert à décrire le comportement du logiciel dans son environnement d’exploitation cible: Logiciel & matériel. » ?
  - bonne réponse : **Contraintes d’ interface**
  - off    : VI · Recueil des besoins · Contraintes de performance
  - spacy  : Exigences fonctionnelles · Recueil des besoins · Contraintes de performance
  - ollama : Exigences fonctionnelles · Recueil des besoins · Contraintes de performance
**Clustering.pdf** p.3 [definition_term] Which term completes this definition: “… is a form of unsupervised learning”?
  - bonne réponse : **Clustering**
  - off    : POS · k-means · Classification
  - spacy  : Key inputs · k-means · Classification
  - ollama : NLP · k-means · Classification
**DeepLearningIntro.pdf** p.14 [definition_term] Which term matches this description: “representations learned on big unlabelled dataset, but not specific neither to the data nor to the task (ex: BERT, word2vec, glove, etc.)”?
  - bonne réponse : **pre-trained word vectors**
  - off    : Train multilayer neural · Classical machine learning · NN
  - spacy  : Train multilayer neural · Classical machine learning · Deep learning
  - ollama : Classical machine learning · Train multilayer neural · Deep learning
**DeepLearning_WordEmbeddings.pdf** p.15 [cloze_term] Fill in the blank (“Inspiration : neural probabilistic language…”): “There are no cycles or loops in the network such as in _____.”
  - bonne réponse : **RNN**
  - off    : BERT · CBOW · ML
  - spacy  : CBOW · BERT · ML
  - ollama : CBOW · SVD · ML
**DeepLearning_WordEmbeddings.pdf** p.26 [definition_term] Which term is defined as: “update W et W 0 in order to minimize the loss”?
  - bonne réponse : **Learning objective**
  - off    : Sentence embeddings · CBOW Model · BERT
  - spacy  : Sentence embeddings · CBOW Model · Doc2vec
  - ollama : Sentence embeddings · CBOW Model · BERT
**DevOps 3 - Livraison continue_Docker.pdf** p.6 [definition_term] Quel terme désigne : « Chaque VM intègre son propre système » ?
  - bonne réponse : **OS Intégré**
  - off    : Docker API · Isolation des applications · Faiblement couplé
  - spacy  : Docker API · Docker Daemon · Partage d'OS et d'espace mémoire
  - ollama : Faiblement couplé · Isolation des applications · Docker Daemon
**DevOps 3 - Livraison continue_Docker.pdf** p.9 [definition_term] Quel terme désigne : « Fournit tout ce dont une application a besoin » ?
  - bonne réponse : **Fourniture de services complets**
  - off    : Isolation au niveau des conteneurs · Partage d'OS et d'espace mémoire · Isolation des applications
  - spacy  : Isolation au niveau des conteneurs · Partage d'OS et d'espace mémoire · Isolation des applications
  - ollama : Isolation au niveau des conteneurs · Docker API · Isolation des applications
**DevOps 3 - Livraison continue_Docker.pdf** p.10 [definition_term] Quel terme correspond à cette description : « Chaque application est séparée des autres pour éviter les conflits. » ?
  - bonne réponse : **Isolation des applications**
  - off    : Partage d'OS et d'espace mémoire · Fourniture de services complets · OS Intégré
  - spacy  : Fourniture de services complets · Isolation au niveau des conteneurs · Partage d'OS et d'espace mémoire
  - ollama : Fourniture de services complets · OS Intégré · Partage d'OS et d'espace mémoire
**DevOps 3 - Livraison continue_Docker.pdf** p.15 [definition_term] Quel terme complète cette définition : « … est une instance d’une image exécutée » ?
  - bonne réponse : **conteneur**
  - off    : Registry · Flexible · Évolutif
  - spacy  : Flexible · Évolutif · Portable
  - ollama : Portable · Léger · Flexible
**DevOps 3 - Livraison continue_Docker.pdf** p.15 [definition_term] Comment appelle-t-on : « Dépôt public d’images mises à disposition par Docker » ?
  - bonne réponse : **Docker HUB**
  - off    : Docker API · Registry · Docker Machine
  - spacy  : Docker API · Docker Daemon · Docker Machine
  - ollama : Docker Daemon · Docker Machine · Docker API
**DevOps 3 - Livraison continue_Docker.pdf** p.16 [definition_term] Comment appelle-t-on : « Dépôt privé d’images Docker » ?
  - bonne réponse : **Registry**
  - off    : Évolutif · Portable · Conteneur
  - spacy  : conteneurisation · Évolutif · Portable
  - ollama : Léger · Portable · Conteneur
**DevOps 3 - Livraison continue_Docker.pdf** p.18 [definition_term] Quel terme désigne : « Même les applications les plus complexes peuvent être conteneurisées. » ?
  - bonne réponse : **Flexible**
  - off    : Évolutif · Conteneur · Léger
  - spacy  : Image · Conteneur · Portable
  - ollama : Portable · Conteneur · Léger
**DevOps 3 - Livraison continue_Docker.pdf** p.18 [definition_term] Comment appelle-t-on : « Les conteneurs exploitent et partagent l’OS hôte, ce qui les rend beaucoup plus efficaces en termes de ressources système que les machines virtuelles. » ?
  - bonne réponse : **Léger**
  - off    : Portable · conteneurisation · Flexible
  - spacy  : Docker · Portable · Flexible
  - ollama : Image · Flexible · conteneurisation
**DevOps 3 - Livraison continue_Docker.pdf** p.18 [definition_term] Comment appelle-t-on : « Moins de dépendances avec la machine hôte. » ?
  - bonne réponse : **Portable**
  - off    : Léger · Docker · Conteneur
  - spacy  : Image · Conteneur · Flexible
  - ollama : Conteneur · Léger · Flexible
**DevOps 3 - Livraison continue_Docker.pdf** p.18 [definition_term] Quel terme désigne : « Les conteneurs sont hautement autonomes et encapsulés, ce qui vous permet de remplacer ou de mettre à niveau l’un sans en perturber les autres. » ?
  - bonne réponse : **Faiblement couplé**
  - off    : Docker Daemon · Docker Machine · Docker API
  - spacy  : Évolutif · conteneurisation · Isolation des applications
  - ollama : Léger · Docker Machine · OS Intégré
**DevOps 3 - Livraison continue_Docker.pdf** p.18 [definition_term] Quel terme correspond à cette description : « Vous pouvez augmenter et distribuer automatiquement les répliques de conteneurs dans un centre de données. » ?
  - bonne réponse : **Évolutif**
  - off    : Léger · Flexible · Docker
  - spacy  : Flexible · conteneurisation · Image
  - ollama : conteneurisation · Léger · Flexible
**DevOps 3 - Livraison continue_Docker.pdf** p.20 [definition_term] Quel terme désigne : « L'interface en ligne » ?
  - bonne réponse : **Docker CLI (Command Line Interface)**
  - off    : Docker API · Docker HUB · Partage d'OS et d'espace mémoire
  - spacy  : Docker API · Docker Machine · Docker Daemon
  - ollama : Docker API · Docker Daemon · Docker HUB
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.12 [cloze_term] Fill in the blank: “Such systems, whether _____ or otherwise, are deeply integrated in initiating, authorizing, recording, processing and reporting financial transactions.”
  - bonne réponse : **ERP**
  - off    : CIA · CA · NSA
  - spacy  : SAP · JD · COBIT
  - ollama : SAP · RSM · NSA
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.13 [cloze_term] Fill in the blank: “Whether through a unified _____ system or a disparate collection of operational and financial management software applications, IT is the foundation of an effec
  - bonne réponse : **ERP**
  - off    : IV · AG · CIA
  - spacy  : SAP · COBIT · JD
  - ollama : AG · IV · SAP
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.14 [definition_term] Which term completes this definition: “… are updated and changed as necessary to correspond with changes in internal control or financial reporting processes”?
  - bonne réponse : **Ensuring that IT controls**
  - off    : statement that the certifying officers · Evidence that the changed controls · controls at service organizations
  - spacy  : Evidence that the changed controls · statement that the certifying officers · More detailed IT control objectives
  - ollama : controls at service organizations · More detailed IT control objectives · Control activities
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.16 [definition_term] Which term completes this definition: “… are required to align IT with business requirements.”?
  - bonne réponse : **Monitoring and reporting**
  - off    : Ensuring that IT controls · requirements of Sarbanes-Oxley · Control activities
  - spacy  : Following the description · requirements of Sarbanes-Oxley · Retention periods and storage terms
  - ollama : Ensuring that IT controls · System-generated reports · Control activities
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.17 [statement_true] Which statement is correct?
  - bonne réponse : **Former or disgruntled employees can be a threat to a system; therefore, terminated employee passwords and user IDs shoul**
  - off    : Former or disgruntled employees can be a threat to a system; therefore, terminat · Former or disgruntled employees can be a threat to a system; therefore, terminat · Former or disgruntled employees can be a threat to a system; therefore, terminat
  - spacy  : Former or disgruntled employees can be a threat to a system; therefore, terminat · Former or disgruntled employees can be a threat to a system; therefore, terminat · Former or disgruntled employees can be a threat to a system; therefore, terminat
  - ollama : Former or disgruntled employees can be a threat to a system; therefore, terminat · Former or disgruntled employees can be a threat to a system; therefore, terminat · Former or disgruntled employees can be a threat to a system; therefore, terminat
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.19 [definition_term] Which term completes this definition: “… refers to the readiness of the organization to embrace change.”?
  - bonne réponse : **current state**
  - off    : Scope There · Application controls · General controls
  - spacy  : Existence Transactions · Entity-level controls · Application controls
  - ollama : Entity-level controls · What follows · Scope There
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.20 [cloze_term] Fill in the blank: “Overcoming the Obstacles As part of the process of assessing its _____, an organization identifies the relevant obstacles to change.”
  - bonne réponse : **current state**
  - off    : Those who see · Risk Assessment · Many organizations
  - spacy  : Entity-level controls · Many organizations · Application controls
  - ollama : Those who see · issues that · Retention periods
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.20 [definition_term] Which term completes this definition: “… are naturally resistant to change, and people need to understand the purpose of change and the benefits of it.”?
  - bonne réponse : **Organizations**
  - off    : COSO · Controls · Issue
  - spacy  : Issue · Controls · current state
  - ollama : CIOs · Issue · Controls
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.20 [definition_term] Which term completes this definition: “… are complicated and the wide variety of opinions on what constitutes the right amount of work suggests that training and education are esse
  - bonne réponse : **requirements of Sarbanes-Oxley**
  - off    : Sarbanes-Oxley projects · Monitoring and reporting · Service Auditor Issue
  - spacy  : Sarbanes-Oxley projects · Adequate segregation of duties · Monitoring and reporting
  - ollama : Sarbanes-Oxley projects · Following the description · Appendix A—Sarbanes-Oxley Primer
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.22 [definition_term] Which term completes this definition: “… is a voluntary private-sector organization dedicated to improving the quality of financial reporting through business ethics, effective int
  - bonne réponse : **COSO**
  - off    : CIA · SEC · IV
  - spacy  : CIA · FEI · SAS
  - ollama : COBIT · FEI · CA
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.22 [cloze_term] Fill in the blank: “The sections that follow provide further insight into _____ and its implications for IT.”
  - bonne réponse : **COSO**
  - off    : IV · SEC · CA
  - spacy  : FEI · SAS · ASIS
  - ollama : FEI · COBIT · CA
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.22 [cloze_term] Fill in the blank: “Known as the _____ report, it provides a suitable and available framework for purposes of management’s assessment.”
  - bonne réponse : **COSO**
  - off    : SEC · ASIS · AG
  - spacy  : ASIS · FEI · SAS
  - ollama : FEI · CA · COBIT
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.22 [cloze_term] Fill in the blank: “For that reason, the performance and reporting directions in this standard are based on the _____ framework.”
  - bonne réponse : **COSO**
  - off    : CA · CIA · SEC
  - spacy  : PCAOB · SAS · ASIS
  - ollama : COBIT · CA · FEI
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.22 [cloze_term] Fill in the blank: “Although different frameworks may not contain exactly the same elements as _____, they should have elements that encompass, in general, all the themes in COSO.”
  - bonne réponse : **COSO**
  - off    : IV · CA · AG
  - spacy  : SAS · FEI · ASIS
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.23 [cloze_term] Fill in the blank: “For Sarbanes-Oxley compliance efforts, it is important to demonstrate how IT controls support the _____ framework.”
  - bonne réponse : **COSO**
  - off    : CA · IV · SEC
  - spacy  : ASIS · SAS · FEI
  - ollama : CA · COBIT · FEI
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.23 [statement_true] Which statement is correct?
  - bonne réponse : **An organization should have IT control competency in all five of the components COSO identifies as essential for effecti**
  - off    : An organization should have IT control competency in all five of the components  · An organization should have IT control competency in all five of the components  · An organization should have IT control competency in all five of the components 
  - spacy  : An organization should have IT control competency in all five of the components  · An organization should have IT control competency in all five of the components  · An organization should have IT control competency in all five of the components 
  - ollama : An organization should have IT control competency in all five of the components  · An organization should have IT control competency in all five of the components  · An organization should have IT control competency in all five of the components 
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.23 [definition_term] Which term completes this definition: “… are included in the appendices as considerations for compliance with the Sarbanes-Oxley Act.”?
  - bonne réponse : **More detailed IT control objectives**
  - off    : Evidence that the changed controls · requirements of Sarbanes-Oxley · Adequate segregation of duties
  - spacy  : Obtaining evidence that the controls · Evidence that the changed controls · Ensuring that IT controls
  - ollama : Obtaining evidence that the controls · Evidence that the changed controls · Ensuring that IT controls
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.24 [definition_term] Which term completes this definition: “… are the policies, procedures and practices that are put into place so that business objectives are achieved and risk mitigation strategies 
  - bonne réponse : **Control activities**
  - off    : General controls · Application controls · Entity-level controls
  - spacy  : Manual controls · Application controls · Automated controls
  - ollama : Application controls · General controls · Automated controls
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.24 [definition_term] Which term completes this definition: “… are developed to specifically address each control objective to mitigate the risks identified.”?
  - bonne réponse : **Control activities**
  - off    : General controls · Preventive controls · Application controls
  - spacy  : Automated controls · Preventive controls · Application controls
  - ollama : Preventive controls · Application controls · General controls
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.24 [cloze_term] Fill in the blank: “Data center operation controls—_____ such as job setup and scheduling, operator actions, and data backup and recovery procedures”
  - bonne réponse : **Controls**
  - off    : Monitoring · Issue · Organizations
  - spacy  : Sarbanes · Organizations · Monitoring
  - ollama : Organizations · Issue · Monitoring
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.24 [statement_true] Which statement is correct?
  - bonne réponse : **System software controls—Controls over the effective acquisition, implementation and maintenance of system software, dat**
  - off    : System software controls—Monitoring over the effective acquisition, implementati · System software controls—Organizations over the effective acquisition, implement · System software controls—Issue over the effective acquisition, implementation an
  - spacy  : System software controls—Monitoring over the effective acquisition, implementati · System software controls—Organizations over the effective acquisition, implement · System software controls—Sarbanes over the effective acquisition, implementation
  - ollama : System software controls—Monitoring over the effective acquisition, implementati · System software controls—Issue over the effective acquisition, implementation an · System software controls—Organizations over the effective acquisition, implement
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.33 [definition_term] Which term completes this definition: “… are a fundamental component of the COSO model and should take into consideration IT operations that support financial reporting.”?
  - bonne réponse : **Entity-level controls**
  - off    : Following the description · Application controls · General controls
  - spacy  : Automated controls · Application controls · General controls
  - ollama : Application controls · Control activities · General controls
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.35 [definition_term] Which term completes this definition: “… Are Relevant Controls Financial risks are not all equal in likelihood and materiality.”?
  - bonne réponse : **Identify Which Controls**
  - off    : Manual controls · General controls · Automated controls
  - spacy  : Automated controls · Manual controls · General controls
  - ollama : Manual controls · General controls · Control activities
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.35 [definition_term] Which term completes this definition: “… are typically more effective than detective controls.”?
  - bonne réponse : **Preventive controls**
  - off    : Manual controls · Application controls · General controls
  - spacy  : Application controls · Manual controls · Automated controls
  - ollama : Control activities · General controls · Manual controls
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.35 [definition_term] Which term completes this definition: “… are more reliable than manual controls.”?
  - bonne réponse : **Automated controls**
  - off    : Preventive controls · General controls · Application controls
  - spacy  : Preventive controls · General controls · Application controls
  - ollama : General controls · Control activities · Application controls
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.35 [definition_term] Which term completes this definition: “… are also subject to human error.”?
  - bonne réponse : **Manual processes**
  - off    : Automated controls · Control activities · Manual controls
  - spacy  : Automated controls · Application controls · Manual controls
  - ollama : Automated controls · Application controls · Manual controls
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.36 [cloze_term] Fill in the blank: “Statement of the control objective designed to reduce the risk of the process or subprocess to an acceptable level and a description of its alignment to the ___
  - bonne réponse : **COSO**
  - off    : BP · IV · AG
  - spacy  : BP · B20 · SAS
  - ollama : COBIT · BP · CA
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.42 [cloze_term] Fill in the blank: “However, the _____ goes on to describe three conditions under which an IT general control deficiency could result in more than a deficiency and could perhaps be
  - bonne réponse : **PCAOB**
  - off    : IV · AG · CIA
  - spacy  : IV · AG · CIA
  - ollama : BCP · CPA · BP
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.44 [cloze_term] Fill in the blank: “Reviewing recent SEC and _____ guidance and speeches to determine if changes in interpretation could impact the future approach”
  - bonne réponse : **PCAOB**
  - off    : IV · AG · ERP
  - spacy  : IV · AG · ERP
  - ollama : ERP · CPA · BCP
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.47 [cloze_term] Fill in the blank: “Auditing Internal Control Over Financial Reporting In March 2004, the _____ approved Auditing Standard No.”
  - bonne réponse : **PCAOB**
  - off    : CIA · SEC · USA
  - spacy  : CIA · SEC · USA
  - ollama : CIA · BCP · CPA
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.49 [statement_true] Which of these statements is true?
  - bonne réponse : **For the latest on requirements for section 404 requirements, refer to the SEC’s website.**
  - off    : For the latest on requirements for section 404 requirements, refer to the AG’s w · For the latest on requirements for section 404 requirements, refer to the CA’s w · For the latest on requirements for section 404 requirements, refer to the IV’s w
  - spacy  : For the latest on requirements for section 404 requirements, refer to the CA’s w · For the latest on requirements for section 404 requirements, refer to the IMA’s  · For the latest on requirements for section 404 requirements, refer to the IV’s w
  - ollama : For the latest on requirements for section 404 requirements, refer to the SAS’s  · For the latest on requirements for section 404 requirements, refer to the COSO’s · For the latest on requirements for section 404 requirements, refer to the CA’s w
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.52 [cloze_term] Fill in the blank: “Under the Sarbanes-Oxley Act, standards for the auditor’s attestation are now the responsibility of the _____.”
  - bonne réponse : **PCAOB**
  - off    : IV · SEC · AG
  - spacy  : IV · SEC · AG
  - ollama : CPA · BCP · LLP
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.54 [cloze_term] Fill in the blank: “Figure 10 illustrates the IT processes of _____ and maps their relationship to the appropriate COSO component.”
  - bonne réponse : **COBIT**
  - off    : IV · CA · BP
  - spacy  : ISACA · ERP · ITIL
  - ollama : FEI · CA · CIOs
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.55 [definition_term] Which term completes this definition: “… is a comprehensive framework for management of the governance of risk and control of IT, comprising four domains, 34 IT processes and 215 c
  - bonne réponse : **COBIT**
  - off    : COSO · AG · IV
  - spacy  : COSO · IV · ERP
  - ollama : COSO · IV · CA
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.55 [statement_true] Which of these statements is true?
  - bonne réponse : **Furthermore, each IT control objective has been reconciled to COSO to support alignment with an organization’s overall S**
  - off    : Furthermore, each IT control objective has been reconciled to CA to support alig · Furthermore, each IT control objective has been reconciled to CIA to support ali · Furthermore, each IT control objective has been reconciled to IV to support alig
  - spacy  : Furthermore, each IT control objective has been reconciled to IV to support alig · Furthermore, each IT control objective has been reconciled to CIA to support ali · Furthermore, each IT control objective has been reconciled to SAS to support ali
  - ollama : Furthermore, each IT control objective has been reconciled to CA to support alig · Furthermore, each IT control objective has been reconciled to IV to support alig · Furthermore, each IT control objective has been reconciled to COBIT to support a
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.57 [cloze_term] Fill in the blank: “In developing this publication, the IT control objectives, illustrative controls and tests of controls were derived using _____, see appendix B.”
  - bonne réponse : **COBIT**
  - off    : COSO · CA · IV
  - spacy  : ISACA · IV · ERP
  - ollama : IV · CA · COSO
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.66 [cloze_term] Fill in the blank: “Control Objective—_____ provide reasonable assurance that system changes of financial reporting significance are authorized and appropriately tested before bein
  - bonne réponse : **Controls**
  - off    : Organizations · Issue · Sarbanes
  - spacy  : Organizations · Monitoring · Sarbanes
  - ollama : Monitoring · Issue · Organizations
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.77 [cloze_term] Fill in the blank: “Control Objective—_____ provide reasonable assurance that data recorded, processed and reported remain complete, accurate and valid throughout the update and st
  - bonne réponse : **Controls**
  - off    : Organizations · Issue · Sarbanes
  - spacy  : Monitoring · Organizations · Sarbanes
  - ollama : Issue · Monitoring · Organizations
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.83 [definition_term] Which term completes this definition: “… are subject to the inherent risk of human error and, as a result, are often considered less reliable.”?
  - bonne réponse : **Manual controls**
  - off    : Automated controls · Application controls · Manual processes
  - spacy  : Application controls · General controls · Manual processes
  - ollama : Automated controls · General controls · Manual processes
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.83 [cloze_term] Fill in the blank (“Appendix D—Application Controls”): “Predefined data listings—_____ that provide the user with predefined lists of acceptable data.”
  - bonne réponse : **Controls**
  - off    : Organizations · Issue · Sarbanes
  - spacy  : Organizations · Monitoring · Sarbanes
  - ollama : Monitoring · Issue · Organizations
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.88 [definition_term] Which term completes this definition: “… are generated for use to identify Completeness posting errors/out-of-balance conditions.”?
  - bonne réponse : **Existence Variance reports**
  - off    : Identify Which Controls · Existence Transactions · Existence Cash receipts data
  - spacy  : Existence Cash receipts data · Existence Transactions · Identify Which Controls
  - ollama : Monitoring and reporting · Existence Transactions · Existence Cash receipts data
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.88 [definition_term] Which term completes this definition: “… are either rejected, or accepted and Completeness identified, on exception reports in the event of Existence”?
  - bonne réponse : **Existence Transactions**
  - off    : Existence Cash receipts data · Account codes and transaction amounts · Existence Variance reports
  - spacy  : Existence Cash receipts data · Application controls · Existence Variance reports
  - ollama : Account codes and transaction amounts · Existence Cash receipts data · Existence Variance reports
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.91 [definition_term] Which term completes this definition: “… are transferred completely and Valuation accurately to the shipping and invoicing activities.”?
  - bonne réponse : **Valuation Order entry data**
  - off    : Account codes and transaction amounts · Control activities · Existence Cash receipts data
  - spacy  : controls at service organizations · Existence Cash receipts data · Account codes and transaction amounts
  - ollama : Account codes and transaction amounts · Existence Cash receipts data · Adequate segregation of duties
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.91 [definition_term] Which term completes this definition: “… are valid and are entered for Completeness”?
  - bonne réponse : **Existence Cash receipts data**
  - off    : Existence Variance reports · Valuation Order entry data · Existence Transactions
  - spacy  : Existence Transactions · Existence Variance reports · Valuation Order entry data
  - ollama : Account codes and transaction amounts · Valuation Order entry data · Existence Transactions
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.108 [statement_true] Which of these statements is true?
  - bonne réponse : **Implementation plans did not Communication plans should be included as part of include communication plans.**
  - off    : Implementation plans did not Application controls should be included as part of  · Implementation plans did not Sarbanes-Oxley projects should be included as part  · Implementation plans did not Risk Assessment should be included as part of inclu
  - spacy  : Implementation plans did not Control activities should be included as part of in · Implementation plans did not Application controls should be included as part of  · Implementation plans did not Control Environment should be included as part of i
  - ollama : Implementation plans did not General controls should be included as part of incl · Implementation plans did not Application controls should be included as part of  · Implementation plans did not Many organizations should be included as part of in
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.114 [statement_true] Which of these statements is true?
  - bonne réponse : **The remainder of this appendix identifies issues by SAS 70 topics that may exist or surface when evaluating the sufficie**
  - off    : The remainder of this appendix identifies issues by AG 70 topics that may exist  · The remainder of this appendix identifies issues by IV 70 topics that may exist  · The remainder of this appendix identifies issues by CA 70 topics that may exist 
  - spacy  : The remainder of this appendix identifies issues by CIA 70 topics that may exist · The remainder of this appendix identifies issues by SEC 70 topics that may exist · The remainder of this appendix identifies issues by COSO 70 topics that may exis
  - ollama : The remainder of this appendix identifies issues by CISSP 70 topics that may exi · The remainder of this appendix identifies issues by ISACA 70 topics that may exi · The remainder of this appendix identifies issues by SEC 70 topics that may exist
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.114 [definition_term] Which term completes this definition: “… are several issues that may result in the scope of the SAS 70 report not being sufficient to provide the evidence that the service organiza
  - bonne réponse : **Scope There**
  - off    : Evidence that the changed controls · Application controls · General controls
  - spacy  : Although there · System-generated reports · Evidence that the changed controls
  - ollama : Although there · Entity-level controls · General controls
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.115 [definition_term] Which term completes this definition: “… are operating effectively through direct testing or other means”?
  - bonne réponse : **Obtaining evidence that the controls**
  - off    : Evidence that the changed controls · Scope There · statement that the certifying officers
  - spacy  : statement that the certifying officers · Retention periods and storage terms · More detailed IT control objectives
  - ollama : Evidence that the changed controls · Ensuring that IT controls · More detailed IT control objectives
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.116 [definition_term] Which term completes this definition: “… are usually designed in such a manner that effective internal control over the processes requires the user organizations to implement certa
  - bonne réponse : **controls at service organizations**
  - off    : statement that the certifying officers · procedures to be performed · Adequate segregation of duties
  - spacy  : Ensuring that IT controls · Evidence that the changed controls · Identify Which Controls
  - ollama : General controls · Ensuring that IT controls · Control activities
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.117 [definition_term] Which term completes this definition: “… are operating effectively may be more difficult to obtain.”?
  - bonne réponse : **Evidence that the changed controls**
  - off    : Ensuring that IT controls · Scope There · Obtaining evidence that the controls
  - spacy  : More detailed IT control objectives · Ensuring that IT controls · statement that the certifying officers
  - ollama : Ensuring that IT controls · More detailed IT control objectives · Obtaining evidence that the controls
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.117 [definition_term] Which term completes this definition: “… are discussed in PCAOB Auditing Standard No.”?
  - bonne réponse : **procedures to be performed**
  - off    : controls at service organizations · Qualifications and Exceptions Issue · Ensuring that IT controls
  - spacy  : Retention periods and storage terms · Ensuring that IT controls · Qualifications and Exceptions Issue
  - ollama : Adequate segregation of duties · Manual processes · Ensuring that IT controls
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.118 [definition_term] Which term matches this description: “The report covers controls placed in operation but does not include tests of operating effectiveness.”?
  - bonne réponse : **Issue**
  - off    : Organizations · General controls · Scope There
  - spacy  : Organizations · General controls · Scope There
  - ollama : Organizations · Scope There · COSO
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.119 [definition_term] What is the name for: “The opinion of the service auditor or the exceptions reported within the Information Provided by the Service Auditor section of the report result”?
  - bonne réponse : **Qualifications and Exceptions Issue**
  - off    : procedures to be performed · Account codes and transaction amounts · Service Auditor Issue
  - spacy  : procedures to be performed · Service Auditor Issue · Account codes and transaction amounts
  - ollama : procedures to be performed · Adequate segregation of duties · Service Auditor Issue
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.120 [definition_term] Which term matches this description: “The reputation, competence, independence and professional standing of the service auditor are not sufficient to support management’s assessmen
  - bonne réponse : **Service Auditor Issue**
  - off    : Entity-level controls · Scope There · Qualifications and Exceptions Issue
  - spacy  : controls at service organizations · Existence Variance reports · Qualifications and Exceptions Issue
  - ollama : Monitoring and reporting · Qualifications and Exceptions Issue · controls at service organizations
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.121 [definition_term] Which term completes this definition: “… is an important consideration in determining if a company’s control activities are effective in achieving the objectives of internal contro
  - bonne réponse : **Adequate segregation of duties**
  - off    : controls at service organizations · More detailed IT control objectives · General controls
  - spacy  : requirements of Sarbanes-Oxley · Obtaining evidence that the controls · Qualifications and Exceptions Issue
  - ollama : procedures to be performed · controls at service organizations · Qualifications and Exceptions Issue
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.122 [statement_true] Which of these statements is true?
  - bonne réponse : **However, this traditional notion of segregation of duties needs to be refined in a fully automated ERP system environmen**
  - off    : However, this traditional notion of segregation of duties needs to be refined in · However, this traditional notion of segregation of duties needs to be refined in · However, this traditional notion of segregation of duties needs to be refined in
  - spacy  : However, this traditional notion of segregation of duties needs to be refined in · However, this traditional notion of segregation of duties needs to be refined in · However, this traditional notion of segregation of duties needs to be refined in
  - ollama : However, this traditional notion of segregation of duties needs to be refined in · However, this traditional notion of segregation of duties needs to be refined in · However, this traditional notion of segregation of duties needs to be refined in
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.47 [statement_true] About “Appendix A—Sarbanes-Oxley Primer”, which statement is correct?
  - bonne réponse : **Designing controls necessary to meet the requirements of Sarbanes-Oxley**
  - off    : Designing controls necessary to meet the Monitoring and reporting · Designing controls necessary to meet the Sarbanes-Oxley projects · Designing controls necessary to meet the Ensuring that IT controls
  - spacy  : Designing controls necessary to meet the Sarbanes-Oxley projects · Designing controls necessary to meet the Monitoring and reporting · Designing controls necessary to meet the Adequate segregation of duties
  - ollama : Designing controls necessary to meet the Sarbanes-Oxley projects · Designing controls necessary to meet the IT Compliance Road · Designing controls necessary to meet the Identify Application Controls
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.47 [cloze_term] Fill in the blank (“Appendix A—Sarbanes-Oxley Primer”): “Assessing the _____ of the IT control environment”
  - bonne réponse : **current state**
  - off    : Monitoring and reporting · General controls · Risk Assessment
  - spacy  : Risk Assessment · Entity-level controls · Many organizations
  - ollama : Entity-level controls · Monitoring and reporting · What follows
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.55 [statement_true] Which of these statements is true?
  - bonne réponse : **This process of evaluation resulted in some COBIT control objectives being excluded or combined into a single objective **
  - off    : This process of evaluation resulted in some CIA control objectives being exclude · This process of evaluation resulted in some IV control objectives being excluded · This process of evaluation resulted in some CA control objectives being excluded
  - spacy  : This process of evaluation resulted in some IV control objectives being excluded · This process of evaluation resulted in some ERP control objectives being exclude · This process of evaluation resulted in some ISACA control objectives being exclu
  - ollama : This process of evaluation resulted in some CA control objectives being excluded · This process of evaluation resulted in some COSO control objectives being exclud · This process of evaluation resulted in some IV control objectives being excluded
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.10 [statement_true] About “Executive Summary”, which statement is correct?
  - bonne réponse : **Issues in and approach for using SAS 70 examination reports**
  - off    : Issues in and approach for using SEC 70 examination reports · Issues in and approach for using CA 70 examination reports · Issues in and approach for using CIA 70 examination reports
  - spacy  : Issues in and approach for using COSO 70 examination reports · Issues in and approach for using SEC 70 examination reports · Issues in and approach for using CIA 70 examination reports
  - ollama : Issues in and approach for using SEC 70 examination reports · Issues in and approach for using ISACA 70 examination reports · Issues in and approach for using CISSP 70 examination reports
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.116 [statement_true] Which of these statements is true?
  - bonne réponse : **This tradeoff often results in the SAS 70 report date preceding the balance sheet date of the user organization.**
  - off    : This tradeoff often results in the CA 70 report date preceding the balance sheet · This tradeoff often results in the CIA 70 report date preceding the balance shee · This tradeoff often results in the IV 70 report date preceding the balance sheet
  - spacy  : This tradeoff often results in the CIA 70 report date preceding the balance shee · This tradeoff often results in the SEC 70 report date preceding the balance shee · This tradeoff often results in the COSO 70 report date preceding the balance she
  - ollama : This tradeoff often results in the CISSP 70 report date preceding the balance sh · This tradeoff often results in the ISACA 70 report date preceding the balance sh · This tradeoff often results in the SEC 70 report date preceding the balance shee
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.22 [cloze_term] Fill in the blank (“Setting the Ground Rules”): “Specifically, the SEC referred to _____.1”
  - bonne réponse : **COSO**
  - off    : CA · IV · COBIT
  - spacy  : SAS · FEI · ACA
  - ollama : COBIT · FEI · CA
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.86 [statement_true] Which statement is correct?
  - bonne réponse : **This functionality is commonly found in integrated ERP environments, such as SAP, PeopleSoft, Oracle, JD Edwards and oth**
  - off    : This functionality is commonly found in integrated CA environments, such as SAP, · This functionality is commonly found in integrated IV environments, such as SAP, · This functionality is commonly found in integrated SEC environments, such as SAP
  - spacy  : This functionality is commonly found in integrated COBIT environments, such as S · This functionality is commonly found in integrated ISO environments, such as SAP · This functionality is commonly found in integrated ITIL environments, such as SA
  - ollama : This functionality is commonly found in integrated RSM environments, such as SAP · This functionality is commonly found in integrated IV environments, such as SAP, · This functionality is commonly found in integrated LLP environments, such as SAP
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.32 [association_category] In “2.Assess IT Risk”, which term is associated with “Nature of technology”?
  - bonne réponse : **complex or simple**
  - off    : existence variance reports · experienced or inexperienced · centralized or decentralized
  - spacy  : existence variance reports · experienced or inexperienced · centralized or decentralized
  - ollama : following the description · experienced or inexperienced · centralized or decentralized
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.32 [association_category] In “2.Assess IT Risk”, which term is associated with “Nature of people”?
  - bonne réponse : **experienced or inexperienced**
  - off    : service auditor issue · complex or simple · centralized or decentralized
  - spacy  : identify which controls · complex or simple · centralized or decentralized
  - ollama : monitoring and reporting · complex or simple · centralized or decentralized
**IT_Control_Objectives_for_Sarbanes-Oxley_2nd_research.pdf** p.32 [association_category] In “2.Assess IT Risk”, which category does “Nature of processes” belong to?
  - bonne réponse : **centralized or decentralized**
  - off    : experienced or inexperienced · manual processes · complex or simple
  - spacy  : experienced or inexperienced · manual processes · complex or simple
  - ollama : experienced or inexperienced · controls at service organizations · complex or simple
**LectureSentimentAnalysis_HybridMethods.pdf** p.15 [definition_term] Which term matches this description: “words that are interchangeable in some context without changing the truth value of the proposition”?
  - bonne réponse : **Synonyms**
  - off    : Judgment · POS · PRO
  - spacy  : Judgment · Application context · love
  - ollama : Judgment · WordNet · CLAUSE
**LectureSentimentAnalysis_HybridMethods.pdf** p.29 [definition_term] What is the name for: “education (if rapport between interlocutors is low, tutees attempted and solved more problems when their tutors hedged instructions)”?
  - bonne réponse : **Application context**
  - off    : Synonyms · Manage the « Irrealis blocking · Markov assumption
  - spacy  : Judgment · Syntactic categories (parts of speech) · Markov assumption
  - ollama : Synonyms · Syntactic categories (parts of speech) · Markov assumption
**LectureSentimentAnalysis_HybridMethods.pdf** p.32 [cloze_term] Fill in the blank: ““_____” is a transitive verb and the target (Iphone) is its object”
  - bonne réponse : **love**
  - off    : WordNet · Synonyms · Training
  - spacy  : Training · Judgment · Synonyms
  - ollama : Synonyms · Judgment · SentiWordNet
**LectureSentimentAnalysis_HybridMethods.pdf** p.40 [definition_term] Which term matches this description: “first-order markov chain (the probability of a particular state depends only on the previous state)”?
  - bonne réponse : **Markov assumption**
  - off    : Manage the « Irrealis blocking · Application context · Syntactic categories (parts of speech)
  - spacy  : Syntactic categories (parts of speech) · Application context · Judgment
  - ollama : Judgment · Application context · Manage the « Irrealis blocking
**LectureSentimentAnalysis_HybridMethods.pdf** p.52 [definition_term] Which term matches this description: “social or ethical appraisal of other’s behavior”?
  - bonne réponse : **Judgment**
  - off    : WordNet · APPR · Synonyms
  - spacy  : Markov assumption · Synonyms · Application context
  - ollama : CLAUSE · APPR · Synonyms
**LectureSentimentAnalysis_HybridMethods.pdf** p.49 [cloze_term] Fill in the blank: “« The senators supporting the leader failed to praise his hopeless _____ prevention program »”
  - bonne réponse : **HIV**
  - off    : APPR · POS · PRO
  - spacy  : PRO · ML · NEG
  - ollama : NN · ABSA · PRO
**LectureSentimentAnalysis_Intro.pdf** p.8 [definition_term] Which term is defined as: “Art lover robot at Quai Branly discuss the criteria for aesthetic months in space to keep an astronaut company appreciation with visitors”?
  - bonne réponse : **Berenson**
  - off    : Mood · Agents · Emotion
  - spacy  : Mood · Emotion · Attitudes
  - ollama : Emotion · Agents · Mood
**LectureSentimentAnalysis_Intro.pdf** p.17 [definition_term] Which term matches this description: “affective stance toward another person in a specific interaction”?
  - bonne réponse : **Interpersonal stances**
  - off    : Attitudes · Personality traits · Emotion
  - spacy  : Attitudes · Personality traits · Emotion
  - ollama : Agents · Personality traits · Berenson
**LectureSentimentAnalysis_Intro.pdf** p.17 [definition_term] What is the name for: “enduring, affectively colored beliefs, dispositions towards objects or persons”?
  - bonne réponse : **Attitudes**
  - off    : Interpersonal stances · Emotion · Mood
  - spacy  : Interpersonal stances · Emotion · Personality traits
  - ollama : Interpersonal stances · Mood · Emotion
**LectureSentimentAnalysis_Intro.pdf** p.17 [definition_term] Which term matches this description: “stable personality dispositions and typical behavior tendencies”?
  - bonne réponse : **Personality traits**
  - off    : Attitudes · Agents · Interpersonal stances
  - spacy  : Agents · Berenson · Interpersonal stances
  - ollama : Agents · Berenson · Interpersonal stances
**LectureSentimentAnalysis_Intro.pdf** p.18 [association_category] In “Various types of sentiment categories”, which term is associated with “Hate-speech”?
  - bonne réponse : **emotion**
  - off    : agents · attitude · interpersonal stance
  - spacy  : agents · attitude · interpersonal stance
  - ollama : mood · attitude · interpersonal stance
**Sequence_Modeling_Part1.pdf** p.67 [definition_term] What is the name for: “Each word is represented by a continuous feature vector of dimension d ≪∣V∣”?
  - bonne réponse : **Continuous feature vectors**
  - off    : Convolutional networks · usual evaluation measure perplexity · Input words
  - spacy  : Batch Normalization · usual evaluation measure perplexity · Input words
  - ollama : usual evaluation measure perplexity · Convolutional networks · Batch Normalization
**Sequence_Modeling_Part1.pdf** p.126 [statement_true] Which of these statements is true?
  - bonne réponse : **However, for SRL, the correct tag for a word may easily depend on a word outside of the current window**
  - off    : However, for LSTM, the correct tag for a word may easily depend on a word outsid · However, for POS, the correct tag for a word may easily depend on a word outside · However, for NLP, the correct tag for a word may easily depend on a word outside
  - spacy  : However, for LSTM, the correct tag for a word may easily depend on a word outsid · However, for GRU, the correct tag for a word may easily depend on a word outside · However, for SGD, the correct tag for a word may easily depend on a word outside
  - ollama : However, for SGD, the correct tag for a word may easily depend on a word outside · However, for LSTM, the correct tag for a word may easily depend on a word outsid · However, for NLP, the correct tag for a word may easily depend on a word outside
**Sequence_Modeling_Part1.pdf** p.147 [definition_term] Which term completes this definition: “… are processed differently depending on their position”?
  - bonne réponse : **Input words**
  - off    : Convolutional networks · Continuous feature vectors · Batch Normalization
  - spacy  : Assigning labels to words · Continuous feature vectors · Batch Normalization
  - ollama : Batch Normalization · Convolutional networks · Assigning labels to words
**Sequence_Modeling_Part1.pdf** p.31 [cloze_term] Fill in the blank (“The most used is arguably the trigram”): “Often extended to 4-gram, 5-gram _____.”
  - bonne réponse : **LMs**
  - off    : NLP · LSTM · POS
  - spacy  : NLP · CNN · POS
  - ollama : NLP · MLE · SRL
**Sequence_Modeling_Part1.pdf** p.178 [cloze_term] Fill in the blank (“RNN-LMs: Assessment”): “CNNs are very fast, but not adapted to _____:”
  - bonne réponse : **LMs**
  - off    : LSTM · GRU · W2V
  - spacy  : CS224N · NLP · POS
  - ollama : MLE · NLP · SRL
**SonarQube.pdf** p.1 [cloze_term] Complétez (« Tests Dynamiques vs Tests Statiques ») : « Analyser le code _____ sans le lancer »
  - bonne réponse : **SOURCE**
  - off    : BON · SMELL · JAMAIS
  - spacy  : SQL · API · SMELL
  - ollama : MIEUX · SMELL · BON
**SonarQube.pdf** p.5 [definition_term] Comment appelle-t-on : « Code à vérifier manuellement » ?
  - bonne réponse : **Security Hotspots**
  - off    : SMELL · API · SOURCE
  - spacy  : API · Word · SMELL
  - ollama : SMELL · API · SOURCE
**Three-Lines-Model-Updated-French.pdf** p.5 [cloze_term] Complétez : « Pour autant, la gestion des risques demeure l’apanage des rôles de première ligne et s’inscrit dans le périmètre d’action du _____. »
  - bonne réponse : **management**
  - off    : gouvernance · TROIS · ERM
  - spacy  : gouvernance · L’audit interne · RH
  - ollama : gouvernance · CEO · TROIS
**Three-Lines-Model-Updated-French.pdf** p.7 [cloze_term] Complétez : « Instaure les structures et les processus de _____, y compris les comités auxiliaires si nécessaire. »
  - bonne réponse : **gouvernance**
  - off    : management · Structure, rôles · ERM
  - spacy  : management · Structure, rôles · L’audit interne
  - ollama : management · Structure, rôles · TROIS
**Three-Lines-Model-Updated-French.pdf** p.7 [cloze_term] Complétez : « Délègue des responsabilités et alloue des ressources au _____ pour lui permettre de réaliser les objectifs de l’organisation. »
  - bonne réponse : **management**
  - off    : gouvernance · L’audit interne · ERM
  - spacy  : gouvernance · L’audit interne · ERM
  - ollama : gouvernance · CEO · ERM
**Three-Lines-Model-Updated-French.pdf** p.11 [cloze_term] Complétez : « À mesure que les organisations gagnent en taille et en complexité, le _____ a tendance à se structurer autour de rattachements fonctionnels et hiérarchiques et à se s
  - bonne réponse : **management**
  - off    : ERM · L’audit interne · gouvernance
  - spacy  : L’audit interne · Structure, rôles · gouvernance
  - ollama : CEO · ERM · gouvernance
**Three-Lines-Model-Updated-French.pdf** p.11 [cloze_term] Complétez : « Même dans ce cas de figure, les membres du _____ investis de rôles de première ligne demeurent responsables de la gestion des risques. »
  - bonne réponse : **management**
  - off    : gouvernance · Principe no 3 · ERM
  - spacy  : gouvernance · Structure, rôles · L’audit interne
  - ollama : gouvernance · TROIS · CEO
**Three-Lines-Model-Updated-French.pdf** p.11 [cloze_term] Complétez (« Structure, rôles et responsabilités ») : « L’indépendance vis-à-vis du _____ est l’une des spécificités de la troisième ligne. »
  - bonne réponse : **management**
  - off    : gouvernance · TROIS · Principe no 5
  - spacy  : gouvernance · L’audit interne · TROIS
  - ollama : gouvernance · TROIS · IIA
**Three-Lines-Model-Updated-French.pdf** p.13 [cloze_term] Complétez : « Fondé en 1941, l’_____ compte actuellement quelque 200 000 membres dans plus de 170 pays et territoires. »
  - bonne réponse : **IIA**
  - off    : CEO · TROIS · ERM
  - spacy  : CEO · RH · ERM
  - ollama : TROIS · ERM · MODELE
**Three-Lines-Model-Updated-French.pdf** p.13 [cloze_term] Complétez (« 10 ») : « Avertissement L’_____ publie ce document à titre informatif et pédagogique. »
  - bonne réponse : **IIA**
  - off    : TROIS · ERM · MODELE
  - spacy  : RH · CEO · ERM
  - ollama : MODELE · TROIS · ROLES
**Three-Lines-Model-Updated-French.pdf** p.13 [cloze_term] Complétez : « L’_____ recommande de consulter systématiquement des experts indépendants sur les points concernant les situations spécifiques. »
  - bonne réponse : **IIA**
  - off    : TROIS · RH · ERM
  - spacy  : RH · CEO · ERM
  - ollama : TROIS · ERM · MODELE
**Three-Lines-Model-Updated-French.pdf** p.13 [cloze_term] Complétez : « L’_____ décline toute responsabilité pour les cas où quiconque s’appuierait exclusivement sur cette publication. »
  - bonne réponse : **IIA**
  - off    : MODELE · ERM · TROIS
  - spacy  : CEO · ERM · MODELE
  - ollama : MODELE · TROIS · ERM
**chap4_MapReduce.pdf** p.6 [definition_term] Quel terme correspond à cette description : « Rangement des piles par ordre au niveau de chaque Reducer » ?
  - bonne réponse : **Tri**
  - off    : MapReduce · Mélange · Application Master
  - spacy  : MapReduce · Mélange · Application Master
  - ollama : MapReduce · Mélange · Task (Container)
**chap4_MapReduce.pdf** p.11 [cloze_term] Complétez : « JobTracker est intégré à _____ et ne supporte que les applications utilisant le framework de programmation MapReduce »
  - bonne réponse : **MapReduce**
  - off    : Tri · NodeManager · ResourceManager
  - spacy  : Tri · NodeManager · ResourceManager
  - ollama : NodeManager · Mélange · ResourceManager
**chapitre4.pdf** p.1 [definition_term] Quel terme correspond à cette description : « Messages courts, faciles à traiter par le navigateur et le serveur. » ?
  - bonne réponse : **Léger et simple**
  - off    : Charge utile (Payload) · Sans état · Gestion des clés
  - spacy  : Gestion des clés · Sans état · Mise en cache
  - ollama : Mise en cache · Charge utile (Payload) · Ressource spécifique
**chapitre4.pdf** p.1 [definition_term] Quel terme désigne : « Aucune information de session stockée côté serveur, réduisant la consommation de mémoire. » ?
  - bonne réponse : **Stateless**
  - off    : Sécurisé · Représentation · Ressource
  - spacy  : Ressource · Représentation · Sécurisé
  - ollama : Sans état · Représentation · Sécurisé
**chapitre4.pdf** p.1 [definition_term] Quel terme désigne : « Améliore la performance et la montée en charge. » ?
  - bonne réponse : **Mise en cache**
  - off    : Gestion des clés · Léger et simple · Charge utile (Payload)
  - spacy  : Charge utile (Payload) · Léger et simple · Gestion des clés
  - ollama : Léger et simple · Ressource spécifique · Charge utile (Payload)
**chapitre4.pdf** p.1 [definition_term] Quel terme complète cette définition : « … est un style architectural pour les services Web qui définit un ensemble de contraintes pour l'échange de données et l'invocation de serv
  - bonne réponse : **REST**
  - off    : PUT · POST · GET
  - spacy  : POST · PUT · GET
  - ollama : GET · DELETE · POST
**chapitre4.pdf** p.3 [definition_term] Quel terme correspond à cette description : « L'URI est une chaîne de caractères utilisée pour identifier une ressource sur le web de manière unique. » ?
  - bonne réponse : **URI (Uniform Resource Identifier)**
  - off    : Mise en cache · Gestion des clés · Ressource spécifique
  - spacy  : Léger et simple · Charge utile (Payload) · Ressource spécifique
  - ollama : Léger et simple · Mise en cache · Ressource spécifique
**chapitre4.pdf** p.5 [cloze_term] Complétez : « Ces annotations sont utilisées pour associer des méthodes Java à des méthodes _____ spécifiques. »
  - bonne réponse : **HTTP**
  - off    : PUT · JAX · POST
  - spacy  : POST · HTML · URI
  - ollama : API · POST · HTML
**chapitre4.pdf** p.7 [definition_term] Quel terme désigne : « @Path est utilisée pour définir le chemin d'accès relatif de la ressource. » ?
  - bonne réponse : **Annotation**
  - off    : Auto-descriptif · Sécurisé · Paramètre
  - spacy  : Complexité · Représentation · Paramètre
  - ollama : Représentation · Auto-descriptif · Paramètre
**chapitre4.pdf** p.8 [cloze_term] Complétez : « L'annotation @_____ est utilisée pour indiquer qu'une méthode doit répondre aux requêtes HTTP GET. »
  - bonne réponse : **GET**
  - off    : MIME · POST · PUT
  - spacy  : DELETE · POST · PUT
  - ollama : RES · POST · PUT
**chapitre4.pdf** p.8 [cloze_term] Complétez (« Les Annotations : @GET, @POST, @PUT,@DELETE ») : « Les requêtes _____ sont généralement utilisées pour récupérer des données du serveur. »
  - bonne réponse : **GET**
  - off    : POST · PUT · JWT
  - spacy  : PUT · POST · REST
  - ollama : PUT · RES · POST
**chapitre4.pdf** p.8 [cloze_term] Complétez : « L'annotation @_____ est utilisée pour indiquer qu'une méthode doit répondre aux requêtes HTTP POST. »
  - bonne réponse : **POST**
  - off    : PUT · Description · MIME
  - spacy  : DELETE · GET · PUT
  - ollama : PUT · MIME · RES
**chapitre4.pdf** p.8 [cloze_term] Complétez : « Les requêtes _____ sont généralement utilisées pour envoyer des données au serveur pour créer une nouvelle ressource. »
  - bonne réponse : **POST**
  - off    : URI · PUT · RES
  - spacy  : PUT · DELETE · HTTP
  - ollama : HTTP · RES · PUT
**chapitre4.pdf** p.8 [cloze_term] Complétez : « L'annotation @_____ est utilisée pour indiquer qu'une méthode doit répondre aux requêtes HTTP PUT. »
  - bonne réponse : **PUT**
  - off    : MIME · Description · POST
  - spacy  : REST · GET · POST
  - ollama : GET · RES · POST
**chapitre4.pdf** p.8 [cloze_term] Complétez : « Les requêtes _____ sont généralement utilisées pour mettre à jour une ressource existante sur le serveur. »
  - bonne réponse : **PUT**
  - off    : JWT · RES · URI
  - spacy  : POST · REST · GET
  - ollama : GET · RES · POST
**chapitre4.pdf** p.9 [cloze_term] Complétez (« Paramètres des requêtes ») : « Utilisé pour extraire des valeurs à partir de l'_____ du chemin. »
  - bonne réponse : **URI**
  - off    : HTTP · POST · RS
  - spacy  : RS · POST · HTTP
  - ollama : HTTP · RES · RS
**chapitre4.pdf** p.10 [cloze_term] Complétez (« Paramètres des requêtes ») : « Utilisé pour extraire des valeurs des données de formulaire envoyées par méthode _____. »
  - bonne réponse : **POST**
  - off    : URI · RS · HTTP
  - spacy  : RS · HTTP · DELETE
  - ollama : PUT · HTTP · RS
**chapitre4.pdf** p.11 [definition_term] Comment appelle-t-on : « Signé numériquement pour garantir son authenticité. » ?
  - bonne réponse : **Sécurisé**
  - off    : Annotation · Ressource · Paramètre
  - spacy  : Paramètre · Standardisé · Ressource
  - ollama : Paramètre · Taille · Ressource
**chapitre4.pdf** p.11 [definition_term] Quel terme correspond à cette description : « Compatible avec divers langages et plateformes. » ?
  - bonne réponse : **Standardisé**
  - off    : Ressource · Sécurisé · Représentation
  - spacy  : Taille · Paramètre · Sécurisé
  - ollama : Complexité · Paramètre · Représentation
**chapitre4.pdf** p.11 [definition_term] Quel terme désigne : « Implémentation plus technique. » ?
  - bonne réponse : **Complexité**
  - off    : Représentation · Auto-descriptif · Annotation
  - spacy  : Annotation · Représentation · Taille
  - ollama : Paramètre · Standardisé · Représentation
**chapitre4.pdf** p.11 [definition_term] Comment appelle-t-on : « Peut être volumineux et impacter les performances. » ?
  - bonne réponse : **Taille**
  - off    : Standardisé · Ressource · Annotation
  - spacy  : Standardisé · Représentation · Complexité
  - ollama : Standardisé · Paramètre · Sécurisé
**chapitre4.pdf** p.12 [definition_term] Quel terme correspond à cette description : « (C'est la deuxième partie du jeton) » ?
  - bonne réponse : **Charge utile (Payload)**
  - off    : Léger et simple · Gestion des clés · Mise en cache
  - spacy  : Ressource spécifique · Léger et simple · Mise en cache
  - ollama : Léger et simple · Ressource spécifique · Mise en cache
**chapitre4.pdf** p.9 [cloze_term] Complétez (« Paramètres des requêtes ») : « Utilisé pour extraire des valeurs à partir des en-têtes _____. »
  - bonne réponse : **HTTP**
  - off    : URI · RS · POST
  - spacy  : POST · URI · RS
  - ollama : POST · HTML · RS
**chapitre4.pdf** p.9 [cloze_term] Complétez (« Paramètres des requêtes ») : « Utilisé pour extraire des paramètres de requête de l'_____. »
  - bonne réponse : **URI**
  - off    : HTTP · RES · RS
  - spacy  : RS · POST · HTTP
  - ollama : RS · HTTP · RES
**chapitre4.pdf** p.7 [statement_true] À propos de « L' annotation @PATH », laquelle de ces affirmations est exacte ?
  - bonne réponse : **Path et des autres annotations JAX-RS présentes dans cette classe.**
  - off    : Path et des autres annotations HTML-RS présentes dans cette classe. · Path et des autres annotations API-RS présentes dans cette classe. · Path et des autres annotations RES-RS présentes dans cette classe.
  - spacy  : Path et des autres annotations API-RS présentes dans cette classe. · Path et des autres annotations HTML-RS présentes dans cette classe. · Path et des autres annotations RES-RS présentes dans cette classe.
  - ollama : Path et des autres annotations JWT-RS présentes dans cette classe. · Path et des autres annotations DELETE-RS présentes dans cette classe. · Path et des autres annotations RES-RS présentes dans cette classe.
**chapitre4.pdf** p.9 [cloze_term] Complétez (« Paramètres des requêtes ») : « Utilisé pour extraire des valeurs à partir des cookies _____. »
  - bonne réponse : **HTTP**
  - off    : RS · URI · POST
  - spacy  : URI · RS · POST
  - ollama : HTML · RS · URI
**chapitre4.pdf** p.4 [cloze_term] Complétez (« L'approche de développement d’un Service Web… ») : « Spécifier les codes de statut _____ pour les réponses. »
  - bonne réponse : **HTTP**
  - off    : POST · PUT · RES
  - spacy  : DELETE · URI · HTML
  - ollama : POST · HTML · API
**chapitre4.pdf** p.10 [cloze_term] Complétez (« Paramètres des requêtes ») : « Utilisé pour extraire des paramètres de matrice de l'_____. »
  - bonne réponse : **URI**
  - off    : RES · RS · HTTP
  - spacy  : POST · HTTP · RS
  - ollama : HTTP · RES · RS
**chapitre4.pdf** p.1 [statement_true] Quelle affirmation est vraie ?
  - bonne réponse : **Cette figure représente une architecture REST (Representational State Transfer) simplifiée, mettant en évidence les prin**
  - off    : Cette figure représente une architecture JAX (Representational State Transfer) s · Cette figure représente une architecture HTML (Representational State Transfer)  · Cette figure représente une architecture RS (Representational State Transfer) si
  - spacy  : Cette figure représente une architecture GET (Representational State Transfer) s · Cette figure représente une architecture PUT (Representational State Transfer) s · Cette figure représente une architecture URI (Representational State Transfer) s
  - ollama : Cette figure représente une architecture DELETE (Representational State Transfer · Cette figure représente une architecture URI (Representational State Transfer) s · Cette figure représente une architecture HTML (Representational State Transfer) 
**chapitre4.pdf** p.4 [cloze_term] Complétez (« L'approche de développement d’un Service Web… ») : « Définir les _____ pour les ressources. »
  - bonne réponse : **URI**
  - off    : HTTP · RES · PUT
  - spacy  : RES · HTTP · RS
  - ollama : HTTP · RES · RS
**chapitre4.pdf** p.10 [statement_true] Laquelle de ces affirmations est exacte ?
  - bonne réponse : **Ces annotations facilitent l'extraction des différentes parties des requêtes HTTP dans vos services RESTful, rendant le **
  - off    : Ces annotations facilitent l'extraction des différentes parties des requêtes RES · Ces annotations facilitent l'extraction des différentes parties des requêtes RS  · Ces annotations facilitent l'extraction des différentes parties des requêtes JAX
  - spacy  : Ces annotations facilitent l'extraction des différentes parties des requêtes URI · Ces annotations facilitent l'extraction des différentes parties des requêtes HTM · Ces annotations facilitent l'extraction des différentes parties des requêtes API
  - ollama : Ces annotations facilitent l'extraction des différentes parties des requêtes API · Ces annotations facilitent l'extraction des différentes parties des requêtes RES · Ces annotations facilitent l'extraction des différentes parties des requêtes HTM