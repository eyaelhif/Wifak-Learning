# Classificateur hybride du type de connaissance — rapport final (novembre 2026)

Mesures faites sur le PC (`run_type_hybride.bat`, 6/11/2026, scikit-learn 1.6.1, 668 s), sans API externe ni Ollama.
Détail complet : `models/knowledge_type_hybrid/report.md` et `metadata.json`.

**État : rien n'est activé.** Le réglage `type_classifier` vaut `"rules"` (comportement d'origine) ; le mode
`"hybrid"` s'active seulement si on le décide.

## 1. Architecture finale

```
phrase candidate
   ├─ règles v2 (rules.rule_type, inchangé) ── rule_decision : classe, test qui décide, contradictions
   ├─ ML : TF-IDF mots + TF-IDF caractères + indices de structure + indices du type
   │        -> régression logistique multiclasse -> confiance recalibrée (température)
   └─ moteur de décision (hybrid_type.decide)
        1. règle FORTE (précision mesurée) et sans contradiction : gardée si le ML est d'accord ;
           en désaccord, le ML ne gagne que s'il dépasse un seuil élevé (sinon règle + « à vérifier »)
        2. règle faible / absente / contradictoire : ML si sa confiance dépasse le seuil
        3. sinon abstention : classe des règles gardée, « à vérifier »
   -> knowledge_type (4 classes, inchangé), knowledge_subtype (inchangé),
      + type_decision {source RULES / MACHINE_LEARNING, confiance ML, règle, à vérifier} en mode hybride
```

Réglages du modèle final, choisis sur la validation (jamais sur le test) :
- ML : mots en unigrammes (min_df 2), **poids du TF-IDF caractères = 0** (la validation l'a écarté dans tous
  les plis), C = 0,3, sans `class_weight`, lignes IA au poids 0,5 ;
- règles fortes : `T1_colon` (précision 0,78 sur 76 phrases humaines) et `T1_copula` (0,92 sur 13) ;
- seuil du ML pour une règle faible : 0 (le ML décide toujours dans ce cas) ; le ML ne contredit jamais une
  règle forte (seuil 1,01) ;
- température 1,12 (erreur de calibration ECE 0,097 → 0,084, hors pli).

## 2. Fichiers créés et modifiés

| Fichier | Nature |
|---|---|
| `app/ml/rules.py` | **ajout** de `rule_decision` (et `COARSE`) ; `rule_type` non modifié (résultat identique vérifié sur 3 732 phrases, v1 et v2) |
| `app/ml/predictor.py` | charge le modèle hybride seulement si `type_classifier = "hybrid"` et si le fichier existe ; sinon règles |
| `app/core/config.py` | réglage `type_classifier = "rules"` |
| `scripts/audit_quiz.py` | respecte le réglage ; empreinte et liste des réglages complétées |
| `app/ml/type_data.py` | **nouveau** : données, origine humain / IA de chaque type, exclusions |
| `app/nlp/type_features.py` | **nouveau** : indices du type (négation, verbes d'action, connecteurs, deux-points, numérotation, définition, comparaison, avantage + inconvénient, section) |
| `app/ml/hybrid_type.py` | **nouveau** : pipeline ML, calibration, moteur de décision |
| `app/ml/train_type_hybrid.py` | **nouveau** : validation croisée imbriquée, modèle final, test humain, rapport |
| `tests/test_type_hybrid.py` | **nouveau** : 17 tests |
| `run_type_hybride.bat` | **nouveau** |
| `models/knowledge_type_hybrid/` | modèle hybride, régression logistique seule, rapport, métadonnées |

Sauvegarde des fichiers d'origine : `_sauvegarde_type_hybride/avant/`. `StructuralFeatures`
(utilisé par le modèle d'importance) n'est pas modifié.

## 3. Résultats de chaque approche

Données : 539 phrases typées, 20 documents (267 types humains, 272 types IA) ; 28 phrases de l'ancien test
humain retirées. Scores calculés sur les phrases à type **humain** seulement.

**Validation croisée imbriquée par document (5 plis)** — les règles v2 ont été conçues sur ces données : leur
score est optimiste.

| Approche | F1 macro | Accuracy | κ | Couverture | Risque sélectif |
|---|---|---|---|---|---|
| Règles v1 | 0,403 | 54,3 % | 0,307 | — | — |
| Règles v2 (déployées) | **0,472** | 57,3 % | **0,372** | — | — |
| Régression logistique seule | 0,415 | 49,8 % | 0,267 | — | — |
| Hybride | 0,466 | 56,6 % | 0,367 | 68,9 % | 0,435 |

**Test humain v7 (124 phrases, 3 cours jamais vus, ouvert une seule fois)**

| Approche | F1 macro | Accuracy | κ | F1 DEF | F1 FACT | F1 PROC | F1 EVAL |
|---|---|---|---|---|---|---|---|
| Règles v1 | 0,352 | 52,4 % | 0,307 | 65 % | 66 % | 0 % | 11 % |
| Règles v2 (déployées) | 0,422 | 48,4 % | 0,242 | 69 % | 54 % | 27 % | 19 % |
| Régression logistique seule | 0,426 | 54,8 % | 0,336 | 71 % | 62 % | 38 % | 0 % |
| **Hybride** | **0,426** | **54,8 %** | **0,336** | 71 % | 62 % | 38 % | **0 %** |

Phrases importantes seulement (56) : règles v2 F1 0,300 / κ 0,198 ; hybride F1 0,394 / κ 0,304.

Écart hybride − règles v2 sur le test (bootstrap apparié, 5 000 tirages, IC 95 %) :
- κ : **+0,094 [+0,008 ; +0,183]** ;
- accuracy : **+6,4 points [+0,8 ; +12,1]** ;
- F1 macro : +0,006 [−0,075 ; +0,082], **pas de différence démontrée**.

Sur le test, l'hybride donne exactement les mêmes réponses que la régression logistique seule. Sur les 23 phrases
où une règle forte décide, le ML était toujours d'accord. Sur les 18 phrases où l'hybride et les règles v2 diffèrent,
l'hybride a raison 11 fois et les règles 3 fois.

## 4. Matrices de confusion (test humain v7)

Hybride :

| réel \ prédit | DEFINITION | FACT | PROCESS | EVALUATION |
|---|---|---|---|---|
| **DEFINITION** | 21 | 7 | 0 | 0 |
| **FACT** | 2 | 38 | 5 | 1 |
| **PROCESS** | 2 | 22 | 9 | 0 |
| **EVALUATION** | 6 | 10 | 1 | 0 |

Règles v2 :

| réel \ prédit | DEFINITION | FACT | PROCESS | EVALUATION |
|---|---|---|---|---|
| **DEFINITION** | 18 | 9 | 0 | 1 |
| **FACT** | 2 | 33 | 10 | 1 |
| **PROCESS** | 0 | 26 | 7 | 0 |
| **EVALUATION** | 4 | 9 | 2 | 2 |

## 5. Métriques par classe (hybride, test humain v7)

| Classe | Précision | Rappel | F1 | Support |
|---|---|---|---|---|
| DEFINITION | 67,7 % | 75,0 % | 71,2 % | 28 |
| FACT | 49,4 % | 82,6 % | 61,8 % | 46 |
| PROCESS | 60,0 % | 27,3 % | 37,5 % | 33 |
| EVALUATION | 0,0 % | 0,0 % | 0,0 % | 17 |

## 6. Erreurs encore présentes

- **EVALUATION n'est jamais reconnue** (0 sur 17 ; les règles en trouvent 2). Les avantages du test sont surtout
  des listes « Étiquette : explication » (« La montée en charge : garantie d'une montée en charge maximale »),
  prises pour des définitions, ou des phrases sans mot-indice (« Stockage et traitement de données volumineuses »).
- **PROCESS est encore confondu avec FACT** (22 sur 33) : des procédures sans verbe en tête ni numéro.
- **FACT sert de classe refuge** (rappel 83 %, précision 49 %).
- Certaines étiquettes du test sont discutables (« Requires huge labelled dataset » annoté ADVANTAGE).

## 7. Limites de l'expérimentation

- Petits effectifs : 267 phrases humaines pour apprendre (32 EVALUATION, 39 PROCESS), 124 pour le test
  (17 EVALUATION). Les intervalles de confiance sont larges.
- Le test v7 avait déjà servi une fois pour mesurer les règles v2. Il n'a jamais servi à régler, mais il ne
  peut plus servir à valider une nouvelle correction : **toute correction faite après ce rapport (par exemple
  garder les règles pour EVALUATION) devra être mesurée sur de nouvelles annotations humaines.**
- Les règles v2 ont été conçues en regardant les données d'entraînement : leur avance en validation croisée
  est en partie optimiste.
- La moitié des étiquettes d'entraînement viennent de l'IA (poids 0,5, choisi par la validation).
- Avertissement « Unknown solver options: iprint » : sans effet sur les résultats (versions scikit-learn 1.6.1
  et scipy 1.18 du PC).

## 8. Le système hybride est-il meilleur ?

**En partie seulement.** Sur des cours jamais vus, il s'accorde mieux avec l'humaine que les règles v2 :
κ +0,09 et +6 points d'accuracy, deux écarts dont l'intervalle de confiance ne contient pas 0. Il reconnaît
aussi mieux les définitions, les faits et les procédures. Mais le F1 macro, la métrique principale fixée avant
l'expérience, ne progresse pas de façon démontrée, et l'hybride perd complètement la classe EVALUATION.
C'est elle qui donne au quiz ses questions sur les avantages et les inconvénients.

En validation croisée, les règles v2 restent légèrement devant (0,472 contre 0,466). Le système hybride
retenu par la validation fonctionne presque comme la régression logistique seule (les règles ne décident que
pour les deux tests les plus fiables). L'apport du ML vient surtout des mots, pas des n-grammes de caractères.

Quiz : en mode règles, le quiz est **identique** à avant (114 questions). En mode hybride, il garde 114
questions choisies (280 générées au lieu de 266) avec un peu moins de questions d'avantages et
d'inconvénients (7 au lieu de 8).

**Recommandation :** garder les règles par défaut. Présenter l'hybride comme une expérience mesurée qui
améliore l'accord avec l'humaine (κ). Pour qu'il devienne le mode par défaut, il faut d'abord annoter de
nouveaux avantages et inconvénients par un humain, puis mesurer une version corrigée sur un nouveau test.
