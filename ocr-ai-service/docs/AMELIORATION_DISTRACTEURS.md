# Amélioration ciblée des distracteurs (mauvaises réponses du quiz) — novembre 2026

Périmètre : seulement le choix des mauvaises réponses. Pas de nouvelle bibliothèque, pas d'API externe, pas de
changement du schéma JSON des questions, des contrôles E1–E21 (`validator.py` inchangé) ni du secours
Ollama → spaCy → off. Ollama reste facultatif.

**Sur les annotations** : toutes les étiquettes utilisées ici viennent d'une **pré-annotation faite par une IA**
(fichier `eval_r3_preannotation_IA.csv`, 345 distracteurs), complétée par une **annotation IA** des distracteurs
nouveaux (`eval_r4_annotation_IA_nouveaux_distracteurs.csv`, 156 distracteurs). Ce n'est **pas** une évaluation
humaine. Codes : o = correct, n = non crédible, b = bruit, g = forme incompatible, v = pourrait être juste,
p = trop proche de la réponse.

## 1. Fichiers modifiés

| Fichier | Nature |
|---|---|
| `app/quiz/distractor_generator.py` | vocabulaire du cours, classement des candidats, nombres |
| `app/quiz/question_generator.py` | règles par gabarit : accord, articles, avantages / inconvénients |
| `tests/test_distractors_quality.py` | **nouveau** : 15 tests, un par défaut corrigé |
| `run_distracteurs.bat` | **nouveau** : tests + mesures avec et sans Ollama sur le PC |
| `data/quiz_eval/eval_r4_annotation_IA_nouveaux_distracteurs.csv` | **nouveau** : annotation IA des nouveaux distracteurs |

Sauvegarde des fichiers d'origine : `_sauvegarde_distracteurs/avant/`.

## 2. Problèmes identifiés (audit des 345 distracteurs pré-annotés)

Avant : Plausibilité 0,583 ; Précision@3 0,478 ; 60 QCM sur 115 avec au plus un bon distracteur.

| Code | Problème | Exemple |
|---|---|---|
| D1 | fausses définitions dans le vocabulaire | « What follows », « Scope There », référence bibliographique |
| D2 | titres de structure et morceaux d'expression pris pour des notions | « Objectifs du Chapitre », « Appendix J… », « Modèle en 3 », « Structure, rôles » |
| D3 | mots courants en capitales pris pour des sigles | « AS », « BY », « US », « CA » |
| D4 | **défaut de code** : le filtre qualité / notion ne s'appliquait qu'avec `same_kind=True`, que les gabarits n'utilisent jamais | « Flexible », « Portable » proposés pour « conteneur » |
| D5 | pas de priorité aux termes de la même partie du cours | même section : 73 % de bons ; ailleurs : 33 % |
| D6 | forme : nombre (« … est » + « Méthodes agiles »), articles (« du », sigles après « l' ») | |
| D7 | avantages / inconvénients : polarité contradictoire, énoncé d'un « Problème » pris pour des inconvénients | « N'est pas efficace… » proposé comme un atout ; liste « Problème : » du MVC |
| D8 | nombres : « to » lu comme « To » (téraoctets), séparateur de milliers lu comme virgule, ± 1 sur un nombre rond | « 2009 to », « 15,38 hours », « 101 années » |

## 3. Améliorations apportées

Vocabulaire (`distractor_generator.py`) :
- une définition « X is / are … » n'entre dans le vocabulaire que si elle est fiable (`reliable_definition`) : pas de début de phrase (« What follows »), d'action en -ing suivie de son complément (« Ensuring that… »), de définition négative ni de référence bibliographique. Une ligne répétée sur 3 pages ou plus (en-tête) ne compte pas ;
- un concept n'entre plus s'il est un titre de structure, une expression coupée (finit par un mot-outil ou un chiffre, contient une virgule) ou toujours suivi du même mot (morceau d'expression) ;
- les termes définis dans une section ou une ligne d'**exemples** sont marqués comme exemples ;
- sigles : liste fermée de mots courants de deux lettres (AS, BY, US, CA…) et des étiquettes (NB, PS…). Un mot du dictionnaire écrit en capitales n'est gardé comme sigle que s'il est développé ou défini dans le cours. Les vrais sigles courts (RM, AM, BD, GL, RS, F1) sont gardés.

Classement (`similar_terms`) :
- qualité contre notion : exclue pour **tous** les gabarits (correction de D4) ;
- exemple proposé pour une notion : exclu. Pour une réponse qui est elle-même un exemple, les autres exemples passent d'abord ;
- bonus « frère » (`SIBLING_BONUS = 0.1`) pour un terme cité dans la même section que la phrase de la question.

Gabarits (`question_generator.py`) :
- « … est » (singulier) : pas de groupe nominal nettement au pluriel (« Méthodes agiles ») ;
- articles : « du / au » (pas de voyelle, nom masculin d'après le cours), sigles après « l' / le / la » selon le son sûr de la première lettre ;
- avantages / inconvénients : une liste sous un sous-titre fait foi face au classifieur. Une réponse rangée dans les deux polarités est refusée. Un sous-titre « Problème : » n'est plus lu comme une liste d'inconvénients. Les distracteurs de la même partie passent d'abord ;
- nombres : unités de stockage sensibles à la casse, séparateur de milliers, pas de ± 1 sur un nombre rond.

## 4. Règles et réglages : comment ils ont été choisis

| Réglage | Essais | Retenu | Mesure (classement des distracteurs annotés, AUC bon > mauvais) |
|---|---|---|---|
| `SIBLING_BONUS` | 0 / 0,05 / 0,1 / 0,15 / 0,2 / 0,3 | **0,1** | off : 0,735 → 0,755 ; spaCy : 0,674 → 0,698 |
| exclure sigle ≠ expression | oui / non | **non** | le classement se dégrade (0,744 → 0,686) |
| candidats k = 12 → 20 | 12 / 20 | **12** (inchangé) | aucune question gagnée, 2 bons distracteurs perdus |
| rejet de la notion parente | — | **non ajouté** | 70 % de bons dans ce cas : pas de défaut mesuré |
| rejet du développement d'un sigle | — | **non ajouté** | aucun cas dans les questions produites |
| normalisation des scores entre moteurs (D9) | — | **non faite** | impossible à mesurer sans Ollama dans l'environnement de travail |

Les coefficients d'origine (`SEM_WEIGHT`, `SEM_SYNONYM`, bonus de nature, pénalité de longueur) n'ont pas été modifiés.

## 5. Tests E1–E21 et non-régression

- `validator.py` n'est pas modifié : les 21 contrôles s'appliquent tels quels. Les rejets mesurés restent du même type (E10, E6, E12…).
- Schéma JSON : mêmes jeux de clés et mêmes types de valeurs avant / après, vérifié sur toutes les questions générées des 31 cours.
- Tests (environnement de travail) : 77 réussis, 1 ignoré, dont les 15 nouveaux tests. **À confirmer sur le PC** avec `run_distracteurs.bat`.

## 6. Tableau avant / après

Mesuré sur les questions **choisies** (8 par cours au plus), 31 cours, annotation IA.

| Indicateur | spaCy avant | spaCy après | off avant | off après |
|---|---|---|---|---|
| Plausibilité | 0,614 | 0,612 | 0,635 | 0,633 |
| Compatibilité de forme | 0,892 | 0,927 | 0,892 | 0,924 |
| Absence de réponse possiblement juste (1 − v/N) | 0,953 | 0,973 | 0,956 | 0,979 |
| Distinction | 0,982 | 0,991 | 0,982 | 0,991 |
| Précision@3 | 0,488 | 0,536 | 0,518 | 0,564 |
| QCM valides (≥ 2 bons distracteurs) | 0,491 | 0,527 | 0,509 | 0,555 |
| Taux de rejet du validateur | 0,208 | 0,203 | 0,211 | 0,207 |
| Questions choisies | 118 | 114 | 118 | 114 |

**Avec Ollama** (référence sur le PC, `apres_C_pc2`) : Plausibilité 0,583 ; Forme 0,867 ; 1 − v/N 0,962 ;
Distinction 0,986 ; Précision@3 0,478 ; QCM valides 0,478. Le « après » avec Ollama doit être mesuré sur le PC
(`run_distracteurs.bat`), puis les distracteurs nouveaux seront annotés de la même façon (IA).

## 7. Régressions et limites

- **4 questions de moins** servies (118 → 114, − 3,4 %, sous le seuil d'arrêt de 5 %). Elles viennent toutes du cours « Architecture & Conception » : les questions MVC reposaient sur la liste « Problème : », lue à tort comme des inconvénients (3 distracteurs « pourrait être juste »). Ce cours passe de 8 à 4 questions.
- Questions générées : 284 → 266. Elles reposaient sur un mauvais distracteur (« Key inputs », « to » lu comme une unité, « Méthodes lourdes » pour un singulier…).
- **La plausibilité ne progresse pas** (0,61–0,63) : les distracteurs « non crédibles » (n), premier défaut en nombre, viennent surtout de cours au vocabulaire pauvre ou hétérogène (IT_Control, Sentiment Analysis). Ce n'est pas réglable par des filtres : il faudrait plus de vrais termes frères, donc un meilleur vocabulaire en amont.
- Défauts non traités : niveau de catégorie dans les phrases à trous (« méthodes _____ » + « POST » pour « HTTP »), verbe contre nom (« love » / « WordNet »), paraphrases dans les listes d'avantages.
- Annotation IA, petit échantillon (par exemple 43 paires pour régler le bonus) : les écarts de 1 ou 2 points ne sont pas significatifs.
- La mesure avec Ollama reste à faire sur le PC.

## 8. Conclusion

Sans changer l'architecture, le schéma ni les contrôles, les mauvaises réponses sont plus propres : moins de bruit
(b : 18 → 12), de formes incompatibles (g : 19 → 13), de réponses « pourrait être juste » (v : 15 → 7) et de
réponses trop proches (p : 6 → 3) (moteur off). La Précision@3 gagne environ 5 points et les QCM valides 4 à
5 points, avec et sans spaCy. En contrepartie, 4 questions servies de moins. La plausibilité reste le point faible ;
elle dépend surtout de la richesse du vocabulaire du cours.
