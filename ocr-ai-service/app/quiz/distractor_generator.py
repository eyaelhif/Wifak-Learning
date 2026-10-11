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

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

try:
    from app.nlp.preprocessing import STOPWORDS, preprocess
except Exception:  # noqa: BLE001
    from preprocessing import STOPWORDS, preprocess  # type: ignore

_ACRONYM = re.compile(r"\b[A-Z][A-Z0-9]{1,7}s?\b")
_DEF_COLON = re.compile(r"^\s*([^:]{2,40}?)\s*:\s+(\S.{8,})$")
_DEF_VERB = re.compile(r"^\s*((?:(?:le|la|les|l['’]|un|une|the|an?)\s+)?[\wÀ-ÿ'’\- ]{2,40}?)\s+"
                       r"(est une?|sont des|désigne|consiste en|signifie|is an?|are|means|refers to|is defined as)\s+"
                       r"(\S.{8,})$", re.I)
_LEAD_ARTICLE = re.compile(r"^(?:le|la|les|l['’]|un|une|des|the|an?)\s+", re.I)
_NUM_UNIT = re.compile(r"(?<![\w.])(\d+(?:[.,]\d+)?)(\s?(?:%|ms|s|min|minutes?|h|heures?|hours?|secondes?|seconds?|"
                       r"go|gb|to|tb|mo|mb|ko|kb|bits?|octets?|bytes?|dollars?|€|\$|ans|années|years?|mois|months?|"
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


class CourseVocabulary:
    """Termes d'un cours + leur contexte (TF-IDF), construit à partir des phrases classées."""

    def __init__(self, sentences: list[dict]):
        self.sentences = sentences
        self.texts = [preprocess(s["text"], s.get("language", "")).clean for s in sentences]
        self.vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True, min_df=1)
        self.X = self.vec.fit_transform([t.lower() for t in self.texts]) if self.texts else None
        imp = [i for i, s in enumerate(sentences) if s.get("importance") == "IMPORTANT" or s.get("quiz_candidate")]
        terms: dict[str, str] = {}          # norm -> forme affichée
        self.defined: dict[str, str] = {}   # norm -> définition
        self.defined_src: dict[str, dict] = {}   # norm -> phrase source (section, page)
        for i in imp:
            d = split_definition(self.texts[i])
            if d and _BROKEN_DEF.search(d[1]):
                d = None                        # « y one hot vector of the target I The model… » : puces fusionnées
            if d:
                terms.setdefault(norm(d[0]), d[0])
                self.defined[norm(d[0])] = d[1]
                self.defined_src[norm(d[0])] = sentences[i]
            c = (sentences[i].get("concept") or "").strip()
            # un concept n'entre dans le vocabulaire que s'il apparaît tel quel au moins 2 fois dans le
            # cours (évite les concepts tronqués comme « neural probabilistic language »)
            if c and len(c) > 2 and not _BAD_TERM.match(c) and not _SUBORD.match(c) and not _LABEL_TERM.search(c) \
                    and sum(t.lower().count(c.lower()) for t in self.texts) >= 2:
                terms.setdefault(norm(c), c)
        # sigles : SVD, RNN, CPU… mais pas les mots anglais écrits en capitales dans les
        # diapositives (INPUT, PRACTICE) : exclus s'ils apparaissent aussi en minuscules
        full = " ".join(self.texts)
        lower_words = set(re.findall(r"\b[a-zà-ÿ]{2,}\b", full))
        for t in self.texts:
            for a in _ACRONYM.findall(t):
                if a.lower().rstrip("s") not in lower_words and a.lower() not in lower_words and len(a) <= 6:
                    terms.setdefault(norm(a), a)
        self.terms = {k: v for k, v in terms.items() if k and v}
        # contexte de chaque terme = moyenne TF-IDF des phrases qui le contiennent
        self.context = {}
        low = [t.lower() for t in self.texts]
        for k, v in self.terms.items():
            ids = [i for i, t in enumerate(low) if v.lower() in t]
            if ids and self.X is not None:
                self.context[k] = np.asarray(self.X[ids].mean(axis=0)).ravel()

    def sentence_vector(self, text: str) -> np.ndarray:
        return self.vec.transform([preprocess(text).clean.lower()]).toarray().ravel()

    def similar_terms(self, answer: str, source_text: str, k: int = 3, same_kind: bool = True) -> list[str]:
        """k termes du cours proches du contexte de la question, différents de la réponse."""
        a = norm(answer)
        src = norm(source_text)
        kind = term_kind(answer)
        sv = self.sentence_vector(source_text)
        scored = []
        for key, disp in self.terms.items():
            if not key or key == a or key in a or a in key:
                continue
            if f" {key} " in f" {src} ":            # présent dans la phrase : pourrait être juste
                continue
            if key in STOPWORDS:
                continue
            ctx = self.context.get(key)
            sim = float(ctx @ sv / (np.linalg.norm(ctx) * np.linalg.norm(sv) + 1e-9)) if ctx is not None else 0.0
            bonus = 0.15 if term_kind(disp) == kind else (-0.3 if same_kind else 0.0)
            len_pen = -0.05 * abs(len(disp.split()) - len(answer.split()))
            scored.append((sim + bonus + len_pen, disp))
        out, seen = [], set()
        for _, d in sorted(scored, key=lambda x: -x[0]):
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
    dec = "," if "," in num_s else "."
    x = float(num_s.replace(",", "."))
    is_int = x.is_integer() and dec not in num_s
    cands = [x * 2, x / 2, x * 4, x + 1 if is_int else x * 1.5, x * 10, x - 1 if is_int and x > 1 else x / 4]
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
