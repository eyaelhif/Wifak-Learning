# Module Data Science — Génération et adaptation automatique de quiz

**Projet : Wifak Learning — contexte bancaire (100 % local, aucune API d'IA externe)**

Ce document décrit l'architecture, le dataset, les modèles et la feuille de route
du module de génération/adaptation de quiz. Tout s'exécute localement : aucun
contenu de cours n'est envoyé vers un service externe.

---

## 1. Analyse de l'existant (réutilisé, non réécrit)

Le microservice Python `ocr-ai-service` (FastAPI) est le **service Data Science**
de l'architecture. Composants réutilisés tels quels :

| Composant existant | Rôle réutilisé |
|---|---|
| `OCRService.extract_document()` | PDF → texte + pages + langue |
| `CourseStructureAnalyzer.analyze()` | Texte → `structured_content` : liste de `TextBlock` (type, titre, page, gras, niveau de liste, position…) |
| `TextBlock` (schemas/course.py) | Porte déjà les **features structurelles** et la **traçabilité** |
| `KeywordService` (KeyBERT + MiniLM) | Extraction de concepts, distracteurs |
| `storage/` + `analysis_path()` | Analyses sauvegardées en JSON → **source du dataset** |
| `quiz_service.py` (extractif) | Base du moteur de génération à templates (Phase 8) |

Conséquence : le dataset et le feature engineering **partent du `structured_content`
déjà produit**, sans relancer l'OCR ni dupliquer de logique.

---

## 2. Architecture cible

```
Angular (wifak-frontoffice)
   ↓  REST
Spring Boot (back-office)
   ↓  REST
Python Data Science Service  (ocr-ai-service, FastAPI)
   → OCR (existant) → NLP → ML → Quiz Engine → Analytics
```

Structure de code (dans `ocr-ai-service/`) :

```
app/
├── services/        EXISTANT (OCR, structure, keyword) — inchangé
├── nlp/             preprocessing.py, feature_extraction.py, concept_extraction.py, dataset_schema.py, build_dataset.py
├── ml/              train_importance.py, train_knowledge_type.py, train_difficulty.py, predictor.py, evaluation.py
├── quiz/            question_generator.py, distractor_generator.py, validator.py
├── analytics/       mastery.py, weak_concepts.py, adaptive_engine.py
└── api/v1/routes/   datascience.py  (nouveaux endpoints)
data/{raw,processed,datasets}/
models/{importance,knowledge_type,difficulty}/
notebooks/          dataset_analysis, preprocessing, training, evaluation
```

Endpoints REST (ajoutés à `api_router`, sans toucher `/courses`) :

- `POST /analyze-course` — PDF/texte → phrases classées (importance, type, difficulté, concept)
- `POST /generate-quiz` — cours → QCM (traçable)
- `POST /evaluate-answer` — enregistre une réponse
- `POST /update-user-performance` — met à jour la maîtrise par concept
- `GET  /user-performance/{userId}` — analytics
- `GET  /weak-concepts/{userId}` — concepts faibles

---

## 3. Dataset (Phase 1 — IMPLÉMENTÉ)

Une ligne = une phrase d'un cours. Fichier : `data/datasets/annotation_v1.csv`.
Généré par `app/nlp/build_dataset.py` depuis les analyses de `storage/`.

**Dictionnaire des colonnes**

*Traçabilité* (chaque question restera reliable au cours) :
`row_id`, `course_id`, `section_id`, `section_title`, `page`, `block_type`.

*Texte* : `text` (phrase originale, jamais modifiée).

*Features structurelles* : `char_count`, `word_count`, `is_title`, `is_bold`,
`indent_level`, `has_number`, `has_definition_cue`, `position_in_section`,
`position_in_course`.

*Suggestions automatiques* (heuristiques, à corriger par l'annotateur, pour
accélérer le travail) : `importance_suggested`, `knowledge_type_suggested`,
`difficulty_suggested`, `concept_suggested`.

*Labels à annoter* :
- `importance` ∈ {IMPORTANT, NON_IMPORTANT}
- `knowledge_type` ∈ {DEFINITION, FACT, PROCESS, COMPARISON, ADVANTAGE, DISADVANTAGE, APPLICATION}
- `difficulty` ∈ {EASY, MEDIUM, HARD}
- `concept` (texte libre court)

**Audit des données (réalisé sur les données réelles, avant correction)**

| Constat | Mesure | Correction appliquée |
|---|---|---|
| Analyses répétées d'un même PDF (mise au point de l'OCR) | 100 analyses pour 15 fichiers ; 14 330 lignes dont **77 % de doublons** | 1 analyse par document (la plus récente) + dédoublonnage des phrases → **1 481 phrases uniques** |
| Phrases coupées entre deux blocs OCR | **313 / 1 253** paires de blocs consécutifs (25 %) | Reconstruction dans le dataset (même type, même page, pas de ponctuation finale, suite en minuscule) ; colonne `n_merged_blocks` |
| Titres non reconnus | types réels `chapter_title` / `subchapter_title` | `is_title` corrigé → 247 titres |
| Fichiers non pertinents | images de test (`test-ocr.png`) ; documents RH/assurance (Staff Privacy Notice, Life And Disability DUE) | exclus (`--exclude "Privacy,DUE"`) |
| Texte commençant par « = » (ex. « => make up… ») | 25 phrases de l'échantillon | forcé en texte brut dans l'Excel (pas de formule / injection) |

Pourquoi c'est important : sans dédoublonnage, une même phrase se retrouverait
dans le train ET le test → **fuite de données** et métriques artificiellement
gonflées. Le split train/test se fera en plus **par document** (`source_file`).

Corpus retenu : 11 documents de cours, **1 224 phrases uniques** (EN 825 / FR 399), dont 224 titres.
Échantillon d'annotation : 600 phrases, stratifié par document et par type suggéré,
annoté avec un **outil d'annotation local** (`data/datasets/annotation_tool.html`, généré par
`app/nlp/annotation_tool.py`) : une phrase à la fois avec son contexte, boutons et raccourcis
clavier (valeurs contraintes → aucun label mal orthographié), sauvegarde automatique, export
CSV (`annotation_sample_v1_labeled.csv`). Aucune donnée ne quitte le poste. Une version
Excel avec listes déroulantes est aussi fournie.
Les suggestions heuristiques (marqueurs lexicaux) classent ~95 % des phrases en
FACT : elles ne détectent que les marqueurs explicites. C'est la **baseline**
que les modèles ML (entraînés sur les labels humains) devront dépasser.

**Protocole d'annotation : annotation assistée par IA + validation humaine en aveugle**

1. *Grille écrite* (`docs/ANNOTATION_GUIDELINES.md`) : définition opérationnelle de
   chaque label, règles de décision (ex. « un titre est toujours NON_IMPORTANT »).
2. *Annotation assistée* : les **1 224 phrases** ont été étiquetées en suivant la
   grille, phrase par phrase avec son contexte, par un assistant IA utilisé
   **pendant le développement** sur les supports de cours fournis par l'autrice
   (`annotator = ai-assisted`). En production, aucune donnée ne quitte le
   système : les modèles entraînés sont 100 % locaux.
3. *Validation humaine en aveugle* : 100 phrases (30 NON_IMPORTANT + 10 par type,
   réparties entre documents, ordre mélangé) sont ré-annotées par un humain **sans
   voir** les labels existants (`app/nlp/validation.py prepare`,
   `validation_tool.html`).
4. *Accord inter-annotateurs* : kappa de Cohen par label (`validation.py
   agreement` → `validation_report.md`), interprété sur l'échelle de Landis & Koch.
5. *Jeu de test de référence* : les 100 phrases validées par l'humain
   (`gold_test_v1.csv`) sont exclues de l'entraînement et servent à l'évaluation
   finale des modèles ; les désaccords sont listés pour arbitrage.

**Résultat de l'annotation (dataset v1 : `annotation_v1_labeled.csv`)**

| Label | Répartition |
|---|---|
| importance | IMPORTANT 632 · NON_IMPORTANT 592 |
| knowledge_type (IMPORTANT) | FACT 253 · DEFINITION 148 · PROCESS 74 · ADVANTAGE 55 · DISADVANTAGE 40 · APPLICATION 36 · COMPARISON 26 |
| difficulty (IMPORTANT) | MEDIUM 364 · EASY 192 · HARD 76 |
| concepts distincts | 246 |

Classes déséquilibrées sur le type (FACT ≈ 10× COMPARISON) et la difficulté (HARD
minoritaire) : à traiter en phase 5/6 (pondération des classes, métriques macro).

**Baseline à battre (règles lexicales `*_suggested` vs labels)**

| Tâche | Règles | Classe majoritaire |
|---|---|---|
| importance | 51,7 % | 51,6 % |
| knowledge_type | 42,4 % | 40,0 % |
| difficulty | 51,9 % | — |

Les règles ne font pas mieux que prédire toujours la classe majoritaire : elles
ne voient que les marqueurs explicites. C'est la justification de l'approche
supervisée.

**Validation round 1 (grille v1) → grille v2 → dataset v2**

| Label | n | Accord brut | κ de Cohen | Landis & Koch |
|---|---|---|---|---|
| importance | 96 | 64,6 % | 0,341 | passable |
| knowledge_type | 36 | 36,1 % | 0,251 | passable |
| difficulty | 36 | 47,2 % | −0,06 | aucun accord |

(3 phrases exclues : l'annotatrice avait vu le label de l'IA ; `validation.py agreement --exclude-ids`.)

Analyse (`validation_report.md`) : 31 désaccords d'importance sur 34 dans le même
sens (IA trop large sur les fragments, étiquettes, détails d'études) ; types
spécifiques contre FACT ; difficulté non reproductible.

Décisions :
1. **Grille v2** (`docs/ANNOTATION_GUIDELINES.md`, EN ; copie FR `_fr.md`) : test de
   la question + sujet identifiable + table d'exclusions ; types par tests ordonnés
   avec indice explicite obligatoire ; testée à blanc sur les 100 phrases du round 1
   (phrases ambiguës : 27 → 19 → causes corrigées).
2. **Difficulté retirée de l'annotation** : estimation a priori par règle explicite,
   puis mesure empirique sur les réponses des apprenants (taux de réussite).
3. **Dataset v2** (`annotation_v2_labeled.csv`, `annotator = ai-assisted-v2`) :
   1 224 phrases ré-annotées avec la grille v2. IMPORTANT 461 / NON_IMPORTANT 763 ;
   FACT 208 · DEFINITION 106 · PROCESS 69 · ADVANTAGE 37 · DISADVANTAGE 26 ·
   COMPARISON 10 · APPLICATION 5. Le v1 est conservé tel quel.
   COMPARISON et APPLICATION sont trop rares pour être appris seuls : à traiter en
   phase 5 (regroupement de classes ou exclusion, justifié par les métriques).
4. **Validation round 2** : 50 nouvelles phrases en aveugle (22 NON_IMPORTANT + types
   stratifiés), aucune phrase du round 1 (`--exclude`), outil avec badge TITRE et
   sans difficulté (`validation_tool_v2.html` → `validation_report_v2.md`).
   C'est ce round, et non les 100 phrases ayant servi à écrire la grille, qui mesure
   honnêtement la fiabilité de la v2.

**Validation round 2 (grille v2, 50 phrases nouvelles)**

| Label | n | Accord brut | κ de Cohen | Landis & Koch |
|---|---|---|---|---|
| importance | 50 | 62,0 % | 0,281 | passable |
| knowledge_type | 11 | 81,8 % | 0,768 | substantiel |

Le type est devenu fiable (0,25 → 0,77 ; n faible). L'importance reste en désaccord
**systématique** : 17 désaccords sur 19 dans le même sens (IA IMPORTANT, humaine
NON_IMPORTANT) ; principale cause : éléments de liste dont le sujet n'est que dans
le titre de section (7), puis nom + outils (2), étapes de TP / commandes (2).

Décision : l'annotatrice humaine est la référence. **Grille v2.1** : le sujet doit
être nommé dans la phrase ; nom + outils, étapes de TP / configuration, annonces
de liste (« : ») et analogies → NON_IMPORTANT ; types inchangés. Les 461 phrases
IMPORTANT de la v2 ont été revues (seul changement possible : IMPORTANT → NON).
**Dataset v2.1** (`annotation_v2_1_labeled.csv`) : IMPORTANT 273 / NON_IMPORTANT 951 ;
FACT 107 · DEFINITION 86 · PROCESS 44 · ADVANTAGE 14 · DISADVANTAGE 12 ·
COMPARISON 7 · APPLICATION 3.

Contrôles (optimistes, car la v2.1 a été écrite à partir du round 2) : κ importance
sur le round 2 = 0,58. Sur le round 1, κ = 0,26 : le round 1 avait été annoté avec
la grille v1, dont la définition de l'importance était différente. Conséquence
pour l'évaluation finale : les labels d'importance du round 1 ne sont pas
comparables ; le jeu de test humain de l'importance sera formé des rounds 2 et 3
(ou des 100 phrases du round 1 ré-arbitrées avec la v2.1).

**Round 3** : 30 phrases nouvelles (aucune des rounds 1 et 2), 15 NON_IMPORTANT +
15 IMPORTANT selon la v2.1 → `validation_tool_v3.html` → `validation_report_v3.md`.
C'est la mesure honnête de la v2.1.

**Résultat du round 3 (grille v2.1, 30 phrases nouvelles)**

| Label | n | Accord brut | κ de Cohen | Landis & Koch |
|---|---|---|---|---|
| importance | 30 | 76,7 % | 0,533 | modéré |
| knowledge_type | 9 | 44,4 % | 0,262 | passable (n très faible) |
| importance, rounds 2 + 3 | 80 | 81,2 % | 0,570 | modéré |
| knowledge_type, rounds 2 + 3 | 18 | 66,7 % | 0,571 | modéré |

Progression de l'importance : 0,34 (v1) → 0,28 (v2) → **0,53 (v2.1)**. Les itérations
de grille s'arrêtent ici (risque de sur-ajustement à de petits échantillons).
Entraînement sur `annotation_v2_1_labeled.csv` ; évaluation finale contre les labels
humains des rounds 2 et 3 (80 phrases, exclues de l'entraînement).

---

## 3 bis. Phases 2 à 4 — preprocessing, features, modèle d'importance

**Phase 2 — preprocessing** (`app/nlp/preprocessing.py`). Chaque règle corrige un
artefact mesuré sur les 1 224 phrases : césures FR (« aug- menter », 25 phrases),
trait d'union parasite EN (« pre- training », 5), puces (104), flèches (11), URL (16),
pictogrammes (33), gras Markdown (7), ligatures (2), citations [Auteur, année] (8).
Élisions françaises séparées (« d'un » → « d », « un »), nombres → `<num>`, URL → `<url>`.
Pas de lemmatiseur : corpus bilingue et technique ; la morphologie est captée par les
n-grammes de caractères. Le texte original n'est jamais modifié (traçabilité).

**Phase 3 — features** (`app/nlp/feature_extraction.py`). Trois familles activables :
TF-IDF mots (1-2 grammes, sans mots vides), TF-IDF caractères (3-5, `char_wb`),
48 features explicables (structure du TextBlock, forme du texte, indices de la grille
v2.1, indices du titre de section). Pipeline scikit-learn picklable ; `row_from_block`
adapte un bloc OCR d'un nouveau cours au même format.

**Phase 4 — importance** (`app/ml/train_importance.py`, `run_train_importance.bat`).
Protocole fixé à l'avance : 80 phrases du test humain (rounds 2 + 3) exclues ;
hold-out 80/20 **par document** ; sur les 80 %, CV GroupKFold (5 plis par document)
de 24 configurations (LogReg C ∈ {0.3, 1, 3, 10}, LinearSVC C ∈ {0.1, 0.3, 1},
RandomForest 400 arbres × 3 jeux de features), classes pondérées ; critère F1 macro.

Résultats (exécution de contrôle, scikit-learn 1.8 ; l'exécution locale avec 1.6.1
peut varier légèrement — le rapport de référence est `models/importance/report.md`) :

| Évaluation | F1 macro | κ |
|---|---|---|
| CV par document (modèle retenu : LogReg C=10, mots + structure) | 0,629 ± 0,074 | 0,29 |
| CV aléatoire (mêmes cours en train et test), pour comparaison | 0,768 | 0,54 |
| Hold-out 20 % (3 cours jamais vus) | 0,584 | 0,17 |
| Baseline classe majoritaire (hold-out) | 0,415 | 0 |
| Test humain (80 phrases, cours déjà vus) — modèle vs humaine | 0,755 | 0,51 |
| Référence : annotation IA v2.1 vs humaine (mêmes phrases) | 0,784 | 0,57 |

Enseignements :
- **Ablation** : mots + structure (0,63) > structure seule (0,59) > tout (0,52) > texte
  seul (0,49). Les n-grammes de caractères font sur-apprendre le vocabulaire propre à
  chaque cours et dégradent la généralisation à un cours nouveau.
- **Généralisation** : l'écart CV aléatoire / CV par document (κ 0,54 → 0,29) montre
  que la difficulté principale est le changement de cours (vocabulaire, taux de phrases
  importantes de 4 % à 58 % selon le cours).
- Sur les cours déjà vus, le modèle approche l'accord de l'annotation de référence
  avec l'humaine (κ 0,51 vs 0,57).
- Pistes : plus de cours annotés (le levier principal), représentations sémantiques
  locales (sentence embeddings multilingues, sans API externe), calibration du seuil.
  Un essai de filtrage du vocabulaire aux termes présents dans ≥ 2 cours n'a pas
  amélioré la CV (0,626 vs 0,629) et n'a pas été retenu.

## 3 ter. Phase 5 — type de connaissance

**Schéma de classes** (règle fixée avant l'entraînement : une classe est apprise seule
si elle a ≥ 15 exemples, ≈ 3 par pli). Sur 245 phrases IMPORTANT : FACT 103,
DEFINITION 77, PROCESS 41, ADVANTAGE 11, DISADVANTAGE 8, COMPARISON 3, APPLICATION 2
→ 4 classes : DEFINITION, FACT (+ COMPARISON, APPLICATION), PROCESS, EVALUATION
(ADVANTAGE + DISADVANTAGE ; la polarité est retrouvée par règle pour les questions).

**Candidats** : les 24 modèles supervisés de la Phase 4 (LogReg en solveur lbfgs,
multiclasse) et le **système à règles de la grille v2.1** (`app/ml/rules.py`, tests
ordonnés sur les indices explicites), évalués avec le même protocole.

| Évaluation | Règles de la grille | Meilleur supervisé (LogReg C=0,3, mots + structure) |
|---|---|---|
| CV par document, F1 macro | **0,416** ± 0,10 | 0,345 ± 0,14 |
| Hold-out (3 cours jamais vus), F1 macro / κ | **0,562 / 0,645** | 0,418 / 0,446 |
| Test humain (23 phrases), κ | **0,312** | 0,245 |
| Référence : annotation IA v2.1 vs humaine (18 phrases), κ | 0,605 | |

**Décision (par les métriques) : le système à règles est déployé** (`models/knowledge_type/model.joblib`,
même interface qu'un modèle scikit-learn) ; le meilleur modèle supervisé est conservé
pour comparaison (`model_supervise.joblib`).

Pourquoi le ML perd ici : 245 exemples pour 4 classes (19 seulement pour EVALUATION),
des cours très différents (CV aléatoire 0,55 contre 0,33 par document), et des labels
définis par la grille à partir d'indices explicites, que les règles codent
directement. Le ML ne pourrait faire mieux qu'avec beaucoup plus d'exemples : le
pipeline est prêt pour être réentraîné quand le dataset grandira (`run_train_knowledge_type.bat`).
Limite connue des règles : PROCESS est mal détecté (F1 25 % en CV) ; les consignes à
l'impératif ne sont pas encore repérées. C'est une piste d'amélioration.

## 3 quater. Phases 6 et 7 — difficulté et classification d'un nouveau cours

**Phase 6 — difficulté** (`app/ml/difficulty.py`). Pas de modèle supervisé : le label
n'est pas reproductible (κ ≈ 0 au round 1). Deux mesures séparées :
- *a priori*, règle explicite à points : type (DEFINITION 0 — mémoriser ; FACT et
  EVALUATION 1 ; PROCESS 2 — retrouver un ordre), phrase de plus de 25 mots (+1),
  chiffre ou formule (+1), au moins deux sigles techniques (+1) ; 0-1 = EASY,
  2 = MEDIUM, ≥ 3 = HARD. Sur les 273 phrases IMPORTANT : EASY 178, MEDIUM 78, HARD 17 ;
- *empirique*, indice de difficulté de la théorie classique des tests (part de bonnes
  réponses), lissé vers le taux attendu du niveau a priori (EASY 0,8 / MEDIUM 0,6 /
  HARD 0,4) avec un poids de 5 réponses fictives ; p ≥ 0,70 = EASY, p < 0,45 = HARD.
  Exemple : 3 bonnes réponses sur 10 à une question a priori EASY → p = 0,47 → MEDIUM.

**Concepts** (`app/nlp/concept_extraction.py`). Règles dans l'ordre : « X : explication »,
sujet d'une définition (« X est un… »), partie spécifique du titre de section
(« Création d'un projet - Job Jenkins » → « Job Jenkins »), sigle, nom propre.
Évaluation contre les concepts annotés (273 phrases IMPORTANT) : correspondance exacte
31 %, partielle 46 %, contre 16 % / 27 % pour l'heuristique initiale (sigle / nom propre).
Limite : les concepts restent approximatifs ; ils servent au suivi de maîtrise, où une
notion un peu large reste utilisable.

**Phase 7 — prédicteur** (`app/ml/predictor.py`, `run_classify_course.bat`). Lit une
analyse de `storage/results` (le code OCR n'est pas modifié), reconstruit les phrases avec
exactement la même fonction que le dataset (`build_dataset._rows_for_course`), puis :
importance + probabilité (modèle Phase 4) → type + sous-type (règles Phase 5, polarité
avantage / inconvénient) → difficulté a priori → concept. Chaque phrase garde sa
traçabilité (course_id, section, page, texte original). Sorties dans `data/processed/` :
JSON (pour l'API et la génération de questions), CSV et une page HTML de relecture.
Modèles chargés une seule fois (singleton `CoursePredictor.load()`), classification
d'un cours de ~120 phrases en < 0,1 s.
Attention : les 11 cours actuels ont servi à l'entraînement ; la qualité réelle sur un
cours nouveau est celle mesurée par la CV par document (Phase 4).

## 3 quinquies. Phases 8 et 9 — génération et validation des questions

**Génération** (`app/quiz/question_generator.py`, `run_generate_quiz.bat`). Aucun modèle
génératif : des gabarits par type, remplis avec le texte du cours ; au plus une question
par phrase IMPORTANT, avec repli sur un autre gabarit si le premier ne s'applique pas.

| Type | Gabarit | Réponse | Distracteurs |
|---|---|---|---|
| DEFINITION (« X : … », « X est un … ») | « Quel terme correspond à la description suivante ? » (terme masqué dans la description) | X | autres termes définis du cours, les plus proches en contexte |
| EVALUATION (inconvénient / avantage) | « Laquelle est un inconvénient (avantage) de C ? » | la phrase | phrases de polarité opposée **sur le même sujet** (vraies, mais pas des inconvénients) ; sinon repli sur une phrase à compléter |
| FACT, PROCESS | phrase à compléter | nombre (+ unité) ou terme du cours | variantes numériques ; termes du cours de même nature, proches en contexte, absents de la phrase |

Vocabulaire des distracteurs (`app/quiz/distractor_generator.py`) : termes définis, sigles
(les mots anglais en capitales des diapositives, comme INPUT, sont exclus s'ils existent
aussi en minuscules), concepts présents au moins deux fois dans le cours. Un terme est
représenté par le TF-IDF (n-grammes de caractères) des phrases où il apparaît ; le choix
se fait par similarité cosinus avec la phrase de la question. Les mots courants isolés
ont été retirés après relecture (ils donnaient des distracteurs de nature différente).
Chaque question garde : course_id, sentence_id, section, page, texte source, concept,
type, difficulté, explication citant le cours.

**Validation** (`app/quiz/validator.py`). Rejet si : question vide (E1), moins de 4 options
(E2), réponse absente ou multiple (E3), options en double (E4), distracteur qui contient
la réponse (E5), trou absent ou réponse visible (E6), distracteur présent dans la phrase
source (E7), traçabilité incomplète (E8), option vide ou trop longue (E9), question en
double ou quasi identique (E10), sigle développé dans la phrase (E11, « _____ – Singular
Value Decomposition »), trou dans une énumération (E12, « (_____, RAM, disque) » : un autre
élément de la même catégorie serait aussi juste). Avertissements : réponse nettement la plus longue (W1), nombres
et texte mélangés (W2), indice lexical dans la question (W3).

Résultats sur deux cours réels :

| Cours | Phrases IMPORTANT | Questions générées | Validées | Rejets | Avertissements |
|---|---|---|---|---|---|
| Docker (FR) | 25 | 22 | 17 | E12 × 2, E6 × 2, E10 × 1 | W3 × 3, W1 × 1 |
| Word Embeddings (EN) | 35 | 11 | 8 | E11 × 2, E7 × 1 | W3 × 1 |

Correction après relecture de l'annotatrice : une question « inconvénient des VMs » avait pour
distracteurs trois avantages des *conteneurs* ; la réponse se devinait au sujet. Les distracteurs
doivent désormais porter sur le même sujet (titre de section ou concept) ; la même relecture a
conduit à la règle E12.

Le cours Docker, riche en définitions « X : … », donne beaucoup de questions ; le cours
Word Embeddings, fait de phrases techniques sans terme défini, en donne peu : la
couverture dépend de la forme du cours. Limites observées : phrases
source coupées par l'OCR ; la relecture humaine des avertissements reste utile.

## 3 sexies. Phases 10 à 12 — suivi de l'apprenant, quiz adaptatif, learning analytics

**Journal des réponses** (`app/analytics/store.py`) : base SQLite locale
(`storage/analytics/answers.sqlite`, module standard de Python) ; une ligne par réponse, avec
la traçabilité de la question (cours, phrase, page, concept, type, difficulté a priori).

**Maîtrise par concept** (`app/analytics/mastery.py`). v1 : taux de réussite lissé (2 réponses
fictives à 50 %) et pondéré par la récence (demi-vie 14 jours). Limite : une réussite à une
question facile (ou au hasard, 1 chance sur 4) y compte autant qu'une réussite à une question
difficile. Version retenue : estimation de Rasch (théorie de la réponse à l'item) avec hasard
g = 0,25, difficulté b = −1 / 0 / +1 (EASY / MEDIUM / HARD), récence dans la vraisemblance,
a priori N(0, 1) ; score = σ(θ̂). Niveaux : UNKNOWN, WEAK (< 0,5), LEARNING, MASTERED
(≥ 0,8 et au moins 2 réponses récentes). **Concepts faibles** (`weak_concepts.py`) : WEAK, puis
« à consolider » (LEARNING < 0,65), avec les pages du cours liées aux questions ratées.

**Quiz adaptatif** (`app/analytics/adaptive_engine.py`) : quotas WEAK 50 % / LEARNING 20 % /
UNKNOWN 20 % / MASTERED 10 % (redistribués si un groupe est vide) ; difficulté cible (faible →
EASY puis MEDIUM ; non évalué et en cours → MEDIUM, la plus informative ; maîtrisé → HARD) ;
difficulté empirique dès 5 réponses ; une question réussie il y a moins de 24 h est exclue ;
au plus 2 questions par concept ; ordre croissant de difficulté ; chaque choix est expliqué
(« concept faible (Docker Machine, score 0,37) → question EASY (a priori) »).

**Learning analytics** (`app/analytics/learning_analytics.py`) : par apprenant, réussite
globale, par type, par difficulté, maîtrise par concept, concepts faibles, progression par
jour et moyenne glissante ; par cours, analyse des questions (p, difficulté empirique vs a
priori, discrimination point-bisériale, alerte si discrimination négative).

**Évaluation par simulation** (`app/analytics/simulate.py`, `run_simulation.bat`), faute de
vrais apprenants. 150 apprenants simulés (Rasch + 25 % de hasard ; apprentissage +0,15 après
une erreur corrigée, +0,05 après une réussite), 6 sessions de 8 questions, mêmes apprenants
pour les deux politiques ; **moyenne ± écart-type sur 5 répétitions** (un premier essai sur un
seul tirage donnait des écarts qui disparaissaient en changeant de tirage).

| Mesure | Banque réelle — adaptatif | Banque réelle — aléatoire | Synthétique — adaptatif | Synthétique — aléatoire |
|---|---|---|---|---|
| Questions sur des concepts réellement faibles | 46,0 % ± 0,6 | 43,8 % ± 1,0 | 41,2 % ± 2,8 | 41,3 % ± 2,6 |
| Spearman maîtrise estimée (Rasch) ↔ vraie | 0,365 ± 0,025 | 0,418 ± 0,017 | 0,369 ± 0,027 | 0,404 ± 0,023 |
| Spearman v1 (réussite lissée, sans difficulté) | 0,352 ± 0,024 | 0,404 ± 0,014 | 0,373 ± 0,022 | 0,387 ± 0,021 |
| Spearman taux brut | 0,357 ± 0,024 | 0,389 ± 0,015 | 0,342 ± 0,029 | 0,351 ± 0,024 |
| Concepts faibles : précision / rappel | 56 % / 52 % | 60 % / 58 % | 49 % / 62 % | 52 % / 60 % |
| Gain de maîtrise des concepts initialement faibles | +0,186 ± 0,004 | +0,176 ± 0,003 | +0,255 ± 0,006 | +0,239 ± 0,002 |

(Banque réelle : 25 questions validées, 24 concepts ; synthétique : 20 concepts × 6 questions.)

Lecture honnête :
- **Estimation de la maîtrise** : la version tenant compte de la difficulté (Rasch) fait un peu
  mieux que la v1 et que le taux brut, de façon constante, mais la corrélation reste modérée
  (≈ 0,4) : avec ~2 réponses par concept et 25 % de hasard, l'information est faible.
- **Ciblage** : le quiz adaptatif pose un peu plus de questions sur les concepts réellement
  faibles sur la banque réelle (+2 points, au-delà du bruit), pas sur la banque synthétique.
  L'estimation est trop imprécise pour cibler beaucoup mieux que le hasard.
- **Compromis** : en concentrant les questions, l'adaptatif couvre moins de concepts, ce qui
  réduit la qualité d'estimation globale (exploration / exploitation).
- **Gain de maîtrise** : légèrement meilleur avec l'adaptatif (+6 % et +7 %, au-delà du bruit),
  mais cette mesure dépend de l'hypothèse d'apprentissage.
- Levier principal : plus de questions par concept (la banque réelle en a souvent une seule).
- Paramètres fixés à l'avance, non réglés sur la simulation. Un défaut de reproductibilité a été
  corrigé (ordre d'un ensemble Python dans la répartition des quotas). À refaire sur de vraies
  réponses (mêmes fonctions).

## 3 septies. Intégration dans l'application : un quiz pour chaque nouveau cours

À chaque analyse d'un PDF (`CourseAnalysisService.analyze_upload`), le quiz du cours est
maintenant produit par le module Data Science. Code existant modifié en place, sans
changer l'API ni le schéma de réponse (`QuizQuestion` : question, options, correct_answer,
explanation, difficulty) :

- `course_analysis_service.py` : passe en plus à `QuizGenerator.generate` le
  `structured_content`, la langue, l'identifiant du cours et le nom du fichier ;
- `quiz_service.py` : trois moteurs, dans l'ordre, chacun optionnel :
  1. module Data Science (classification → gabarits → validation) ; choix de 8 questions
     réparties sur tout le cours, d'abord celles sans avertissement ; l'explication cite
     la page et la section ;
  2. générateur extractif existant (`ml/quiz_qg`), pour compléter si le cours donne moins
     de 8 questions ;
  3. repli historique (concept ↔ phrase).
  Une erreur ou une dépendance absente (modèles non entraînés, bibliothèque manquante)
  fait passer au moteur suivant : l'analyse d'un cours n'échoue jamais à cause du quiz.
- La banque complète de questions validées est sauvegardée dans
  `data/processed/<course_id>_quiz.json` (+ page HTML de relecture et phrases classées),
  pour le quiz adaptatif.
- `run_backend.bat` limite les threads de calcul (OpenBLAS), comme les autres scripts.

Corrections après le premier test dans l'application (cours LectureSentimentAnalysis_Intro,
8 questions toutes justes par rapport au PDF, mais 5 sur la même page, une question sur les
objectifs du cours et un faux terme « annotating data in opinions ») :
- choix des 8 questions à tour de rôle entre les pages, au plus 2 par page (plafond levé
  seulement si la banque du cours n'a pas assez de pages différentes) ;
- garde-fou de la grille après le modèle d'importance : phrases des sections « méta »
  (« At the end of the course », objectifs du cours, plan, références…) et phrases
  d'objectifs (« You will… ») → NON_IMPORTANT (`importance_rule = meta_section`) ;
- un groupe commençant par un verbe en -ing (« annotating data… is a difficult task »)
  n'est plus pris pour un terme défini.

Testé hors ligne sur des analyses réelles : Docker → 8 questions du module DS ; un document
qui n'en donne que 6 → complété par les moteurs suivants ; modèles absents ou ancien appel
sans `structured_content` → repli sans erreur.

### Amélioration de la qualité et de la variété du quiz (retour utilisateur)

**Constat** (quiz généré dans l'application pour « LectureSentimentAnalysis_Intro ») : 6 questions sur 8
étaient du même gabarit (« Quel terme correspond à… »), 5 venaient de la même diapositive (p. 17),
et la dernière, complétée par l'ancien moteur extractif, était illisible (« Complétez : ## _____ analysis… »).
**Diagnostic sur les données du cours** : le modèle d'importance ne garde que 11 phrases sur 118 ;
l'essentiel du diaporama est fait de **listes structurées**, pas de phrases complètes :
`Hate-speech (emotion)`, `Sarcasm detection (interpersonal stance)`,
`Multi-class classification (fear, anger, joy)`, `ML advantages` / `ML drawback` suivis de puces.

**Changements** (toujours sans modèle génératif, tout vient du texte du cours) :

| Ajout | Principe | Exemple (cours Intro) |
|---|---|---|
| `definition_meaning` | sens inverse de `definition_term` : « Que désigne X ? » ; distracteurs = définitions d'autres termes, d'abord de la même section, jamais une description d'avantage | « What does “Mood” refer to? » |
| `association_category` | listes « élément (catégorie) » : ≥ 3 éléments et ≥ 3 catégories différentes dans la même section ; distracteurs = les autres catégories de la liste (complétées seulement par des termes **définis** du cours) | « Sarcasm detection » → interpersonal stance |
| `association_examples` | listes « terme (exemples) » : distracteurs = les autres termes de la liste, complétés seulement par des expressions du cours de **même nom tête** | « fear, anger, joy » → Multi-class classification (option : Text classification) |
| avantages / inconvénients listés | puces sous un sous-titre court (« ML advantages », « ML drawback ») ajoutées au réservoir des questions d'évaluation | « Which is an advantage of ML? » |
| phrases secondaires | phrases non retenues mais les mieux notées (score ≥ 0,10, ≤ 25 % du cours), passées après les phrases IMPORTANT | |
| `_pick_spread` | au plus 2 questions par page, 3 par gabarit (levé seulement si nécessaire), **jamais deux fois la même bonne réponse** | |
| anciens moteurs | secours uniquement si le module DS ne produit **aucune** question : un quiz plus court plutôt qu'une question illisible | |

**Filtres ajoutés** (chacun motivé par un cas réel observé) : étiquettes numérotées (« Task#2 »),
mots de diapositive (« Définition », « ILLUSTRATION », « PRACTICE », « drawback »), termes coupés
(« Rules that », parenthèse non fermée), définitions coupées par la mise en page (se terminant par un
mot-outil : « qui gère les »), puces OCR fusionnées (« target I The model »), formules (« m − 1 »,
« doc 1 » : un indice n'est pas un fait), terme présent dans sa propre définition, échange d'un sigle
contre une expression dans « laquelle est exacte ? », terme en tête / dans une énumération / dans un
nom composé pour les phrases à trous secondaires.

**Résultat** (mêmes analyses stockées, 13 cours ; gabarits distincts dans le quiz de 8 questions) :

| Cours | Avant | Après |
|---|---|---|
| LectureSentimentAnalysis_Intro | 7 questions DS (6 `definition_term`, 5 sur la p. 17) + 1 question illisible | 8 questions sur 6 pages, 6 gabarits différents, aucune question des anciens moteurs |
| DevOps 3 – Docker | 7 `definition_term` sur 8 | `definition_term`, `definition_meaning`, évaluation (inconvénient) |
| Autres cours | — | 5 à 8 questions ; 0 pour les documents sans contenu de cours exploitable (`test-ocr.png`, formulaire d'assurance) |

**Deuxième test dans l'application** (nouvel upload du même cours, OCR amélioré entre-temps) :
3 questions sur 8 restaient mauvaises. Diagnostic sur `aa542fdb…_classified.json` :

| Question | Cause prouvée | Correction |
|---|---|---|
| « Kirobo: the Japanese robot who left _____ » → 18 | la ligne est coupée par la mise en page (la suite « months in space » est ailleurs) | un nombre nu en fin de ligne sans ponctuation = ligne coupée (`_truncated`, `_cloze_target`) |
| « Lab Sequential Model for NLP - Matthieu Labeau » | section « Presentation of the course. Master X » : organisation du cours | `_META_SECTION` étendu (présentation du cours, équipe pédagogique, programme, notation) |
| « You will master sequential models for _____ » | phrase d'objectif ; le garde-fou méta n'était appliqué qu'aux phrases prédites IMPORTANT, or celle-ci était une phrase secondaire | garde-fou appliqué à **toutes** les phrases |

Le nouvel OCR découpe correctement les listes (« Hate-speech (emotion) » sur sa propre ligne), mais le
jeu de données écarte les lignes de moins de 4 mots : les questions sur les listes n'étaient donc plus
générées. Elles lisent désormais directement les blocs OCR (`structure_lines`), sans changer le jeu de
données ni les modèles. Résultat sur ce même upload : 8 questions sur 6 pages, aucune des 3 questions fautives.

**Troisième test** (« LectureSentimentAnalysis_HybridMethods ») : 3 bonnes questions, 5 à revoir.

| Question | Problème | Correction |
|---|---|---|
| « What does “Synonyms” refer to? » avec l'option « Set of synonyms » | un distracteur contient le terme interrogé : piège, pas connaissance | distracteurs contenant un mot du terme refusés |
| « … is a meronym of building » → window | « window » est un EXEMPLE (mot courant, cité une fois), pas une notion | forme « x is a … » avec un mot courant en minuscules cité une seule fois = exemple (`_weak_term`) ; exclu aussi des distracteurs |
| « Chunking » → « NP (Noun Phrase) = DET ADJ NN ADJ » | motif / formule, pas une définition | `_formula` : « = » ou ≥ 50 % de mots en capitales |
| « Hedging appropriately » → « A pragmatic competence. » | affirmation (terme finissant par un adverbe), pas une définition | terme en « -ly » refusé |
| « (SOURCE/TARGET/_____) » → APPR | trou dans une énumération à barres obliques | E12 et `_term_position_ok` étendus à « / » |
| (vu en re-test) « ‘accident’ _____ probability » avec l'option 150 % | un pourcentage > 100 s'élimine sans réfléchir | distracteurs de pourcentage bornés à [0, 100] |

Limite assumée : sur un diaporama très fragmenté, le quiz peut compter moins de 8 questions ;
c'est volontaire (qualité avant quantité) et la banque complète reste dans `data/processed/<id>_quiz.json`.

### Amélioration du modèle d'importance : réduire la variance (ensemble)

**Constat** (courbe d'apprentissage affichée par `train_importance`) : F1 d'entraînement ≈ 0,99 pour toute
taille de données, F1 de validation 0,48 → 0,63. Le modèle (TF-IDF mots + 48 features, C = 10) peut
mémoriser des phrases qu'il a déjà vues : ce n'est pas un bug, c'est le signe d'une **forte variance**. La
validation monte encore avec les données (+0,15) et varie beaucoup d'un cours à l'autre
(de 0,42 sur SonarQube, 4 % de phrases importantes, à 0,80 sur l'Intro).

**Essais**, tous dans le même protocole (validation croisée GroupKFold par document sur les 80 %,
sélection sur la CV uniquement ; hold-out et test humain jamais utilisés pour choisir) :

| Technique | F1 macro CV | Retenu ? |
|---|---|---|
| référence : régression logistique C = 10, mots + structure | 0,629 ± 0,074 | — |
| régularisation plus forte (C = 0,03 / 0,1 / 0,3) | 0,507 / 0,561 / 0,607 | non : l'écart train/validation baisse mais la validation aussi |
| pénalité L1 (sélection de features), C = 1 | 0,640 ± 0,096 | non (gain < ensemble) |
| seuil de décision optimisé par CV interne | 0,613 – 0,628 | non |
| features de contexte (phrases voisines, taille de section, rang dans le cours) | 0,613 – 0,620 | non |
| gradient boosting (HistGB) sur la structure seule | 0,606 ± 0,072 | non |
| **vote souple : rég. logistique (mots + structure) + forêt aléatoire (structure)** | **0,659 ± 0,093** | **oui** |
| vote souple : rég. logistique + HistGB | 0,656 ± 0,076 | non (égalité, F1 un peu plus bas) |

Les ensembles ont été ajoutés comme candidats **après** avoir observé la variance ; ils sont sélectionnés
par la même règle (meilleur F1 macro en CV). Code : `app/ml/ensemble.py`.

**Résultats du modèle retenu** (évalués une seule fois, après le choix) :

| | avant (rég. logistique) | après (ensemble) |
|---|---|---|
| CV par document, F1 macro | 0,629 | 0,659 |
| hold-out (3 cours jamais vus), F1 macro / κ | 0,584 / 0,172 | 0,624 / 0,257 |
| hold-out, AUC ROC | — | 0,759 |
| test humain (80 phrases), F1 macro / κ | 0,755 / 0,513 | 0,779 / 0,559 |
| test humain, AUC ROC | — | 0,870 |

**Plafond** : les labels d'entraînement (annotation IA, grille v2.1) ne sont d'accord avec l'annotatrice
humaine qu'à F1 macro 0,784 (κ 0,570). Le modèle atteint 0,779 sur les mêmes phrases, soit 99 % de ce
plafond : il n'est pas possible d'obtenir des scores « excellents » (> 0,9) avec ces labels. Les leviers
restants sont les données : plus de cours annotés (la courbe d'apprentissage monte encore) et des labels
validés par un humain (réduire le bruit des labels).

### Round 4 — vérification humaine des labels d'entraînement (`app/nlp/relabel.py`)

381 phrases relues en aveugle (critères fixés avant la relecture : toutes les IMPORTANT de l'IA, les
NON_IMPORTANT que le modèle juge probablement importantes, 30 témoins ; test humain exclu).

| Groupe | n | label IA confirmé | corrigé |
|---|---|---|---|
| A. IA = IMPORTANT | 245 | 102 (42 %) | 143 (58 %) |
| B. IA = NON, modèle ≥ 0,5 | 104 | 87 (84 %) | 17 (16 %) |
| C. témoins | 30 | 30 (100 %) | 0 |

Constat : l'annotation IA sur-étiquette IMPORTANT. Après correction, IMPORTANT passe de 273 à 147 phrases
(22 % → 12 %). Aux rounds 2 + 3, l'annotatrice confirmait 64 % des IMPORTANT de l'IA (18/28) : le
critère du round 4 est plus strict. Les F1 avant / après ne sont donc **pas comparables** (la cible a
changé) ; sur les 80 phrases du test (labels inchangés), la mesure sans seuil progresse : AUC ROC
0,870 → 0,896, AUC-PR 0,778 → 0,843, précision IMPORTANT 65 % → 85 % (rappel 74 % → 48 %, le modèle
suit le critère plus strict). L'accuracy du hold-out (88,5 %) n'est pas un bon indicateur : la classe
majoritaire seule obtient 87,7 %.

**Round 5 (préparé)** : ré-annotation en aveugle des 80 phrases du test, pour mesurer l'accord
intra-annotateur (même personne, deux moments) et évaluer avec le même critère que l'entraînement
(`gold_test_v5.csv`, l'ancien test reste affiché pour comparaison).

**Conséquence pour le quiz** : avec un label IMPORTANT plus rare (2 à 4 % sur certains cours), le quiz
ne s'appuie plus sur le seul label : `predictor.py` marque comme candidates les phrases IMPORTANT **et**
les 10 % du cours les mieux classées par le modèle (`quiz_candidate`, `candidate_rule = top_rank`),
ce qui correspond à la qualité mesurée du modèle (AUC, précision@k par cours).

### Challenge du modèle d'importance (après le round 4) — `app/ml/experiments_importance.py`

Toutes les pistes, même protocole : validation croisée par cours **répétée** (5 répartitions
aléatoires des cours × 5 plis) sur les 80 % d'entraînement (917 phrases, 91 IMPORTANT, 8 cours).
Constat de départ : un seul découpage en plis donnait 0,632 à la référence, la moyenne de 5
découpages 0,597 — avec si peu de phrases IMPORTANT, un découpage peut favoriser un modèle par
chance. `train_importance` confirme donc désormais les 6 meilleurs candidats par CV répétée.

| Piste | Configuration | F1 macro (CV répétée) |
|---|---|---|
| référence | vote rég. log. (mots + structure) + boosting (structure) | 0,597 ± 0,042 |
| plongements lexicaux pré-entraînés (spaCy fr/en `*_md`, locaux) | seuls / + structure / vote | 0,499 / 0,576 / 0,599 |
| vocabulaire transversal (mots présents dans ≥ 4 cours) | rég. log. / vote avec boosting | 0,630 / 0,654 |
| structure seule | rég. log. / boosting / **vote rég. log. + boosting** | 0,627 / 0,635 / **0,663 ± 0,029** |
| (essais précédents, sans gain) | contexte des phrases voisines, seuil optimisé par CV interne, boosting plus profond | ≤ 0,63 |

**Enseignements** :
- l'importance d'une phrase dépend de sa **forme et de sa place** (titre, « X : … », liste,
  indices de définition…), pas de son **sujet** : les plongements lexicaux (sens des mots) seuls
  font à peine mieux que le hasard, et les mots propres à un cours font sur-apprendre le thème ;
- n'apprendre que le vocabulaire commun à plusieurs cours (« définition », « permet », « étape »)
  corrige en grande partie ce défaut (0,567 → 0,630 pour la rég. log.) ;
- le modèle retenu (règle fixée : à égalité, le plus simple) : **vote rég. logistique + gradient
  boosting, tous deux sur les 48 features de structure** ; écart train/validation réduit
  (0,99 → 0,83 en F1 d'entraînement).

Évaluation finale (une fois, après le choix) :

| | avant (vote mots + structure) | après (vote structure) |
|---|---|---|
| CV répétée, F1 macro | 0,620 | **0,659** |
| hold-out (3 cours jamais vus) : F1 / κ / AUC | 0,686 / 0,374 / 0,755 | 0,679 / 0,363 / **0,779** |
| hold-out : rappel IMPORTANT | 36 % | **57 %** |
| test humain (80 phrases, rounds 2 + 3) : F1 / κ | 0,749 / 0,509 | **0,834 / 0,669** |
| test humain : AUC | 0,896 | 0,876 |

Sur le test humain, le modèle est désormais plus d'accord avec l'annotatrice (κ 0,669) que
l'annotation IA d'origine (κ 0,570).

Les embeddings de phrases Hugging Face (`app/nlp/embeddings.py`, sentence-transformers) restent
disponibles comme candidats si `install_embeddings.bat` est lancé ; au vu de ce résultat
(le sujet des phrases ne prédit pas l'importance), un gain important n'est pas attendu.

### Évaluation humaine de la qualité des quiz — round 1 (`app/quiz/evaluate_quiz.py`)

90 questions (les 8 questions qu'un étudiant voit, pour 14 cours), jugées en aveugle par l'annotatrice.
Acceptable = réponse correcte + question claire + utile. Seuils fixés AVANT de regarder les résultats :
≥ 95 % de réponses correctes, ≥ 80 % de questions acceptables sur des cours nouveaux.

| | n | acceptables [IC 95 %] | correctes |
|---|---|---|---|
| tous les cours | 90 | 73 % [63 – 81] | 90 % |
| cours nouveaux (jamais utilisés pour régler le générateur) | 27 | 63 % [44 – 78] | 81 % |
| cours vus pendant la mise au point | 63 | 78 % [66 – 86] | 94 % |

Par gabarit : définition → terme 88 %, terme → définition 86 %, phrase à trous (terme) 62 %,
affirmation exacte 57 %, **phrase à trous (nombre) 22 %**. Seuils non atteints : le générateur est fiable
sur les définitions, faible sur les nombres et les affirmations.

Limite de mesure : le critère « mauvaises réponses plausibles » a été compris à l'envers (0 donné aux
bonnes questions : 61 fois sur 66) ; il n'est pas interprétable au round 1. Libellé corrigé pour le round 2.

**Corrections tirées de ce round** (chacune liée à des questions jugées non acceptables) : nombres
interrogés seulement avec une unité (%, minutes, Go…) ; sections « Plan du cours / Plan module » exclues ;
définitions tronquées (« permet de configurer l’…. ») refusées ; termes génériques (« Intuition »,
« First approach ») refusés ; étiquettes numérotées (« STEP 1 »), lignes « Analogie », code (« # »,
« public String… ») exclus ; affirmations : échange seulement avec des termes définis ou cités ≥ 2 fois.
Sur les 24 questions non acceptables, 20 ne sont plus produites. Les 4 cours « nouveaux » ayant servi
à ces corrections, un round 2 sur **d'autres** cours nouveaux est nécessaire pour une mesure honnête.

## 3 octies. Chatbot du cours (onglet Outils → « Assistant IA »)

**Besoin** : un étudiant pose une question sur UN cours ; la réponse doit venir **uniquement** du
fichier de ce cours, avec la page, et le chatbot doit savoir dire « Je ne trouve pas cette
information dans ce cours. ». Tout est local : aucune donnée du cours ne sort de la machine.

**Choix : RAG hybride vérifié** (`app/chat/course_chatbot.py`), branché sur les routes existantes
`GET /courses/{id}/search` et `POST /courses/{id}/ask` (même contrat `AskResponse` /
`SearchResponse` : Spring Boot et Angular sont inchangés). L'ancien `VectorStoreService`
(faiss + sentence-transformers + QA transformers) n'était pas installé ni activé
(`enable_vector_index=False`) : la zone « Assistant IA » ne répondait pas.

| Étape | Méthode | Pourquoi |
|---|---|---|
| Index | lignes OCR recollées en unités logiques (texte inchangé), passages = section + blocs (≤ 700 car.), page, titre | la page et la section servent de citation |
| Recherche | BM25 (mots FR/EN sans mots vides, variantes de même racine, mots composés « k-means », « RandIndex ») + TF-IDF de n-grammes de caractères | exact sur les termes techniques, robuste aux fautes d'OCR ; pas de modèle à télécharger |
| Hors cours | **couverture** = part (pondérée IDF) des mots de la question présents dans le cours ; **score** = même part dans le meilleur passage ; seuils 0,5 / 0,5 | deux nombres explicables ; seuils réglés par balayage sur un jeu automatique |
| Phrases réponses | définition du sujet (« X : … », « X est … »), début de la section dont le titre est le sujet, phrases partageant le plus de mots rares ; plan et références pénalisés | réponse extractive = zéro invention |
| Rédaction (option) | Ollama local (`llama3.2`, température 0) reçoit les SEULS passages, doit citer [1], [2]… | réponse plus naturelle |
| Vérification | ≥ 75 % des mots de la réponse présents dans les passages (même racine), tous les nombres présents, citations valides ; sinon **repli extractif** | le modèle génératif ne peut pas ajouter de connaissance extérieure sans être rejeté |

Réglages `.env` : `CHAT_USE_LLM` (true/false), `CHAT_MODEL`, `CHAT_TIMEOUT` (60 s), `CHAT_TOP_K` (4).
Ollama éteint ou trop lent → réponse extractive automatiquement.

**Évaluation** (`python -m app.chat.evaluate_chatbot`, `run_evaluation_chatbot.bat` ; avec Ollama :
`run_evaluation_chatbot_llm.bat`) sur les 14 cours :

| Jeu | Dans le cours : a répondu | bonne page 1re source | bonne page top 3 | page citée correcte | Hors cours : refus correct |
|---|---|---|---|---|---|
| Manuel, écrit pendant la mise au point (61 + 24 questions) | 97 % [89–99] | 89 % [78–94] | 98 % [91–100] | 95 % [86–98] | 88 % [69–96] |
| Automatique (269 + 168 questions) | 100 % | 96 % | 99 % | 99 % | 98 % |

Honnêteté : (1) le jeu manuel a servi à repérer des erreurs pendant le développement : il est
optimiste ; il faut ajouter des questions écrites par quelqu'un d'autre (origine « nouveau » dans
`data/chat_eval/questions_manual.csv`), le rapport les sépare ; (2) les questions « dans le
cours » du jeu automatique sont fabriquées avec le même motif de définition que celui qui répond :
ce jeu mesure surtout la recherche et sert à régler les seuils.

**Limites connues** : recherche lexicale → pas de synonymes (« défis » ≠ « Challenges »,
« machines virtuelles » ≠ « VMs ») ; un mot absent mais secondaire fait refuser (« En quel langage
Jenkins est-il écrit ? ») et, à l'inverse, une question hors cours qui partage la plupart de ses mots
avec le cours est acceptée (« Quel est le prix de la version Entreprise de Docker ? » → passage le
plus proche) ; le texte des images (schémas des 3V du Big Data) n'est pas dans l'index. Piste :
plongements de phrases multilingues pour la recherche (déjà prévus dans `app/nlp/embeddings.py`).

### RAG vectoriel avec LlamaIndex (embeddings locaux, VectorStore sauvegardé)

**Ce qui change** : la RECHERCHE des passages. Le reste du chatbot (garde hors cours, réponse
d'Ollama vérifiée, repli sur les phrases exactes) ne change pas. Fichiers :
`app/chat/vector_index.py` (RAG), `app/chat/optimize_rag.py` (optimisation),
`models/rag/rag_config.json` (réglage retenu).

| Brique | LlamaIndex (llama-index-core) | Notre choix |
|---|---|---|
| Embeddings | `BaseEmbedding` → `OllamaLocalEmbedding` | calculés par Ollama sur la machine (`/api/embed`), aucune donnée envoyée dehors |
| Découpage (chunks) | `Document`, `SentenceSplitter`, `SentenceWindowNodeParser` | comparés : section, 40 mots, 80 mots, phrase + 2 voisines, page |
| Stockage | `VectorStoreIndex` + VectorStore **par défaut** (`SimpleVectorStore`), `storage_context.persist` / `load_index_from_storage` | `storage/vectorstores/<cours>/<modèle>__<découpage>/` (default__vector_store.json = embeddings, docstore.json, index_store.json, meta.json) ; recalcul automatique si l'analyse du cours change |
| Recherche | `VectorIndexRetriever` (dense), `BaseRetriever` (BM25 du chatbot), `QueryFusionRetriever` | comparées : lexicale, dense, hybride RRF, hybride par scores (α = 0,3 / 0,5 / 0,7) |

**Small-to-big** : les chunks servent à chercher ; le modèle de langage reçoit le passage-section
complet qui contient le chunk (texte exact du cours, avec page) — la vérification anti-invention
reste possible.

**Optimisation** (`run_optimisation_rag.bat`) : A. modèle d'embeddings (all-minilm, nomic-embed-text,
paraphrase-multilingual, bge-m3) ; B. découpage × méthode ; C. nombre de passages donnés au modèle
(plus petit k qui retrouve ≥ 95 % de ce que retrouvent 8 passages) ; D. garde hors cours (lexicale
seule, ou aussi « cosinus ≥ τ » pour les questions posées avec d'autres mots). Mesures : MRR,
hit@1, hit@3, rappel@k par page attendue, sur trois jeux de questions : `auto` (générées), `manuel`
(questions d'étudiant), `paraphrase` (30 questions écrites avec D'AUTRES mots que le cours :
« points faibles » pour « inconvénients », « défis » pour « Challenges »). Une paraphrase sur deux
(`paraphrase_test`) n'est jamais utilisée pour choisir : c'est la mesure honnête. Départage : à moins
de 0,01 du meilleur, le modèle le plus léger, le découpage puis la méthode les plus simples, la garde
la plus prudente. Si la recherche lexicale seule reste la meilleure, elle est retenue (résultat à
présenter tel quel).

Référence lexicale (avant embeddings) : sur les paraphrases, le chatbot ne répond qu'à 8 questions
sur 30 (la garde lexicale refuse : les mots ne sont pas dans le cours) et la bonne page n'est en
premier que pour 18 sur 30 — c'est ce que les embeddings doivent améliorer.

**Résultats** (LlamaIndex 0.12.3, 14 cours, `data/chat_eval/rag_optimisation.md`) :

| Recherche | Score de sélection | auto | manuel | paraphrase | **paraphrase_test** (jamais utilisé pour choisir) |
|---|---|---|---|---|---|
| lexicale (avant) | 0,864 | 0,954 | 0,825 | 0,812 | 0,548 |
| dense seule (paraphrase-multilingual, section) | 0,739 | 0,590 | 0,828 | 0,800 | 0,738 |
| hybride RRF (section) | 0,824 | 0,781 | 0,856 | 0,833 | 0,658 |
| **hybride par scores α = 0,5 (section) — retenu** | **0,898** | 0,918 | 0,859 | 0,917 | **0,699** |

(MRR : 1 = bonne page toujours en premier.) Modèle : paraphrase-multilingual (0,824 en hybride RRF
contre 0,812 nomic-embed-text et 0,810 all-minilm ; bge-m3 non testé, trop lourd pour la machine).
Lecture : (1) les embeddings seuls perdent les termes techniques exacts (HDFS, Dockerfile) ; les mots
seuls ratent les synonymes ; la fusion des deux est meilleure que chacun ; (2) la fusion par SCORES
bat la fusion par RANGS (RRF), qui traite une correspondance lexicale très forte comme une faible ;
(3) découper plus finement n'aide pas : une section de diapositive est déjà courte et cohérente
(40 / 80 mots, phrase + fenêtre : pas mieux, jusqu'à 3,5 fois plus de chunks) ; (4) top_k = 4
(rappel 98 % contre 100 % à 8) ; (5) garde hors cours « lexicale OU cosinus ≥ 0,6 » : répond à 95 %
des questions du cours (74 % avant) en refusant 95 % des questions hors cours (96 % avant) ;
sur `paraphrase_test`, le chatbot répond à 67 % des questions (27 % avant).
Limites : `paraphrase_test` ne compte que 15 questions (une question change le MRR d'environ 0,07) ;
25 configurations comparées sur les jeux de sélection -> leurs scores sont un peu optimistes, d'où le
jeu de test séparé ; paraphrase-multilingual tronque les textes à 128 tokens (début de section seul).

**Correction après test réel** (« Quels sont les avantages de Hadoop ? », réponse attendue p. 6
« Atouts de Hadoop ») : le RAG retenu classait la p. 6 seulement 4e, derrière le plan (p. 3, qui
contient « Atout Hadoop ») et des passages riches en « Hadoop ». Deux corrections, à re-mesurer par
`run_optimisation_rag.bat` : (1) les passages méta (plan, références, objectifs) sont écartés des
résultats, sauf si la question porte sur eux ; (2) nouvelle méthode `hybride_adaptatif` : si les mots
distinctifs de la question sont absents du cours (couverture < 0,5, ex. « avantages »), le score
lexical ne repose que sur des mots génériques (« Hadoop ») -> recherche par le sens seule ; sinon
fusion par scores. Dans ce cas (« paraphrase »), la réponse extractive est le début du passage trouvé
par les embeddings, et ce passage est donné en premier à Ollama.

**2e optimisation** (après ces corrections) : `hybride_adaptatif` retenu (section, α = 0,3, top_k = 3,
garde cosinus ≥ 0,6) ; sur `paraphrase_test`, MRR 0,830 contre 0,699 pour le réglage précédent et
0,548 pour la recherche lexicale seule. Cette exécution a révélé un défaut du garde-fou « méta »
existant (`app/ml/predictor.py`, partagé avec le quiz) : « notation » attrapait « Data AnNOTATION »
et « assessment » attrapait « RNN-LMs: Assessment » — 30 passages de contenu technique (cours
SentimentAnalysis_Data et Sequence_Modeling) étaient traités comme du plan ; corrigé (notation du
cours seulement). Effet aussi sur le quiz : les phrases de ces sections ne sont plus forcées
NON_IMPORTANT.

**Résultat final** (3e exécution, après la correction du filtre méta ; mêmes 14 cours, mêmes questions) :

| Recherche | Score de sélection | auto | manuel | paraphrase | **paraphrase_test** | hit@1 (moy.) |
|---|---|---|---|---|---|---|
| lexicale seule | 0,870 | 0,957 | 0,836 | 0,817 | 0,548 | — |
| dense seule (section) | 0,753 | 0,594 | 0,831 | 0,833 | 0,774 | 64 % |
| hybride RRF (section) | 0,828 | 0,772 | 0,867 | 0,844 | 0,662 | 72 % |
| hybride par scores α = 0,5 (réglage v1) | 0,902 | 0,915 | 0,869 | 0,922 | 0,720 | 83 % |
| **hybride adaptatif α = 0,3 (retenu)** | **0,918** | 0,938 | 0,867 | 0,950 | **0,830** | **87 %** |

Réglage retenu, identique à la 2e exécution (choix stable) : paraphrase-multilingual, découpage
« section », hybride adaptatif α = 0,3, top_k = 3 (rappel 96 % contre 100 % à 8), garde « lexicale OU
cosinus ≥ 0,6 » : répond à 95 % des questions du cours (74 % avec la garde lexicale seule) et refuse
97 % des questions hors cours (98 %). α = 0,5 est aussi bon (0,916 ; 0,863 sur paraphrase_test) :
l'écart est dans le bruit, la règle de départage a gardé α = 0,3.

Installation : `install_llamaindex.bat` (sauvegarde `pip freeze`, contraintes pour ne pas changer
numpy / scikit-learn / pydantic / fastapi…), `installer_modeles_embeddings.bat`, `tester_rag.bat`.
`CHAT_RAG=off` dans `.env` : retour à la recherche lexicale seule.

## 4. Feuille de route (phases)

| Phase | Contenu | Livrables |
|---|---|---|
| **1. Dataset** ✅ | Schéma + constructeur depuis `structured_content` + suggestions | `nlp/dataset_schema.py`, `nlp/build_dataset.py` |
| **2. Preprocessing NLP** ✅ | Nettoyage des artefacts OCR mesurés, normalisation, tokenisation FR/EN, mots vides ; texte original conservé | `nlp/preprocessing.py` |
| **3. Feature engineering** ✅ | TF-IDF mots / caractères + 48 features structurelles et lexicales, modulaire (ablation) | `nlp/feature_extraction.py` |
| **4. Modèle *importance*** ✅ | LogReg / SVM linéaire / RandomForest × features, CV par document + hold-out 80/20 + test humain, sauvegarde | `ml/evaluation.py`, `ml/train_importance.py`, `models/importance/` |
| **5. Modèle *type de connaissance*** ✅ | 4 classes (règle ≥ 15 exemples), 24 modèles supervisés vs règles de la grille ; **règles retenues** par les métriques | `ml/rules.py`, `ml/train_knowledge_type.py`, `models/knowledge_type/` |
| **6. *Difficulté*** ✅ | Plus annotée (κ ≈ 0) : règle a priori explicite, puis taux de réussite lissé (bayésien) sur les réponses | `ml/difficulty.py` |
| **7. Classification d'un nouveau cours** ✅ | Lit l'analyse OCR, mêmes phrases/features qu'à l'entraînement, importance + score, type + sous-type, difficulté, concept, traçabilité ; sorties JSON/CSV/HTML | `ml/predictor.py`, `nlp/concept_extraction.py` |
| **8. Génération de questions** ✅ | Gabarits par type (terme ↔ définition, avantage / inconvénient, phrase à compléter) + distracteurs du même cours, traçabilité complète | `quiz/question_generator.py`, `quiz/distractor_generator.py` |
| **9. Validation automatique** ✅ | 11 contrôles bloquants (E1-E11) + 3 avertissements (W1-W3), rapport des rejets | `quiz/validator.py` |
| **10. Concepts faibles** ✅ | Journal des réponses (SQLite local) ; maîtrise par concept = estimation de Rasch pondérée par la récence ; concepts faibles + pages à réviser | `analytics/store.py`, `analytics/mastery.py`, `analytics/weak_concepts.py` |
| **11. Quiz adaptatif** ✅ | Quotas par niveau de maîtrise, difficulté cible, difficulté empirique, anti-répétition, raison de chaque choix | `analytics/adaptive_engine.py` |
| **12. Learning analytics** ✅ | Apprenant (global, type, difficulté, concept, progression) ; analyse des questions (p, discrimination) ; évaluation par simulation | `analytics/learning_analytics.py`, `analytics/simulate.py` |

**Chaque phase** : (1) explication, (2) fichiers créés/modifiés, (3) code complet,
(4) test, (5) exemples d'E/S, (6) intégration avec la suivante.

---

## 5. Expérimentation (pour le rapport PFE)

Pour chaque modèle (phases 4–6), produire dans `notebooks/` :
statistiques du dataset, distribution des classes, comparaison des algorithmes
(Accuracy / Precision / Recall / F1), matrices de confusion, classification
reports, analyse d'erreurs, et **justification du choix du modèle final par les
métriques** (jamais un choix arbitraire). Modèles sauvegardés (`joblib`) pour ne
pas réentraîner à chaque requête ; script de réentraînement quand le dataset
grandit.

---

## 6. Conformité aux contraintes bancaires

- ✅ Aucune API d'IA générative externe ; aucun envoi de données de cours.
- ✅ 100 % local, modèles entraînables et évaluables sur la machine.
- ✅ Aucune connaissance inventée : distracteurs issus du même cours ; chaque
  question tracée jusqu'à `course_id` / `section_id` / `page`.
- ✅ Architecture modulaire, modèles sauvegardés, réentraînement prévu.
