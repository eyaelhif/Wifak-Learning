# Amélioration de la génération de quiz par ML/DL — Architecture & feuille de route

Document de conception (PFE Wifak Learning). Objectif : remplacer la génération
de quiz actuelle (un seul appel LLM sur un bloc de texte tronqué) par un
**pipeline de génération de questions ancré dans le cours et contrôlé par des
modèles**, de qualité défendable devant un jury data science.

---

## 1. Diagnostic de l'existant

Génération actuelle (`app/services/quiz_service.py`, méthode `_generate_via_ollama`) :

- un seul prompt système envoyé à un LLM local (Ollama, `.env` = `llama3.2:latest`, soit ~3 B) ;
- entrée = `analysis_text[:25000]` (le cours entier, tronqué, en vrac) ;
- sortie = 8-10 QCM en un seul JSON ; `temperature = 0.5` ;
- aucune vérification que la bonne réponse existe réellement dans le cours ;
- distracteurs laissés au modèle (souvent invraisemblables ou hors-sujet) ;
- parsing `json.loads` fragile → au moindre écart, on retombe sur un **fallback**
  (`_generate_fallback`) qui associe un mot-clé à une phrase et prend les autres
  mots-clés comme mauvaises réponses (qualité très faible).

**Causes racines de la mauvaise qualité :**

1. **Pas d'ancrage** : le modèle « invente » à partir d'un gros bloc → hallucinations, réponses fausses.
2. **Modèle trop faible** (3 B) pour un raisonnement pédagogique fiable.
3. **Distracteurs non maîtrisés** : ni plausibles, ni calibrés en difficulté.
4. **Aucun contrôle qualité** : rien ne filtre une question fausse, ambiguë ou dupliquée.
5. **Couverture non maîtrisée** : un seul passage tronqué → chapitres entiers ignorés.

## 2. Objectifs et exigences

| Exigence | Cible mesurable |
|---|---|
| Fidélité au cours (zéro hallucination) | ≥ 95 % des questions dont la réponse est *entailée* par un passage du cours |
| Exactitude de la bonne réponse | ≥ 95 % de *round-trip answerability* (un modèle QA retrouve la réponse) |
| Distracteurs plausibles | ≥ 80 % des distracteurs dans la « bande de similarité » cible |
| Couverture | ≥ 1 question par chapitre significatif |
| Difficulté | répartition contrôlée (ex. 30 % facile / 50 % moyen / 20 % difficile) |
| Langue | français (cours FR), robuste à l'anglais |
| Non-régression produit | fallback conservé si les modèles sont indisponibles |

## 3. Architecture cible (pipeline en étages)

```
Cours structuré (structured_content, par chapitre)
        │
        ▼
[1] Segmentation en passages + sélection des passages saillants (RAG)
        │
        ▼
[2] Sélection de la réponse (answer-aware) : span/kephrase par passage
        │
        ▼
[3] Génération de la question  ── voie A : LLM (Ollama 8B, few-shot)
                                └─ voie B : modèle DL fine-tuné (mT5/Barthez QG)
        │
        ▼
[4] Génération des distracteurs (embeddings + hard negatives + ressources FR)
        │
        ▼
[5] Couche de VALIDATION ML :
      - answerability (round-trip QA)
      - fidélité (NLI : réponse entailée par le passage ?)
      - déduplication sémantique
      - score de difficulté
        │
        ▼
QCM final (question, options, bonne réponse, explication, difficulté, passage source)
```

Chaque question **conserve son passage source** (traçabilité, explication, révision ciblée).

## 4. Détail des étages (techniques et modèles)

### [1] Segmentation + sélection de passages (RAG)

- **Découpage** par chapitre/sous-chapitre via `structured_content` (déjà produit),
  puis en passages de ~100-200 tokens avec léger chevauchement.
- **Embeddings** : réutiliser le vector store existant
  (`sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`) ou monter en
  gamme avec `intfloat/multilingual-e5-base` ou `dangvantuan/sentence-camembert-base`.
- **Sélection des passages saillants** : score = densité de concepts-clés +
  centralité (similarité au centroïde du chapitre) → on génère surtout sur le
  contenu important, pas sur les transitions.
- *Pourquoi (DS)* : ancrer chaque question dans UN passage supprime l'essentiel
  des hallucinations et donne une couverture équilibrée.

### [2] Sélection de la réponse (answer-aware QG)

- Choisir d'abord le **span de réponse** dans le passage, puis générer la question
  POUR cette réponse (paradigme *answer-aware question generation*).
- Techniques : extraction de mots/phrases-clés **KeyBERT** (avec un
  sentence-transformer FR) ou **YAKE** (léger, multilingue) ; ou spans nominaux
  (spaCy `fr_core_news_lg`) ; sélection par saillance (TF-IDF/embedding).
- *Pourquoi* : garantit une correspondance nette question ↔ réponse (au lieu de
  laisser le modèle inventer les deux).

### [3] Génération de la question

**Voie A — LLM local amélioré (rapide, robuste)**
- Modèle : `llama3.1:8b` ou `qwen2.5:7b` (bien meilleurs que 3 B).
- Prompt **few-shot** (2-3 exemples de QCM de qualité), génération **par passage**,
  `temperature ≈ 0.3`, sortie JSON contrainte, parsing robuste (extraction du 1ᵉʳ
  tableau JSON valide).

**Voie B — modèle DL dédié fine-tuné (axe deep learning fort, GPU dispo)**
- Base : **mT5-base/large** ou **Barthez** (BART français) ou architecture
  **encoder-decoder CamemBERT2CamemBERT**.
- Tâche : *answer-aware QG* — entrée `« génère une question : <réponse> </s> <passage> »`,
  sortie = la question. Fine-tuning sur **FQuAD** + **PIAF** (+ SQuAD-FR traduit).
- Avantage jury : contribution DL mesurable, spécialisée français, indépendante d'un LLM propriétaire.

### [4] Génération des distracteurs (le point le plus faible aujourd'hui)

- **Candidats** : concepts/entités du cours (mots-clés, titres, entités spaCy).
- **Sélection par similarité** : embeddings, on garde les distracteurs dans une
  **bande de similarité** avec la bonne réponse (ni quasi-synonymes = ambigus,
  ni trop éloignés = triviaux) → *hard negatives* plausibles.
- **Enrichissement lexical FR** (option) : **JeuxDeMots**, **WOLF** (WordNet
  français), **ConceptNet** pour des voisins sémantiques du même type.
- **Contrôles** : type/format cohérent avec la réponse, pas de chevauchement
  textuel, unicité.
- *Option DL avancée* : fine-tuner un T5 de *distractor generation* (littérature
  sur RACE en anglais ; en FR, l'approche embeddings reste la plus rentable).

### [5] Couche de validation ML (cœur data science)

- **Answerability / round-trip QA** : répondre à la question générée avec un
  extracteur QA FR (`etalab-ia/camembert-base-squadFR-fquad-piaf` ou le
  `deepset/xlm-roberta-base-squad2` déjà en config) ; si la réponse retrouvée ≈
  réponse visée (EM/F1 ou similarité), on garde, sinon on rejette.
- **Fidélité (NLI)** : un modèle **NLI multilingue**
  (`MoritzLaurer/mDeBERTa-v3-base-xnli...`) vérifie que « passage ⇒ (question a
  pour réponse X) » est *entailment* → élimine les hallucinations.
- **Déduplication sémantique** : embeddings des questions, suppression des
  quasi-doublons (cosinus > seuil) + *self-BLEU* pour la diversité.
- **Score de difficulté** : features (rareté/IDF de la réponse, similarité
  moyenne des distracteurs, longueur, profondeur dans le plan) → règle ou petit
  classifieur ; permet d'imposer la répartition de difficulté cible.

## 5. Piste fine-tuning (GPU disponible)

- **Données** : FQuAD (1.0/1.1), PIAF, SQuAD-FR ; pour l'évaluation MCQ,
  s'inspirer de **FrenchMedMCQA** (QCM en français) comme jeu de référence de format.
- **Modèle QG** : mT5-base (démarrage) → mT5-large ou Barthez si la VRAM le permet ;
  objectif *answer-aware QG* ; entraînement seq2seq classique (teacher forcing),
  early stopping sur une métrique de validation.
- **Hyperparamètres de départ** : lr 3e-4 (mT5), batch effectif 16-32 (grad
  accumulation), 3-5 epochs, max_len entrée 512 / sortie 64, beam search (4) +
  éventuellement *diverse beam* pour varier les questions.
- **Éval du modèle QG** : BLEU-4 / ROUGE-L / METEOR vs questions de référence,
  puis surtout les métriques *aval* (answerability, entailment) sur le cours réel.
- **Distracteurs (option DL)** : modèle génératif de distracteurs fine-tuné, ou
  ré-ordonnancement des candidats par un classifieur de plausibilité.

## 6. Jeu de données et protocole d'évaluation

**Métriques automatiques** (calculables à chaque exécution) :

- *Answerability rate* (round-trip QA, EM/F1) ;
- *Faithfulness* (taux d'entailment NLI) ;
- *Distractor plausibility* (% dans la bande de similarité cible) et
  *discrimination* (écart de similarité bonne réponse vs distracteurs) ;
- *Diversité* (distinct-1/2, self-BLEU, dispersion des embeddings) ;
- *Couverture* (fraction de chapitres/concepts couverts) ;
- *Calibration de difficulté* (distribution obtenue vs cible).

**Évaluation humaine** (échantillon) : grille 1-5 sur pertinence, exactitude,
plausibilité des distracteurs, clarté, difficulté ressentie. Option : *LLM-as-judge*
(un modèle fort note selon la même grille) pour passer à l'échelle.

**Protocole A/B** : mêmes cours, ancien pipeline vs nouveau, comparaison sur les
métriques ci-dessus + préférence humaine → tableau directement exploitable dans
le rapport.

## 7. Intégration applicative

- Nouveau module `quiz_service_v2` (ou refonte de `QuizGenerator`) exposant la même
  interface `generate(...)` → aucune rupture pour `course_analysis_service`.
- **Flag de bascule** (`.env`, ex. `QUIZ_ENGINE=v2`) pour comparer ancien/nouveau
  et sécuriser un retour arrière.
- **Endpoint dédié** `POST /courses/{id}/quiz/regenerate` pour régénérer UNIQUEMENT
  le quiz d'un cours déjà analysé (sans relancer toute l'analyse).
- **Fallback** actuel conservé si Ollama / modèles indisponibles.
- Persistance : stocker aussi le **passage source** et les **scores de validation**
  par question (utile pour l'explication et le rapport).

## 8. Feuille de route (par phases)

| Phase | Contenu | Effort | Livrable |
|---|---|---|---|
| 0 | Quick wins : modèle 8B, prompt few-shot, génération par chapitre, T°=0.3, parsing JSON robuste, dédup | 0.5-1 j | quiz nettement meilleur, faible risque |
| 1 | RAG + answer-aware (réutilise le vector store) | 2-4 j | questions ancrées + passage source |
| 2 | Validation ML (answerability + NLI + dédup + difficulté) | 2-4 j | filtrage qualité mesurable |
| 3 | Distracteurs par embeddings (+ ressource FR) | 1-2 j | distracteurs plausibles |
| 4 | Éval (métriques + A/B) + (option) fine-tuning mT5/Barthez QG sur GPU | 1-2 sem | axe DL + résultats pour le rapport |

## 9. Risques et garde-fous

- **Latence** : la validation multi-modèles ralentit la génération → mettre en
  cache les embeddings, traiter par lots, exécuter la validation en parallèle.
- **Sur-filtrage** : des seuils trop stricts vident le quiz → seuils calibrés sur
  un petit jeu de validation, avec un minimum de questions garanti (repli assoupli).
- **Dépendance modèles** : tout doit dégrader proprement vers le fallback.
- **Biais linguistique** : vérifier la robustesse sur cours FR ET EN.
- **Reproductibilité** (exigence PFE) : fixer les seeds, versionner modèles et seuils.

## 10. Références (modèles / jeux de données, Hugging Face)

- Embeddings : `paraphrase-multilingual-MiniLM-L12-v2`, `intfloat/multilingual-e5-base`, `dangvantuan/sentence-camembert-base`
- QA FR : `etalab-ia/camembert-base-squadFR-fquad-piaf`, `deepset/xlm-roberta-base-squad2`
- NLI : `MoritzLaurer/mDeBERTa-v3-base-xnli-multilingual-nli-2mnli`
- QG (fine-tuning) : bases `google/mt5-base|large`, `moussaKam/barthez`
- Mots-clés : KeyBERT, YAKE, spaCy `fr_core_news_lg`
- Données FR : FQuAD, PIAF, SQuAD-FR ; format QCM : FrenchMedMCQA
- Ressources lexicales : JeuxDeMots, WOLF, ConceptNet

---

*Prochaine étape suggérée : valider ce plan, puis démarrer par la Phase 0 (gain
immédiat) en parallèle de la préparation des données de fine-tuning (Phase 4).*
