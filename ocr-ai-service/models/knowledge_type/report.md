# Modèle du type de connaissance — rapport d'entraînement

Généré le 2026-09-26T19:25:56 · scikit-learn 1.6.1 · durée 21 s

## Données et schéma de classes

- Phrases IMPORTANT (grille v2.1), test humain exclu : **245**, 11 documents
- Effectifs fins : DEFINITION 77 · FACT 103 · PROCESS 41 · COMPARISON 3 · ADVANTAGE 11 · DISADVANTAGE 8 · APPLICATION 2
- Règle fixée à l'avance : une classe est apprise seule si elle a ≥ 15 exemples (≈ 3 par pli) ; sinon regroupement :
  ADVANTAGE + DISADVANTAGE → **EVALUATION** ; COMPARISON, APPLICATION → **FACT**
- Classes : FACT 108 (44 %) · DEFINITION 77 (31 %) · PROCESS 41 (17 %) · EVALUATION 19 (8 %)
- Hold-out 80/20 par document : 196 / 49 ; documents de test : Chapitre 2 - CI-Jenkins.pdf, DevOps 3 - Livraison continue_Docker.pdf, LectureSentimentAnalysis_Intro.pdf

## 1. Comparaison (CV par document, 5 plis, sur les 80 %)

| Candidat | F1 macro (moy. ± écart-type) | Accuracy | κ | F1 DEFINITION | F1 FACT | F1 PROCESS | F1 EVALUATION |
|---|---|---|---|---|---|---|---|
| regles_grille_v2.1 **← retenu** | 0.416 ± 0.102 | 54.1 % | 0.264 | 57.6 % | 60.6 % | 25.5 % | 31.6 % |
| logreg_C0.3 · word+struct | 0.345 ± 0.140 | 41.3 % | 0.124 | 38.6 % | 43.9 % | 47.4 % | 0.0 % |
| linsvm_C1 · word+struct | 0.339 ± 0.120 | 41.8 % | 0.095 | 38.2 % | 49.7 % | 33.9 % | 0.0 % |
| linsvm_C0.3 · word+struct | 0.333 ± 0.136 | 41.3 % | 0.094 | 38.5 % | 48.4 % | 34.9 % | 0.0 % |
| logreg_C10 · struct | 0.332 ± 0.150 | 39.8 % | 0.130 | 39.7 % | 38.1 % | 50.0 % | 0.0 % |
| logreg_C3 · struct | 0.332 ± 0.147 | 39.8 % | 0.127 | 37.2 % | 37.8 % | 53.5 % | 0.0 % |
| linsvm_C0.1 · struct | 0.329 ± 0.112 | 38.8 % | 0.106 | 36.7 % | 36.8 % | 50.6 % | 14.3 % |
| linsvm_C0.3 · struct | 0.327 ± 0.143 | 38.8 % | 0.100 | 34.7 % | 40.3 % | 50.7 % | 0.0 % |
| logreg_C1 · struct | 0.323 ± 0.147 | 38.8 % | 0.130 | 39.7 % | 32.4 % | 52.2 % | 0.0 % |
| logreg_C10 · word+struct | 0.322 ± 0.109 | 40.8 % | 0.076 | 38.5 % | 49.2 % | 27.6 % | 0.0 % |
| linsvm_C1 · struct | 0.317 ± 0.135 | 37.8 % | 0.089 | 34.2 % | 39.0 % | 49.4 % | 0.0 % |
| logreg_C1 · word+struct | 0.316 ± 0.129 | 38.8 % | 0.060 | 36.2 % | 44.9 % | 34.4 % | 0.0 % |
| linsvm_C0.1 · word+struct | 0.315 ± 0.132 | 39.3 % | 0.068 | 37.0 % | 45.8 % | 33.3 % | 0.0 % |
| logreg_C3 · word+struct | 0.309 ± 0.112 | 38.8 % | 0.048 | 37.0 % | 46.5 % | 26.7 % | 0.0 % |
| logreg_C0.3 · struct | 0.299 ± 0.138 | 36.7 % | 0.114 | 39.7 % | 26.6 % | 50.0 % | 0.0 % |
| logreg_C10 · all | 0.292 ± 0.063 | 39.3 % | 0.034 | 31.5 % | 51.2 % | 23.2 % | 0.0 % |
| linsvm_C1 · all | 0.283 ± 0.058 | 38.3 % | 0.028 | 29.1 % | 50.0 % | 26.3 % | 0.0 % |
| linsvm_C0.1 · all | 0.277 ± 0.068 | 37.2 % | 0.009 | 28.6 % | 48.8 % | 24.7 % | 0.0 % |
| linsvm_C0.3 · all | 0.275 ± 0.057 | 37.2 % | 0.011 | 28.6 % | 49.0 % | 24.3 % | 0.0 % |
| logreg_C3 · all | 0.275 ± 0.050 | 37.8 % | 0.005 | 29.4 % | 51.7 % | 15.2 % | 0.0 % |
| logreg_C1 · all | 0.271 ± 0.046 | 37.8 % | 0.001 | 29.6 % | 52.2 % | 12.3 % | 0.0 % |
| rf_400 · all | 0.266 ± 0.044 | 44.9 % | 0.043 | 30.8 % | 59.1 % | 4.8 % | 0.0 % |
| rf_400 · struct | 0.264 ± 0.102 | 37.2 % | -0.013 | 27.0 % | 50.7 % | 16.7 % | 0.0 % |
| logreg_C0.3 · all | 0.262 ± 0.049 | 36.7 % | -0.010 | 28.8 % | 52.0 % | 9.2 % | 0.0 % |
| rf_400 · word+struct | 0.251 ± 0.098 | 41.3 % | -0.009 | 24.5 % | 56.4 % | 4.9 % | 0.0 % |
| baseline_majoritaire | 0.191 ± 0.048 | 46.4 % | 0.000 | 0.0 % | 63.4 % | 0.0 % | 0.0 % |

Règle de choix fixée à l'avance : meilleur F1 macro moyen ; en cas d'écart < 0,01, le candidat le plus simple (règles, puis régression logistique, puis jeu de features le plus simple).

### Meilleur modèle supervisé (logreg_C0.3 · word+struct) : analyses complémentaires

| Validation croisée | F1 macro | κ |
|---|---|---|
| par document, 4 classes | 0.325 | 0.124 |
| aléatoire (mêmes cours), 4 classes | 0.546 | 0.390 |
| par document, schéma fin à 7 classes | 0.181 | 0.135 |
| règles, schéma fin à 7 classes | 0.353 | 0.272 |

Schéma fin (supervisé), F1 par classe : DEFINITION 40.6 % (n=53) · FACT 39.7 % (n=86) · PROCESS 46.7 % (n=40) · COMPARISON 0.0 % (n=3) · ADVANTAGE 0.0 % (n=8) · DISADVANTAGE 0.0 % (n=4) · APPLICATION 0.0 % (n=2)

Ablation (CV par document) :

| Features | F1 macro |
|---|---|
| texte seul (mots + caractères) | 0.258 ± 0.061 |
| mots seuls | 0.293 ± 0.061 |
| structure + indices seuls | 0.299 ± 0.138 |
| mots + structure | 0.345 ± 0.140 |
| tout | 0.262 ± 0.049 |

## 2. Hold-out 20 % (documents jamais vus)

| | Accuracy | F1 macro | κ |
|---|---|---|---|
| regles_grille_v2.1 **(retenu)** | 79.6 % | 0.562 | 0.645 |
| logreg_C0.3 · word+struct | 67.3 % | 0.418 | 0.446 |
| baseline classe majoritaire | 34.7 % | 0.129 | — |

Candidat retenu (regles_grille_v2.1) :

| Classe | Précision | Rappel | F1 | Support |
|---|---|---|---|---|
| DEFINITION | 74.2 % | 95.8 % | 83.6 % | 24 |
| FACT | 86.7 % | 76.5 % | 81.2 % | 17 |
| PROCESS | 0.0 % | 0.0 % | 0.0 % | 1 |
| EVALUATION | 100.0 % | 42.9 % | 60.0 % | 7 |

| réel \ prédit | DEFINITION | FACT | PROCESS | EVALUATION |
|---|---|---|---|---|
| **DEFINITION** | 23 | 1 | 0 | 0 |
| **FACT** | 4 | 13 | 0 | 0 |
| **PROCESS** | 0 | 1 | 0 | 0 |
| **EVALUATION** | 4 | 0 | 0 | 3 |

## 3. Test humain (phrases jugées IMPORTANT par l'humaine, rounds 2 + 3)

23 phrases seulement : résultat indicatif (intervalle de confiance très large).

| Comparaison avec l'humaine | n | Accuracy | F1 macro | κ |
|---|---|---|---|---|
| regles_grille_v2.1 **(retenu)** | 23 | 52.2 % | 0.388 | 0.312 |
| logreg_C0.3 · word+struct | 23 | 43.5 % | 0.417 | 0.245 |
| annotation IA v2.1 (référence ; phrases IMPORTANT pour l'IA aussi) | 18 | 72.2 % | 0.678 | 0.605 |

| réel \ prédit | DEFINITION | FACT | PROCESS | EVALUATION |
|---|---|---|---|---|
| **DEFINITION** | 8 | 1 | 0 | 0 |
| **FACT** | 1 | 2 | 0 | 3 |
| **PROCESS** | 2 | 2 | 0 | 0 |
| **EVALUATION** | 0 | 2 | 0 | 2 |

## 4. Interprétation du meilleur modèle supervisé (logreg_C0.3 · word+struct)

**DEFINITION** : `struct__colon_head` (0.995), `struct__cue_definition` (0.566), `struct__sec_definition` (0.482), `struct__is_bold` (0.474), `word__state` (0.391), `word__docker` (0.353), `word__probability` (0.327), `word__intégration` (0.302)

**EVALUATION** : `struct__lang_fr` (0.946), `struct__cue_advantage` (0.828), `struct__sec_disadvantage` (0.792), `struct__sec_advantage` (0.715), `word__order` (0.51), `struct__cue_disadvantage` (0.481), `word__possible` (0.479), `word__source target` (0.466)

**FACT** : `struct__indent_level` (0.356), `struct__has_number` (0.339), `struct__sec_generic` (0.311), `word__<num>` (0.301), `struct__cue_application` (0.291), `struct__position_in_section` (0.253), `word__échanges` (0.248), `struct__had_citation` (0.238)

**PROCESS** : `struct__cue_process` (0.753), `struct__had_enum` (0.532), `word__vectors` (0.497), `struct__had_arrow` (0.418), `word__compute` (0.405), `word__use` (0.379), `word__categories` (0.34), `word__ex` (0.339)

## Fichiers

- `model.joblib` : candidat retenu (regles_grille_v2.1), chargé par le prédicteur
- `model_supervise.joblib` : meilleur modèle supervisé (logreg_C0.3 · word+struct), pour comparaison
- `metadata.json`, `cv_results.csv`, `confusion_holdout.png`, `confusion_test_humain.png`