# Audit du module de génération de quiz — Wifak Learning

Date : 1er novembre 2026. Périmètre : `app/ml/predictor.py`, `app/ml/rules.py`,
`app/quiz/question_generator.py`, `distractor_generator.py`, `validator.py`, `quality.py`,
`app/services/quiz_service.py`.

## Méthode

- Lecture complète des fichiers et de leurs dépendances (prétraitement, extraction de concepts,
  difficulté, schéma `QuizQuestion` lu par le backend Java).
- **Rejeu réel** de la génération sur les 31 cours analysés, à partir des phrases déjà classées par
  les modèles entraînés (`scripts/dump_classified.py`, puis `scripts/audit_quiz.py`) : génération,
  validation, choix des 8 questions, sans la reformulation Ollama.
- Limite : dans l'environnement d'audit, Ollama n'est pas disponible. La proximité de sens des
  mauvaises réponses y utilise les vecteurs spaCy (secours automatique), et non le modèle
  `paraphrase-multilingual` de ton PC. Les chiffres « avant / après » sont comparés dans les mêmes
  conditions.

## État mesuré avant correction (31 cours)

| | valeur |
|---|---|
| questions générées / validées / choisies | 317 / 250 / 127 |
| cours sans aucune question | 5 |
| cours avec un quiz incomplet (< 8) | 17 |
| rejets du validateur | E10 doublon 46, E6 trou 14, E12 3, E5 1, E11 1, E16 1, E17 1 |

Type de connaissance sur les données d'entraînement (567 phrases typées, règles actuelles) :
**procédures reconnues 14 sur 104**, évaluations 32 sur 78. La règle « deux-points dans les
40 premiers caractères » classe à tort en définition 51 des 185 phrases prédites DEFINITION
(32 faits, 13 évaluations, 6 procédures).

## Problèmes identifiés, par priorité

### Critiques (justesse des questions)

1. **Affirmations fausses non démontrées** (`q_statement`, `q_true_false`). Une variante
   « fausse » est obtenue en remplaçant un terme par un autre terme du cours, sans aucune preuve
   que la nouvelle phrase est fausse. Exemples réels du rejeu :
   - « Un projet utilisant **Nouveau** est composé d'itérations… » (Scrum remplacé par « Nouveau »,
     une étiquette de diapositive prise pour un terme défini) ;
   - « architecture **GET** (Representational State Transfer) » : variante absurde, et le
     développement du sigle trahit la bonne réponse ;
   - « annotations **API-RS** », « **COSO** 70 examination reports » : non-sens.
2. **Variable globale partagée** `vocab_noise` dans `question_generator.py` : remplacée à chaque
   génération, elle est lue par `q_evaluation`. Deux quiz générés en même temps (FastAPI exécute les
   routes synchrones dans un pool de threads) peuvent se croiser. Non observé au rejeu (31 cours en
   parallèle, 3 fois), mais le risque est réel.
3. **La reformulation Ollama n'est pas revalidée** : `StemRewriter.rewrite` vérifie les guillemets
   et la réponse, mais pas les contrôles E1-E17 (énoncé bruité, trop long, réponse dans l'énoncé…).

### Importants (qualité)

4. **Mauvaises réponses** : faux sigles dans le vocabulaire (« ESPRIT », « TESTER », « CA »,
   « IMA », « II ») ; `term_kind()` ne distingue que sigle / nombre / mot / expression ; pas de
   contrôle de forme (article, singulier / pluriel) ; quasi-synonymes et notions générales non
   exclus ; trois mauvaises réponses toujours exigées, mais acceptées même médiocres.
5. **Règles du type de connaissance** : règle des deux-points trop large (étiquettes « Étape 2 : »,
   « drawback : », « Avantage : » classées en définition) ; indices de procédure trop étroits
   (consignes à l'infinitif ou à l'impératif, étapes numérotées, titres « Étapes / Configuration /
   TP » absents) ; pas de possibilité de ne pas trancher.
6. **Choix final** (`_pick_spread`) : la diversité des concepts et de la difficulté n'est pas prise
   en compte ; la détection des répétitions ne regarde que les énoncés presque identiques.
7. **Banque de questions ≠ questions servies** : la banque `data/processed/<id>_quiz.json` contient
   les énoncés des gabarits, alors que le frontoffice reçoit les énoncés reformulés. Seul l'outil de
   simulation lit la banque, mais la différence n'est documentée nulle part.

### Mineurs

8. `rule_type()` est appelé deux fois par phrase dans `GridRuleTypeClassifier.predict`.
9. Chargements paresseux (`wordvectors._tables`, `CoursePredictor._instance`) sans verrou :
   au pire un double chargement, sans erreur.
10. Variantes de nombres parfois peu plausibles (× 10, × 4).

## Plan de correction

| Phase | Contenu | Fichiers |
|---|---|---|
| 2 | Fausseté démontrée ou rejet (vrai / faux, affirmation exacte) ; suppression de la variable globale ; cas limites | `question_generator.py` |
| 3 | Vocabulaire nettoyé (faux sigles), nature et forme des mauvaises réponses, synonymes, rejet si insuffisant | `distractor_generator.py`, `question_generator.py` |
| 4 | Nouveaux contrôles (options équivalentes, forme, fausseté non démontrée, traçabilité) ; revalidation après reformulation | `validator.py`, `quality.py`, `quiz_service.py` |
| 5 | Choix : diversité des concepts, des difficultés, répétitions de sens | `quiz_service.py` |
| 2 bis | Règles du type : deux-points restreint, indices de procédure, abstention | `rules.py` (mesuré sur les données d'entraînement, test humain utilisé une seule fois) |
| 6 | Tests et mesures avant / après | `tests/`, `scripts/audit_quiz.py` |

Contraintes respectées : aucun service externe, aucune nouvelle bibliothèque, modèles entraînés et
données conservés, format JSON du backend (`QuizQuestion`) inchangé.
