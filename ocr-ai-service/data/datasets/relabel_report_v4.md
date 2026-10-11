# Round 4 — vérification humaine des labels d'entraînement

Phrases relues en aveugle : **379** sur 381 sélectionnées. Nouveau fichier d'entraînement : `annotation_v2_2_labeled.csv`.

| Groupe | n | label IA confirmé | label IA corrigé |
|---|---|---|---|
| A. IA = IMPORTANT | 245 | 102 (42 %) | 143 (58 %) |
| B. IA = NON, modèle ≥ 0,5 | 104 | 87 (84 %) | 17 (16 %) |
| C. témoins (IA = NON) | 30 | 30 (100 %) | 0 (0 %) |

Accord IA / humain sur ces phrases : κ = 0.239 (passable). Échantillon **non aléatoire** (phrases choisies parce que douteuses) : ce κ n'est pas comparable à celui des rounds 2 et 3.

Corrections : IMPORTANT → NON_IMPORTANT : 143, NON_IMPORTANT → IMPORTANT : 17

| IA \ humain | IMPORTANT | NON_IMPORTANT |
|---|---|---|
| **IMPORTANT** | 102 | 143 |
| **NON_IMPORTANT** | 17 | 117 |

Le test humain (rounds 2 + 3) n'a pas été modifié : il reste la mesure de référence.