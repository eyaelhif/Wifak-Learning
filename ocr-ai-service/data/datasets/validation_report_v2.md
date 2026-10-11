# Validation de l'annotation (v2) — accord IA / humain

Échantillon annoté en aveugle par l'humain : **50 phrases**.

| Label | n | Accord brut | Kappa de Cohen | Interprétation |
|---|---|---|---|---|
| importance | 50 | 62.0% | 0.281 | passable |
| knowledge_type | 11 | 81.8% | 0.768 | substantiel |

Le type (et la difficulté, si annotée) est comparé sur les phrases jugées IMPORTANT par les deux annotateurs.
Échelle de Landis & Koch (1977) : 0,41-0,60 modéré ; 0,61-0,80 substantiel ; > 0,80 presque parfait.

## Matrices de confusion

### importance

| IA \ humain | IMPORTANT | NON_IMPORTANT |
|---|---|---|
| **IMPORTANT** | 11 | 17 |
| **NON_IMPORTANT** | 2 | 20 |

### knowledge_type

| IA \ humain | DEFINITION | FACT | PROCESS | COMPARISON | ADVANTAGE | DISADVANTAGE |
|---|---|---|---|---|---|---|
| **DEFINITION** | 3 | 0 | 0 | 0 | 0 | 0 |
| **FACT** | 0 | 1 | 0 | 0 | 0 | 0 |
| **PROCESS** | 0 | 0 | 1 | 0 | 0 | 0 |
| **COMPARISON** | 0 | 0 | 1 | 0 | 0 | 0 |
| **ADVANTAGE** | 1 | 0 | 0 | 0 | 1 | 0 |
| **DISADVANTAGE** | 0 | 0 | 0 | 0 | 0 | 3 |
---

## Analyse des résultats (round 2)

**Type de connaissance : fiable.** κ = 0,77 (substantiel) contre 0,25 au round 1.
Les tests ordonnés avec indice explicite obligatoire rendent le type reproductible.
Limite : n = 11 seulement (phrases jugées IMPORTANT par les deux) ; l'intervalle de
confiance est large, le chiffre sera confirmé sur le jeu de test humain complet.

**Importance : désaccord toujours systématique.** κ = 0,28. Sur 19 désaccords, 17 vont
dans le même sens (IA = IMPORTANT, humain = NON_IMPORTANT). L'humaine a jugé 13 phrases
sur 50 IMPORTANT, l'IA 28. Le critère humain est plus strict que la grille v2 :
- 7 désaccords : élément de liste **sans sujet dans la phrase**, sujet donné seulement par
  le titre de section (« difficult interpretation of trained models », section *ML
  drawback* ; « Useful for the identification of the sources », section *English LIWC*) ;
- 2 : nom + outil entre parenthèses (« Plugins de gestion de sources (Git plugin), ») ;
- 2 : étape ou commande de TP (« 1.Créer un "pipeline"… », « Analyser un projet Maven mvn… ») ;
- 6 : cas isolés (analogie, référence, phrase d'introduction terminée par « : », objectif).

Interprétation : la grille v2 définit IMPORTANT comme « une question de quiz est
possible ». L'humaine applique « contenu central qui mérite une question ». Les deux
critères diffèrent surtout sur les éléments de liste dont le sujet n'est que dans le
titre de section.
