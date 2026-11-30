# Règles de validation E22 à E27 — proposition (NON implémentée)

*1er novembre 2026 · en attente de ta validation · E1 à E21 restent inchangées.*

Principes communs :
- chaque règle est **complémentaire** : elle ne remplace et n'assouplit aucune règle existante ;
- chaque règle peut être activée ou désactivée par un réglage. Désactivée, le quiz reste identique, vérifié par `compare_audit` ;
- chaque rejet est enregistré avec son contenu (outil de l'étape 0), pour mesurer les faux rejets.

**Simulation faite avant toute implémentation.** Les conditions ci-dessous ont été appliquées, dans un script hors projet, aux **222 questions validées** de la référence PC (`audit_apres_C_pc2`). La colonne « IA » reprend ma pré-annotation, qui n'est pas une vérité terrain.

| Règle | Déclenchements sur 222 validées | dont choisies | Jugées non acceptables par l'IA | Faux rejets possibles |
|---|---|---|---|---|
| E22 | 2 | 2 | 1 | 1 (discutable) |
| E23 | 6 | 2 | 2 / 2 choisies ; les 4 autres sont du même type cassé | 0 constaté |
| E24 | 2 | 2 | 2 | 0 constaté |
| E25 | 1 | 1 | 1 | 0 constaté |
| E26 | 2 | 2 | 0 (jugées acceptables, mais formulation notée 0/2) | 2 (voir la règle) |
| E27 | non simulable aujourd'hui (dépend du contrôle de compatibilité de l'étape 1) | | | |

---

## E22 — Citation vide ou coupée

| | |
|---|---|
| **Objectif** | Ne jamais servir un énoncé dont la phrase citée ne contient pas assez de sens pour être comprise. |
| **Problème détecté** | Ligne d'OCR ou de diapositive coupée : il reste un guillemet ouvert sans fermeture, ou presque aucun mot de contenu. |
| **Déclenchement** | Gabarits `definition_term`, `true_false`, `statement_true`, `cloze_*`. On ignore la citation de contexte « (partie « … ») ». La **citation principale** va du premier guillemet ouvrant au dernier fermant. Rejet si elle contient un « ou un “ non refermé, **ou** moins de 2 mots de contenu (au moins 3 lettres, hors mots vides) après retrait du trou. |
| **Doit rejeter** | « Which term is defined as: “ex: « would”? » (LectureSentimentAnalysis_HybridMethods, p. 28) |
| **Doit accepter** | « Quel terme correspond à cette description : « Synonyme d'un nom de table ou de colonne. » ? » ; « Fill in the blank: ““_____” is a transitive verb and the target (Iphone) is its object” » (guillemets imbriqués **fermés**) |
| **Risque de faux rejet** | Définitions très courtes et justes. La simulation rejette aussi « … sont des observateurs » (Architecture, p. 29), que l'IA jugeait acceptable mais peu claire (1/2). Seuil volontairement bas (< 2 mots, pas < 3) : à 3, la simulation rejetait aussi « … est une instance / implémentation de UP » et « L'interface en ligne ». |
| **Tests prévus** | (1) guillemet imbriqué non fermé → rejet ; (2) citation d'un seul mot de contenu → rejet ; (3) imbrication fermée (« IHM », “love”) → accepté ; (4) contexte « (partie « Projection ») » ignoré → accepté ; (5) gabarit `association_*` jamais concerné ; (6) les 222 validées de la référence : exactement les 2 rejets attendus. |

## E23 — Nombre collé à une unité ambiguë, ou trou au bord d'un intervalle

| | |
|---|---|
| **Objectif** | Empêcher les trous numériques absurdes nés d'une mauvaise lecture de l'unité. |
| **Problème détecté** | `_NUM_UNIT` lit le « to » anglais comme l'unité « To » (téraoctet), d'où des options « 2008 to », « 30 to » et des trous qui coupent un intervalle (« figures _____ 27 »). |
| **Déclenchement** | Une option de la forme `nombre + « to »` (minuscule) ; **ou** un trou collé à un autre nombre, avec ou sans « to / à / - » (« _____ 27 », « 15 _____ »). |
| **Doit rejeter** | « until 15 December _____ provide… » avec les options « 1004 to / 2009 to / 2008 to / 4016 to » ; « controls in figures _____ 27 » |
| **Doit accepter** | « Environ _____ des cas d'utilisation… » avec « 5 % / 10 % / 20 % / 30 % » ; « Un disque de _____ » avec « 1 To / 2 To » (unité française en **majuscule**) |
| **Risque de faux rejet** | Très faible. Un intervalle écrit au trou (« de _____ à 6 semaines ») est rejeté, mais il est déjà écarté à la génération. La cause sera corrigée à l'étape 1 (G-1) ; E23 reste une protection. |
| **Tests prévus** | (1) « 2008 to » → rejet ; (2) « _____ 27 » → rejet ; (3) « 1 To » en français → accepté ; (4) « 5 minutes », « 30 % », « 2.5 hours » → accepté ; (5) simulation : les 6 cas IT_Control, pas d'autre. |

## E24 — Réponse qui est une étiquette ou un mot-outil

| | |
|---|---|
| **Objectif** | La bonne réponse d'une question « terme » doit être une **notion**, pas l'étiquette d'une ligne de diapositive. |
| **Problème détecté** | « But : Calculer… » devient « Quel terme désigne… ? → But » ; « Entre : le développement… » → « Entre ». |
| **Déclenchement** | Gabarits `definition_term`, `cloze_term`, `association_*`. Réponse normalisée dans une **liste fermée d'étiquettes** (but, objectif, goal, aim, détails, utilisation, usage, remarque, note, exemple, example, définition, principe, idée, résultat, result, entre), **ou** réponse d'un seul mot qui est un mot vide (fr / en). |
| **Doit rejeter** | « Quel terme désigne : « Calculer le nombre d'occurrences des mots… » ? » → **But** (chap4_MapReduce, p. 7) ; → **Entre** (Ingénierie des exigences, p. 19) |
| **Doit accepter** | → **Alias**, → **Registry**, → **Hive** (un seul mot, mais une notion) |
| **Risque de faux rejet** | Un cours où « Exemple » ou « Principe » est une vraie notion (rare). « Annotation » n'est **pas** dans la liste : c'est une vraie notion dans SentimentAnalysis_Data. La question « Annotation → @Path » (chapitre4) ne sera donc pas rejetée ici ; elle relève de l'axe 2. |
| **Tests prévus** | (1) « But », « Entre » → rejet ; (2) « Alias », « Hive » → accepté ; (3) « Annotation » → accepté ; (4) gabarits hors liste jamais concernés ; (5) simulation : 2 rejets seulement. |

## E25 — Phrase source qui est du code

| | |
|---|---|
| **Objectif** | Ne pas interroger sur un extrait de code ou un commentaire de code pris pour du texte. |
| **Problème détecté** | Commentaires « ✅ BON CODE (recommandé par SonarQube) public void saveUser(User user) { try {… » lus comme une liste « élément (catégorie) ». |
| **Déclenchement** | La phrase source présente **au moins 2** signaux de code parmi : accolade ou point-virgule ; mot-clé (public, private, void, return, String, int, class, def, import, new) ; commentaire (`//`, `/*`) ; appel suivi de `;` ou `{` ; symboles ✅ / ❌. Un seul signal ne suffit pas (une phrase SQL du cours reste acceptée). |
| **Doit rejeter** | « Dans « Tests Dynamiques vs Tests Statiques », quel terme est associé à « BON CODE » ? » (SonarQube, p. 1) |
| **Doit accepter** | « Les colonnes sont données après la clause _____. » (SQL) ; « Il faut utiliser la fonction de conversion "CAST"… » |
| **Risque de faux rejet** | Un cours de programmation dont la phrase est justement une ligne de code à connaître. Le seuil de 2 signaux limite ce risque, mais un cours Java pourrait en souffrir : à surveiller sur un tel cours. |
| **Tests prévus** | (1) l'exemple SonarQube → rejet ; (2) une phrase avec un seul « ; » → accepté ; (3) phrase SQL « SELECT … FROM … » → accepté ; (4) simulation : 1 rejet seulement. |

## E26 — Options identiques sauf l'étiquette

| | |
|---|---|
| **Objectif** | Éviter les QCM dont les options ne diffèrent que par un mot devant « : ». La forme n'est pas naturelle et on ne sait pas ce qui est demandé. |
| **Problème détecté** | « Flexible : Même les applications les plus complexes… / Évolutif : Même les applications… / Léger : … / Portable : … ». |
| **Déclenchement** | Au moins 3 options de la forme « X : texte », et toutes ont **le même texte** après « : » (ou la même étiquette avant). |
| **Doit rejeter** | DevOps 3 – Docker, p. 18, les deux questions « laquelle de ces affirmations est exacte ? » ci-dessus |
| **Doit accepter** | « Le vol de véhicules a chuté de 28 % / 55 % / … » (affirmation chiffrée : pas de forme « X : ») ; des définitions différentes |
| **Risque de faux rejet** | **Réel** : ces 2 questions sont justes et portent sur une connaissance utile (associer une qualité à sa description). Ma pré-annotation les juge acceptables, avec une formulation à 0/2. Une meilleure solution est de les **générer autrement** (« Quel avantage de Docker correspond à « … » ? »), ce qui relève de l'étape 5. Je propose donc E26 comme **avertissement (W5)** jusqu'à cette étape, puis comme rejet ensuite. |
| **Tests prévus** | (1) 4 options « X : même texte » → déclenché ; (2) affirmations chiffrées → non déclenché ; (3) définitions « X : textes différents » → non déclenché ; (4) simulation : 2 déclenchements. |

## E27 — Moins de 2 mauvaises réponses compatibles

| | |
|---|---|
| **Objectif** | Rejeter un QCM dont la réponse se devine parce qu'au plus une mauvaise réponse est crédible. |
| **Problème détecté** | 60 QCM sur 115 ont au plus 1 distracteur correct (pré-annotation IA) : bruit (« BON », « What follows »), nature ou forme différente (adjectif contre nom, pluriel contre « est »). |
| **Déclenchement** | Moins de 2 distracteurs qui passent le contrôle `compatible(réponse, candidat, énoncé)` de l'étape 1 (D-3) : même nature (sigle / nombre / nom / qualité / phrase), même nombre, casse cohérente, article du trou ; et pas dans la liste de bruit (D-2). |
| **Doit rejeter** | « Comment appelle-t-on : « Code à vérifier manuellement » ? » avec BON / MIEUX / SMELL ; « … est une instance d'une image exécutée » avec Registry / Flexible / Portable (2 adjectifs) |
| **Doit accepter** | « Quel est le rôle de « PUT » ? » avec les rôles de POST, GET et @Consumes |
| **Risque de faux rejet** | **Le plus élevé des six** : il dépend directement de la qualité de `compatible`, qui n'existe pas encore. |
| **Proposition** | Ne l'implémenter **qu'après l'étape 1**. La règle est d'abord mesurée en avertissement, avec ses déclenchements comparés à l'évaluation humaine, avant d'en faire un rejet. |
| **Tests prévus** | (1) 3 distracteurs bruit → rejet ; (2) 2 adjectifs sur 3 pour un nom → rejet ; (3) distracteurs frères → accepté ; (4) un sigle parmi des sigles → accepté ; (5) comparaison des déclenchements avec l'évaluation humaine r3. |

---

## Décision demandée

| Règle | Proposition |
|---|---|
| E22, E23, E24, E25 | à implémenter comme **rejets** (étape 4 du plan, ou dès l'étape 1 pour E23, qui protège la correction de `_NUM_UNIT`) |
| E26 | **avertissement W5** d'abord, puis rejet une fois l'étape 5 faite |
| E27 | **après l'étape 1**, d'abord en avertissement, puis rejet selon l'accord avec l'évaluation humaine |
