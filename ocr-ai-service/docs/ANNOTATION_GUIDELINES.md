# Annotation Guidelines — v2.1

These guidelines apply in the same way to every sentence, whether it is
annotated by the AI or validated by a human. Their goal is that **two people
applying them reach the same label**. When a rule decides a case, follow the
rule, even if your intuition says otherwise.

v2 fixed the disagreements measured during the round-1 blind validation
(κ importance 0.34; type 0.25; difficulty ≈ 0). v2.1 makes **importance stricter**
after round 2 (κ type 0.77, but importance 0.28: the human reference was
stricter than v2). The list of changes is at the end.

Example sentences are quoted **verbatim** from the courses, so some are in French.
Cue words are given in English **and** French, because the corpus is bilingual.

## 0. What you may look at

Judge **the sentence in the blue frame + the section title** shown above it.
The grey lines before and after are only there to help you find your way: do
not use them to complete the sentence. The future model will see the same
information (the sentence and its section), so the label must rely on it only.

**What the section title is used for.** A title that names a notion ("SVD
drawback", "Limites des VMs", "Docker - Avantages") can provide a **type cue**
(§2). Since v2.1 it **never provides the subject** for importance: the sentence
must name its notion itself (§1). A generic title ("Introduction", "Conclusion",
"Remarks", "Example", "Méthode", "Plan") provides nothing at all.

## 1. importance

### The main test

> **Does the sentence name the notion it is about, and does it state
> something about that notion that deserves a quiz question?**
> Yes → **IMPORTANT**. No → **NON_IMPORTANT**.

Length does not matter. A short sentence can be IMPORTANT if it names its
notion: "La difficulté de gérer plusieurs conteneurs simultanément" (names the
containers) → "Quelle est une difficulté de Docker ?".

### The subject must be identifiable

The notion must be **named in the sentence itself**, even if it is not the
grammatical subject: "Stop when the assignment function or centroids do not
change" names the centroids → IMPORTANT.

The section title does **not** count. A list item whose subject is only in the
title is **NON_IMPORTANT (subject not in sentence)**, even if the title is
precise:

- "difficult interpretation of trained models" (section *ML drawback*) → NON;
- "Useful for the identification of the sources" (section *English LIWC*) → NON;
- "Stop after a fixed number of iterations" (section *Introduction*) → NON.

Same for an unresolved pronoun ("Elles pourraient se révéler
contre-productives…") or "the goal / the example / it" with no named notion.
An "Example :" / "Ex:" prefix changes nothing: apply the same rule to the rest
of the sentence.

### Always NON_IMPORTANT, even if the test seems to pass

| Case | Precise definition | Real examples |
|---|---|---|
| **Title or subtitle** | the tool shows a TITLE badge | "Docker - Workflow et Commandes", "Les possibilités de coopération" |
| **Question asked by the course** | the sentence ends with "?" | "How can we influence the clustering at this step?" |
| **Transition, announcement, meta** | outline, author, slide template, "Questions?", announcement of what follows | "Modèle de présentation Télécom ParisTech" |
| **Fragment** | cut sentence where the missing part carries the information; **subordinate clause with no main clause** | "C'est une technologie qui permet d'exécuter plusieurs"; "In order to obtain representations for words that did not appear in the training data." |
| **Label** | **verbless** noun phrase that only names something, with at most a gloss of 4 words or fewer that **rephrases** it (a gloss that adds a new notion or property is not a rephrasing: "Bert representation : contextualized word embeddings" is a definition) | "Tests Dynamiques (Code en Exécution)", "Rapport → Affiche les résultats", "c) Imports non utilisés java" |
| **Details of a study used as an illustration** | the data, corpus or experimental setting of a paper cited as an example | "Data: Asynchronous job interviews", "data: peer-tutoring interactions (23000 utterances)", "Detect extrovert personality in job interview data => personality traits" |
| **Data examples** | data **quoted as is**: review sentences, raw values, lists of raw examples (not categories such as "tweet" or "newspaper article") | "This travel was a mistake.", "Frustration, satisfaction, fear, etc." |
| **Code, command, URL, reference** | with no explanation of what it does | "Installation avec Docker Étape 1 : Lancer SonarQube bash", "Emotion Markup Language: http://…" |
| **Practical step of an exercise or tool setup** | a hands-on step (create, click, configure, install, run a command) in a lab, exercise or tool configuration; steps of a **method or algorithm** that name their notion stay IMPORTANT | "1.Créer un "pipeline" en tant que type de projet;", "Analyser un projet Maven mvn clean verify sonar:sonar" |
| **Name + tools** | a notion followed only by tool, product or plugin names (in parentheses or in a list), with no statement about them | "Plugins de gestion de sources (Git plugin),", "VMs dans le Cloud (Azure, AWS, VMware)" |
| **List announcement** | a sentence that introduces what follows and ends with ":" | "La virtualisation lourde, appelée aussi virtualisation à base d'hyperviseur :" |
| **Analogy** | a comparison with everyday life used to explain ("C'est comme…", "it is like…") | "Analogie : C'est comme un correcteur orthographique pour ton code…" |

### Borderline cases decided: IMPORTANT

- **Noun phrase that states something**: it is not a label if it links **two
  course notions named in the sentence** with a linking word (for, pour, de… à,
  avec) ("Topic similarity for topic clustering"), or if it expresses a
  **quality** with an evaluative adjective ("Effective use of word order").
- **Cut list item whose main idea is complete**: "drawback : pre-trained models
  have difficulties to deal with data that is" → we already know what the
  drawback is → IMPORTANT.
- **Study with a conclusion**: if the sentence contains a **generalisable
  conclusion** (a result, an observed effect), it is IMPORTANT even if it also
  describes the study's setting.
- **Name + real explanation** (more than a rephrasing): "Actions pré-build :
  permet de configurer les étapes de construction Maven".
- **Cut sentence whose main idea is already complete**: "pre-trained word
  vectors : representations learned on big unlabelled".
- **"Ex:" that explains a course notion**, not a data example: "Ex: Mood
  (diffuse non-caused low-intensity long-duration change in subjective feeling)".
- **General numeric result**, even if attributed to a study: "…pourrait
  entraîner une chute de 5 % du PIB mondial, d'après une étude de l'OMC".
  The "details of a study" rule only covers the data and setup of a study used
  as an illustration, not its conclusions.

## 2. knowledge_type (only if IMPORTANT)

Apply the tests **in order** and stop at the **first one that applies**.
Specific types require an **explicit cue**, in the sentence **or in a useful
section title** ("Limites des VMs", "Docker - Avantages", "SVD drawback").
Never infer them from what you know about the topic. Without an explicit cue,
the type is **FACT**.

### Test 1: DEFINITION

The sentence says what a **named** notion **is** (named in the sentence or by
the section title). **Closed list** of accepted forms:

- "X is / are / means / refers to / is defined as / is a …", or in French
  "X est / sont / désigne / consiste en / signifie";
- "X = …";
- "X : explanation" or "X (explanation)", **only if X is a course notion** (a
  term, a method, a tool, a component);
- "X : allows to… / is used to… / its role or mission is…", or in French
  "X : permet de… / sert à… / a pour rôle ou mission de…", when X is a
  component or an institution.

**Not definitions**:

- "X : …" when X is an **evaluative word** (drawback, Évolutif), a **step name**
  (FORWARD) or a **criterion** (Modality). Move on to the next tests.
- "X is + past participle" ("Rules that are built on…", "nouns are attributed
  an SO…"): this is a property → next tests.
- A description whose notion is **not named**, neither in the sentence nor by a
  useful title: not a definition (and often the subject is not found →
  NON_IMPORTANT).

Examples: "Unsupervised learning : no labelling based on human expertise";
"Actions pré-build : permet de configurer…"; "Le FMI a pour mission de…".

### Tests 2 to 7

| Order | Type | Required explicit cue | Real examples |
|---|---|---|---|
| 2 | **COMPARISON** | **two or more notions named in the sentence** and set against each other: vs, unlike, whereas, more / less than, >, similar to, like, same as; FR: contrairement à, alors que, plus / moins que, similaire à, comme | "Alors même que le commerce de biens stagne, les échanges de services continuent à croître"; "Modality : Audio > Language > Video" |
| 3 | **PROCESS** | an action or an order: **instruction to carry out** (imperative or infinitive: Use, Stop, Install; FR: Installer, Indiquer…), step, first / then / next (FR: d'abord / ensuite / puis), "to compute X you first need Y", stopping condition; "→" **only if it links two actions or steps** | "FORWARD : we need to compute all the outputs of the m − 1 layer…"; "Stop when the centroids do not change" |
| 4 | **DISADVANTAGE** | an explicit negative word: drawback, limitation, disadvantage, problem, risk, hard / difficult to, not appropriate, not guaranteed, counter-productive, suffer from, harm, hinder; FR: limite, inconvénient, problème, risque, n'est pas garanti, contre-productif, subir, faire les frais de, pâtir, nuire, freiner | "drawback : pre-trained models have difficulties…"; "Portabilité d'application n'est pas garantie" (section *Limites des VMs*) |
| 5 | **ADVANTAGE** | an explicit positive word: advantage, benefit, best option, easier, better, effective, improves, strengthens, avoids, reduces; FR: avantage, améliore, renforce, évite, réduit; or a **quality used as a label** ("Évolutif : …") | "The best option when sufficient data…"; "few linguistic expertise is required…" (section *ML advantages*) |
| 6 | **APPLICATION** | an explicit use or domain: used for / in, applied to, application(s), use case, "in the field of"; FR: utilisé pour / dans, appliqué à, cas d'usage, « dans le domaine de » (a plain "for" is not enough) | "Pre-trained vectors are used for sentiment analysis" (template form) |
| 7 | **FACT** | everything else: property, characteristic, number, how something works, history, mathematical notation | "Un build est programmé toutes les 5 minutes"; "An assignment function f: D -> {1,…,K} that minimizes the objective function" |

Details:

- **Cue lists**: the listed words and their **direct synonyms** (same meaning,
  same strength). Nothing else.
- **Instruction vs description**: "Stop when the centroids do not change" is an
  action of the method → PROCESS. A sentence where the named notion *does*
  something ("SonarQube analyse le code…") is a description → next tests.
- **A numeric decrease or increase** ("une chute de 5 % du PIB") describes a
  quantity: it is not a DISADVANTAGE cue → FACT.
- **"allows to" / « permet de »**: "Component : allows to…" defines the
  component → DEFINITION (test 1). If it presents a benefit without defining the
  notion ("Cette approche permet également de paralléliser…") → ADVANTAGE.
- **COMPARISON** requires **both sides to be named**. In "There are no cycles or
  loops in the network such as in RNN", only one side is named, and no other
  test applies → FACT.
- **Mathematical arrows and colons** (f: D -> {1,…,K}) or "task => phenomenon"
  are not PROCESS cues.
- **An implicit advantage or drawback is not a cue.** With no evaluative word in
  the sentence or in a useful title → FACT.

## 3. difficulty — no longer annotated by hand

Round 1 showed that the perceived difficulty of a sentence is not reproducible
from one annotator to another (κ ≈ 0). It is therefore no longer annotated.

- **A priori**, before there are learner answers: difficulty is computed by an
  explicit, documented rule (type, length, presence of numbers or formulas,
  number of technical terms). It is not a training label.
- **A posteriori**: the difficulty of a question is measured on real learner
  answers (rate of correct answers). This measure replaces the a priori
  estimate as soon as there are enough answers (phases 10 to 12).

In the tool, the `difficulty` column can stay empty.

## 4. concept

The main notion in 1 to 3 words, in its canonical form, in the language of the
course ("Docker", "word2vec", "K-means", "SonarQube").

- If the sentence describes a property, drawback or step **of a method**, the
  concept is **the method**, often given by the section title ("Hard to
  incorporate new words or documents", section *SVD drawback* → "SVD").
- Also fill in the concept for titles when the notion is clear; otherwise leave
  it empty.

---

## Changes v1 → v2

| Point | v1 | v2 | Why |
|---|---|---|---|
| Allowed context | not specified | sentence + section title; generic titles excluded | the two annotators were not looking at the same thing |
| Importance test | list of examples | question test + identifiable subject + exclusion table | 31 of 34 disagreements went the same way (AI too broad) |
| Fragments, labels, study details | implicit | precise definitions + decided borderline cases | main source of disagreement |
| Titles | written rule | TITLE badge shown in the tool | 3 titles judged IMPORTANT because this was not visible |
| Type | free table | ordered tests, DEFINITION as a closed list, explicit cue required, otherwise FACT | confusion between FACT and the specific types |
| Difficulty | annotated EASY / MEDIUM / HARD | no longer annotated: a priori rule, then measured on answers | κ ≈ 0, label not reproducible |

**Dry run (v2).** Before release, the guidelines were applied as a dry run to the 100
round-1 sentences, counting the sentences for which they allowed two labels.
First draft: 27 ambiguous sentences (8 causes). After correction: 19 (9 finer
causes). These 9 causes were then fixed in turn (implied subject vs instruction,
pronouns, glosses, noun phrases, cue lists, studies with a conclusion,
"Example :", data examples, examples cited by the guidelines).

### Changes v2 → v2.1 (after round 2)

| Point | v2 | v2.1 | Why (round 2) |
|---|---|---|---|
| Subject | in the sentence **or** in a useful section title | **in the sentence only** | 7 of 19 disagreements: list items whose subject was only in the title |
| Name + tools | IMPORTANT (FACT) | NON_IMPORTANT | 2 disagreements |
| Exercise / tool-setup steps and commands | IMPORTANT (PROCESS) | NON_IMPORTANT (method and algorithm steps stay IMPORTANT) | 2 disagreements |
| List announcement ending with ":", analogy | not covered | NON_IMPORTANT | isolated disagreements, general rule |
| Types | — | unchanged (κ 0.77) | — |

Round 2: 17 of 19 importance disagreements went the same way (AI IMPORTANT,
human NON_IMPORTANT). The human annotator, who knows the courses best, is the
reference: v2.1 aligns importance with her stricter criterion. Round 3 measures
v2.1 on new sentences.
