# Amélioration de la qualité du quiz — Phase 1 (audit) et Phase 2 (proposition)

*1er novembre 2026 · aucun fichier de code n'a été modifié · en attente de ta validation (Phase 3)*

## 0. Nature des preuves

| Source | Statut |
|---|---|
| Lecture du code (copie identique au PC, empreintes vérifiées) | fait |
| Diagnostics chiffrés **rejoués** sur les 31 cours (scripts hors projet, lecture seule) | mesuré ; moteur sémantique spaCy dans le cloud (Ollama sur le PC) : les **comptes de génération et de rejets sont identiques au PC** (282 / 38 E10…), quelques distracteurs diffèrent |
| Qualité des questions et des distracteurs | **pré-annotation IA** (`eval_r3_preannotation_IA.csv`) : hypothèse, pas une vérité ; à confirmer par `eval_r3_tool.html` |
| Objectifs chiffrés | **objectifs**, pas des résultats |

Trois corrections de prémisses, pour partir sur des bases exactes :

1. **E19 après reformulation** : E19 ne regarde que les **options** ; la reformulation Ollama ne change que l'**énoncé**. Une question qui passe E19 avant reformulation le passe donc forcément après. Le seul rejet E19 enregistré (BackToDeepLearning, exécution PC) a lieu à la **première** validation et dépend des distracteurs choisis avec Ollama ; il n'apparaît pas avec spaCy. Je ne peux donc pas encore dire s'il s'agit d'un faux rejet : il faut journaliser les questions rejetées (proposition V-4).
2. Le **type de connaissance déployé est le classifieur à règles** (`GridRuleTypeClassifier` = `rules.rule_type`), pas un modèle entraîné : le corriger ne demande **aucun réentraînement**.
3. Le **classement relatif de l'importance existe déjà** en partie : sont candidates les phrases IMPORTANT **plus les 10 % mieux classées** de chaque cours (`predictor.TOP_SHARE`). Ce qui manque : l'évaluation de ce classement (Precision@8, NDCG) et la prise en compte des parties du cours.

## 1. Architecture actuelle (telle que le code l'exécute)

```
analyse OCR (structured_content, document Docling si présent)
  └─ predictor.classify (app/ml/predictor.py)
       ├─ _rows_for_course : phrases (éléments de liste < 4 mots écartés)
       ├─ importance : modèle models/importance (vote rég. log. + boosting, 48 variables de structure)
       │     candidates = IMPORTANT ∪ top 10 % par score (hors méta, titres, questions, < 5 mots)
       ├─ type (candidates seulement) : rules.rule_type (phrase + titre de section, PAS les en-têtes de liste)
       ├─ concept : nlp/concept_extraction.extract_concept / _title_concept
       └─ difficulté : ml/difficulty.prior_difficulty(phrase, type)        ← sur la PHRASE
  └─ quiz_service._generate_via_ds
       ├─ question_generator.generate_questions
       │     CourseVocabulary (distractor_generator) : termes = définitions « X : … » des candidates
       │       + concepts vus ≥ 2 fois + sigles (≥ 2 occurrences) ; sens : Ollama → spaCy → off
       │     chaîne de gabarits par type (definition_term / meaning / cloze / statement / true_false,
       │       evaluation_*, association_*, order_steps) ; phrases secondaires ; questions structurelles
       ├─ validator.validate_quiz : E1–E21 (rejet), W1–W4 (avertissement)
       ├─ _pick_spread (priorité, avertissements, page, gabarit, difficulté, _same_knowledge, _same_stem)
       │     + _diversify (types rares)
       ├─ quality.StemRewriter (Ollama, 4 gabarits) + check_question + rewrite_ok
       └─ sauvegardes : <cid>_quiz_served.json (questions servies)
knowledge.py : construit à part (scripts/build_knowledge.py), NON branché
```

Ollama intervient à **deux** endroits : le sens des distracteurs (`_semantic_table`, avec repli spaCy) et la reformulation. Les deux sont facultatifs.

## 2. Diagnostic détaillé des neuf axes

### Axe 1 — Distracteurs (`distractor_generator.py`, et le choix dans `question_generator.py`)

**Fonctionnement réel.** `CourseVocabulary.similar_terms` classe **tous** les termes du vocabulaire du cours par proximité :
- contexte TF-IDF en n-grammes de caractères ;
- sens (Ollama ou spaCy) ;
- bonus de même forme (sigle / mot / expression) et pénalité de longueur.

Exclusions : la réponse, ses variantes, les termes présents dans la phrase, les qualités contre les notions, les termes liés par une définition, les quasi-synonymes (≥ 0,6 avec Ollama, ≥ 0,85 avec spaCy).

**Causes identifiées dans le code**

| Défaut | Cause | Preuve |
|---|---|---|
| Distracteurs « d'ailleurs » | `q_definition` prend les 12 termes les plus proches de **tout le cours**, sans préférence pour la même liste ou partie (seul `q_meaning` a un tri « même section ») ; le complément `dis += ranked` accepte des termes **non définis** | 283 distracteurs choisis sur 327 (87 %) ne viennent ni de la même liste ni de la même partie |
| Bruit dans le vocabulaire | « BON », « MIEUX », « SMELL », « TROIS » entrent par la **règle des sigles** (capitales, ≥ 2 occurrences, ou ≥ 4 pour un mot du dictionnaire) ; « What follows », « Scope There », « Following the description » par `split_definition` (en-tête « X : ») ; « Appendix J—Sample Approach », « Structure, rôles » comme **concepts** vus 2 fois | vérifié terme par terme |
| Nature / forme | les qualités ne sont reconnues que si le **titre de section** contient « Avantages » ; `_fits_article` ne vérifie que le / la / l' / un / une **dans les trous** ; aucun contrôle du nombre, ni de « du / au / des », ni pour `definition_term` | « Flexible », « Portable » contre « conteneur » ; « Méthodes agiles » contre « … est » |
| Remplissage forcé | `q_definition` complète jusqu'à 3 avec n'importe quel terme proche | 60 QCM sur 115 avec ≤ 1 distracteur correct (IA) |
| Dépendance à Ollama | `SEM_WEIGHT = 0,5` dans le score, seuil de synonymie différent selon le moteur, moteur non enregistré dans la question | déjà démontré (Three-Lines : 5 distracteurs changent) |

**Ce que montrent les données sur les « frères »** (pré-annotation IA, à confirmer) :

| Origine du distracteur choisi | n | Jugés corrects (IA) |
|---|---|---|
| même liste | 36 | **89 %** |
| même partie | 8 | **88 %** |
| ailleurs dans le cours | 283 | **40 %** |

**Limite importante** : seuls **36 des 109 QCM** choisis (33 %) ont au moins 3 frères disponibles dans la même liste ou la même partie, d'après `knowledge.py`. Les frères ne suffisent donc pas seuls. Il faut une **cascade**, puis un **refus** quand aucun palier ne donne 3 bons candidats.

**Déjà présent et à garder** : exclusion des synonymes, des termes de la phrase et des termes liés ; `_real_acronym` ; préférence pour les termes définis.

### Axe 2 — Listes et type de connaissance (`rules.py`, `question_generator.polarity`, `concept_extraction`)

**Causes identifiées**

| Défaut | Cause dans le code | Preuve |
|---|---|---|
| Polarité perdue sous un en-tête | `rule_type` et `polarity` ne voient que **la phrase et le titre de section**. Un en-tête de liste (« Avantages », « Inconvénients: ») est un bloc séparé ; seul `inline_polarity_items` le suit, et seulement pour des lignes de ≤ 30 mots sur la même page | sur 9 éléments typés sous un en-tête Avantages / Inconvénients, **8** reçoivent une autre polarité (6 aucune, 2 inversées) |
| Négation ignorée | `cue_advantage` contient « efficace » : « N'**est pas** efficace… » devient un AVANTAGE | question fausse #56 (Chapitre 3) |
| « Problème : » lu comme un inconvénient | `cue_disadvantage` contient « problème » | MVC : questions fausses #65 et #68 |
| Faux infinitifs | `starts_with_action` : tout mot de ≥ 5 lettres finissant par -er / -ir / -re et absent de `_NOT_VERB`, **même en anglais** | sur 152 phrases candidates typées PROCESS, **au moins 71** commencent par un mot qui n'est pas une action : Figure (11), There (9), Therefore (9), Furthermore (4), Where, However, Further… ; « Gestionnaire », « Builder », « Prière », « Culture » aussi |
| Étiquettes prises pour des termes | `split_definition` accepte tout en-tête de 1 à 5 mots avant « : » ; `_BAD_TERM` ne contient ni « but », ni « entre », ni « détails », ni « annotation » | « But », « Entre », « Annotation », « Method for explainability » |
| Faits posés en définitions | `_DEF_VERB` accepte « X **are** Y » | « Monitoring and reporting are required… » (#90) |
| Sujet tronqué | `_title_concept` (puis `_clean`) réduit « Modèle de cycle de vie en V (3/3) » **et** « … en cascade (3/3) » à « Modèle de cycle » | évaluations mélangeant 3 modèles (#54 – 57) ; et **33 des 38 rejets E10** sont des questions d'évaluation à l'énoncé identique (« Quel est un avantage de Modèle de cycle ? ») |

`knowledge.py` contient déjà des versions plus strictes : action réservée à `_EN_ACTIONS` en anglais, noms en -aire / -oire / -ure / -eur / -ère exclus, annonces « … : » et étiquettes en UNKNOWN. Elles sont testées, mais sa catégorisation globale reste faible (44 % sur le test). Il faut donc **réutiliser ses règles et sa structure** (listes, parties), pas ses catégories.

### Axe 3 — Sélection (`quiz_service._pick_spread`, `_same_knowledge`)

**Fonctionnement.** Tri par priorité (IMPORTANT / secondaire) → absence d'avertissement → page. Puis tour de rôle par page (≤ 2, levé jusqu'à 3), ≤ 3 par gabarit, la difficulté la moins représentée d'abord, et `_diversify`.

**Causes**
- `_same_knowledge` compare la phrase source, l'énoncé qui contient la réponse, et le concept + section. Il ignore la **liste** et la **section seule**, et le contrôle concept + section saute quand les plafonds sont levés.
- Aucun **score de qualité** dans le tri : une question aux distracteurs absurdes passe avant une bonne question « secondaire ».

**Mesures (24 quiz)**
- 20 paires de questions issues de la **même liste** ; 10 quiz ont 2 ou 3 questions sur la même liste.
- 3,5 parties différentes par quiz en moyenne ; 2,8 gabarits ; seulement 9 quiz sur 24 ont 8 questions.
- Dans 52 cas, la bonne réponse d'une question figure **parmi les options** d'une autre. Ce n'est pas toujours une fuite (un même terme peut servir de distracteur), mais c'est le cas quand le vrai / faux est montré à côté de ses frères (#32 → #33).

### Axe 4 — Validateur (`validator.py`)

- **Une seule couche** de codes E1–E21, sans regroupement ni « composant responsable ».
- Les **rejetées ne sont pas sauvegardées** avec leur contenu dans l'audit (seulement des comptes), d'où l'impossibilité d'analyser les faux rejets, dont E19.
- Ce qui passe mais ne devrait pas :
  - énoncé vide de sens (« ex: « would » ») ;
  - unité collée (« 2008 to ») ;
  - réponse qui est une étiquette ;
  - source en code ;
  - options identiques sauf l'étiquette (#84 – 85).
- **Faux rejets identifiés** : les 33 E10 d'évaluation ne sont pas des doublons au sens strict (réponses différentes). Leur énoncé est identique parce que le sujet est tronqué. Les corriger relève de l'axe 2, pas d'un assouplissement de E10.

### Axe 5 — Génération à partir des faits (`question_generator.py`)

- **87 % des phrases candidates sans question** (FACT 94 %). Un fait n'a que le trou, l'affirmation exacte et le vrai / faux :
  - le trou exige un **terme du vocabulaire** présent dans la phrase. Or le vocabulaire ne contient que les définitions des candidates, les concepts vus 2 fois et les sigles ;
  - l'affirmation et le vrai / faux exigent une **fausseté démontrée** (définition sœur ou valeur chiffrée).
- **`_NUM_UNIT`** (testé) :

  | Texte | Lecture actuelle |
  |---|---|
  | « until 15 December 2008 to provide » | **2008 + « to »**, pris pour l'unité téraoctet française « To » |
  | « figures 15 to 27 » | 15 to |
  | « 3 to 6 weeks » | 3 to |
  | « 2008. » | rien |
  | « toutes les 5 minutes. » | 5 **sans unité** (point final) |
  | « 5 GB », « 30 % », « 2.5 hours », « 10 seconds » | corrects |

  Comme « to » est pris pour l'unité, les garde-fous « intervalle » et « année » ne s'appliquent plus : c'est l'origine exacte des questions cassées #95 et #96.
- « **Complétez cette étape** » est déclenché par `knowledge_type == "PROCESS"`, donc par les faux infinitifs de l'axe 2.

### Axe 6 — Difficulté (`app/ml/difficulty.py` ; il n'existe pas d'autre `difficulty.py`)

- `prior_difficulty(phrase, type)` = type (DEFINITION 0, FACT / EVALUATION 1, PROCESS 2) + phrase de plus de 25 mots + chiffre ou symbole (`=>` compte) + au moins 2 sigles. Elle est calculée dans le prédicteur, **avant** la génération.
- La question finale **hérite** de la difficulté de sa phrase : ni le gabarit, ni les distracteurs, ni le nombre d'éléments à comparer ne comptent.
- Sur les 222 questions validées : 171 faciles. Les 25 moyennes ou difficiles choisies doivent leurs points au type (7 faux PROCESS) et aux chiffres ou symboles (12).
- `empirical_difficulty` (taux de réussite lissé) existe mais n'est **pas utilisée** faute de réponses d'apprenants enregistrées par question.

### Axe 7 — Importance (`predictor.py`, `models/importance`)

- **Mesures (round 6, 3 cours jamais vus)** : F1 macro 0,735, κ 0,47, précision IMPORTANT 0,571 ; précision des 5 premières phrases de chaque cours 0,667, des 10 premières 0,567. Plafond probable : accord IA / humain de κ 0,57.
- **Cause des anecdotes retenues** :
  - les variables sont **locales à la phrase** (longueur, deux-points, gras…) ;
  - le top 10 % par cours ne tient pas compte des **parties** (une diapositive d'exemples peut fournir plusieurs candidates) ;
  - les sections d'exemples ne sont pas pénalisées.
- **Écartées avant même l'importance** : les éléments de liste de moins de 4 mots (566 sur 2 176) ; la génération les retrouve seulement par les questions structurelles.

### Axe 8 — Reformulation Ollama (`quality.StemRewriter`)

- Protections en place : guillemets gardés, réponse non révélée, ≤ 2 mots nouveaux, ≤ 30 mots, revalidation complète, retour à l'original en cas d'échec, `temperature 0`.
- **Jamais mesurée** : les compteurs existent (`rewriter.stats`, journal `quiz_stems`) et le fichier `<cid>_quiz_served.json` aussi, mais il n'y en a **aucun** dans `data/processed` (aucune génération par l'API depuis leur ajout). La version du modèle n'est pas enregistrée.

### Axe 9 — Intégration de `knowledge.py`

- **Disponible** : parties hiérarchiques, listes (ordonnées ou non) avec leurs éléments **même courts**, relations `sibling` / `defines` / `parent` / `compares` / `step_order`, traçabilité exacte.
- **À ne pas reprendre** : sa catégorisation (44 % sur le test humain).
- **Limite** : Docling n'est disponible que pour 3 cours ; ailleurs, les listes viennent de `structured_content` (puces conservées dans `marker`).

## 3. Solutions recommandées et tableau des modifications

Toutes les modifications sont **activables / désactivables** par un réglage de `config.py` (désactivé = comportement actuel strictement identique, vérifié par `compare_audit`). Aucun changement du JSON, des modèles, des jeux de données ; aucune règle E supprimée ; aucune bibliothèque ajoutée.

| # | Composant | Problème | Cause identifiée | Solution proposée | Fichiers | Risque | Métrique | Classe |
|---|---|---|---|---|---|---|---|---|
| D-1 | Distracteurs | 87 % « d'ailleurs », 40 % corrects | pas de préférence de proximité dans `q_definition`, `cloze`, `_fill` | **cascade** : même liste → même partie → même catégorie (même gabarit de réponse : terme défini / sigle / qualité) → même chapitre → cours, à l'aide des listes et sections de `knowledge.py` (rattachement par texte exact, déjà mesuré à 100 %) ; dans chaque palier, l'ordre actuel (contexte + sens) est conservé | distractor_generator, question_generator | moyen : certaines questions changent de distracteurs | % distracteurs corrects ; origine liste / partie | Amélioration importante |
| D-2 | Distracteurs | bruit dans le vocabulaire | règle des sigles, en-têtes « X : », concepts | exclure les sigles qui sont des mots courants en capitales (FR **et** EN) lorsqu'ils n'apparaissent que dans du code ou des commentaires ; en-têtes « X : » en mots-outils (« What follows », « Scope There ») ; concepts contenant un tiret long, « Appendix / Annexe », ou finissant par une virgule | distractor_generator | faible : un vrai sigle rare peut être perdu (liste blanche des sigles définis) | nombre de distracteurs « bruit » (28 aujourd'hui, IA) | Correction nécessaire |
| D-3 | Distracteurs | forme incompatible | contrôles limités aux trous | fonction unique `compatible(answer, cand, stem)` : même nature (sigle / nombre / nom / qualité / phrase), même nombre (pluriel « -s / -x » sur la tête), casse cohérente (minuscule / majuscule initiale), article du trou étendu à du / au / des / an / a ; appliquée à **tous** les gabarits | question_generator (+ E21 étendu, voir V-2) | faible | % « forme incompatible » (IA : 18) | Correction nécessaire |
| D-4 | Distracteurs | remplissage forcé | complément sans seuil | si moins de 3 candidats passent D-1 à D-3 : pas de question avec ce gabarit (repli sur le gabarit suivant) ; jamais de bruit pour compléter | question_generator | moyen : moins de questions (c'est voulu) | QCM avec ≥ 2 distracteurs corrects | Correction nécessaire |
| D-5 | Distracteurs | dépend d'Ollama | moteur non enregistré | enregistrer `semantic_engine` dans chaque question (champ interne, hors JSON servi) et dans le rapport ; signaler le repli | distractor_generator, quiz_service | nul | reproductibilité | Correction nécessaire |
| D-6 | Distracteurs | plausibilité ≠ distinction | un seul score | deux scores explicites : **plausibilité** = palier de la cascade + contexte ; **distinction** = 1 − sens (le seuil de synonyme existant) ; un candidat doit dépasser les deux | distractor_generator | moyen | calibration sur l'évaluation humaine | Expérimentale |
| T-1 | Listes | polarité perdue | en-têtes ignorés | polarité **héritée de l'en-tête de liste** (annonce « Avantages / Inconvénients / Limites : » détectée dans les listes de `knowledge.py`) lorsqu'aucun indice contraire ; « Problème(s) » n'est **pas** une polarité d'évaluation (élément en UNKNOWN pour les gabarits d'évaluation) | question_generator (`polarity`, `inline_polarity_items`, `evaluation_pool`) | moyen | polarité correcte sous en-tête (8 sur 9 fausses aujourd'hui) ; 0 question fausse d'évaluation | Correction nécessaire |
| T-2 | Type | négation | indice sans portée | négation (« ne… pas », « n'est pas », « not ») dans les 3 mots qui précèdent un indice d'avantage : l'indice ne compte pas | rules.py (copie locale des indices ; `feature_extraction.CUES` intact car utilisé par le modèle d'importance) | faible | #56 corrigé ; macro F1 type sur le test | Correction nécessaire |
| T-3 | Type | faux infinitifs | suffixe -er / -ir / -re, même en anglais | reprendre la règle de `knowledge._action` (anglais : liste `_EN_ACTIONS` seulement ; français : exclusion -aire / -oire / -ure / -eur / -ère et mots de liaison) sous un réglage `type_rules_v3` | rules.py | moyen : quelques vraies étapes perdues | faux positifs PROCESS (≥ 71 / 152) ; κ et F1 sur `type_test_v7.csv` | Correction nécessaire |
| T-4 | Type / génération | étiquettes prises pour des termes | `split_definition` | liste d'étiquettes (« but », « objectif », « entre », « détails », « annotation », « utilisation », « méthode for… ») + terme d'un seul mot-outil refusé ; `_DEF_VERB` : « are » seulement si le sujet est court et sans verbe modal (« are required to » refusé) | distractor_generator (`split_definition`, `_BAD_TERM`) | faible | questions avec réponse-étiquette (5 aujourd'hui) | Correction nécessaire |
| T-5 | Sujet | « Modèle de cycle » | `_title_concept` tronque | pour les gabarits d'évaluation, sujet = **titre complet de la partie** sans pagination « (3/3) » ni suffixes génériques ; questions d'un sujet ambigu refusées | question_generator (`_topic`, `_concept_of`) | faible | E10 d'évaluation (33) ; évaluations mélangées | Correction nécessaire |
| T-6 | Type | UNKNOWN | classification forcée | ne pas forcer : un élément sans indice suffisant garde FACT (comme aujourd'hui) mais **n'alimente pas** les gabarits d'évaluation ni « cette étape » | question_generator | faible | — | Amélioration importante |
| S-1 | Sélection | répétitions | `_same_knowledge` sans liste | même liste ou même partie = même connaissance (une question par liste tant qu'il reste d'autres parties ; plafond 2 par partie) ; fuite : refuser une question dont l'énoncé **ou l'affirmation montrée** (vrai / faux) apparaît en option d'une autre | quiz_service | moyen : quiz plus courts sur les petits cours | paires même liste (20) ; parties couvertes (3,5) | Correction nécessaire |
| S-2 | Sélection | pas de qualité | tri sans qualité | score explicite, voir § 3.1 | quiz_service | moyen | qualité moyenne des choisies (IA puis humain) | Amélioration importante |
| S-3 | Sélection | redondance | — | MMR (§ 3.1), comparé à S-1 seul ; gardé seulement s'il fait mieux | quiz_service | moyen | mêmes métriques | Expérimentale |
| V-1 | Validateur | une seule couche | — | **regrouper** les codes existants en 4 couches (tableau de correspondance, aucun renommage) et ajouter le composant responsable au rapport | validator | nul | rapport des rejets | Amélioration importante |
| V-2 | Validateur | casse non détectée | contrôles absents | nouveaux codes **E22** citation vide ou coupée (< 3 mots de contenu entre guillemets), **E23** nombre collé à une unité ambiguë (« 2008 to »), **E24** réponse étiquette ou mot-outil, **E25** source qui ressemble à du code, **E26** options identiques sauf l'étiquette, **E27** moins de 2 distracteurs compatibles (D-3) | validator | faible : faux rejets possibles → mesurés | questions cassées servies (7 aujourd'hui) | Correction nécessaire |
| V-3 | Validateur | faux rejets | — | relecture humaine d'un échantillon de rejetées, par code | (outil) | nul | taux de faux rejets par code | Amélioration importante |
| V-4 | Validateur | rejetées non gardées | audit sans contenu | `audit_quiz` enregistre les rejetées avec code, énoncé et options ; permet d'identifier le rejet E19 du PC | scripts/audit_quiz.py | nul | — | Correction nécessaire |
| G-1 | Génération | `_NUM_UNIT` | « to » unité, point final | « To / TB » seulement en majuscule et pas en anglais devant un nombre ou un verbe ; point final accepté ; intervalle « X to Y » reconnu comme borne ; année seule refusée même suivie d'une unité ambiguë | distractor_generator (`_NUM_UNIT`), question_generator | faible | #95 – 96 ; tests des cas listés | Correction nécessaire |
| G-2 | Génération | « Complétez cette étape » | type PROCESS faux | formulation « étape » seulement si l'élément appartient à une liste **ordonnée d'actions** (`knowledge.py`), sinon formulation neutre | question_generator | faible | — | Correction nécessaire |
| G-3 | Génération | 87 % sans question | cible de trou trop restreinte | cible de trou : un terme **défini n'importe où dans le cours** ou sujet d'un élément de liste (pas seulement les candidates) ; jamais un mot-outil, un sujet de tout le cours ou un mot présent ≥ 30 % des phrases | question_generator | élevé : risque de trous faciles | taux de génération **et** taux strict (les deux) | Amélioration importante |
| G-4 | Génération | faits sans fausseté | — | fausseté démontrée par un **frère de la même liste** (même forme « X : D ») déjà en place ; l'étendre aux listes de `knowledge.py` (les éléments courts écartés aujourd'hui) | question_generator | moyen | vrai / faux et affirmations valides | Expérimentale |
| G-5 | Génération | matrice type → gabarit | — | appliquer la matrice du § 3.2 **avec les gabarits existants** ; pas de nouveau gabarit de comparaison dans cette mission (ce serait une fonctionnalité) | question_generator | moyen | diversité des gabarits ; taux strict | Amélioration importante |
| DF-1 | Difficulté | difficulté de la phrase | `prior_difficulty` | difficulté de la **question** par règle explicite, voir § 3.3 ; l'ancienne valeur est gardée dans un champ interne pour comparaison | difficulty.py (nouvelle fonction), question_generator | moyen | accord avec la difficulté perçue humaine (κ) | Amélioration importante |
| I-1 | Importance | classement non mesuré | — | mesurer Precision@8, NDCG@8 et MAP du classement actuel sur les 203 phrases du round 6 (sans rien changer) | script d'évaluation | nul | P@8, NDCG@8 | Correction nécessaire |
| I-2 | Importance | anecdotes | top 10 % sans parties | **re-classement sans réentraînement** : quota par partie et pénalité explicite des parties « Exemple(s) / Autres exemples / Cas », renvois et chiffres d'exemples, appliqués au score du modèle | predictor (sélection des candidates) | moyen | P@8 sur le round 6 ; questions anecdotiques | Amélioration importante |
| I-3 | Importance | variables locales | — | variables de contexte (§ 2, axe 7) **avec réentraînement** | train_importance | élevé | F1, P@8 | À reporter (autorisation nécessaire) |
| R-1 | Reformulation | jamais mesurée | — | exécuter la génération par l'API sur les 31 cours ; compter reformulées / acceptées / refusées / indisponibles ; enregistrer le nom et l'empreinte (digest) du modèle Ollama | quality.py (champ interne), outil | nul | comptes | Correction nécessaire |
| R-2 | Reformulation | apport inconnu | — | évaluation **A/B en aveugle** original contre reformulé (outil r3 adapté) ; reformulation désactivée par gabarit si elle n'apporte rien | outil | nul | préférence humaine, sens conservé | Amélioration importante |

### 3.1 Score de sélection proposé (S-2, S-3)

Pour une question validée `q` :

```
Q(q) = 0,35·I(q) + 0,35·D(q) + 0,15·P(q) + 0,15·C(q)  − pénalités
```

- **I** : score d'importance du modèle (déjà calculé, 0 – 1), car c'est la mesure la plus validée (AUC 0,81).
- **D** : qualité des distracteurs = part des distracteurs issus des paliers liste / partie (D-1) et compatibles (D-3). C'est le premier défaut mesuré, d'où son poids égal à I.
- **P** : 1 si gabarit et type sont cohérents (matrice § 3.2), 0,5 sinon.
- **C** : clarté mesurable = 1 − (avertissements W1 / W3 présents) − énoncé de plus de 30 mots.
- **Pénalités** : partie d'exemples (− 0,2), réponse chiffrée d'un exemple (− 0,2).

Les poids sont un **point de départ justifié, pas un résultat**. Ils seront comparés à 2 variantes (I seul ; D seul) sur les questions déjà notées par toi ; on garde la variante qui maximise le taux de questions acceptables au sens strict.

**MMR** (S-3) : choisir `q` qui maximise `λ·Q(q) − (1 − λ)·max sim(q, choisies)`, avec sim = 1 (même liste), 0,7 (même partie), 0,5 (même concept), 0 sinon, et λ ∈ {0,5 ; 0,7}. Il n'est gardé que s'il fait mieux que S-1 + S-2 sur les métriques de redondance **sans baisser** la qualité.

### 3.2 Matrice type → gabarits existants (G-5)

| Connaissance (indice exigé) | Gabarits autorisés |
|---|---|
| Définition « X : D » / « X est un D » | definition_term, definition_meaning, true_false / statement (si frère qui contredit) |
| Fait avec un terme défini ailleurs | cloze_term |
| Valeur chiffrée **avec unité** | cloze_number, statement (valeur unique, sans « environ ») |
| Avantage / inconvénient (indice, en-tête ou titre) | evaluation_*, evaluation_not_* (≥ 3 du même sujet) |
| Procédure : liste **numérotée d'actions** | order_steps ; cloze « étape » |
| Élément (catégorie) | association_* |
| Exemple, renvoi, question, annonce de liste, UNKNOWN | aucun gabarit |

### 3.3 Difficulté de la question (DF-1)

```
score = opération + proximité + charge + forme
opération : rappel nom ↔ définition 0 · trou 1 · association 1 · avantage / inconvénient 1 · « n'est PAS » 2 · ordre 2
proximité : distracteurs tous frères (même liste / partie) +1 ; tous « d'ailleurs » −1
charge    : ordre de ≥ 5 étapes +1 ; énoncé > 25 mots +0,5
forme     : (supprimé) chiffre, sigle ou symbole ne comptent plus, sauf cloze_number (+0,5)
EASY ≤ 0,5 < MEDIUM ≤ 1,5 < HARD
```

Les seuils seront calés sur la difficulté perçue de l'évaluation r3 (64 questions), en validation croisée par cours. La difficulté empirique remplacera cette règle dès qu'il y aura assez de réponses d'apprenants.

## 4. Dépendances entre composants

```
T-2 / T-3 / T-4 / T-5 (compréhension) ──► G-2, polarité (T-1) ──► questions d'évaluation, E10
D-1 … D-4 (distracteurs) ──► V-2 (E27) ──► S-2 (score D) ──► DF-1 (proximité)
G-1 (_NUM_UNIT) ──► cloze_number, falsifications chiffrées, E23
V-4 (rejetées journalisées) ──► V-3 (faux rejets), diagnostic E19
I-1 (mesure) ──► I-2 (re-classement) ──► nombre de candidates ──► G-3
knowledge.py (listes / parties) ──► D-1, T-1, G-2, S-1, I-2
```

Conséquences sur ton ordre de priorité :
- **G-1 et T-4 / T-5** sont de petites corrections dont dépendent les distracteurs (forme des réponses) et les évaluations : je propose de les faire **avec** l'étape 1.
- **V-4** passe en tête : c'est un outil de mesure, il ne change aucune question.

## 5. Risques de régression

| Changement | Risque | Parade |
|---|---|---|
| D-1 / D-4 | moins de questions sur les petits cours ; quiz plus courts | mesuré ; pas de remplissage par du bruit (préférence explicite de la mission) |
| T-3 | vraies étapes perdues (« Récupère ») | test sur `type_test_v7` + liste des PROCESS perdus relue |
| T-1 | en-tête mal détecté → polarité forcée à tort | polarité héritée seulement sans indice contraire ; sinon UNKNOWN |
| G-3 | trous faciles ou sans réponse unique | taux strict surveillé ; réglage désactivable |
| S-1 / S-2 | quiz moins complets | % de quiz à 8 suivi à côté de la qualité |
| V-2 | faux rejets | revue humaine des rejetés par code (V-3) |
| DF-1 | déplacement de la répartition sans gain réel | jugé uniquement sur l'accord avec l'humain |
| Tous | dépendance à Ollama | chaque mesure faite **avec et sans** Ollama |

## 6. Plan d'expérimentation

1. **Référence figée** :
   - `audit_apres_C_pc2.json` (avec Ollama) et une exécution **sans** Ollama ;
   - `eval_r3_humain.csv` dès que tu l'as rempli ;
   - le résultat de `eval_auto` comme signal.
2. **Une étape = un réglage** : désactivé, `compare_audit` doit donner IDENTIQUES ; activé, on mesure.
3. **Mesures par étape** :
   - automatiques : génération, rejets, origine des distracteurs, répétitions, couverture, fuites ;
   - `eval_auto` : se devine, options seules, suspecte ;
   - **évaluation humaine différentielle** : seules les questions qui **changent** sont présentées, en A/B aveugle (ancienne contre nouvelle version). C'est moins long qu'une évaluation complète.
4. **Séparation développement / test** : les règles sont réglées sur les 28 autres cours ; les 3 cours de test (Chap2_Hadoop, 1.Langage SQL, DeepLearningIntro) sont rapportés à part et jamais utilisés pour décider.
5. **Traçabilité** : chaque rapport d'audit enregistre l'empreinte des fichiers du module, les réglages actifs, le moteur sémantique, le modèle Ollama et la date.
6. **Arrêt** : une étape avec régression non expliquée (questions acceptables en baisse, nouvelle question fausse) n'est pas validée.

## 7. Métriques de validation (référence → objectif)

| Dimension | Métrique | Référence | Objectif |
|---|---|---|---|
| Distracteurs | corrects (IA puis humain) | 48 % (IA) | ≥ 75 % |
| | QCM avec ≥ 2 distracteurs corrects | 55 / 115 (IA) | ≥ 80 % |
| | issus de la même liste / partie | 13 % | à suivre (pas un but en soi) |
| | bruit / forme incompatible / pourrait être juste | 28 / 18 / 13 (IA) | ↓ |
| Compréhension | questions fausses | 6 (IA) | 0 |
| | faux positifs PROCESS | ≥ 71 / 152 | ↓, sans perdre de vraies étapes |
| | macro F1 / κ type (`type_test_v7`) | 0,42 | ≥ référence |
| | polarité sous en-tête | 1 / 9 correcte | ≥ 8 / 9 |
| Sélection | paires même liste | 20 | ≤ 5 |
| | parties par quiz | 3,5 | ↑ |
| | quiz à 8 questions | 9 / 24 | à suivre (pas au détriment de la qualité) |
| Validation | questions cassées servies | 7 (IA) | 0 |
| | faux rejets par code | inconnu | mesuré |
| Génération | phrases candidates avec au moins un gabarit applicable | 13 % (207 / 1 558) | ↑ sans baisse du taux strict |
| | questions acceptables au sens strict | 32 % (IA) | ↑ (humain) |
| Difficulté | κ avec la difficulté perçue | inconnu | mesuré, > 0 |
| Importance | Precision@8, NDCG@8 (round 6) | non mesurés | mesurés, puis ↑ |
| Reformulation | acceptées / refusées / indisponibles ; préférence A/B | non mesurés | mesurés |
| Global | quiz identiques réglages désactivés ; fonctionnement sans Ollama ; JSON ; E1–E21 présents | — | vérifiés à chaque étape |

## 8. Proposition d'ordre d'exécution (après ton accord)

| Étape | Contenu | Pourquoi à ce moment |
|---|---|---|
| 0 | V-4 (rejetées journalisées), I-1 (mesure du classement), R-1 (comptes de reformulation), D-5 (moteur enregistré) | mesures seulement, aucune question ne change |
| 1 | Distracteurs : D-2, D-3, D-4, puis D-1, avec G-1 et T-4 | premier défaut mesuré ; G-1 et T-4 corrigent la forme des réponses |
| 2 | Listes et type : T-1, T-2, T-3, T-5, T-6, G-2 | supprime les 6 questions fausses connues et les 33 E10 d'évaluation |
| 3 | Sélection : S-1, puis S-2, puis S-3 (expérimental) | a besoin du score D de l'étape 1 |
| 4 | Validateur : V-1, V-2, V-3 | protège contre ce qui reste |
| 5 | Génération : G-3, G-5, puis G-4 (expérimental) | augmente l'offre une fois la qualité assurée |
| 6 | Difficulté : DF-1 | a besoin des distracteurs (proximité) et de l'évaluation humaine |
| 7 | Importance : I-2 ; I-3 seulement avec ton autorisation de réentraîner | |
| 8 | Reformulation : R-2 | |

`knowledge.py` est intégré **au fil de ces étapes** (D-1, T-1, G-2, S-1, I-2), chaque fois derrière son propre réglage, jamais d'un bloc.

**Décisions attendues de ta part** : valider (ou modifier) cet ordre ; autoriser ou non les nouveaux codes E22 – E27 ; confirmer que I-3 (réentraînement) reste reporté.
