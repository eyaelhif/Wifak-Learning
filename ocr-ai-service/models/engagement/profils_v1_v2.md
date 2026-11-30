# Profils d'apprenants (K-means) : V1 / V2, évaluation et validation de bout en bout

*3 novembre 2026 · évaluation : `app/engagement/evaluate_profiles.py` · résultats bruts : `profils_evaluation_v1.json`, `profils_evaluation_v2.json`*

## 1. Nature des données (à lire d'abord)

| Source | Apprenants | Vérité connue | Valeur de preuve |
|---|---|---|---|
| Simulation (`simulate.py`, graine 7) | 240 | 4 types | valide la **méthode** ; le générateur suppose ce que le modèle cherche |
| Démonstration (`demo_events.csv`) | 40 | 6 types | autre générateur, vrais cours : test plus exigeant |
| Réel (`learning_events`, hors démo) | — | non | **en attente** : `run_export_engagement.bat` n'a pas encore été lancé |

**Aucun chiffre de ce rapport ne porte sur de vrais employés.**

Les deux simulateurs fabriquent le score au quiz à partir de l'attention (`0,30 + 0,65 × part attentive`, `simulate.py` et `demo_dataset.py`). Le test « quiz selon le profil » y est donc **circulaire** : il est marqué comme tel et n'est jamais présenté comme une preuve indépendante. Aucune variable de quiz n'entre dans le clustering V2 (vérifié dans le code et par un test).

## 2. Mesures choisies et raison

- **Silhouette, Davies-Bouldin, Calinski-Harabasz** : séparation des groupes sans vérité ; trois biais différents, on cherche leur accord.
- **ARI et AMI** avec les vrais types : accord corrigé du hasard ; l'AMI pénalise moins un nombre de profils différent du nombre de types.
- **Stabilité bootstrap hors sac** : 100 tirages d'apprenants ; chaque modèle classe des apprenants qu'il n'a pas vus. Le **Jaccard par profil** (Hennig 2007) indique un profil dissous sous 0,5 et très stable au-dessus de 0,85.
- **Kruskal-Wallis, ε² et comparaisons deux à deux** (Mann-Whitney, correction de Holm).
- **Sensibilité** : plafonds 1/99 et 10/90, seuils des noms × 0,75 et × 1,25, k ± 1, 5 graines.
- **Ablation** : retrait d'une dimension à la fois, à k fixé.

## 3. Résultats V1 / V2 (mêmes données, mêmes mesures)

| Données | Mesure | V1 | V2 |
|---|---|---|---|
| Simulation (240) | k | 5 | 4 |
| Simulation (240) | Silhouette | 0.277 | 0.330 |
| Simulation (240) | Davies-Bouldin | 1.33 | 1.23 |
| Simulation (240) | ARI vrais types | 0.555 | 0.851 |
| Simulation (240) | AMI vrais types | 0.561 | 0.827 |
| Simulation (240) | Stabilité hors sac, moyenne | 0.73 | 0.97 |
| Simulation (240) | Stabilité hors sac, 5e centile | 0.56 | 0.91 |
| Simulation (240) | Quiz ε² (circulaire) | 0.41 | 0.39 |
| Démonstration (40) | k | 5 | 2 |
| Démonstration (40) | Silhouette | 0.368 | 0.304 |
| Démonstration (40) | Davies-Bouldin | 0.83 | 1.12 |
| Démonstration (40) | ARI vrais types | 0.461 | 0.170 |
| Démonstration (40) | AMI vrais types | 0.521 | 0.362 |
| Démonstration (40) | Stabilité hors sac, moyenne | 0.65 | 0.75 |
| Démonstration (40) | Stabilité hors sac, 5e centile | 0.21 | -0.06 |
| Démonstration (40) | Quiz ε² (circulaire) | 0.07 | 0.00 |
| Simulation → démonstration | ARI (transfert) | 0.478 | 0.367 |
| Réel | toutes | en attente | en attente |

**Simulation.** k = 4 est choisi par la règle écrite ; c'est le vrai nombre de types.

| Profil V2 | Vrais types retrouvés | Part des membres pour qui le nom est vrai |
|---|---|---|
| Lecteur attentif | 72 / 76 attentifs | 60 % |
| Survoleur | 47 / 47 | 84 % |
| Distrait · bonne progression | 52 / 58 distraits | 88 % |
| Distrait · progression faible | 55 / 59 décrocheurs | 71 % |

En V1, 66 attentifs étaient nommés « Révision » et le profil « Lecteur attentif » se dissolvait (Jaccard 0,46). En V2, tous les profils ont un Jaccard de 0,97 à 0,99.

**Démonstration.** La règle choisit k = 2 : les Survoleurs (8 apprenants, critère vrai pour 100 % d'entre eux) et un **Profil mixte** (32). Ce profil mixte compte 36 % de distraits, 14 % d'inactifs et 36 % de lecteurs attentifs : aucun comportement n'y est majoritaire.

## 4. Analyse des baisses (démonstration et transfert)

**Baisse de l'ARI sur la démonstration (0,461 → 0,170).** Elle vient du **choix de k**, pas des variables :

| k imposé sur la démonstration | ARI V2 |
|---|---|
| 2 (choix de la règle) | 0,170 |
| 4 | 0,580 |
| 5 (le k de V1) | **0,686**, contre 0,461 en V1 |
| 6 | 0,705 |

Sur 33 apprenants confirmés, seuls k = 2 (stabilité 0,61, plus petit profil 5) et k = 4 (0,62 ; 4) sont admissibles. k = 5 à 8 créent un profil de 2 apprenants, et k = 3 est instable (0,45). La règle a été écrite **avant** de voir ces données et n'a pas été modifiée après coup. Le k = 5 de V1 n'était pas justifié : sa stabilité tombait à 0,21 au 5e centile.

**Baisse du transfert simulation → démonstration (0,478 → 0,367).** Les deux générateurs ne décrivent pas les mêmes comportements (médianes par type) :
- **Types absents de la simulation** : 12 des 40 apprenants de la démonstration (lecteur lent 6, inactif 6) n'ont aucun équivalent simulé.
- **Décrocheurs** : distraits en simulation (26 % hors page), pas du tout en démonstration (0 %, ils survolent plutôt).
- **Survoleurs** : 19 % hors page en simulation, 6 % en démonstration.

Un modèle appris sur un générateur se transfère mal à l'autre. C'est l'argument pour **calibrer la simulation sur les vraies traces** avant de s'y fier.

## 5. Sensibilité, ablation, noms

- **Partition robuste** : graines (ARI 1,0), plafonds 1/99 (0,98) et 10/90 (0,96).
- **Noms et plafonds : corrigé.** Les noms sont maintenant calculés sur les **valeurs d'origine des membres** (médiane), et non plus sur des centres plafonnés. Avec des plafonds 10/90, 1,7 % des apprenants changent de nom, contre 57 % avant correction.
- **Noms et seuils : encore fragile.** Avec des seuils × 1,25, 69 % des noms changent en simulation, contre 20 % avec × 0,75. La médiane des survoleurs simulés (31 %) est proche du seuil (25 % × 1,25 = 31 %), et le profil attentif atteint juste la majorité (60 %). C'est une limite à présenter au jury.
- **Règle de majorité (nouvelle).** Un nom n'est donné que s'il est vrai pour au moins 60 % des membres du profil, sinon « Profil mixte ». Avant cette règle, le groupe hétérogène de la démonstration était nommé « Lecteur attentif » à tort.
- **Ablation (simulation).** Lecture (ARI 0,58 sans elle) et engagement (0,57) sont indispensables. L'attention apporte peu (0,82). La régularité n'apporte rien sur ces simulations (0,86), qui la font peu varier : à réévaluer sur données réelles.

## 6. Limites encore présentes

1. Aucune donnée réelle. La conclusion actuelle est donc : **méthode validée sur simulation, à confirmer sur de vrais employés**.
2. Sur moins de 40 apprenants confirmés, la règle donne des profils grossiers (k = 2). C'est un résultat honnête, mais peu détaillé.
3. Les noms restent sensibles à une hausse de 25 % des seuils.
4. Le seuil « Survoleur » a été ramené de 35 % à 25 % après avoir vu qu'il ratait les survoleurs simulés ; la démonstration (51 %) sert de vérification indépendante.
5. Le lien entre profil et quiz n'est pas évaluable sans données réelles (circularité des simulateurs).
