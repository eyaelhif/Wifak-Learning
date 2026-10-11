# Qualité des quiz générés — évaluation humaine en aveugle

90 questions évaluées (les 8 questions que voit un étudiant, pour chaque cours). Acceptable = réponse correcte + question claire + utile (oui ou moyen). IC 95 % : intervalle de Wilson.

## Résultat global

| | n | acceptables [IC 95 %] | correctes | ambiguës | claires | utiles | mauvaises réponses plausibles |
|---|---|---|---|---|---|---|---|
| **tous les cours** | 90 | 73 % [63 – 81] | 90 % | 2 % | 78 % | 70 % | 0.7 / 3 |
| cours NOUVEAUX (mesure honnête) | 27 | 63 % [44 – 78] | 81 % | 7 % | 74 % | 59 % | 0.9 / 3 |
| cours vus pendant la mise au point | 63 | 78 % [66 – 86] | 94 % | 0 % | 79 % | 75 % | 0.6 / 3 |

## Par gabarit de question

| gabarit | n | acceptables [IC 95 %] | correctes | ambiguës | claires | utiles | mauvaises réponses plausibles |
|---|---|---|---|---|---|---|---|
| definition_term | 32 | 88 % [72 – 95] | 97 % | 0 % | 88 % | 78 % | 0.5 / 3 |
| definition_meaning | 21 | 86 % [65 – 95] | 95 % | 0 % | 95 % | 86 % | 0.3 / 3 |
| cloze_term | 13 | 62 % [36 – 82] | 77 % | 15 % | 69 % | 62 % | 0.7 / 3 |
| cloze_number | 9 | 22 % [6 – 55] | 78 % | 0 % | 22 % | 22 % | 1.8 / 3 |
| statement_true | 7 | 57 % [25 – 84] | 71 % | 0 % | 57 % | 57 % | 1.6 / 3 |
| association_category | 3 | 67 % [21 – 94] | 100 % | 0 % | 100 % | 67 % | 1.3 / 3 |
| association_examples | 2 | 50 % [9 – 91] | 100 % | 0 % | 50 % | 50 % | 1.5 / 3 |
| evaluation_disadvantage | 2 | 100 % [34 – 100] | 100 % | 0 % | 100 % | 100 % | 0.0 / 3 |
| evaluation_advantage | 1 | 100 % [21 – 100] | 100 % | 0 % | 100 % | 100 % | 0.0 / 3 |

## Par cours

| cours | n | acceptables [IC 95 %] | correctes | ambiguës | claires | utiles | mauvaises réponses plausibles |
|---|---|---|---|---|---|---|---|
| BackToDeepLearning.pdf | 8 | 88 % [53 – 98] | 100 % | 0 % | 88 % | 75 % | 0.8 / 3 |
| Chap1_Introduction_Big_Data.pdf | 8 | 62 % [31 – 86] | 88 % | 0 % | 75 % | 62 % | 0.8 / 3 |
| Chap2_Hadoop.pdf | 8 | 75 % [41 – 93] | 88 % | 12 % | 75 % | 75 % | 0.6 / 3 |
| Chapitre 2 - CI-Jenkins.pdf | 8 | 75 % [41 – 93] | 75 % | 0 % | 75 % | 75 % | 0.8 / 3 |
| Clustering.pdf | 5 | 100 % [57 – 100] | 100 % | 0 % | 100 % | 100 % | 0.0 / 3 |
| DeepLearningIntro.pdf | 3 | 67 % [21 – 94] | 67 % | 0 % | 67 % | 33 % | 1.3 / 3 |
| DeepLearning_WordEmbeddings.pdf | 6 | 83 % [44 – 97] | 83 % | 0 % | 83 % | 83 % | 0.5 / 3 |
| DevOps 3 - Livraison continue_Docker.pdf | 8 | 100 % [68 – 100] | 100 % | 0 % | 100 % | 100 % | 0.0 / 3 |
| Evaluation.pdf | 5 | 100 % [57 – 100] | 100 % | 0 % | 100 % | 100 % | 0.0 / 3 |
| LectureSentimentAnalysis_HybridMethods.pdf | 6 | 67 % [30 – 90] | 100 % | 0 % | 67 % | 67 % | 1.2 / 3 |
| LectureSentimentAnalysis_Intro.pdf | 8 | 75 % [41 – 93] | 100 % | 0 % | 88 % | 75 % | 0.8 / 3 |
| SentimentAnalysis_Data.pdf | 1 | 0 % [0 – 79] | 0 % | 0 % | 0 % | 0 % | 3.0 / 3 |
| Sequence_Modeling_Part1.pdf | 8 | 50 % [22 – 78] | 75 % | 12 % | 75 % | 50 % | 1.2 / 3 |
| SonarQube.pdf | 8 | 38 % [14 – 69] | 100 % | 0 % | 38 % | 25 % | 1.1 / 3 |

## Mesures automatiques (sans humain)

| cours | ensemble | phrases | questions générées | validées | dans le quiz | pages couvertes | gabarits différents |
|---|---|---|---|---|---|---|---|
| BackToDeepLearning.pdf | dev | 194 | 27 | 26 | 8 | 8 | 4 |
| Chap1_Introduction_Big_Data.pdf | nouveau | 115 | 13 | 12 | 8 | 7 | 4 |
| Chap2_Hadoop.pdf | nouveau | 56 | 22 | 16 | 8 | 6 | 3 |
| Chapitre 2 - CI-Jenkins.pdf | dev | 120 | 21 | 15 | 8 | 8 | 4 |
| Clustering.pdf | dev | 71 | 6 | 5 | 5 | 3 | 3 |
| DeepLearningIntro.pdf | nouveau | 76 | 4 | 4 | 3 | 2 | 2 |
| DeepLearning_WordEmbeddings.pdf | dev | 122 | 6 | 6 | 6 | 4 | 4 |
| DevOps 3 - Livraison continue_Docker.pdf | dev | 110 | 23 | 18 | 8 | 7 | 3 |
| Evaluation.pdf | dev | 41 | 5 | 5 | 5 | 4 | 3 |
| LectureSentimentAnalysis_HybridMethods.pdf | dev | 218 | 8 | 6 | 6 | 5 | 3 |
| LectureSentimentAnalysis_Intro.pdf | dev | 123 | 16 | 13 | 8 | 5 | 6 |
| SentimentAnalysis_Data.pdf | dev | 100 | 1 | 1 | 1 | 1 | 1 |
| Sequence_Modeling_Part1.pdf | nouveau | 447 | 19 | 14 | 8 | 8 | 3 |
| SonarQube.pdf | dev | 124 | 17 | 12 | 8 | 4 | 5 |

## Questions non acceptables (pour corriger le générateur)

| cours | gabarit | problème | question | commentaire |
|---|---|---|---|---|
| LectureSentimentAnalysis_Intro | association_examples | pas claire, pas utile | According to the course (part “Task#1: Classification of documents in sentiment categories |  |
| Sequence_Modeling_Part1.pdf | cloze_term | réponse ambiguë | Fill in the blank (course part “Subword models: Word Embeddings”):
“Goal: to be as efficie |  |
| SonarQube.pdf | cloze_number | pas claire, pas utile | Complétez (partie « Exemple réel » du cours) :
« Dans SonarQube : _____ Bugs détectés » |  |
| SonarQube.pdf | cloze_number | pas claire, pas utile | Complétez (partie « b) Trop de paramètres » du cours) :
« CODE SMELL : _____ paramètres !  |  |
| BackToDeepLearning.pdf | cloze_number | pas claire, pas utile | Fill in the blank (course part “Attention slices for explainability”):
“Data: Asynchronous |  |
| Chap1_Introduction_Big_Data.pd | definition_meaning | pas utile | D'après le cours, que désigne « Institut national de santé » ? |  |
| Sequence_Modeling_Part1.pdf | definition_meaning | réponse fausse, pas utile | According to the course, what does “Intuition” refer to? |  |
| Chapitre 2 - CI-Jenkins.pdf | definition_term | réponse fausse, pas claire, pas utile | Quel terme correspond à la description suivante ?
« permet de configurer l’…. » |  |
| LectureSentimentAnalysis_Intro | association_category | pas utile | According to the course (part “Various types of sentiment categories”), which term is asso |  |
| Sequence_Modeling_Part1.pdf | definition_meaning | pas claire, pas utile | According to the course, what does “First approach” refer to? |  |
| Chap2_Hadoop.pdf | cloze_term | réponse ambiguë, pas claire | Complétez (partie « Plan module » du cours) :
« Langages de requête Hadoop :Pig, _____ » |  |
| SonarQube.pdf | cloze_number | pas claire, pas utile | Complétez (partie « 2. Détection des Défauts Exemples réels de défauts détectés » du cours |  |
| Chapitre 2 - CI-Jenkins.pdf | statement_true | réponse fausse, pas claire, pas utile | D'après le cours (partie « Plan du cours »), laquelle de ces affirmations est exacte ? |  |
| DeepLearning_WordEmbeddings.pd | cloze_number | réponse fausse, pas claire, pas utile | Fill in the blank (course part “Distributional semantics”):
“Hypothesis : _____ words occu |  |
| SentimentAnalysis_Data.pdf | cloze_number | réponse fausse, pas claire, pas utile | Fill in the blank (course part “Examples”):
“Reddit conversations labelled in _____ emotio |  |
| Chap1_Introduction_Big_Data.pd | statement_true | réponse fausse, pas claire, pas utile | D'après le cours (partie « Plan module »), laquelle de ces affirmations est exacte ? |  |
| DeepLearningIntro.pdf | cloze_term | réponse fausse, pas claire, pas utile | Fill in the blank (course part “Train multilayer neural networks in an end-to-end fashion” |  |
| Chap2_Hadoop.pdf | definition_term | pas claire, pas utile | Quel terme correspond à la description suivante ?
« garantie d’une … maximale. » |  |
| Chap1_Introduction_Big_Data.pd | cloze_number | pas claire, pas utile | Complétez (partie « Expansion volume de données » du cours) :
« Plus de données créées dan |  |
| Sequence_Modeling_Part1.pdf | definition_term | pas claire, pas utile | Which term matches the following description?
“Topic classification, Sentiment classificat |  |
| SonarQube.pdf | cloze_term | pas claire, pas utile | Complétez la phrase du cours :
« Analogie : C'est comme un correcteur orthographique pour  |  |
| LectureSentimentAnalysis_Hybri | cloze_term | pas claire, pas utile | Fill in the blank (course part “Rules for knowledge-driven features”):
“_____ : « #PREP_DE |  |
| LectureSentimentAnalysis_Hybri | definition_term | pas claire, pas utile | Which term matches the following description?
“words that are interchangeable in some cont |  |
| SonarQube.pdf | statement_true | pas claire, pas utile | D'après le cours (partie « Tests Dynamiques vs Tests Statiques »), laquelle de ces affirma |  |