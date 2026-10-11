# Grille d'annotation — v2.1

Cette grille s'applique de la même façon à toutes les phrases, qu'elles soient
annotées par l'IA ou validées par un humain. Elle est faite pour que **deux
personnes qui l'appliquent arrivent au même label**. Quand une règle tranche, on
la suit, même si on aurait intuitivement choisi autre chose.

La v2 a corrigé les désaccords mesurés pendant la validation en aveugle du
round 1 (κ importance 0,34 ; type 0,25 ; difficulté ≈ 0). La v2.1 rend
**l'importance plus stricte** après le round 2 (κ type 0,77, mais importance
0,28 : la référence humaine était plus stricte que la v2). La liste des
changements est à la fin.

## 0. Ce qu'on a le droit de regarder

On juge **la phrase du cadre bleu + le titre de section** affiché au-dessus.
Les lignes grises avant et après servent seulement à se repérer : on ne s'en
sert pas pour compléter la phrase. Le futur modèle verra la même information
(la phrase et sa section), donc le label doit reposer uniquement sur elle.

**À quoi sert le titre de section.** Un titre qui nomme une notion (« SVD
drawback », « Limites des VMs », « Docker - Avantages ») peut fournir un
**indice de type** (§2). Depuis la v2.1, il ne fournit **jamais le sujet** pour
l'importance : la phrase doit nommer elle-même sa notion (§1). Un titre
générique (« Introduction », « Conclusion », « Remarks », « Example »,
« Méthode », « Plan ») ne fournit rien du tout.

## 1. importance

### Le test principal

> **La phrase nomme-t-elle la notion dont elle parle, et dit-elle sur cette
> notion quelque chose qui mérite une question de quiz ?**
> Oui → **IMPORTANT**. Non → **NON_IMPORTANT**.

La longueur ne compte pas. Une phrase courte peut être IMPORTANT si elle nomme
sa notion : « La difficulté de gérer plusieurs conteneurs simultanément »
(nomme les conteneurs) → « Quelle est une difficulté de Docker ? ».

### Le sujet doit être nommé dans la phrase

La notion doit être **nommée dans la phrase elle-même**, même si ce n'est pas le
sujet grammatical : « Stop when the assignment function or centroids do not
change » nomme les centroïdes → IMPORTANT.

Le titre de section **ne compte pas**. Un élément de liste dont le sujet n'est
que dans le titre est **NON_IMPORTANT (sujet absent de la phrase)**, même si le
titre est précis :

- « difficult interpretation of trained models » (section *ML drawback*) → NON ;
- « Useful for the identification of the sources » (section *English LIWC*) → NON ;
- « Stop after a fixed number of iterations » (section *Introduction*) → NON.

Même chose pour un pronom non résolu (« Elles pourraient se révéler
contre-productives… ») ou « le but / l'exemple / it » sans notion nommée. Un
préfixe « Example : » / « Ex: » ne change rien : on applique la même règle au
reste de la phrase.

### Toujours NON_IMPORTANT, même si le test semble passer

| Cas | Définition précise | Exemples réels |
|---|---|---|
| **Titre ou sous-titre** | l'outil affiche un badge TITRE | « Docker - Workflow et Commandes », « Les possibilités de coopération » |
| **Question posée par le cours** | la phrase se termine par « ? » | « How can we influence the clustering at this step? » |
| **Transition, annonce, méta** | plan, auteur, modèle de slide, « Questions ? », annonce de la suite | « Modèle de présentation Télécom ParisTech » |
| **Fragment** | phrase coupée dont la partie manquante porte l'information ; **subordonnée sans proposition principale** | « C'est une technologie qui permet d'exécuter plusieurs » ; « In order to obtain representations for words that did not appear in the training data. » |
| **Étiquette** | groupe nominal **sans verbe** qui ne fait que nommer, avec au plus une glose de 4 mots ou moins qui le **reformule** (une glose qui ajoute une notion ou une propriété nouvelle n'est pas une reformulation : « Bert representation : contextualized word embeddings » est une définition) | « Tests Dynamiques (Code en Exécution) », « Rapport → Affiche les résultats », « c) Imports non utilisés java » |
| **Détails d'une étude donnée en illustration** | les données, le corpus, le contexte expérimental d'un article cité comme exemple | « Data: Asynchronous job interviews », « data: peer-tutoring interactions (23000 utterances) », « Detect extrovert personality in job interview data => personality traits » |
| **Exemples de données** | données **citées telles quelles** : phrases d'avis, valeurs brutes, énumérations d'exemples bruts (pas des catégories comme « tweet » ou « newspaper article ») | « This travel was a mistake. », « Frustration, satisfaction, fear, etc. » |
| **Code, commande, URL, référence** | sans explication de ce qu'ils font | « Installation avec Docker Étape 1 : Lancer SonarQube bash », « Emotion Markup Language: http://… » |
| **Étape pratique d'un TP ou de configuration d'outil** | une manipulation (créer, cliquer, configurer, installer, lancer une commande) dans un TP, un exercice ou la configuration d'un outil ; les étapes d'une **méthode ou d'un algorithme** qui nomment leur notion restent IMPORTANT | « 1.Créer un "pipeline" en tant que type de projet; », « Analyser un projet Maven mvn clean verify sonar:sonar » |
| **Nom + outils** | une notion suivie seulement de noms d'outils, de produits ou de plugins (entre parenthèses ou en liste), sans rien affirmer | « Plugins de gestion de sources (Git plugin), », « VMs dans le Cloud (Azure, AWS, VMware) » |
| **Annonce de liste** | une phrase qui introduit la suite et se termine par « : » | « La virtualisation lourde, appelée aussi virtualisation à base d'hyperviseur : » |
| **Analogie** | une comparaison avec la vie courante pour expliquer (« C'est comme… », « it is like… ») | « Analogie : C'est comme un correcteur orthographique pour ton code… » |

### Cas limites tranchés : IMPORTANT

- **Groupe nominal qui affirme quelque chose** : il n'est pas une étiquette s'il
  relie **deux notions du cours nommées dans la phrase** par un mot de liaison
  (for, pour, de… à, avec) (« Topic similarity for topic clustering »), ou s'il
  exprime une **qualité** avec un adjectif évaluatif (« Effective use of word
  order »).
- **Élément de liste coupé dont l'idée principale est complète** : « drawback :
  pre-trained models have difficulties to deal with data that is » → on sait
  déjà quel est le défaut → IMPORTANT.
- **Étude avec conclusion** : si la phrase contient une **conclusion
  généralisable** (un résultat, un effet observé), elle est IMPORTANT même si
  elle décrit aussi le contexte de l'étude.
- **Nom + explication réelle** (plus qu'une reformulation) : « Actions
  pré-build : permet de configurer les étapes de construction Maven ».
- **Phrase coupée dont l'idée principale est déjà complète** : « pre-trained
  word vectors : representations learned on big unlabelled ».
- **« Ex: » qui explique une notion du cours**, et pas un exemple de données :
  « Ex: Mood (diffuse non-caused low-intensity long-duration change in
  subjective feeling) ».
- **Résultat chiffré général**, même attribué à une étude : « …pourrait
  entraîner une chute de 5 % du PIB mondial, d'après une étude de l'OMC ».
  La règle « détails d'une étude » ne vise que les données et le dispositif
  d'une étude prise comme illustration, pas ses conclusions.

## 2. knowledge_type (seulement si IMPORTANT)

On applique les tests **dans l'ordre** et on s'arrête au **premier qui
s'applique**. Les types spécifiques exigent un **indice explicite**, dans la
phrase **ou dans un titre de section utile** (« Limites des VMs », « Docker -
Avantages », « SVD drawback »). On ne les déduit jamais de ce qu'on sait du
sujet. Sans indice explicite, c'est **FACT**.

### Test 1 : DEFINITION

La phrase dit ce qu'**est** une notion **nommée** (dans la phrase ou par le
titre de section). **Liste fermée** des formes acceptées :

- « X est / sont / désigne / consiste en / signifie / means / refers to / is
  defined as / is a … » ;
- « X = … » ;
- « X : explication » ou « X (explication) », **seulement si X est une notion
  du cours** (un terme, une méthode, un outil, un composant) ;
- « X : permet de… / sert à… / a pour rôle ou mission de… », quand X est
  un composant ou une institution.

**Ne sont pas des définitions** :

- « X : … » quand X est un **mot évaluatif** (drawback, Évolutif), un **nom
  d'étape** (FORWARD) ou un **critère** (Modality). On passe aux tests suivants.
- « X est + participe passé » (« Rules that are built on… », « nouns are
  attributed an SO… ») : c'est une propriété → tests suivants.
- Une description dont la notion n'est **pas nommée**, ni dans la phrase ni par
  un titre utile : ce n'est pas une définition (et, souvent, le sujet est
  introuvable → NON_IMPORTANT).

Exemples : « Unsupervised learning : no labelling based on human expertise » ;
« Actions pré-build : permet de configurer… » ; « Le FMI a pour mission de… ».

### Tests 2 à 7

| Ordre | Type | Indice explicite obligatoire | Exemples réels |
|---|---|---|---|
| 2 | **COMPARISON** | **deux notions ou plus nommées dans la phrase** et mises en regard : vs, contrairement à, alors que, plus / moins que, >, unlike, similaire à / similar, comme, same as | « Alors même que le commerce de biens stagne, les échanges de services continuent à croître » ; « Modality : Audio > Language > Video » |
| 3 | **PROCESS** | une action ou un ordre : **consigne à exécuter** (impératif ou infinitif : Installer, Indiquer, Use, Stop…), étape, d'abord / ensuite / puis, « pour calculer X il faut d'abord Y », condition d'arrêt ; « → » **seulement s'il relie deux actions ou étapes** | « FORWARD : we need to compute all the outputs of the m − 1 layer… » ; « Stop when the centroids do not change » |
| 4 | **DISADVANTAGE** | un mot négatif explicite : drawback, limite, inconvénient, problème, risque, hard / difficult to, not appropriate, n'est pas garanti, contre-productif, subir, faire les frais de, pâtir, nuire, freiner | « drawback : pre-trained models have difficulties… » ; « Portabilité d'application n'est pas garantie » (section *Limites des VMs*) |
| 5 | **ADVANTAGE** | un mot positif explicite : avantage, best option, easier, better, effective, améliore, renforce, évite, réduit ; ou une **qualité en étiquette** (« Évolutif : … ») | « The best option when sufficient data… » ; « few linguistic expertise is required… » (section *ML advantages*) |
| 6 | **APPLICATION** | un usage ou un domaine explicite : used for / in, applied to, utilisé pour / dans, appliqué à, application(s), cas d'usage, « dans le domaine de » (un simple « for » ne suffit pas) | « Pre-trained vectors are used for sentiment analysis » (forme type) |
| 7 | **FACT** | tout le reste : propriété, caractéristique, chiffre, fonctionnement, historique, notation mathématique | « Un build est programmé toutes les 5 minutes » ; « An assignment function f: D -> {1,…,K} that minimizes the objective function » |

Précisions :

- **Listes d'indices** : les mots listés et leurs **synonymes directs** (même
  sens, même force). Rien d'autre.
- **Consigne ou description** : « Stop when the centroids do not change » est une
  action de la méthode → PROCESS. Une phrase où la notion nommée *fait* quelque
  chose (« SonarQube analyse le code… ») est une description → tests suivants.
- **Une baisse ou une hausse chiffrée** (« une chute de 5 % du PIB ») décrit une
  quantité : ce n'est pas un indice de DISADVANTAGE → FACT.
- **« permet de »** : « Composant : permet de… » définit le composant →
  DEFINITION (test 1). Si « permet de » présente un bénéfice sans définir
  la notion (« Cette approche permet également de paralléliser… ») → ADVANTAGE.
- **COMPARISON** exige que **les deux côtés soient nommés**. Dans « There are
  no cycles or loops in the network such as in RNN », un seul côté est nommé,
  et aucun autre test ne s'applique → FACT.
- **Flèches et deux-points mathématiques** (f: D -> {1,…,K}) ou « tâche =>
  phénomène » ne sont pas des indices de PROCESS.
- **Un avantage ou un défaut implicite n'est pas un indice.** Sans mot
  évaluatif dans la phrase ou dans un titre utile → FACT.

## 3. difficulty — n'est plus annotée à la main

Le round 1 a montré que la difficulté perçue d'une phrase n'est pas
reproductible d'un annotateur à l'autre (κ ≈ 0). On ne l'annote donc plus.

- **A priori**, avant d'avoir des réponses d'apprenants : la difficulté est
  calculée par une règle explicite et documentée (type, longueur, présence de
  chiffres ou de formules, nombre de termes techniques). Ce n'est pas un label
  d'apprentissage.
- **A posteriori** : la difficulté d'une question est mesurée sur les réponses
  réelles des apprenants (taux de bonnes réponses). Cette mesure remplace
  l'estimation a priori dès qu'il y a assez de réponses (phases 10 à 12).

Dans l'outil, la colonne `difficulty` peut rester vide.

## 4. concept

La notion principale en 1 à 3 mots, sous sa forme canonique, dans la langue du
cours (« Docker », « word2vec », « K-means », « SonarQube »).

- Si la phrase décrit une propriété, un défaut ou une étape **d'une méthode**,
  le concept est **la méthode**, souvent donnée par le titre de section
  (« Hard to incorporate new words or documents », section *SVD drawback* →
  « SVD »).
- On remplit aussi le concept pour les titres quand la notion est claire ; sinon
  on le laisse vide.

---

## Changements v1 → v2

| Point | v1 | v2 | Pourquoi |
|---|---|---|---|
| Contexte autorisé | non précisé | phrase + titre de section ; titres génériques exclus | les deux annotateurs ne regardaient pas la même chose |
| Test d'importance | liste d'exemples | test de la question + sujet identifiable + tableau des exclusions | 31 désaccords sur 34 dans le même sens (IA trop large) |
| Fragments, étiquettes, détails d'étude | implicites | définitions précises + cas limites tranchés | principale source de désaccord |
| Titres | règle écrite | badge TITRE affiché dans l'outil | 3 titres jugés IMPORTANT faute de le savoir |
| Type | tableau libre | tests ordonnés, DEFINITION en liste fermée, indice explicite obligatoire, sinon FACT | confusion entre FACT et les types spécifiques |
| Difficulté | annotée EASY / MEDIUM / HARD | plus annotée : règle a priori, puis mesure sur les réponses | κ ≈ 0, label non reproductible |

**Test à blanc.** Avant diffusion, la grille a été appliquée à blanc aux 100
phrases du round 1, en comptant les phrases pour lesquelles elle autorisait deux
labels. Premier brouillon : 27 phrases ambiguës (8 causes). Après correction :
19 (9 causes, plus fines). Ces 9 causes ont été corrigées à leur tour (sujet
sous-entendu vs consigne, pronoms, gloses, groupes nominaux, listes d'indices,
études avec conclusion, « Example : », exemples de données, exemples cités par
la grille).

## Changements v2 → v2.1 (après le round 2)

| Point | v2 | v2.1 | Pourquoi (round 2) |
|---|---|---|---|
| Sujet | dans la phrase **ou** dans un titre de section utile | **dans la phrase seulement** | 7 désaccords sur 19 : éléments de liste dont le sujet n'était que dans le titre |
| Nom + outils | IMPORTANT (FACT) | NON_IMPORTANT | 2 désaccords |
| Étapes de TP / configuration d'outil et commandes | IMPORTANT (PROCESS) | NON_IMPORTANT (les étapes de méthode ou d'algorithme restent IMPORTANT) | 2 désaccords |
| Annonce de liste terminée par « : », analogie | non couvert | NON_IMPORTANT | désaccords isolés, règle générale |
| Types | — | inchangés (κ 0,77) | — |

Round 2 : 17 désaccords d'importance sur 19 allaient dans le même sens (IA
IMPORTANT, humaine NON_IMPORTANT). L'annotatrice humaine, qui connaît le mieux
les cours, sert de référence : la v2.1 aligne l'importance sur son critère plus
strict. Le round 3 mesure la v2.1 sur des phrases nouvelles.
