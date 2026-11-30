# Couche de connaissances structurées : audit et proposition

Statut : **étapes A (audit) et B (proposition)**. Aucun fichier de code n'a été modifié.
L'implémentation (étape C) attend ta validation.

---

## Étape A — Audit

### A.1 Fichiers analysés

`app/ml/predictor.py`, `app/ml/rules.py`, `app/ml/difficulty.py`, `app/nlp/build_dataset.py`
(`_rows_for_course`, `merge_continuations`, `split_sentences`), `app/nlp/concept_extraction.py`,
`app/nlp/feature_extraction.py` (indices `CUES`, `SECTION_CUES`), `app/quiz/question_generator.py`,
`app/quiz/distractor_generator.py`, `app/quiz/validator.py`, `app/quiz/quality.py`,
`app/services/quiz_service.py`, `app/schemas/course.py` (`QuizQuestion`), ainsi que 31 analyses
réelles (`storage/results/*.json`, dernière analyse de chaque fichier).

### A.2 Responsabilités

| Composant | Rôle | Entrée → sortie |
|---|---|---|
| `build_dataset._rows_for_course` | Découpe le contenu structuré en phrases, avec indices (page, gras, retrait, position) | `structured_content` → lignes |
| `predictor.CoursePredictor` | Importance (modèle entraîné), type (règles), difficulté a priori, concept ; candidats au quiz | lignes → phrases classées |
| `rules.rule_type` | Type de connaissance (7 labels fins → 4 classes) | phrase → type |
| `question_generator` | Gabarits ; vocabulaire du cours ; lignes structurelles (`structure_lines`) pour les listes ; affirmations fausses prouvées | phrases classées + blocs → questions |
| `distractor_generator.CourseVocabulary` | Termes du cours (définis, concepts, sigles), contexte TF-IDF, proximité de sens | phrases → candidats |
| `validator` | Contrôles E1-E21, avertissements W1-W4, doublons (E10) | questions → questions valides |
| `quality` | Bruit OCR, réponses faibles, formulations, reformulation Ollama contrôlée | — |
| `quiz_service` | Orchestration, choix des 8 questions, reformulation revalidée, sauvegardes, moteurs de secours | analyse → `QuizQuestion` |

### A.3 Dépendances

```
quiz_service ─┬─> predictor ─┬─> build_dataset (phrases)
              │              ├─> rules ──> feature_extraction (CUES)
              │              ├─> difficulty
              │              └─> concept_extraction
              ├─> question_generator ─┬─> distractor_generator ─> preprocessing, feature_extraction
              │                       ├─> quality ─> distractor_generator (norm, sigles)
              │                       └─> predictor (_META_SECTION, pour structure_lines)
              ├─> validator ─> quality, question_generator (BLANK), distractor_generator (norm)
              └─> quality (StemRewriter -> Ollama, facultatif)
```

### A.4 Flux complet de génération

1. `quiz_service._generate_via_ds` reçoit **uniquement** `structured_content` (liste plate de blocs).
2. `predictor.classify` reconstruit les phrases (`_rows_for_course`), prédit l'importance, retient les
   candidats (phrases importantes + 10 % les mieux classées), puis calcule type, difficulté et concept.
3. `generate_questions` construit le vocabulaire du cours (`CourseVocabulary`), puis :
   - pour chaque candidat, essaie une chaîne de gabarits selon le type ;
   - pour les phrases secondaires, essaie « affirmation exacte » et « phrase à trou » ;
   - recalcule des lignes à partir des blocs (`structure_lines`) pour les questions sur les listes
     (associations, évaluations listées, remettre dans l'ordre).
4. `validate_quiz` applique E1-E21 et supprime les doublons.
5. `_pick_spread` choisit 8 questions ; la reformulation éventuelle est revalidée.

### A.5 Où le contexte du cours est perdu (mesuré sur 31 cours, 5 666 blocs)

| Perte | Mesure | Conséquence |
|---|---|---|
| **Éléments de liste courts supprimés** des phrases classées (moins de 4 mots ou 25 caractères) | **566 éléments de liste sur 2 176 (26 %)** | « Compilation. », « Image », « Léger » ne sont ni classés ni candidats ; seul `structure_lines` les revoit, avec d'autres identifiants |
| **Hiérarchie aplatie** : une phrase ne garde que le DERNIER titre | 165 titres de chapitre, 830 de sous-chapitre | Le chapitre d'une phrase est perdu dès qu'un sous-titre apparaît ; « notion parente » devinée par des tests de texte |
| **Marqueur de liste perdu** (« 1. », « • ») | présent dans 2 091 blocs de liste sur 2 176, absent des phrases | La numérotation (étapes) et l'appartenance à une même liste sont reconstituées après coup |
| **Appartenance à une liste** non représentée | — | Les « frères » (éléments d'une même liste) sont approchés par « même section » |
| **Tableaux** traités comme du texte | 17 tableaux, contenu en une seule chaîne | Lignes et colonnes inexploitables |
| **Document Docling** (titres hiérarchisés, plan) | présent dans 3 analyses sur 31 seulement, jamais lu par le quiz | Inutilisable comme source principale aujourd'hui |
| **Relations entre concepts** | aucune représentation explicite | Calculées à la volée et différemment selon le gabarit (définitions, frères, parents, sigles) |

### A.6 Traitements redondants

- **Deux découpages du même cours** : les phrases classées (`row_id`) et `structure_lines` (`blk…`),
  avec des identifiants différents. Une même ligne peut avoir deux traces.
- `split_definition` est appelé dans le vocabulaire, dans `q_definition`, `q_meaning` et
  `_definition_contradictions`.
- Les valeurs chiffrées sont relues par expressions régulières dans `_cloze_target`,
  `_number_contradictions` et `numeric_distractors`.
- Les indices d'avantage et d'inconvénient sont recalculés par `rules.rule_type`, par `polarity`
  et par le vocabulaire (`qualities`).
- Le décompte des mots du cours (`course_word_counts`) est calculé dans `quiz_service` et dans le
  vocabulaire.

### A.7 Validations disponibles

E1 à E21 (forme de la question, options, trous, bruit, longueur, réponse faible ou devinable,
doublons, énumérations, sigle développé, affirmation fausse non démontrée, options équivalentes,
réponse absente de la source, grammaire du trou) et avertissements W1-W4. Détail : `docs/AUDIT_QUIZ.md`.

### A.8 Risques de régression d'une nouvelle couche

1. **Divergence d'identifiants** si la couche crée ses propres phrases sans les relier aux `row_id`
   des phrases classées : la traçabilité serait doublée au lieu d'être unifiée.
2. **Double classification** : si la couche attribue des types qui contredisent `rules.rule_type`,
   deux sources de vérité coexistent.
3. **Effet sur les questions** dès qu'un générateur l'utilise. C'est pourquoi l'étape C ne branche
   rien sur les générateurs.
4. **Temps de traitement** : la couche ajoute un parcours du cours. Il faut le mesurer.
5. **Données de test** : régler les règles de la couche sur les cours de test fausserait la mesure.

---

## Étape B — Proposition d'architecture

### B.1 Le nouveau composant

Un module **`app/quiz/knowledge.py`**, en Python pur, sans nouvelle bibliothèque, sans modèle et sans
Ollama. Il est construit **une fois par cours** à partir de :

- `structured_content` (toujours disponible) ;
- les phrases classées du prédicteur (facultatif) : chaque unité de connaissance est **reliée** à son
  `sentence_id` existant quand le texte correspond, ce qui évite les deux traces ;
- le document Docling (facultatif, 3 cours sur 31) : seulement pour enrichir le chemin de titres.

Il **ne classe rien** au sens de `rules.py` : il repère des **formes explicites** dans le texte et la
structure (« T : D », étape numérotée, valeur + unité…). Le type de connaissance du prédicteur reste
la seule classification utilisée par le quiz. Les deux sont simplement enregistrés côte à côte.

### B.2 Format interne

```python
@dataclass
class Source:                    # traçabilité vers le PDF
    page: int | None
    section_id: str              # identifiant stable de la section
    section_path: list[str]      # ["Chapitre 2 - CI", "Configuration d'un projet - Job Jenkins"]
    block_index: int             # position du bloc dans structured_content
    sentence_id: str | None      # identifiant de la phrase classée (prédicteur), si elle existe
    text: str                    # texte EXACT du bloc ou de la phrase (jamais réécrit)

@dataclass
class Unit:                      # une connaissance
    id: str                      # "k:<course_id>:<n>"
    kind: str                    # voir B.3 ; "UNKNOWN" si ambigu
    subject: str | None          # terme concerné (« Registry »), s'il est écrit
    content: str | None          # définition, propriété, étape… (extrait exact)
    value: str | None            # « 5 », pour une valeur numérique
    unit: str | None             # « minutes »
    approx: bool                 # « environ », « au moins »… présents
    list_id: str | None          # liste dont l'unité fait partie
    position: int | None         # rang dans la liste (étapes numérotées)
    signal: str                  # la règle qui a produit l'unité (« colon_definition »…)
    source: Source

@dataclass
class Relation:                  # seulement des relations ÉCRITES dans le cours
    kind: str                    # defines | sibling | parent | compares | step_order
    a: str; b: str               # identifiants d'unités ou termes
    evidence: str                # id de l'unité qui porte la relation

@dataclass
class KnowledgeBase:
    course_id: str
    sections: list[Section]      # arbre chapitre > section > sous-section (id, titre, niveau, parent, pages)
    lists: list[ListGroup]       # id, section, éléments ordonnés, numérotée oui / non
    units: list[Unit]
    relations: list[Relation]
    stats: dict                  # comptes, part inconnue, temps
```

### B.3 Catégories et signal exigé (sinon `UNKNOWN`)

| Catégorie | Signal explicite exigé |
|---|---|
| DEFINITION | « T : D » avec T une notion (pas une étiquette), ou « T est un / sont des / désigne » en tête |
| PROPERTY | « T : D » dans une partie « Avantages / Limites », ou « qualité : explication » |
| ADVANTAGE / DISADVANTAGE | mot évaluatif explicite dans la phrase ou titre de partie « Avantages / Inconvénients / Limites » |
| PROCEDURE | élément d'une liste numérotée dont les éléments sont des actions, ou consigne en tête de phrase |
| COMPARISON | deux termes nommés et un indice de comparaison (vs, contrairement à, plus que…) |
| EXAMPLE | bloc `example`, ou « Exemple : », « Ex : », « e.g. » |
| NUMERIC | valeur + unité (et indicateur `approx`) |
| FACT | phrase complète (sujet + verbe) sans aucun des signaux ci-dessus |
| UNKNOWN | **plusieurs signaux contradictoires**, fragment, titre, code, tableau, ou rien d'exploitable |

Une unité peut porter **plusieurs** catégories seulement si elles sont compatibles (par exemple
DEFINITION et NUMERIC). Quand deux signaux se contredisent, le résultat est UNKNOWN et le conflit est
noté dans `signal`.

### B.4 Relations (uniquement écrites dans le cours)

- `defines` : terme → unité de définition.
- `sibling` : éléments d'une **même liste** ou définitions d'une même partie de type glossaire.
- `parent` : terme qui apparaît dans le chemin de titres d'une unité.
- `compares` : deux termes nommés dans une même phrase de comparaison.
- `step_order` : étape n → étape n + 1 d'une liste numérotée.

Aucune relation n'est **déduite** : pas de transitivité, pas de synonymie supposée.

### B.5 Qui l'utilisera, plus tard (pas à l'étape C)

| Composant | Utilisation future | Ce qu'elle remplace |
|---|---|---|
| `question_generator` | frères et preuves pour les affirmations fausses, listes pour « remettre dans l'ordre », valeurs numériques | calculs à la volée (`structure_lines`, `_definition_contradictions`, `_number_contradictions`) |
| `distractor_generator` | frères et relations comme source prioritaire des mauvaises réponses | approximation « même section » |
| `validator` | E20 : la réponse doit correspondre à une unité tracée | recherche de texte dans `source_text` |
| `quiz_service` | construit la base une fois et la transmet | — |

### B.6 Changements d'interface

- **Étape C** : **aucun changement** dans les modules existants. Le module est nouveau, testé seul,
  et mesuré par un script.
- **Plus tard** : un paramètre **facultatif** `knowledge=None` dans `generate_questions` (et les
  fonctions qui en profiteront). Sans lui, le comportement reste celui d'aujourd'hui, ce qui permet
  la comparaison avant / après.

### B.7 Compatibilité JSON

`QuizQuestion` et la banque `<id>_quiz.json` ne changent pas. La base de connaissances reste
interne. En option, une copie de relecture `data/processed/<id>_knowledge.json` (nouveau fichier,
aucun schéma existant modifié).

### B.8 Quand refuser (pas d'unité exploitable, donc pas de question à partir de l'unité)

- catégorie UNKNOWN ;
- source incomplète (ni page ni section) ou texte introuvable tel quel dans le bloc d'origine ;
- texte bruité (OCR), fragment coupé, code, adresse web, référence bibliographique ;
- définition dont la tête est une étiquette (« Étape 2 », « Exemple ») ;
- valeur approximative, intervalle, ou séparateur ambigu (« 10,250 ») pour une question chiffrée ;
- liste dont l'ordre n'est pas établi (non numérotée, ou éléments qui ne sont pas des actions).

### B.9 Étape C (après ta validation)

1. `app/quiz/knowledge.py` : construction de la base (sections, listes, unités, relations,
   rattachement aux phrases classées).
2. `tests/test_knowledge.py` : tests unitaires (chaque catégorie, UNKNOWN, conflits, traçabilité,
   cours vide) et **non-régression** (les questions générées sur les 31 cours restent identiques,
   puisque rien n'est branché).
3. `scripts/audit_knowledge.py` : mesures de l'étape D.

### B.10 Étape D : comment on mesurera, honnêtement

| Critère | Mesure |
|---|---|
| Couverture | part des blocs et des phrases représentés par au moins une unité ; part des éléments de liste courts récupérés (566 perdus aujourd'hui) |
| Catégorisation | correspondance avec les étiquettes **humaines** de type ; réglage seulement sur les cours d'entraînement, mesure finale **une seule fois** sur les 3 cours de test (124 phrases) ; les pré-annotations IA ne servent jamais de référence |
| Traçabilité | part des unités avec page, section et texte retrouvé mot pour mot dans le bloc ; part reliée à un `sentence_id` |
| Ambiguïté | part d'UNKNOWN, et lecture d'un échantillon |
| Erreurs d'extraction | échantillon de 50 unités tirées au hasard, **à relire par un humain** (je ne me note pas moi-même) |
| Performance | temps de construction par cours (objectif : moins d'une seconde) |

### B.11 Limites connues dès maintenant

- Le document Docling n'existe que pour 3 cours : la hiérarchie vient surtout des types de blocs
  (`chapter_title`, `subchapter_title`), avec deux niveaux seulement.
- Les tableaux restent du texte : ils seront en UNKNOWN, sans décomposition en lignes.
- Les relations implicites (synonymie, inclusion non écrite) ne seront pas représentées.
- La qualité de l'OCR limite ce qui peut être extrait.

### B.12 Ce qui demande ton autorisation

Rien dans cette proposition ne demande de nouvelle bibliothèque ni de nouveau modèle.
Trois décisions te reviennent :
1. Valider l'architecture (B.1 à B.8).
2. Enregistrer ou non la copie de relecture `<id>_knowledge.json`.
3. Utiliser ou non le document Docling quand il existe (3 cours sur 31).

---

# Étape C — Implémentation de la première couche (rapport)

## 1. Fichiers

| Fichier | Statut |
|---|---|
| `app/quiz/knowledge.py` | **nouveau** — la couche de connaissances |
| `tests/test_knowledge.py` | **nouveau** — 10 tests (catégories, UNKNOWN, traçabilité, listes, relations, Docling / repli, cas limites, copie de relecture, non-régression) |
| `scripts/build_knowledge.py` | **nouveau** — construit `data/processed/<course_id>_knowledge.json` pour chaque cours, le rapport `data/quiz_eval/knowledge_report.json` et l'échantillon `knowledge_sample50.md` à relire |
| `scripts/compare_audit.py` | **nouveau** — comparaison stricte de deux mesures du quiz (non-régression) |
| `predictor.py`, `rules.py`, `question_generator.py`, `distractor_generator.py`, `validator.py`, `quality.py`, `quiz_service.py` | **inchangés** (empreintes MD5 identiques avant / après) |
| modèles, jeux de données, schéma JSON des questions | **inchangés** |

`knowledge.py` LIT des fonctions existantes sans les modifier : `split_sentences`, `split_definition`,
`_NUM_UNIT`, `norm`, les indices `CUES` / `SECTION_CUES`, `noise_reason`, `has_main_verb`,
`starts_with_action`, `_META_SECTION`.

## 2. Décisions techniques

- **Source** : document Docling s'il contient au moins un titre, au moins 3 blocs de texte et au moins
  50 % des mots du contenu structuré ; sinon contenu structuré (PyMuPDF / OCR). La raison du choix est
  enregistrée (`engine_reason`). Les deux sources ne sont jamais mélangées : une seule par cours, donc
  aucun doublon.
- **Élément de liste = une unité**, même court (« Compilation. ») ; les autres blocs sont découpés en
  phrases avec le découpage existant.
- **Catégories** : un seul indice explicite décide ; deux indices incompatibles donnent **UNKNOWN**
  avec la raison (`indices contradictoires : …`). Plus prudente que le quiz : un mot seulement
  coloré (« risque », « meilleur ») ne suffit pas pour avantage / inconvénient (il est noté dans
  `hint`) ; « plus que » ne suffit pas pour une comparaison ; une consigne doit commencer par un vrai
  verbe (« Gestionnaire », « Figure 32 », « Builder » écartés).
- **Valeur chiffrée** : valeur, unité et approximation (« environ »…) enregistrées pour toute unité.
- **Traçabilité** : page, identifiant et chemin de la section, indice du bloc, type de bloc, texte
  exact, et identifiant de la phrase classée du prédicteur quand le texte est identique ; le type et
  l'importance du prédicteur sont recopiés à côté, sans être modifiés.
- **Relations** seulement écrites : `defines`, `sibling` (même liste, ou définitions d'une même
  partie), `parent` (terme défini présent dans un titre), `compares` (« A vs B »), `step_order`
  (étapes consécutives d'une liste numérotée d'actions).

## 3. Résultats mesurés (31 cours, environnement d'audit)

| Mesure | Valeur |
|---|---|
| Cours traités / erreurs | 31 / **0** |
| Source utilisée | contenu structuré 28, Docling 3 |
| Unités extraites | 4 734 |
| **UNKNOWN** | **2 611 (55 %)** — fragments sans verbe 666, éléments de liste nominaux 641, parties méta (plan, objectifs, références) 545, annonces de liste « … : » 313, code 101, bruit OCR 70, adresses web 63, questions 38, formules 37, dates 29, citations 28, références 25 |
| Catégories décidées | fait 1 571, procédure 181, définition 151, exemple 122, inconvénient 41, valeur chiffrée 18, propriété 15, avantage 13, comparaison 11 |
| Couverture des blocs de texte | 99,9 % |
| Éléments de liste courts représentés | 565 (perdus par le découpage du prédicteur) |
| Traçabilité : page / section / texte exact retrouvé dans le bloc d'origine | 100 % / 98,2 % / 100 % |
| Rattachement à une phrase classée | 65,2 % (le reste : éléments courts et phrases que le prédicteur a fusionnées) |
| Unités vides / sans page ni section | 0 / 0 |
| Temps | 2,1 s pour les 31 cours, au plus 0,58 s pour un cours (premier chargement du dictionnaire) |

**Catégorisation comparée aux étiquettes HUMAINES** (4 classes ; UNKNOWN = abstention ; les
pré-annotations IA ne servent jamais de référence) :

| | entraînement (182 phrases retrouvées) | **test** (102 phrases retrouvées sur 124, 3 cours jamais utilisés pour régler) |
|---|---|---|
| abstention (UNKNOWN) | 46 | 23 |
| exactitude hors UNKNOWN | 55 % | **44 %** |
| définition : précision / rappel | 0,93 / 0,61 | 0,64 / 0,56 |
| fait | 0,37 / 0,76 | 0,39 / 0,84 |
| procédure | 0,31 / 0,17 | 0,44 / 0,17 |
| évaluation | 0,67 / 0,33 | 0,50 / 0,07 |

Lecture honnête : la couche est **fiable pour la traçabilité** (100 % des unités retrouvées mot pour
mot avec leur page) et **prudente** (55 % d'UNKNOWN), mais sa **catégorisation est faible** sur
les procédures et les évaluations : elle ne repère que des formes explicites, alors que les annotatrices
jugent souvent au sens. Elle ne doit donc pas remplacer le type du prédicteur.

Précision méthodologique : lors du premier essai, j'ai lu quelques exemples tirés de tous les cours,
y compris deux cours de test (Hadoop, SQL), avant de les exclure de mes relectures. Aucune règle
n'a été réglée d'après les étiquettes du test, mais la séparation n'a pas été parfaite dès la
première minute.

## 4. Tests exécutés (résultats réels, environnement d'audit)

- `tests/test_knowledge.py` : 10 / 10 ; `tests/test_quiz_audit.py` : 14 / 14 ;
  `tests/test_quiz_new_types.py` : 7 / 7 ; `tests/test_distractors_semantic.py` : 2 / 2.
- **Non-régression sur les 31 cours** (`scripts/audit_quiz` avant / après, `scripts/compare_audit`) :
  **identiques** — 225 questions validées et 118 choisies, champ par champ.
- Les 7 modules existants : empreintes MD5 identiques avant / après.

## 5. Erreurs détectées et limites

- Aucune erreur d'exécution ; aucune unité vide ou sans trace.
- Erreurs de catégorisation visibles à la relecture : fragments de phrases coupées par l'OCR classés
  « fait » (`has_main_verb` est permissif), parties mal attribuées par l'OCR (une ligne de la
  structure d'un jeton JWT sous « Inconvénients »). **50 unités tirées au hasard sont à relire par un
  humain** : `data/quiz_eval/knowledge_sample50.md`.
- Tableaux : une seule unité UNKNOWN par tableau.
- Deux défauts trouvés dans le code EXISTANT, **non corrigés** (hors périmètre, à ton accord) :
  1. `distractor_generator._NUM_UNIT` ne reconnaît pas l'unité suivie d'un point final
     (« toutes les 5 minutes. ») : certaines phrases à trou chiffrées sont manquées ;
  2. `rules.starts_with_action` prend des noms pour des infinitifs (« Gestionnaire », « Figure »,
     « Builder », « Furthermore ») : cela touche le type de connaissance du quiz (règles v2).

## 6. Régressions

Aucune : les questions générées sont strictement identiques.

## 7. Prochaines étapes proposées

1. Relecture humaine des 50 unités (environ 15 minutes) pour mesurer les erreurs d'extraction.
2. Décider des deux corrections du code existant (point 5).
3. Ensuite seulement, brancher la couche, gabarit par gabarit, avec `knowledge=None` par défaut et
   une mesure avant / après à chaque branchement. Ordre conseillé : « remettre dans l'ordre »
   (listes numérotées), puis frères pour les affirmations fausses, puis frères pour les mauvaises
   réponses.

## 8. Validation sur le PC (1er novembre 2026)

- `pytest -k "knowledge or quiz or distractors"` : **33 / 33**.
- Première comparaison (`apres_pc` / `apres_C_pc`) : **différente** sur 5 questions à trou du cours
  *Three-Lines-Model* (mauvaises réponses seulement). Cause identifiée : pendant la 2e mesure, Ollama
  n'a pas répondu pour ce cours et le module est passé au secours spaCy (les options obtenues sont
  exactement celles de l'environnement d'audit sans Ollama). `knowledge.py` n'est importé par aucun
  fichier du quiz.
- Diagnostic (`scripts/diag_ollama.py`) : Ollama répond pour les 31 cours (2 à 8 s, premier appel plus
  lent), deux appels successifs donnent des vecteurs identiques.
- Nouvelle mesure avec Ollama disponible (`apres_C_pc2`) : **IDENTIQUES** à `apres_pc` — 31 cours,
  222 questions validées, 118 choisies. **Étape C validée.**
- Défaut révélé (antérieur à l'étape C, non corrigé) : le choix des mauvaises réponses dépend de la
  disponibilité d'Ollama et le moteur utilisé n'est enregistré nulle part : deux générations du même
  cours peuvent différer.
