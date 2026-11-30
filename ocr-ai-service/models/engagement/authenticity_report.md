# Indice d'authenticité des formations - rapport

> Résultats sur SIMULATION (vérité connue) : ils valident la méthode, pas la plateforme réelle. La validation sur la vraie plateforme passe par l'expérience avec des collègues.

Protocole : 15 simulations (600 apprenants chacune), 3 proportions de formations bâclées (5, 10, 20 %), séparation par apprenant (50 % entraînement, 50 % test jamais vu). Seuil d'alerte choisi sur l'entraînement pour une précision ≥ 80%. Durée : 7.0 min.

## Résultat principal (10 % de formations bâclées, 5 simulations)

Méthode retenue : **Isolation Forest** (meilleure PR AUC moyenne à 10 %).

| Méthode | PR AUC | IC 95 % (test regroupé) | ROC AUC | Rappel au seuil | Précision au seuil | Fausses alertes experts | Stabilité |
|---|---|---|---|---|---|---|---|
| Règles (référence) | 0.846 | [0.806 ; 0.879] | 0.976 | 65 % | 85 % | 0 % | 1.000 |
| **Isolation Forest** | 0.929 | [0.894 ; 0.945] | 0.986 | 87 % | 79 % | 0 % | 0.984 |
| LOF | 0.648 | [0.566 ; 0.695] | 0.936 | 20 % | 80 % | 0 % | 0.928 |

Hasard : PR AUC = part de formations bâclées (≈ 0,10). Gain apparié de Isolation Forest sur les règles (PR AUC) : +0.077 (IC 95 % +0.039 ; +0.117) - significatif.

## Selon la proportion de formations bâclées (PR AUC, moyenne et min-max sur 5 simulations)

| Méthode | 5% bâclées | 10% bâclées | 20% bâclées |
|---|---|---|---|
| Règles (référence) | 0.785 (0.630-0.926) | 0.846 (0.770-0.874) | 0.907 (0.885-0.923) |
| Isolation Forest | 0.925 (0.857-0.956) | 0.929 (0.890-0.948) | 0.921 (0.895-0.952) |
| LOF | 0.560 (0.374-0.670) | 0.648 (0.547-0.720) | 0.584 (0.470-0.676) |

## Rappel au seuil selon la façon de bâcler (10 %)

| Méthode | Cocheur (fait défiler) | Sauteur (saute au quiz) | Absent (autre onglet / inactif) |
|---|---|---|---|
| Règles (référence) | 61 % | 85 % | 53 % |
| Isolation Forest | 95 % | 100 % | 68 % |
| LOF | 33 % | 3 % | 20 % |

## Exemples d'alertes expliquées (modèle final)

- **cocheur** - indice 0 / 100 : lecture 9.3 fois plus rapide que sur ses autres cours; 62% des diapositives quittées en moins de 3 s; 96% des diapositives survolées
- **sauteur** - indice 1 / 100 : quiz commencé après avoir vu 33% du cours; score au quiz de 12%; 4 s par question au quiz (médiane)
- **absent** - indice 3 / 100 : 4 s par question au quiz (médiane); 76% du temps sur un autre onglet ou sans activité
- **expert** - indice 16 / 100 : temps de lecture égal à 44% du temps attendu; lecture 1.4 fois plus rapide que sur ses autres cours

Indice d'alerte du modèle final : une formation est **douteuse** si son indice ≤ 9.5, **à vérifier** si son indice ≤ 20, **fiable** au-delà. L'indice est la part des formations de référence au moins aussi suspectes (100 = tout à fait normal).

## Signaux utilisés

| Signal | Suspect quand |
|---|---|
| Temps de lecture | faible |
| Diapositives survolées | élevé |
| Attention (HMM) | faible |
| Temps hors page | élevé |
| Navigation en rafale | élevé |
| Cours vu avant le quiz | faible |
| Temps de réponse au quiz | faible |
| Écart au rythme habituel | faible |
| Score au quiz | faible |

## Limites

- La simulation reflète nos hypothèses sur la façon de bâcler : de vrais bâcleurs peuvent se comporter autrement. Les règles ont été écrites en connaissant ces hypothèses, ce qui les avantage.
- Le nombre de voisins de LOF (35) a été fixé après un essai sur une simulation. LOF compare chaque formation à ses voisines : des bâcleurs qui se ressemblent forment un petit groupe dense et paraissent « normaux » entre eux, d'où ses mauvais résultats ici.
- Sur Wifak, une réponse au quiz est définitive et le quiz ne se passe qu'une fois : « quiz refait sans relire » n'entre donc pas dans le modèle (il reste affiché dans les raisons). Changer d'onglet ou quitter la page termine le quiz : c'est aussi affiché comme raison.
- Un apprenant qui laisse la page ouverte sans bouger n'est vu inactif qu'après 60 s : une partie de son absence compte comme lecture.
- L'indice est RELATIF : il classe les formations entre elles. Sur une plateforme où personne ne bâcle, les formations les plus atypiques auront quand même un indice bas : c'est pourquoi l'indice signale des formations à examiner, sans jamais conclure seul.
- L'indice signale, il ne sanctionne pas : la décision reste à l'administrateur.

## Figures

- `models\engagement\figures\authenticite_pr.png`
- `models\engagement\figures\authenticite_proportions.png`
- `models\engagement\figures\authenticite_groupes.png`
