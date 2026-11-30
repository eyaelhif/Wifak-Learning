# Reformulation Ollama — mesure ref0

Modèle `llama3.2:latest` · Ollama : {'disponible': True, 'modeles': {'all-minilm:latest': '1b226e2802db', 'nomic-embed-text:latest': '0a109f422b47', 'paraphrase-multilingual:latest': 'ba13c2e06707', 'llama3.2:latest': 'a80c4f17acd5'}} · délai 45 s · température 0 · 480.8 s au total.

118 questions choisies, 38 concernées (gabarits definition_meaning, evaluation_, statement_true, association_).

| Statut | Questions |
|---|---|
| acceptee | 8 |
| non_concernee | 80 |
| refusee_rewrite_ok | 30 |

| Gabarit | acceptee | non_concernee | refusee_rewrite_ok |
|---|---|---|---|
| association_category | 0 | 0 | 6 |
| cloze_number | 0 | 5 | 0 |
| cloze_term | 0 | 16 | 0 |
| definition_meaning | 2 | 0 | 14 |
| definition_term | 0 | 52 | 0 |
| evaluation_advantage | 1 | 0 | 3 |
| evaluation_disadvantage | 2 | 0 | 1 |
| evaluation_not_advantage | 3 | 0 | 0 |
| evaluation_not_disadvantage | 0 | 0 | 2 |
| order_steps | 0 | 4 | 0 |
| statement_true | 0 | 0 | 4 |
| true_false | 0 | 3 | 0 |

Reproductibilité : 37 textes proposés identiques sur 38 entre deux passages.

## Exemples (original → proposé)

| cours | statut | original | proposé |
|---|---|---|---|
| AI_Regulation_Standards_a | refusee_rewrite_ok | Which of these is a benefit? | What is the advantage of "being able to learn from one's mistakes"? |
| BackToDeepLearning.pdf | refusee_rewrite_ok | What is the role of “Pooling layer”? | What is the function of a "Pooling layer" in a neural network? |
| BackToDeepLearning.pdf | refusee_rewrite_ok | What does “Social cues” mean? | What are the subtle signals we give off to others, often unintentionally, that convey our emotions, intentions, and soci |
| Chap1_Introduction_Big_Da | refusee_rewrite_ok | Que désigne « Marketing » ? | Le marketing est la stratégie et les tactiques utilisées pour promouvoir et vendre un produit ou un service. |
| Chap1_Introduction_Big_Da | refusee_rewrite_ok | À propos de « Big Data et crime », laquelle de ces affirmations est exacte ? | Quelle est la relation entre l'analyse des données massives et les enquêtes criminelles ? |
| Chap1_Introduction_Big_Da | refusee_rewrite_ok | À quoi sert « Institut national de santé » ? | Quel est l'objectif principal de l'Institut national de santé ? |
| Chap1_Introduction_Big_Da | refusee_rewrite_ok | Quelle est la définition de « L’Open Data Santé » ? | Qu'est-ce que l'Open Data Santé ? |
| Chap2_Hadoop.pdf | acceptee | Quelle est la définition de « HBase » ? | Qu'est-ce que HBase ? |
| chap4_MapReduce.pdf | refusee_rewrite_ok | Quelle est la définition de « Mélange » ? | Qu'est-ce qu'un mélange ? |
| chapitre4.pdf | refusee_rewrite_ok | Qu'est-ce que « Auto-descriptif » ? | Qu'est-ce qu'un terme qui désigne un texte ou un ouvrage qui décrit lui-même ? |
| chapitre4.pdf | refusee_rewrite_ok | Quel est le rôle de « PUT » ? | Qu'est-ce que « PUT » dans le contexte de l'architecture de logiciels ? |
| Chapitre 2 - CI-Jenkins.p | refusee_rewrite_ok | À propos de « Configuration d’un projet - Freestyle », laquelle de ces affirmations est exacte ? | Quelle est la définition de "freestyle" dans le contexte de la configuration d'un projet ? |
| Chapitre 2 - CI-Jenkins.p | acceptee | À quoi sert « Actions pré-build » ? | Qu'est-ce que les « Actions pré-build » ? |
| Chapitre 3.pdf | acceptee | Quel est un inconvénient de Modèle de cycle ? | Quel est un inconvénient du modèle de cycle ? |
| Chapitre 3.pdf | acceptee | Lequel de ces éléments n'est PAS un avantage de Modèle de cycle ? | Quel est l'élément qui n'est pas un avantage du Modèle de cycle ? |
| Chapitre 3.pdf | acceptee | Parmi ces propositions, laquelle est un atout de Modèle de cycle ? | Quelle est la caractéristique positive du modèle de cycle ? |
| Chapitre 3.pdf | acceptee | Parmi ces propositions, laquelle est une limite de Modèle de cycle ? | Quelle est la limite de Modèle de cycle ? |
| Chapitre 4  Architecture  | acceptee | Lequel de ces éléments n'est PAS un avantage ? | Quel est l'élément qui n'est pas un avantage ? |
| Chapitre 4  Architecture  | refusee_rewrite_ok | Quel est un inconvénient ? | Qu'est-ce qui peut être considéré comme un inconvénient ? |
| Chapitre 4  Architecture  | refusee_rewrite_ok | Lequel de ces éléments n'est PAS un inconvénient de MVC ? | Quel est l'inconvénient de l'architecture MVC ? |
| Chapitre 4  Architecture  | refusee_rewrite_ok | Parmi ces propositions, laquelle est un atout de MVC ? | Quelle est la propriété de la modèle-vue-contrôleur (MVC) qui facilite la gestion des données ? |
| Clustering.pdf | refusee_rewrite_ok | What is “Classification”? | What is the process of grouping things into categories based on common characteristics or features? |
| DeepLearning_WordEmbeddin | refusee_rewrite_ok | Which definition matches “CBOW Model”? | What is the meaning of the term "CBOW Model" in the context of natural language processing? |
| DevOps 3 - Livraison cont | acceptee | Lequel de ces éléments n'est PAS un avantage de VMs ? | Quels sont les avantages des machines virtuelles ? |
| DevOps 3 - Livraison cont | refusee_rewrite_ok | Qu'est-ce que « conteneurisation » ? | Qu'est-ce qu'une conteneurisation, qui consiste à stocker des marchandises dans des conteneurs spéciaux pour les transpo |
| DevOps 3 - Livraison cont | refusee_rewrite_ok | Quel est le rôle de « Isolation au niveau des conteneurs » ? | Quel est le rôle de l'isolation au niveau des conteneurs dans la prévention des épidémies ? |
| DevOps 3 - Livraison cont | refusee_rewrite_ok | À propos de « Docker - Avantages », laquelle de ces affirmations est exacte ? | Quels sont les principaux avantages de l'utilisation de Docker ? |
| DevOps 3 - Livraison cont | refusee_rewrite_ok | Quelle affirmation est vraie ? | Quelle est l'affirmation qui est vraie selon les informations disponibles ? |
| Evaluation.pdf | refusee_rewrite_ok | What is “F-score”? | What does the term "F-score" refer to in a mathematical or technical context? |
| IT_Control_Objectives_for | refusee_rewrite_ok | In “2.Assess IT Risk”, which term is associated with “Nature of technology”? | What concept is linked to the "Nature of technology" in the IT risk assessment process? |
| LectureSentimentAnalysis_ | refusee_rewrite_ok | What does “Emotion” mean? | What is the meaning of "emotion"? |
| LectureSentimentAnalysis_ | refusee_rewrite_ok | In “Various types of sentiment categories”, which category does “Condescension” belong to? | What type of sentiment is often characterized by a patronizing tone, implying the speaker is superior to the listener? |
| LectureSentimentAnalysis_ | refusee_rewrite_ok | In “Various types of sentiment categories”, which category does “Likes and dislikes” belong to? | What type of sentiment is expressed in the phrase "Likes and dislikes"? |
| LectureSentimentAnalysis_ | refusee_rewrite_ok | Which of these is NOT a drawback of ML? | What is NOT a common criticism of Machine Learning? |
| LectureSentimentAnalysis_ | refusee_rewrite_ok | What is an advantage of ML? | Machine learning can automatically improve its performance on a task over time, without needing to be explicitly program |
| SonarQube.pdf | refusee_rewrite_ok | Dans « Tests Dynamiques vs Tests Statiques », quel terme est associé à « BON CODE » ? | Quel terme est associé à « BON CODE » dans le contexte des tests dynamiques vs tests statiques ? |
| SonarQube.pdf | refusee_rewrite_ok | Dans « Tests Dynamiques vs Tests Statiques », à quelle catégorie appartient « Tests Dynamiques » ? | Quelle catégorie appartient les tests dynamiques ? |
| SonarQube.pdf | refusee_rewrite_ok | Dans « Tests Dynamiques vs Tests Statiques », quel terme est associé à « Tests Statiques » ? | Quel terme est associé aux tests statiques dans le contexte des tests dynamiques et des tests statiques ? |
