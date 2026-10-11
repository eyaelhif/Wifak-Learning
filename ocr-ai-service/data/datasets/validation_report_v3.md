# Validation de l'annotation (v3) — accord IA / humain

Échantillon annoté en aveugle par l'humain : **30 phrases**.

| Label | n | Accord brut | Kappa de Cohen | Interprétation |
|---|---|---|---|---|
| importance | 30 | 76.7% | 0.533 | modéré |
| knowledge_type | 9 | 44.4% | 0.262 | passable |

Le type (et la difficulté, si annotée) est comparé sur les phrases jugées IMPORTANT par les deux annotateurs.
Échelle de Landis & Koch (1977) : 0,41-0,60 modéré ; 0,61-0,80 substantiel ; > 0,80 presque parfait.

## Matrices de confusion

### importance

| IA \ humain | IMPORTANT | NON_IMPORTANT |
|---|---|---|
| **IMPORTANT** | 9 | 6 |
| **NON_IMPORTANT** | 1 | 14 |

### knowledge_type

| IA \ humain | DEFINITION | FACT | COMPARISON | ADVANTAGE | DISADVANTAGE |
|---|---|---|---|---|---|
| **DEFINITION** | 4 | 0 | 0 | 0 | 0 |
| **FACT** | 0 | 0 | 0 | 0 | 0 |
| **COMPARISON** | 1 | 1 | 0 | 0 | 0 |
| **ADVANTAGE** | 0 | 2 | 0 | 0 | 0 |
| **DISADVANTAGE** | 0 | 1 | 0 | 0 | 0 |
---

## Analyse des résultats (round 3) et bilan de l'annotation

**Importance : accord modéré, mesuré honnêtement.** κ = 0,53 sur 30 phrases nouvelles
(accord brut 76,7 %), contre 0,28 au round 2 et 0,34 au round 1. La grille v2.1 n'a pas
été écrite à partir de ces phrases : c'est la mesure non biaisée. Sur les rounds 2 et 3
réunis (80 phrases), κ = 0,57. Les désaccords restants (7) ne forment plus un bloc
systématique : étapes d'algorithme (2), lignes-étiquettes (2), une définition courte, une
phrase contenant « difficult », une illustration chiffrée.

**Type : estimation peu précise.** κ = 0,26 sur 9 phrases seulement (0,77 sur 11 au
round 2 ; 0,57 sur les 18 réunies). Les désaccords : l'humaine choisit FACT quand le
mot évaluatif (« difficile », « avantages », « best performance ») ne qualifie pas une
notion du cours mais une situation générale. Le faible effectif ne permet pas de conclure
davantage.

**Décision : fin des itérations sur la grille.** Continuer à ajuster la grille sur de
petits échantillons risquerait le sur-ajustement, pour un gain incertain. Un κ modéré
est un résultat courant pour une tâche aussi subjective que « l'importance » d'une phrase.
Suite :
- entraînement sur `annotation_v2_1_labeled.csv` (labels IA, grille v2.1) ;
- évaluation finale des modèles contre les labels **humains** des rounds 2 et 3
  (`gold_test_v2.csv` + `gold_test_v3.csv`, 80 phrases), exclus de l'entraînement ;
- le round 1 (grille v1) n'est pas utilisé comme test de l'importance.
