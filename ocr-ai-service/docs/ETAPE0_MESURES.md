# Étape 0 — mesures de référence (aucune modification fonctionnelle)

*1er novembre 2026*

## Ce qui a été fait

Aucun fichier du module de quiz n'a été modifié : les empreintes de `app/quiz/*`, `quiz_service.py`, `app/ml/*` et `app/nlp/*` sont vérifiées identiques. Seuls des **outils de mesure** ont changé ou ont été ajoutés.

| Fichier | Rôle |
|---|---|
| `scripts/audit_quiz.py` (complété) | (1) enregistre chaque question **rejetée** avec son contenu et ses codes ; (2) observe le **moteur de sens réellement utilisé** pour les distracteurs, par cours, et signale un repli ; (3) écrit un **manifeste** des conditions ; (4) option `--semantic` pour une référence avec ET sans Ollama |
| `scripts/compare_audit.py` (complété) | compare **le contenu du quiz seulement** et **signale** les conditions différentes (deux mesures dans des conditions différentes ne sont jamais déclarées comparables sans avertissement) |
| `scripts/eval_rewrite.py` (nouveau) | rejoue le chemin du service jusqu'à la reformulation Ollama et classe chaque question : non concernée / acceptée / refusée par `rewrite_ok` / refusée à la revalidation / indisponible / non tentée. Garde le texte proposé par Ollama même s'il est refusé, et vérifie la reproductibilité en deux passages |
| `scripts/eval_importance_ranking.py` (nouveau) | mesure le **classement** du modèle d'importance actuel. A : sur les 203 phrases du round 6 étiquetées par un humain. B : répartition des candidates sur les 31 cours |
| `tests/test_audit_tools.py` (nouveau) | 6 tests des outils (faux Ollama, aucun réseau) |
| `run_etape0.bat` (nouveau) | lance toutes les mesures sur le PC et écrit `data/quiz_eval/etape0_log.txt` |

Le manifeste contient :
- la date, les versions (Python, numpy, scikit-learn) et la plateforme ;
- l'empreinte de chaque fichier du module et une empreinte globale ;
- les réglages utiles, sur une **liste fermée** (moteur de sens, modèle d'embeddings, `type_rules_v2`, reformulation, modèle Ollama, adresse ; aucun secret) ;
- les modèles présents dans Ollama, avec leur nom et leur digest ;
- l'empreinte des 31 cours d'entrée.

## Garanties vérifiées dans le cloud

- **Le nouvel outil ne change pas le quiz** : `compare_audit` entre l'ancienne mesure cloud et la nouvelle donne **IDENTIQUES** (31 cours, 225 validées, 118 choisies dans le cloud, où le moteur est spaCy).
- **Les replis sont détectés** : dans le cloud, Ollama est absent et l'outil le dit (« repli du moteur de sens sur 25 cours »). Les 6 autres cours ne cherchent jamais de distracteur.
- **Tous les tests passent** : 46 au total (6 nouveaux + 40 existants, dont les 14 de l'audit du quiz et les 10 de `knowledge.py`).

## Premiers résultats (déjà mesurables sans le PC)

**Anomalie 1 — le label IMPORTANT n'est presque pas sélectif sur les 31 cours.**
- Le prédicteur a marqué **1 540 phrases sur 4 456 (34,6 %)** IMPORTANT, contre 10 % dans les données d'entraînement et 28 % dans le test humain du round 6.
- Le « top 10 % » n'ajoute que **18** candidates : l'ensemble des candidates est donc presque exactement l'ensemble IMPORTANT.
- Les cours les plus touchés : IT_Control **60 %** (776 / 1 290), Three-Lines 52 %, 1.Langage SQL 41 %.
- Conséquence probable : le filtre d'importance laisse passer l'anecdotique, et la génération doit trier seule. La partie A (sur le PC) dira quelle est la précision réelle de ces candidates.

**Anomalie 2 — 87 candidates (5,6 %) viennent de parties d'exemples**, dont 57 dans IT_Control.

**Concentration** : en moyenne, la partie la plus représentée d'un cours fournit 37,5 % de ses candidates. Pour les 4 cours à une seule partie, c'est 100 %.

## À lancer sur le PC (Ollama démarré)

Double-clic sur `run_etape0.bat`, ou les mêmes commandes à la main :

```
.venv\Scripts\python -m pytest -q tests/test_audit_tools.py tests/test_quiz_audit.py tests/test_knowledge.py tests/test_eval_auto.py tests/test_quiz_new_types.py tests/test_distractors_semantic.py
.venv\Scripts\python -m scripts.audit_quiz ref0_ollama
.venv\Scripts\python -m scripts.audit_quiz ref0_ollama_b
.venv\Scripts\python -m scripts.audit_quiz ref0_spacy --semantic spacy
.venv\Scripts\python -m scripts.compare_audit apres_C_pc2 ref0_ollama
.venv\Scripts\python -m scripts.compare_audit ref0_ollama ref0_ollama_b
.venv\Scripts\python -m scripts.compare_audit ref0_ollama ref0_spacy
.venv\Scripts\python -m scripts.eval_importance_ranking
.venv\Scripts\python -m scripts.eval_rewrite ref0 --repeat 2 --ref ref0_ollama
```

| Attendu | Signification |
|---|---|
| `apres_C_pc2` / `ref0_ollama` : IDENTIQUES | l'outil n'a rien changé au quiz |
| `ref0_ollama` / `ref0_ollama_b` : IDENTIQUES | génération reproductible avec Ollama |
| `ref0_ollama` / `ref0_spacy` : DIFFÉRENT | mesure de la dépendance à Ollama (nombre de questions changées) |
| aucun « ATTENTION : repli » pour `ref0_ollama` | Ollama a répondu pour tous les cours |

**La référence de l'étape 1** sera `ref0_ollama` (avec Ollama) et `ref0_spacy` (sans Ollama). Chaque étape suivante se compare aux deux.
