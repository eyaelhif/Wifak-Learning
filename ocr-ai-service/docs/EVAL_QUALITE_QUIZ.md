# Évaluation de la qualité pédagogique des quiz générés — état de référence (r3)

*1er novembre 2026 — aucune ligne de code du module n'a été modifiée pour cette évaluation.*

## 0. À lire d'abord : nature des preuves

| Source | Ce qu'elle mesure | Valeur de preuve |
|---|---|---|
| **Mesures automatiques** (`eval_r3_mesures_auto.json`) | faits vérifiables : texte retrouvé dans le cours, indices lexicaux, longueur des options, répétitions, phrases sans question, composantes de la difficulté | objectives, mais ne jugent pas la pédagogie |
| **Pré-annotation IA** (`eval_r3_preannotation_IA.csv`) | jugement de Claude sur les 118 questions et leurs 345 mauvaises réponses | **hypothèse**, pas une vérité terrain : un seul annotateur, qui connaît le code |
| **Évaluation humaine** (`eval_r3_tool.html`, à faire) | mêmes critères, en aveugle, sur 64 questions tirées au hasard dans chaque cours (les 118 possibles) | **référence** ; servira aussi à mesurer l'accord IA / humain (κ par critère) |

Tous les chiffres « IA » de ce rapport doivent être confirmés par l'évaluation humaine avant toute
conclusion définitive. Je ne présente aucun chiffre IA comme un résultat humain.

**Périmètre.** Les 118 questions effectivement choisies pour les 31 cours (exécution du PC
`audit_apres_C_pc2`, Ollama disponible). Ce n'est pas un échantillon : c'est toute la population des
questions servies. Les énoncés sont ceux des gabarits ; en production, la reformulation Ollama peut
changer au plus 2 mots-outils sur 4 gabarits (`definition_meaning`, `evaluation_*`, `statement_true`,
`association_*`) et ne touche ni aux options ni aux réponses.

## 1. Résumé

* **75 % des questions sont acceptables** au sens de l'évaluation humaine de septembre (réponse
  juste, question compréhensible, notion utile) — IC 95 % [67 – 82]. Mais **seulement 32 %**
  [24 – 41] le restent si l'on exige en plus au moins 2 mauvaises réponses crédibles, aucune ambiguïté
  et une réponse qui ne se devine pas sans le cours.
* **6 questions sur 118 sont fausses** (la bonne réponse indiquée ne l'est pas, ou la prémisse est fausse),
  et 13 autres ne sont qu'à moitié fidèles au cours.
* **Les mauvaises réponses sont le premier défaut** : 42 % s'éliminent sans connaître le cours
  (34 % non crédibles + 8 % de bruit) ; **60 des 115 QCM ont au plus une mauvaise réponse crédible** ;
  42 questions se devinent.
* **La cause des quiz trop courts et trop faciles est en amont** : 87 % des phrases candidates
  (1 351 sur 1 558) ne donnent **aucune** question ; pour les faits (FACT), c'est 94 %. Il ne reste que
  les lignes « Terme : définition », d'où 58 % de questions « nom ↔ définition », toutes de restitution.
* **La difficulté n'est pas celle de la question** : c'est une règle sur la phrase source
  (type + chiffres + sigles + longueur). Une définition vaut 0 point, donc EASY. Les 25 questions
  MEDIUM / HARD le sont à cause du type ou d'un chiffre, pas d'une vraie difficulté ; aucune des 3
  HARD n'est une bonne question.

## 2. Scores par critère (pré-annotation IA, 118 questions)

Échelle : 2 = oui, 1 = moyen, 0 = non.

| Critère | Moyenne / 2 | oui | moyen | non |
|---|---|---|---|---|
| Pertinence pédagogique | 1,28 | 56 | 39 | 23 |
| Naturel | 1,41 | 60 | 46 | 12 |
| Clarté | 1,45 | 68 | 35 | 15 |
| Fidélité au cours | 1,79 | 99 | 13 | 6 |

| Mauvaises réponses (345) | Part |
|---|---|
| crédibles | 58 % |
| forme / grammaire compatible | 87 % |
| sûrement fausses dans le cours | 96 % (13 pourraient être justes) |
| assez différentes de la bonne réponse | 99 % |
| **correctes sur les 4 critères** | **48 %** |

| Défaut de question | Nombre |
|---|---|
| réponse évidente sans le cours (O) | 42 |
| répétitive dans son quiz (R) | 23 |
| superficielle (S) | 14 |
| ambiguë (A) | 13 |
| **aucun défaut** | **23 / 118** |

### Par gabarit

| Gabarit | n | acceptables | stricts | Mauvaises réponses correctes |
|---|---|---|---|---|
| definition_term | 52 | 41 (79 %) | 13 | 45 % (famille « definition ») |
| cloze_term | 16 | 14 (88 %) | 2 | 30 % (famille « cloze ») |
| definition_meaning | 16 | 12 (75 %) | 7 | (famille « definition ») |
| association_category | 6 | 5 | 3 | 9 / 18 |
| cloze_number | 5 | 2 | 2 | |
| evaluation_* (4 gabarits) | 12 | 6 | 5 | 22 / 36, dont **8 pourraient être justes** |
| statement_true | 4 | 2 | 1 | |
| order_steps | 4 | 4 | 2 | |
| true_false | 3 | 3 | 3 | — |

Les gabarits « trou » ont une bonne fidélité (2,0) mais les pires mauvaises réponses : le trou est
souvent sur un mot évident (« requête _____ » → SQL) et les options sont des mots du cours d'une autre
nature. Les gabarits « avantages / inconvénients » concentrent les questions **fausses**.

### Par difficulté affichée

| Difficulté système | n | acceptables | stricts |
|---|---|---|---|
| EASY | 93 | 73 (78 %) | 32 |
| MEDIUM | 22 | 14 (64 %) | 6 |
| HARD | 3 | 2 | 0 |

Les questions « plus difficiles » sont en moyenne **moins bonnes** : leur difficulté vient d'un type
mal attribué ou d'un chiffre, pas d'un niveau cognitif plus élevé (section 5).

## 3. Principaux types d'erreurs et exemples concrets

Chaque exemple : n° dans la pré-annotation · identifiant · cours · page.

### 3.1 Questions fausses (6) — compréhension du cours

| # | id | Cours, page | Problème |
|---|---|---|---|
| 56 | e27f8e5baa56 | Chapitre 3, p. 12 | « laquelle est un **atout** de Modèle de cycle ? » → « N'est pas efficace lorsque les besoins du client ne sont pas stables. » : la réponse **et** les 3 distracteurs sont des inconvénients (la ligne suit « Inconvénients: »). |
| 65 | 2e6d77f5ddab | Architecture, p. 27 | « Quel est un **inconvénient** ? » → une phrase de la liste « **Problème :** » (le problème que MVC résout), pas un inconvénient. |
| 68 | 776f011b3474 | Architecture, p. 32 | « n'est PAS un inconvénient de MVC » : les autres options viennent aussi de « Problème : » → prémisse fausse. |
| 5 | 1e019cf0140f | AI_Regulation, p. 1 | « Which of these is a benefit? » sans sujet ; la réponse est une justification, les distracteurs des définitions. |
| 34 | 09ad347e583f | MapReduce, p. 7 | « Quel terme désigne : « Calculer le nombre d'occurrences… » ? » → **« But »** (l'étiquette « But : » prise pour un terme). |
| 37 | e2142230cfac | Ingénierie des exigences, p. 19 | → **« Entre »** (« Entre : le développement, l'exploitation… »). |

Même famille, à moitié fidèles : « Annotation » au lieu de @Path (#43, chapitre4 p. 7),
« Method for explainability » (#14), « Application context » (#99), « CBOW Model » défini par un titre
de diapositive (#75), « Marketing » défini hors contexte comme « prédiction basée sur l'intuition »
(#18 — le cours parle du marketing traditionnel).

### 3.2 Mauvaises réponses non crédibles ou fautives — distracteurs

* **Bruit et mots de mise en page** : « BON », « MIEUX », « SMELL » pour *Security Hotspots*
  (#116, SonarQube p. 5) ; « TROIS », « Structure, rôles » (#117 – 118, Three-Lines) ;
  « What follows », « Scope There », « Appendix J—Sample Approach » (#91 – 92, IT_Control) ;
  « Objectifs du Chapitre » (#61) ; « Prendront la suite en appliquant des algorithmes prédictifs »
  (fragment, 3 fois dans Big Data).
* **Nature différente** : des adjectifs (« Flexible », « Portable », « Léger ») pour un nom
  (#82 – 83, Docker) ; des organismes pour une notion (#17 « relation ») ; des pluriels contre « … est »
  (#60) ; seule « love » est un verbe (#100) ; l'élision « l'_____ » ne laisse qu'URI (#45) ;
  « du _____ » exclut « gouvernance » (#117).
* **Hors sujet** : pour une définition, des définitions prises n'importe où dans le cours
  (« Question answering, machine translation » pour *Pooling layer*, #10).
* **Pourraient être justes** : « requête SELECT » (#3) ; « SAP » pour « ERP » (#89) ; « montée en
  charge » correspond mieux à « traitement à grande échelle » que la réponse attendue (#25) ;
  « AGL » est aussi un outil de développement (#24).
* **Absurdes** : « 101 années » (#16), « 1004 to », « 4016 to » (#95), « 30 to » pour « figures _____ 27 » (#96).

À l'inverse, quand les distracteurs sont les **frères** de la réponse dans la même liste, la question
est bonne : *Emotion / Mood / Attitudes / Interpersonal stance* (#104 – 106), *PUT / POST / GET /
@Consumes* (#42), *supervised / unsupervised* (#71). Seulement 67 distracteurs sur 333 (20 %) viennent de
la même page que la réponse.

### 3.3 Questions superficielles, anecdotiques ou évidentes

* Exemples pris pour des notions : 4 des 8 questions de *Big Data* portent sur la diapositive
  « Autres exemples » (Institut national de santé, Département d'énergie, Open Data Santé) ou sur
  « le vol de véhicules a chuté de 55 % » (#20 – 23).
* Chiffres sans enjeu : « build toutes les 5 minutes » (#50), « Ann1 uses positive label 50 % » (#111).
* Trou sur un mot évident : « requête _____ » (#3), « fonction de conversion "_____" » (#4).
* Réponse dans l'énoncé : « creates a hierarchy » → *Hierarchical clustering* (#72), « dense vector
  … document » → *Doc2vec* (#76), « Chaque VM intègre » → *OS Intégré* (#78), « sprints » → *Scrum* (#61).
  Deux mesures automatiques (bonne option qui partage plus de mots avec l'énoncé : 5 ; bonne option
  nettement la plus longue : 12) signalent 16 questions, dont 10 jugées évidentes par l'IA ; les autres
  cas « évidents » viennent de distracteurs absurdes, que seul un jugement repère.
* 77 énoncés sur 118 (65 %) reprennent à 80 % ou plus les mots de la phrase du cours : ce sont des
  questions de **restitution** (niveau 1 de Bloom). Aucune ne demande d'appliquer, de comparer ou d'expliquer.

### 3.4 Répétitions dans un même quiz — sélection

* *Architecture* : 4 questions sur 8 sur les mêmes listes MVC (#64, 65, 68, 69), avec des options
  qui se paraphrasent.
* *Chapitre 3* : 4 questions sur 8 sur les avantages / inconvénients de « Modèle de cycle » (#54 – 57),
  dont le nom est coupé : on ne sait pas de quel modèle il s'agit.
* *Jenkins* : 3 « remettre dans l'ordre » dont 2 de bon sens (créer → configurer → lancer).
* Fuites : la question « Mélange » (#32) montre en option la phrase du vrai / faux suivant (#33) ;
  « rôle de PUT » (#42) et « Les requêtes _____ … mettre à jour » (#44) évaluent la même chose.
* Mesures automatiques : 17 questions en trop sur une même page, 4 réponses qui apparaissent dans
  l'énoncé d'une autre question du même quiz.

### 3.5 Questions cassées que la validation a laissé passer (7)

« Which term is defined as: “ex: « would”? » (#98) ; « figures _____ 27 » (#96) ;
« until 15 December _____ provide » avec « 2008 to » (#95) ; « Berenson : Art lover robot at Quai
Branly discuss … months in space to keep an astronaut company » (#103 : deux colonnes mélangées par l'OCR) ;
« BON CODE → recommandé par SonarQube » (#113 : commentaire de code) ; « But » (#34) ; « Entre » (#37).

## 4. Pourquoi si peu de questions : le goulot est la génération

| Étape | Effectif |
|---|---|
| Phrases candidates (IMPORTANT ou quiz_candidate) | 1 558 |
| … sans **aucun** gabarit applicable | **1 351 (87 %)** |
| Questions générées | 282 |
| Validées | 222 (79 % des générées) |
| Choisies | 118 |

Taux d'échec de tous les gabarits, par type de connaissance : **FACT 94 %** (907 / 970),
PROCESS 92 %, EVALUATION 87 %, DEFINITION 56 %. La validation (21 % de rejets, surtout des doublons)
et la sélection ne sont donc pas le frein principal.

Raisons (code lu, sans modification) :
* un fait n'a droit qu'au trou, à l'affirmation exacte ou au vrai / faux. Le trou exige un terme « fort »
  du vocabulaire ; l'affirmation et le vrai / faux exigent depuis l'audit une **fausseté démontrée**
  (définition sœur ou chiffre exact), presque jamais disponible pour un fait ;
* il ne reste donc que les lignes « Terme : définition ». Cela explique les quiz incomplets
  (*Sequence_Modeling* : 447 phrases, 55 candidates, **1** question ; *Three-Lines* : 83 candidates,
  6 questions validées, dont 5 trous dont la réponse est « management », d'où 2 choisies).

Exemples de phrases candidates sans question, pourtant enseignables :
« L'opération de projection consiste à choisir le nom des colonnes… » (SQL) ;
« La couche de gestion des données : Elle sert de communicateur avec la base de données. » (Architecture) ;
« ResourceManager : aucune application ni tache ne peut être exécutée si le RM est non fonctionnel. » (MapReduce).
L'échantillon aléatoire complet est dans `eval_r3_sans_gabarit.json`.

**Les 7 cours sans quiz** ne sont pas tous des échecs :
* 3 sont des documents **administratifs** : 2 conventions de stage et une liste de textes de loi
  (Captures 2026-10-21 et 2026-10-30, *Convention de Stage*). Il serait normal qu'ils n'aient pas de quiz.
* 3 ont un **OCR illisible** : les 2 captures *Three Lines*, et *data_scannee.jpg*
  (« basen meer ee elakannelles… »).
* 1 a un contenu valable : *images.jpg*, un protocole de radiologie fait uniquement de faits et
  d'étapes, que les gabarits ne savent pas traiter.

## 5. Pourquoi si peu de questions moyennes et difficiles

1. **La difficulté est calculée sur la phrase, pas sur la question** (`app/ml/difficulty.py`,
   `prior_difficulty`) : type (DEFINITION 0, FACT / EVALUATION 1, PROCESS 2) + phrase de plus de 25 mots
   + chiffre ou symbole + au moins 2 sigles. 0 – 1 point = EASY. Le gabarit, la proximité des
   distracteurs et le niveau cognitif demandé ne comptent pas.
2. **L'offre est dominée par les définitions** (section 4), qui valent 0 point. Sur les 222 questions
   validées : 171 EASY (77 %), 38 MEDIUM, 13 HARD. La sélection équilibre déjà les difficultés, mais elle ne
   peut pas choisir ce qui n'existe pas (93 / 22 / 3).
3. **Les MEDIUM / HARD existants sont des artefacts.** Pour les 25 : 8 n'ont que le point du type,
   12 le type et un chiffre ou un symbole (« => » compte comme une formule), 3 le type et des sigles,
   2 le type et la longueur. 7 sont typées PROCESS alors que ce ne sont pas des étapes (dont 4
   « Complétez cette étape »). Les 3 HARD sont #63 (« IHM », facile), #74 (bruit OCR) et #95 (cassée).
4. **La difficulté réelle vient des distracteurs**, que la règle ignore. *Emotion / Mood / Attitude*
   (#104) est marquée EASY mais demande de vraiment distinguer quatre notions voisines ; une question
   MEDIUM avec trois distracteurs absurdes est triviale.
5. **Tous les gabarits sont des questions de restitution.** Seuls l'ordre des étapes, l'association et
   « lequel n'est PAS… » demandent un peu de discrimination.

## 6. Composants responsables

| Composant | Défauts observés (nombre de questions concernées) |
|---|---|
| `distractor_generator.similar_terms` + choix des distracteurs dans `question_generator` (`q_meaning`, `_fill`, cloze) | 45 (DIST) : vocabulaire pollué (mots de code, titres, fragments OCR), pas de préférence pour les frères de la même liste, nature / nombre / casse / article non vérifiés pour les options |
| Compréhension du cours : `rules.py` (type, faux infinitifs), importance du prédicteur, `evaluation_pool` / `inline_polarity_items`, `split_definition` | 32 (COMP) : étiquettes prises pour des termes, « Problème : » lu comme une évaluation, polarité inversée, faits posés en définitions, exemples traités comme notions, PROCESS à tort |
| Sélection `quiz_service._pick_spread`, `_same_knowledge` | 23 (SEL) : même liste 3 – 4 fois, fuites entre questions, aucun critère de qualité dans le classement (seulement priorité, avertissements, page) |
| Génération `question_generator` (`_topic`, `_NUM_UNIT`, cloze) | 14 (GEN) : sujet coupé (« Modèle de cycle »), « 2008 to », phrase sans sujet, options identiques sauf l'étiquette (#84 – 85), explication qui cite une autre source que la réponse (#10) |
| `validator.py` | 7 (VAL) : énoncés cassés ou vides, termes réduits à un mot-outil |
| OCR / extraction | 5 questions et 3 cours sans quiz |
| `difficulty.prior_difficulty` | toute l'échelle de difficulté (section 5) |
| Offre de gabarits pour FACT / PROCESS | 1 351 phrases candidates sans question |

## 7. Améliorations recommandées, classées par impact

Toutes respectent les contraintes : pas de nouvelle bibliothèque, de nouveau modèle ou d'API externe,
pas de changement du schéma JSON, modèles et jeux de données intacts. Les cibles sont des **objectifs à
mesurer**, pas des prévisions. Chaque étape sera mesurée avant / après sur les mêmes critères, puis
confirmée par une évaluation humaine.

| Rang | Amélioration | Composants | Défauts visés | Cible mesurable |
|---|---|---|---|---|
| 1 | **Distracteurs « frères »** : d'abord les autres éléments de la même liste ou section (relations `sibling` de `knowledge.py`) ; rejeter le bruit du vocabulaire (mots de code, titres, fragments) ; même nature, nombre, casse et article que la réponse | distractor_generator, question_generator | 45 DIST, ~30 réponses évidentes | ≥ 75 % de distracteurs crédibles (58 % aujourd'hui) ; ≥ 80 % des QCM avec ≥ 2 distracteurs corrects (48 %) |
| 2 | **Comprendre les listes du cours** : polarité donnée par l'en-tête (« Avantages », « Inconvénients », « Problème : ») ; étiquettes courtes (« But », « Entre », « Détails », « Annotation »…) jamais prises pour des termes ; « Complétez cette étape » seulement pour de vraies étapes (défaut connu de `starts_with_action`) | rules.py, question_generator | 6 questions fausses, 32 COMP | 0 question fausse ; COMP divisé par 2 |
| 3 | **Sélection guidée par la qualité** : une seule question par liste tant qu'il reste d'autres parties ; refuser une question dont la réponse figure dans une autre question du quiz ; moins de priorité aux exemples, anecdotes et chiffres d'exemples, et aux questions dont les distracteurs sont faibles | quiz_service | 23 SEL, 14 S | 0 fuite ; ≤ 2 questions par liste |
| 4 | **Rejeter ce qui est cassé** : énoncé cité de moins de 3 mots de contenu, unité collée (« 2008 to »), réponse réduite à un mot-outil ou à une étiquette, source qui ressemble à du code, options identiques sauf l'étiquette | validator.py, question_generator (`_NUM_UNIT`, `_topic`) | 7 VAL, une partie des 14 GEN | 0 question cassée servie |
| 5 | **Plus de questions sur les faits** avec les gabarits existants : choisir dans un fait un terme du cours (cible de trou) au lieu d'exiger un terme « fort » ; affirmation exacte avec fausseté démontrée par une phrase sœur de la même liste | question_generator | 87 % de phrases sans question, 15 quiz incomplets | moins de 87 % sans question, sans baisser le taux de questions acceptables |
| 6 | **Difficulté de la question**, pas de la phrase : règle explicite combinant le niveau a priori de la phrase, le gabarit (ordre / association / « lequel n'est PAS » au-dessus de « nom ↔ définition ») et la proximité des distracteurs (frères = plus difficile) ; calée sur la difficulté perçue de l'évaluation humaine r3, puis remplacée par la difficulté empirique déjà prévue dans `difficulty.py` | difficulty.py, question_generator | échelle de difficulté | accord avec la difficulté perçue par l'humain mesuré (κ), au lieu de 93 / 22 / 3 imposé par le type |
| 7 | **Documents non pédagogiques** (conventions, textes de loi) et OCR illisibles : les signaler comme tels au lieu de les compter comme « cours sans quiz » | quiz_service (message), aucune règle nouvelle sur le contenu | 6 des 7 cours sans quiz | indicateur « cours sans quiz » qui ne compte que de vrais cours |

L'ordre 1 → 2 → 3 → 4 traite d'abord ce qui touche le plus de questions servies. Le 5 et le 6 changent
la composition des quiz : ils viennent ensuite, une fois les questions existantes fiables. La correction
des trois défauts déjà signalés (point final après une unité, faux infinitifs, reproductibilité Ollama)
s'intègre aux étapes 2 et 4.

## 8. Évaluation humaine à faire

* **Outil** : `data/quiz_eval/eval_r3_tool.html`, à ouvrir dans un navigateur, hors ligne.
  Les 64 premières questions forment l'échantillon prioritaire : moitié de chaque quiz, tirée au hasard
  (graine 2026), complétée pour que chaque gabarit soit présent. Les 54 autres sont facultatives.
* **Ce que l'évaluatrice voit** : cours, page, partie, question, options, bonne réponse, phrase du cours
  et les autres questions du même quiz (pour juger la répétition).
  **Ce qu'elle ne voit pas** : le gabarit, la difficulté système, la pré-annotation IA.
* **À noter** : bonne réponse correcte (oui / ambiguë / non), pertinence, naturel, clarté et fidélité
  (oui / moyen / non), un code par mauvaise réponse (mêmes codes que l'IA), défauts (superficielle,
  évidente, ambiguë, répétitive), difficulté perçue, verdict (garder / corriger / rejeter), commentaire.
* **Ensuite** : le CSV exporté sera comparé à la pré-annotation IA, critère par critère (accord et κ),
  et les chiffres de ce rapport seront remplacés par les chiffres humains là où ils diffèrent.
  **Ne pas ouvrir** `eval_r3_preannotation_IA.csv` avant d'avoir évalué.

## 9. Limites

* Pré-annotation par un seul annotateur (IA), qui connaît le code : risque de biais vers les défauts déjà
  connus. C'est pour cela que l'évaluation humaine est prévue.
* Les critères d'« acceptable » reprennent ceux de septembre (réponse juste + claire + utile), mais les
  chiffres ne sont pas comparables tels quels : évaluateur différent et version différente du module
  (septembre : 73 % sur 90 questions, humain).
* Les distracteurs dépendent du moteur sémantique (ici Ollama) : une exécution où Ollama ne répond pas
  peut en changer quelques-uns (défaut déjà signalé).
* Les phrases « sans gabarit » ont été rejouées dans l'environnement cloud. Le nombre de questions
  régénérées est identique au PC pour 30 cours sur 31 (*AI_Regulation* : 6 au lieu de 5, moteur spaCy).

## 10. Fichiers

| Fichier | Contenu |
|---|---|
| `docs/EVAL_QUALITE_QUIZ.md` | ce rapport |
| `data/quiz_eval/eval_r3_tool.html` | outil d'évaluation humaine en aveugle |
| `data/quiz_eval/eval_r3_echantillon.csv` | les 118 questions dans l'ordre de l'outil, avec cours, page, partie, gabarit, difficulté système, réponse, phrase source |
| `data/quiz_eval/eval_r3_preannotation_IA.csv` | notes IA question par question et distracteur par distracteur, avec commentaire, drapeaux et origine (à ouvrir après l'évaluation humaine) |
| `data/quiz_eval/eval_r3_mesures_auto.json` | mesures automatiques par question, offre de phrases par cours, composantes de la difficulté |
| `data/quiz_eval/eval_r3_sans_gabarit.json` | les 1 351 phrases candidates sans question (ordre aléatoire) |
