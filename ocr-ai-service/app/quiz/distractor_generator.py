# -*- coding: utf-8 -*-
"""Phase 8 — Distracteurs (mauvaises réponses) tirés du MÊME cours, 100 % local.

Principe : un bon distracteur est **plausible** (même nature que la bonne réponse,
même thème) mais **faux** (ce n'est pas la réponse, et il n'apparaît pas dans la
phrase source). Aucune connaissance n'est inventée : tous les distracteurs textuels
sont des termes du cours.

1. Vocabulaire du cours (`CourseVocabulary`) : termes définis (« X : … », « X est un… »),
   concepts des phrases et sigles. Les mots courants isolés sont exclus : un essai
   sur le cours Docker donnait des distracteurs de nature différente de la réponse
   (« partagent », « Léger » pour « ressources »), faciles à éliminer. Chaque terme est
   représenté par le TF-IDF moyen des phrases où il apparaît (son contexte).
2. Choix : les termes du même genre (sigle, expression, mot) dont le contexte est le
   plus proche de celui de la phrase de la question (similarité cosinus), en excluant
   la bonne réponse, ses variantes et tout terme présent dans la phrase.
3. Nombres : variations de la bonne valeur (×2, ÷2, ±1 ordre de grandeur…) avec la
   même unité.
"""
from __future__ import annotations

import re
import unicodedata
from collections import Counter

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

try:
    from app.nlp.feature_extraction import SECTION_CUES
    from app.nlp.preprocessing import STOPWORDS, preprocess
except Exception:  # noqa: BLE001
    from feature_extraction import SECTION_CUES  # type: ignore
    from preprocessing import STOPWORDS, preprocess  # type: ignore

_ACRONYM = re.compile(r"\b[A-Z][A-Z0-9]{1,7}s?\b")
_DEF_COLON = re.compile(r"^\s*([^:]{2,40}?)\s*:\s+(\S.{8,})$")
_DEF_VERB = re.compile(r"^\s*((?:(?:le|la|les|l['’]|un|une|the|an?)\s+)?[\wÀ-ÿ'’\- ]{2,40}?)\s+"
                       r"(est une?|sont des|désigne|consiste en|signifie|is an?|are|means|refers to|is defined as)\s+"
                       r"(\S.{8,})$", re.I)
_LEAD_ARTICLE = re.compile(r"^(?:le|la|les|l['’]|un|une|des|the|an?)\s+", re.I)
# unités de stockage SENSIBLES À LA CASSE : « 2008 to provide », « figures 15 to 27 » lisaient « to » comme
# « To » (téraoctets) -> faux nombres à trous « 2009 to » (audit des distracteurs, 3 questions)
_NUM_UNIT = re.compile(r"(?<![\w.])(\d+(?:[.,]\d+)?)(\s?(?:%|ms|s|min|minutes?|h|heures?|hours?|secondes?|seconds?|"
                       r"(?-i:[GTMK][oBb]|go|mo|ko)|bits?|octets?|bytes?|dollars?|€|\$|ans|années|years?|mois|months?|"
                       r"semaines?|weeks?|jours?|days?))?(?![\w.])", re.I)
_BAD_TERM = re.compile(r"^(?:note|exemple|example|ex|remarque|attention|important|input|output|data|option|"
                       r"other option|solution|hypothesis|hypothèse|step \d+|étape \d+|forward|backward|"
                       r"practice|pratique|exercise|exercice|question|quiz|todo|to do|rappel|reminder|"
                       r"d[ée]finition|analogie|analogy|illustration|figure|source|tableau|graphique|r[ée]sultat|result|"
                       r"drawbacks?|advantages?|avantages?|inconv[ée]nients?|limites?|limitations?|method|méthode|"
                       r"ce qui se passe|what happens|principle|principe|main idea|idée|idea|goal|objectif|aim|"
                       r"important question|question importante|intuition|approach|approche|first approach|"
                       r"second approach|première approche|deuxième approche|motivation|context|contexte|"
                       r"overview|aperçu|summary|résumé|conclusion|introduction)$", re.I)
_TRAIL_LABEL = re.compile(r"\s+(?:D[ée]finition|Definition|Analogie|Analogy)$")
# étiquettes numérotées (« Task#2 », « Step 1 », « Partie 3 », « Exercice 2 ») : ce ne sont pas des termes
_LABEL_TERM = re.compile(r"#|\b(?:task|step|étape|phase|part|partie|chapter|chapitre|lecture|cours|lesson|leçon|"
                         r"exercice|exercise|question|slide|tp|td|lab|module|section|niveau|level|exemple|example)\s*\d+\b|"
                         # mot de liaison ou repère temporel seul / en fin de terme (« Code dupliqué Comme », « Avant »)
                         r"\b(?:comme|like|such as)$|^(?:avant|après|apres|before|after|maintenant|now|ensuite|puis)$", re.I)
# une « définition » qui commence par un démonstratif ou un pronom renvoie à la ligne précédente
_DEF_DEICTIC = re.compile(r"(?i)^(?:ces|cette|cet|ce|ceci|cela|il|elle|ils|elles|these|this|those|it|they)\b")


_LEAD_BULLET = re.compile(r"^(?:(?:I|o|▪|•|➢|►)\s+(?=[A-ZÀ-Ý])|>\s*)")   # puces de diapositive lues par l'OCR (« I Wanted outputs »)
_BROKEN_DEF = re.compile(r"(?<=\w)\s+(?:I|o)\s+[A-Z][a-z]|\s{2,}|−.*−")
_SUBORD = re.compile(r"^(?:once|when|if|as|since|because|while|after|before|then|so|we|you|lorsque|quand|si|"
                     r"comme|car|puis|ensuite|alors|dans|in|on|at|with|for|pour|avec|nous|vous|on)\b", re.I)


# ── Qualité du vocabulaire (audit des distracteurs, nov. 2026) ────────────────────────────────────
# Une « définition » X is / are … qui n'en est pas une : un début de phrase pris pour un terme
# (« What follows are two examples… », « Following the description are… », « Scope There are… »).
_VERB_DEF_BAD_SUBJECT = re.compile(
    r"(?i)^(?:what|which|there|here|following|ensuring|making|using|having|being|getting|voici|voilà)\b"
    r"|\b(?:there|here|follows?|following)$")
# « Ensuring that IT controls are … », « Setting the Ground » : une ACTION (verbe en -ing suivi de son complément) ;
# « Clustering », « Learning rate » restent des notions
_VERB_DEF_GERUND = re.compile(r"^[A-ZÀ-Ý][a-zà-ÿ]+ing\s+(?:\S+\s+)?(?:that|the|a|an|whether|how|its|their|this|these|those)\b")
_VERB_DEF_NEGATIVE = re.compile(r"(?i)^(?:are|is|est|sont)\s+(?:not|pas)\b")   # « Labelled data are not … »
# Référence bibliographique (« "Aspect-Based Sentiment Analysis: A Survey…" IEEE Transactions … »)
_BIBLIO = re.compile(r"(?i)\b(?:ieee|acm|arxiv|doi|proceedings|transactions on|journal of|springer|elsevier|"
                     r"vol\.|pp\.)(?!\w)|^\s*[\"“«]")
# Titre de STRUCTURE du document, pas une notion (« Objectifs du Chapitre », « Appendix J—Sample Approach »)
_STRUCT_TITLE = re.compile(
    r"(?i)^(?:(?:objectifs?(?: pédagogiques)?|plan|sommaire|agenda|outline|introduction|conclusion|références|"
    r"references|bibliographie|takeaways?|key points?|key inputs?|points? clés?|à retenir)"
    r"(?:\s+(?:du|de la|of the)\s+(?:chapitre|cours|module|séance|chapter|course|lecture))?\s*[:.]?$"
    r"|(?:annexes?|appendix|appendices|chapitre|chapter|partie)\b)")    # « Plan de test », « Objectifs de contrôle » : gardés
# Expression coupée : finit par un mot-outil ou un chiffre (« Modèle en 3 »), ou contient une virgule (« Structure, rôles »)
_CUT_END = re.compile(r"(?i)(?:\b(?:en|de|du|des|à|au|aux|of|to|for|and|et|ou|or|in|on|with|avec|par|the|a|an|le|la|les)"
                      r"|\d)$|,")
# Section ou ligne d'EXEMPLES : ses termes sont des exemples (« Institut national de santé »), pas des notions
_EXAMPLE_SECTION = re.compile(r"(?i)(?:\bautres? exemples?|\bexemples?\b|\bexamples?\b|\be\.g\.|^ex\s*:|"
                              r"\bpar exemple\b|\bfor instance\b)")
_EXAMPLE_LINE = re.compile(r"(?i)^\s*(?:ex|e\.g\.|exemple|example)\s*[:.]")


def reliable_definition(text: str, d: tuple[str, str]) -> bool:
    """La définition (terme, explication) trouvée par `split_definition` est-elle fiable pour le VOCABULAIRE des
    distracteurs ? La forme « X : explication » reste sûre ; la forme « X is / are … » est vérifiée."""
    term, definition = d
    if _BIBLIO.search(text):
        return False
    if _DEF_COLON.match(text):
        return True
    return not (_VERB_DEF_BAD_SUBJECT.search(term) or _VERB_DEF_GERUND.match(term)
                or _VERB_DEF_NEGATIVE.match(definition))


def norm(s: str) -> str:
    """Forme normalisée pour comparer des termes (minuscules, sans accents, pluriel simple)."""
    s = unicodedata.normalize("NFKD", (s or "").lower())
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    words = re.sub(r"[^a-z0-9]+", " ", s).split()
    return " ".join(w[:-1] if len(w) > 3 and w.endswith("s") else w for w in words)


def split_definition(text: str) -> tuple[str, str] | None:
    """« X : explication » ou « X est un … » -> (terme, définition), sinon None."""
    for rx, gi, gd in ((_DEF_COLON, 1, 2), (_DEF_VERB, 1, 3)):
        m = rx.match(text)
        if not m:
            continue
        term = _LEAD_ARTICLE.sub("", _LEAD_BULLET.sub("", m.group(gi).strip(" -–→*"))).strip().strip("\"'“”«»‘’ ")
        term = _TRAIL_LABEL.sub("", term)       # « Security Hotspots Définition : … » -> « Security Hotspots »
        if re.fullmatch(r"[A-ZÀ-Ý]{7,}", term) or re.search(r"(?i)\b(?:dit|says?|said)$", term):
            continue                            # « ILLUSTRATION : … », « SonarQube dit : … » : étiquettes de diapositive
        if re.match(r"(?i)^(?:some|many|most|all|several|few|certain|certains?|certaines?|plusieurs|quelques|"
                    r"beaucoup|la plupart|tous|toutes)\b", term):
            continue                            # « Some workers : … » : un groupe quelconque, pas un terme
        if len(term) < 2 or re.search(r"(?i)\b(?:that|which|who|of|the|qui|que|dont|de|des|du|la|le|les)$", term):
            continue                            # « Rules that : … », « B : … » : morceau de phrase, pas un terme
        if term.count("(") != term.count(")"):
            continue                            # « Version Entreprise (Entreprise Edition » : coupé au milieu
        definition = m.group(gd).strip()
        if rx is _DEF_VERB:
            definition = m.group(2) + " " + definition
        if _SUBORD.match(term):
            continue                            # « Once the embeddings are learned… » n'est pas une définition
        if rx is _DEF_VERB and re.match(r"^[a-zà-ÿ]\w*ing\b", term):
            continue                            # « annotating data in opinions is a difficult task » : action, pas un terme
        if _LABEL_TERM.search(term) or _DEF_DEICTIC.match(definition):
            continue                            # « Task#2: Sequential annotation… » : une étiquette, pas une définition
        if 1 <= len(term.split()) <= 5 and len(definition.split()) >= 3 and not _BAD_TERM.match(term) \
                and not re.match(r"^(?:il|elle|ce|cela|ceci|it|this|they|these|there|we|nous|on)$", term, re.I):
            return term, definition
    return None


def term_kind(term: str) -> str:
    if _ACRONYM.fullmatch(term.strip()):
        return "acronym"
    if re.fullmatch(r"\d+(?:[.,]\d+)?.*", term.strip()):
        return "number"
    return "multi" if len(term.split()) > 1 else "word"


SEM_WEIGHT = 0.5          # part du SENS dans le score (le reste : contexte TF-IDF dans le cours)
# au-delà : même notion dite autrement, donc réponse peut-être juste. Mesuré sur tes cours
# (scripts/apercu_distracteurs) : « VM » / « machine virtuelle » = 0,67 avec Ollama, alors que de
# vrais « frères » restent en dessous (clustering / classification 0,51, RNN / LSTM 0,42).
# Les vecteurs spaCy ne repèrent pas ces synonymes (0,25) : seuil haut, pour les seuls quasi-doublons.
SEM_SYNONYM = {"ollama": 0.6, "spacy": 0.85}
# Distracteur FRÈRE (cité dans la même section que la phrase de la question) : mesuré sur les distracteurs
# pré-annotés, 73 % de bons dans la même section (37) contre 33 % ailleurs (155). Valeur choisie par
# expérience (classement des distracteurs annotés, 0 / 0,05 / 0,1 / 0,15 / 0,2 / 0,3 essayés, sans moteur de
# sens et avec spaCy) : 0,1 donne le meilleur classement des bons avant les mauvais. 0 = comportement d'avant.
# (Essayé aussi et NON retenu : exclure les sigles face aux expressions — le classement se dégrade.)
SIBLING_BONUS = 0.1


_ASCII_DICT: set | None = None


def _ascii(w: str) -> str:
    return "".join(ch for ch in unicodedata.normalize("NFKD", w.lower()) if not unicodedata.combining(ch))


def _in_dictionary(word: str, tables) -> bool:
    """Mot FRANÇAIS écrit en capitales (« ESPRIT », « MODELE », « PRIVEE », « TROIS »), sans tenir compte
    des accents. Les mots anglais en capitales sont le plus souvent des mots-clés techniques
    (« SELECT », « POST », « MAVEN ») : gardés."""
    global _ASCII_DICT
    if _ASCII_DICT is None:                    # construit une fois (lecture seule ensuite)
        _ASCII_DICT = {_ascii(w) for w in tables[0]}
    return _ascii(word) in _ASCII_DICT and word.lower() not in tables[1]


# mots courants de deux lettres écrits en capitales dans les diapositives (« AS », « BY », « US », « AI »,
# « CA ») : liste fermée. Les tables de mots contiennent aussi beaucoup de vrais sigles de deux lettres
# (« RM », « BD », « GL », « AM ») : elles ne servent donc pas à ce test.
_SHORT_WORDS = frozenset("""AS BY US AU CA AI IT IN ON OR TO OF AT IF IS DO GO NO SO UP WE ME MY BE HE AN
    LE LA DE DU EN ET OU UN IL SI NE SE CE TA MA SA TU ON NI OÙ""".split())


class CourseVocabulary:
    """Termes d'un cours + leur contexte (TF-IDF), construit à partir des phrases classées."""

    def __init__(self, sentences: list[dict]):
        self.sentences = sentences
        self.texts = [preprocess(s["text"], s.get("language", "")).clean for s in sentences]
        self.vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True, min_df=1)
        self.X = None
        if any(t.strip() for t in self.texts):
            try:
                self.X = self.vec.fit_transform([t.lower() for t in self.texts])
            except ValueError:                  # que des mots vides ou des symboles : pas de contexte TF-IDF
                self.X = None
        imp = [i for i, s in enumerate(sentences) if s.get("importance") == "IMPORTANT" or s.get("quiz_candidate")]
        terms: dict[str, str] = {}          # norm -> forme affichée
        self.defined: dict[str, str] = {}   # norm -> définition
        self.defined_src: dict[str, dict] = {}   # norm -> phrase source (section, page)
        self.examples: set[str] = set()     # termes définis dans une section ou une ligne d'EXEMPLES
        origin: dict[str, str] = {}         # norm -> « défini » / « concept » / « sigle »
        # une ligne répétée à l'identique sur plusieurs pages est un en-tête ou un pied de page, pas du contenu
        repeated_lines = Counter(norm(t) for t in self.texts)
        for i in imp:
            d = split_definition(self.texts[i])
            if d and _BROKEN_DEF.search(d[1]):
                d = None                        # « y one hot vector of the target I The model… » : puces fusionnées
            if d and (not reliable_definition(self.texts[i], d) or repeated_lines[norm(self.texts[i])] >= 3
                      or _STRUCT_TITLE.match(d[0])):
                d = None                        # « What follows are… », référence bibliographique, en-tête répété
            if d:
                terms.setdefault(norm(d[0]), d[0])
                origin.setdefault(norm(d[0]), "défini")
                self.defined[norm(d[0])] = d[1]
                self.defined_src[norm(d[0])] = sentences[i]
                if _EXAMPLE_SECTION.search(sentences[i].get("section_title") or "") \
                        or _EXAMPLE_LINE.match(sentences[i].get("text") or ""):
                    self.examples.add(norm(d[0]))
            c = (sentences[i].get("concept") or "").strip()
            # un concept n'entre dans le vocabulaire que s'il apparaît tel quel au moins 2 fois dans le
            # cours (évite les concepts tronqués comme « neural probabilistic language »)
            if c and len(c) > 2 and not _BAD_TERM.match(c) and not _SUBORD.match(c) and not _LABEL_TERM.search(c) \
                    and not _STRUCT_TITLE.match(c) and not _CUT_END.search(c) \
                    and sum(t.lower().count(c.lower()) for t in self.texts) >= 2 \
                    and not self._always_continued(c):
                terms.setdefault(norm(c), c)
                origin.setdefault(norm(c), "concept")
        # sigles : SVD, RNN, CPU… mais pas les mots anglais écrits en capitales dans les
        # diapositives (INPUT, PRACTICE) : exclus s'ils apparaissent aussi en minuscules
        full = " ".join(self.texts)
        lower_words = set(re.findall(r"\b[a-zà-ÿ]{2,}\b", full))
        for t in self.texts:
            for a in _ACRONYM.findall(t):
                if a.lower().rstrip("s") not in lower_words and a.lower() not in lower_words and len(a) <= 6 \
                        and self._real_acronym(a, sentences):
                    terms.setdefault(norm(a), a)
                    origin.setdefault(norm(a), "sigle")
        self.terms = {k: v for k, v in terms.items() if k and v}
        # provenance de chaque terme (audit) : origine, page et section de sa première apparition
        self.provenance: dict[str, dict] = {}
        for k, v in self.terms.items():
            src = self.defined_src.get(k) or next((s for s in sentences if v.lower() in (s.get("text") or "").lower()), {})
            self.provenance[k] = {"origine": origin.get(k, "concept"), "page": src.get("page"),
                                  "section_id": src.get("section_id"), "section": src.get("section_title")}
        # qualités listées (« Léger », « Portable » sous « Docker - Avantages ») : ce sont des ADJECTIFS,
        # jamais de bonnes mauvaises réponses pour un nom (« conteneur ») et inversement
        self.qualities = {k for k, src in self.defined_src.items()
                          if SECTION_CUES["sec_advantage"].search(src.get("section_title") or "")
                          or SECTION_CUES["sec_disadvantage"].search(src.get("section_title") or "")}
        # contexte de chaque terme = moyenne TF-IDF des phrases qui le contiennent
        self.context = {}
        low = [t.lower() for t in self.texts]
        for k, v in self.terms.items():
            ids = [i for i, t in enumerate(low) if v.lower() in t]
            if ids and self.X is not None:
                self.context[k] = np.asarray(self.X[ids].mean(axis=0)).ravel()

    def _real_acronym(self, a: str, sentences: list[dict]) -> bool:
        """Écarte les faux sigles (audit du quiz : « ESPRIT », « TESTER », « II » proposés comme mauvaises
        réponses) : chiffre romain, en-tête / pied de page répété sur la plupart des pages (logo de
        l'école), mot du dictionnaire écrit en capitales et rare dans le cours. Un vrai sigle est cité au
        moins deux fois (« SELECT », « HDFS ») ou défini."""
        if re.fullmatch(r"[IVXLCDM]+", a):
            return False
        ids = [i for i, t in enumerate(self.texts) if re.search(rf"(?<!\w){re.escape(a)}(?!\w)", t)]
        repeated = Counter(norm(t) for t in self.texts)
        if ids and sum(repeated[norm(self.texts[i])] >= 3 for i in ids) >= 0.5 * len(ids):
            return False                        # surtout dans des lignes répétées à l'identique : logo, pied de page
        try:
            from app.quiz.quality import _vocab
            tables = _vocab()
        except Exception:  # noqa: BLE001
            tables = None
        if a.upper() in ("NB", "PS", "EX", "OK", "TODO"):
            return False                        # « NB : … », « PS : … » : des étiquettes, pas des sigles
        word = bool(tables) and len(a) >= 3 and a.isalpha() and _in_dictionary(a, tables)
        short_word = a.upper() in _SHORT_WORDS
        if word or short_word:
            # « BON », « MIEUX », « TROIS » (mots français en capitales), « AS », « US », « AI » (mots de deux
            # lettres) : sigle seulement s'il est défini ou développé dans le cours (« CA : … », « … (CA) »)
            return self._expanded(a)
        return len(ids) >= 2                    # « SELECT », « DELETE » (cours SQL), « RM », « F1 » : cités au moins 2 fois

    def _expanded(self, a: str) -> bool:
        """Le sigle est défini (« HDFS : … ») ou développé (« Hadoop Distributed File System (HDFS) »)."""
        if norm(a) in getattr(self, "defined", {}):
            return True
        rx = re.compile(rf"\(\s*{re.escape(a)}\s*\)|^\s*{re.escape(a)}\s*(?::|\(|=|-\s)")
        return any(rx.search(t) for t in self.texts)

    def _always_continued(self, c: str) -> bool:
        """Concept toujours suivi du même mot dans le cours (« Train multilayer neural » -> networks) : c'est un
        morceau d'expression, pas un terme complet."""
        rx = re.compile(rf"(?<!\w){re.escape(c.lower())}(?!\w)(\s+[a-zà-ÿ0-9][\w\-]*)?")
        nxt = [(m.group(1) or "").strip() for t in self.texts for m in rx.finditer(t.lower())]
        if len(nxt) < 2 or "" in nxt:
            return False                        # au moins une fois en fin de phrase : terme complet
        word, n = Counter(nxt).most_common(1)[0]
        return n == len(nxt) and word not in STOPWORDS

    # ── Proximité de SENS entre termes (Quiz : piste 2 des mauvaises réponses) ──────────────
    # Le TF-IDF ci-dessus compare des morceaux de LETTRES : « intégration continue » peut sortir
    # pour « Jenkins ». On ajoute une proximité de sens entre la réponse et chaque candidat :
    #   - « ollama » : modèle d'embeddings multilingue servi par Ollama (le même que le chatbot,
    #     `paraphrase-multilingual` par défaut), une seule requête par cours ;
    #   - « spacy »  : vecteurs de mots spaCy déjà présents (models/embeddings), moins bons sur le
    #     vocabulaire technique (mesuré : Docker / Maven 0,42 > Docker / Kubernetes 0,29) ;
    #   - « off »    : comportement d'origine.
    # Si le moteur demandé ne répond pas, on passe au suivant (ollama -> spacy -> off).
    def _semantic_table(self) -> dict:
        if getattr(self, "_sem", None) is not None:
            return self._sem
        self._sem, self.semantic_engine = {}, "off"
        try:
            from app.core.config import settings
            mode = str(getattr(settings, "quiz_distractors_semantic", "ollama") or "off").lower()
        except Exception:  # noqa: BLE001
            mode, settings = "off", None
        displays = sorted(set(self.terms.values()))
        if not displays or mode == "off":
            return self._sem
        if mode == "ollama":
            try:
                import httpx
                base = str(getattr(settings, "ollama_base_url", "http://localhost:11434")).rstrip("/")
                model = getattr(settings, "quiz_distractors_embed_model", None) or "paraphrase-multilingual"
                r = httpx.post(f"{base}/api/embed", json={"model": model, "input": displays}, timeout=60)
                if r.status_code >= 400:
                    raise RuntimeError(f"Ollama {r.status_code}")
                vecs = np.asarray(r.json()["embeddings"], dtype=np.float32)
                vecs /= np.linalg.norm(vecs, axis=1, keepdims=True) + 1e-9
                self._sem = dict(zip(displays, vecs))
                self.semantic_engine = f"ollama:{model}"
                return self._sem
            except Exception:  # noqa: BLE001  (Ollama arrêté ou modèle absent : secours)
                mode = "spacy"
        if mode == "spacy":
            try:
                from app.nlp import wordvectors as wv
                if wv.available():
                    for d in displays:
                        toks = [t.lower() for t in re.findall(r"[A-Za-zÀ-ÿ]+", d) if len(t) > 1]
                        if toks and wv.coverage(toks) >= 0.5:
                            v = wv.sentence_vector(toks)
                            n = float(np.linalg.norm(v))
                            if n:
                                self._sem[d] = v / n
                    self.semantic_engine = "spacy"
            except Exception:  # noqa: BLE001
                self._sem = {}
        return self._sem

    def _semantic_sim(self, answer: str, candidate: str) -> float | None:
        table = self._semantic_table()
        va, vc = table.get(answer), table.get(candidate)
        if va is None and table:
            va = self._embed_one(answer)        # réponse hors vocabulaire (groupe de mots, nombre…)
        if va is None or vc is None:
            return None
        return float(va @ vc)

    def _embed_one(self, text: str):
        """Réponse absente du vocabulaire (nombre, groupe de mots) : un seul appel, mis en cache."""
        if text in self._sem:
            return self._sem[text]
        if self.semantic_engine == "spacy":
            from app.nlp import wordvectors as wv
            toks = [t.lower() for t in re.findall(r"[A-Za-zÀ-ÿ]+", text) if len(t) > 1]
            v = wv.sentence_vector(toks) if toks and wv.coverage(toks) >= 0.5 else None
            n = float(np.linalg.norm(v)) if v is not None else 0.0
            self._sem[text] = v / n if n else None
            return self._sem[text]
        try:
            import httpx
            from app.core.config import settings
            base = str(getattr(settings, "ollama_base_url", "http://localhost:11434")).rstrip("/")
            model = getattr(settings, "quiz_distractors_embed_model", None) or "paraphrase-multilingual"
            r = httpx.post(f"{base}/api/embed", json={"model": model, "input": [text]}, timeout=30)
            v = np.asarray(r.json()["embeddings"][0], dtype=np.float32)
            self._sem[text] = v / (np.linalg.norm(v) + 1e-9)
        except Exception:  # noqa: BLE001
            self._sem[text] = None
        return self._sem[text]

    def sentence_vector(self, text: str) -> np.ndarray:
        if self.X is None:
            return np.zeros(1)
        return self.vec.transform([preprocess(text).clean.lower()]).toarray().ravel()

    def _section_of(self, text: str):
        """Section (section_id) de la phrase source de la question, si on la retrouve dans le cours."""
        if getattr(self, "_sec_by_text", None) is None:
            self._sec_by_text = {}
            for s, t in zip(getattr(self, "sentences", []), getattr(self, "texts", [])):
                for key in (norm(s.get("text") or ""), norm(t)):
                    if key:
                        self._sec_by_text.setdefault(key, s.get("section_id"))
        return self._sec_by_text.get(norm(text))

    def _term_sections(self) -> dict:
        """norm(terme) -> sections (section_id) où il est cité."""
        if getattr(self, "_tsec", None) is None:
            low = [(s.get("section_id"), t.lower()) for s, t in zip(getattr(self, "sentences", []), getattr(self, "texts", []))]
            self._tsec = {k: {sid for sid, t in low if sid is not None and v.lower() in t}
                          for k, v in self.terms.items()}
        return self._tsec

    def similar_terms(self, answer: str, source_text: str, k: int = 3, same_kind: bool = True) -> list[str]:
        """k termes du cours proches du contexte de la question, différents de la réponse."""
        a = norm(answer)
        src = norm(source_text)
        kind = term_kind(answer)
        sv = self.sentence_vector(source_text)
        sec = self._section_of(source_text)
        qualities, examples = getattr(self, "qualities", set()), getattr(self, "examples", set())
        scored = []
        for key, disp in self.terms.items():
            if not key or key == a or key in a or a in key:
                continue
            if f" {key} " in f" {src} ":            # présent dans la phrase : pourrait être juste
                continue
            # qualité (adjectif) contre notion (nom) : s'élimine sans réfléchir. Appliqué pour TOUS les gabarits
            # (avant : seulement avec same_kind=True, que les gabarits n'utilisent pas). Mesuré sur les
            # distracteurs pré-annotés : 17 % de bons si qualité ≠ (6 cas), contre 42 % en moyenne.
            if (key in qualities) != (a in qualities):
                continue
            # EXEMPLE (« Institut national de santé ») proposé pour une NOTION : 10 % de bons (10 cas) -> exclu.
            # Pour une réponse qui est elle-même un exemple (« Scrum »), les autres exemples passent d'abord
            # (24 % de bons avec une notion, 17 cas), mais une notion reste possible s'il en manque.
            if key in examples and a not in examples:
                continue
            other = a in examples and key not in examples
            if f" {a} " in f" {norm(self.defined.get(key, ''))} " or f" {key} " in f" {norm(self.defined.get(a, ''))} ":
                continue                        # l'un sert à définir l'autre : notion liée, la réponse pourrait être juste
            if key in STOPWORDS:
                continue
            ctx = self.context.get(key)
            sim = float(ctx @ sv / (np.linalg.norm(ctx) * np.linalg.norm(sv) + 1e-9)) if ctx is not None else 0.0
            sem = self._semantic_sim(answer, disp)
            if sem is not None:
                if sem >= SEM_SYNONYM.get(self.semantic_engine.split(":")[0], 0.85):
                    continue                    # quasi-synonyme de la réponse : pourrait être juste
                sim = (1 - SEM_WEIGHT) * sim + SEM_WEIGHT * sem
            bonus = 0.15 if term_kind(disp) == kind else (-0.3 if same_kind else 0.0)
            if sec is not None and sec in self._term_sections().get(key, ()):
                bonus += SIBLING_BONUS          # FRÈRE : cité dans la même section que la phrase de la question
            len_pen = -0.05 * abs(len(disp.split()) - len(answer.split()))
            scored.append((other, sim + bonus + len_pen, disp))
        out, seen = [], set()
        for _, _, d in sorted(scored, key=lambda x: (x[0], -x[1])):
            nd = norm(d)
            if nd in seen or any(nd in s or s in nd for s in seen):
                continue
            seen.add(nd)
            out.append(d)
            if len(out) == k:
                break
        return out

    def defined_terms(self) -> list[str]:
        return [self.terms[k] for k in self.defined if k in self.terms]


def numeric_distractors(value: str, k: int = 3) -> list[str]:
    """Variations plausibles d'un nombre (même unité, même format)."""
    m = _NUM_UNIT.fullmatch(value.strip())
    if not m:
        return []
    num_s, unit = m.group(1), (m.group(2) or "")
    if re.fullmatch(r"\d{1,3}(?:,\d{3})+", num_s) and not unit.strip() == "%":
        # « 10,250 hours » : séparateur de MILLIERS (anglais), pas une virgule décimale (donnait « 15,38 hours »)
        x = float(num_s.replace(",", ""))
        cands = [x * 2, x / 2, x * 1.5, x * 0.75, x * 4]
        out = []
        for c in cands:
            t = f"{int(round(c)):,}" + unit
            if t != value.strip() and t not in out:
                out.append(t)
        return out[:k]
    dec = "," if "," in num_s else "."
    x = float(num_s.replace(",", "."))
    is_int = x.is_integer() and dec not in num_s
    # ± 1 sur un nombre ROND (« 100 années » -> « 101 années ») se repère tout de suite : × 1,5 / × 0,75 à la place
    step = is_int and not (x >= 10 and x % 10 == 0)
    # d'abord des valeurs du même ordre de grandeur (plausibles), × 10 seulement en dernier recours
    cands = [x * 2, x / 2, x + 1 if step else x * 1.5, x - 1 if step and x > 1 else x * 0.75, x * 4, x * 10]
    out = []
    pct = unit.strip() == "%"
    if pct:                                     # un pourcentage reste dans [0, 100] (« 150 % » serait éliminé d'office)
        cands = [x / 2, x + 10, x - 10, x + 20, x / 4, x - 20] if x <= 100 else cands
    for c in cands:
        if c <= 0 or c == x or (pct and x <= 100 and c > 100):
            continue
        s = str(int(round(c))) if is_int else f"{c:.2f}".rstrip("0").rstrip(".").replace(".", dec)
        if s != num_s and s + unit not in out:
            out.append(s + unit)
        if len(out) == k:
            break
    return out
