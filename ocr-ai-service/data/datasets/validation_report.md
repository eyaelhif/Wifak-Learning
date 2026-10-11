# Validation de l'annotation — accord IA / humain

Échantillon annoté en aveugle par l'humain : **99 phrases**.

| Label | n | Accord brut | Kappa de Cohen | Interprétation |
|---|---|---|---|---|
| importance | 99 | 65.7% | 0.354 | passable |
| knowledge_type | 39 | 41.0% | 0.316 | passable |
| difficulty | 39 | 51.3% | 0.020 | faible |

Type et difficulté sont comparés sur les phrases jugées IMPORTANT par les deux annotateurs.
Échelle de Landis & Koch (1977) : 0,41-0,60 modéré ; 0,61-0,80 substantiel ; > 0,80 presque parfait.

## Matrices de confusion

### importance

| IA \ humain | IMPORTANT | NON_IMPORTANT |
|---|---|---|
| **IMPORTANT** | 39 | 31 |
| **NON_IMPORTANT** | 3 | 26 |

### knowledge_type

| IA \ humain | DEFINITION | FACT | PROCESS | COMPARISON | ADVANTAGE | DISADVANTAGE | APPLICATION |
|---|---|---|---|---|---|---|---|
| **DEFINITION** | 5 | 0 | 1 | 0 | 1 | 0 | 0 |
| **FACT** | 0 | 2 | 1 | 0 | 1 | 0 | 1 |
| **PROCESS** | 0 | 0 | 2 | 0 | 0 | 0 | 0 |
| **COMPARISON** | 0 | 3 | 0 | 1 | 2 | 0 | 0 |
| **ADVANTAGE** | 0 | 3 | 0 | 0 | 3 | 0 | 0 |
| **DISADVANTAGE** | 0 | 3 | 0 | 1 | 0 | 3 | 0 |
| **APPLICATION** | 2 | 3 | 1 | 0 | 0 | 0 | 0 |

### difficulty

| IA \ humain | EASY | MEDIUM | HARD |
|---|---|---|---|
| **EASY** | 1 | 6 | 2 |
| **MEDIUM** | 3 | 18 | 6 |
| **HARD** | 0 | 2 | 1 |
---

## Analyse des résultats (round 1)

**Phrases exclues du calcul.** Pendant la validation, l'annotatrice a demandé et obtenu
le label de l'IA pour 3 phrases (« FORWARD : … », « → Use pre-trained word vectors »,
« Hard to incorporate new words or documents »). Sans ces 3 phrases, sur 96 phrases :
importance κ = 0,341 (accord brut 64,6 %) ; type κ = 0,251 (n = 36) ; difficulté κ = −0,06 (n = 36).
Une phrase n'a pas été annotée (« What is its claimed political affiliation? »).

**Importance : désaccord systématique, pas aléatoire.** Sur 34 désaccords, 31 vont dans
le même sens : IA = IMPORTANT, humain = NON_IMPORTANT. L'IA a appliqué un seuil trop
large : elle a gardé comme IMPORTANT des éléments de liste courts ou coupés
(« C'est une technologie qui permet d'exécuter plusieurs »), des lignes de type
étiquette (« Data: Asynchronous job interviews »), une URL, des commandes. La grille
ne précisait pas assez le cas des éléments de liste et des fragments.
Dans l'autre sens, 3 titres (`subchapter_title`) ont été jugés IMPORTANT par l'humain,
alors que la grille les classe toujours NON_IMPORTANT : l'outil en aveugle
n'affichait pas que la phrase était un titre.

**Type de connaissance.** Les désaccords se concentrent sur FACT : l'humain choisit
FACT là où l'IA a choisi un type plus spécifique (DISADVANTAGE, APPLICATION,
ADVANTAGE, COMPARISON → FACT). Les frontières entre FACT et les autres types
doivent être précisées dans la grille.

**Difficulté : non reproductible.** κ ≈ 0 : l'accord n'est pas meilleur que le hasard.
La difficulté perçue d'une phrase est subjective et la grille EASY/MEDIUM/HARD ne
suffit pas à la rendre reproductible.

**Décisions.**
1. Arbitrage des désaccords → jeu de test de référence définitif.
2. Grille v2 : règles explicites pour les éléments de liste, fragments, étiquettes
   « X: Y », URL/commandes, et pour FACT vs types spécifiques ; afficher le type de
   bloc (titre) dans l'outil.
3. Ré-annotation du dataset selon la grille v2, puis validation round 2 sur un
   nouvel échantillon en aveugle pour mesurer l'amélioration du κ.
4. Difficulté : ne pas entraîner un modèle sur un label non fiable. La difficulté
   d'une question sera mesurée à partir des réponses des apprenants
   (taux de bonnes réponses), avec une estimation a priori par règles explicites
   tant qu'il n'y a pas assez de réponses.
