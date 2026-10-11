# -*- coding: utf-8 -*-
"""Phase 2 — Preprocessing NLP (FR / EN), 100 % local, sans dépendance lourde.

Principe : le texte ORIGINAL n'est jamais modifié (colonne `text`, traçabilité).
Le preprocessing produit une version dérivée, utilisée seulement pour calculer
les features des modèles. La structure (titre, gras, liste, position) n'est pas
touchée : elle vit dans les colonnes structurelles du dataset (Phase 3).

Chaque règle ci-dessous corrige un artefact MESURÉ sur les 1 224 phrases réelles
du dataset (diagnostic du 26/09) :

| Artefact OCR / mise en page                  | Phrases | Exemple réel                          |
|----------------------------------------------|---------|---------------------------------------|
| Césure de fin de ligne (FR)                  | 25      | « aug- menter », « per- sonne »       |
| Trait d'union + espace parasite (EN)         | 5       | « pre- training », « multi- dimensional » |
| Puce en début de ligne (-, •, ❖, ✤, /, I)    | 104     | « - Train… », « I We can reduce… »    |
| Flèche en début de ligne (→, ->, =>)         | 11      | « → Use pre-trained word vectors »    |
| URL                                          | 17      | « http://cs224d.stanford.edu/… »      |
| Emoji / pictogramme                          | 27      | « ❌ MAUVAIS CODE », « ✅ BON CODE »  |
| Gras Markdown résiduel (**)                  | 7       | « *Première connexion :** … »         |
| Ligatures typographiques (ﬁ, ﬂ)              | 2       | « the ﬁrst k singular »               |
| Citation bibliographique [Auteur, année]     | 8       | « [Martin and White, 2005] »          |

Choix justifiés pour le rapport :
  - pas de lemmatiseur (spaCy) : le corpus est bilingue et technique ; les
    n-grammes de caractères (Phase 3) captent la morphologie (pluriels,
    conjugaisons, FR/EN) sans modèle linguistique à télécharger ;
  - nombres remplacés par un jeton <num> (le modèle apprend « il y a un chiffre »,
    pas la valeur), URL par <url> ;
  - les mots vides (stopwords) FR/EN sont retirés seulement pour la vue « mots »,
    pas pour la vue « caractères » ni pour les features lexicales (« est un »,
    « is a », « vs » sont des indices de type de connaissance).

Usage :
    from app.nlp.preprocessing import preprocess
    p = preprocess("→ Use pre- trained word vectors", lang="en")
    p.clean   -> "Use pre-trained word vectors"
    p.norm    -> "use pre-trained word vectors"
    p.tokens  -> ["use", "pre-trained", "word", "vectors"]
    p.content -> ["pre-trained", "word", "vectors"]     (sans mots vides)
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

# ── Listes de mots vides (courtes, écrites à la main : pas de téléchargement) ──
STOPWORDS_EN = frozenset("""
a an the and or but if then else of to in on at by for with from into onto over under
as is are was were be been being am do does did done have has had having it its this that
these those there here which who whom whose what when where why how i you he she we they
me him her us them my your his our their not no nor so than too very can could may might
must shall should will would just also such each other some any all both more most own same
only about against between through during before after above below up down out off again
further once
""".split())

STOPWORDS_FR = frozenset("""
le la les l un une des du de d et ou mais donc or ni car que qu qui quoi dont où ce cet cette
ces c ça cela ceci il elle ils elles on nous vous je j tu me m te t se s lui leur leurs y en
au aux à dans par pour sur sous avec sans entre vers chez son sa ses mon ma mes ton ta tes
notre nos votre vos est sont été être était étaient sera seront a ont avait avaient avoir fait
faire ne pas plus moins très aussi bien comme si tout tous toute toutes même autre autres
peut peuvent doit doivent
""".split())

STOPWORDS = STOPWORDS_EN | STOPWORDS_FR

# ── Expressions régulières (une par artefact mesuré) ─────────────────────────
_URL = re.compile(r"(?:https?://|www\.)\S+", re.I)
_CITATION = re.compile(r"\[[A-ZÀ-Ý][^\[\]]{0,80}?\d{4}[a-z]?\]")
_MD_BOLD = re.compile(r"\*{1,2}")
_BULLET = re.compile(r"^\s*(?:[-–—•▪►▸❖✤✓✔➢➤*/]+|I(?=\s+[A-Z0-9]))\s*")
_ARROW_LEAD = re.compile(r"^\s*(?:→|->|=>)\s*")
_ENUM_LEAD = re.compile(r"^\s*(?:\d{1,2}[./)]|[a-z]\))\s*")
_HYPHEN_BREAK = re.compile(r"(\w)- (?=[a-zà-ÿ])")
_NUMBER = re.compile(r"(?<![\w<])[-+]?\d+(?:[.,]\d+)?\s?%?(?![\w>])")
_SPACES = re.compile(r"\s+")
_TOKEN = re.compile(r"<url>|<num>|[a-zà-ÿœæ0-9]+(?:[-'’][a-zà-ÿœæ0-9]+)*", re.I)
_LIGATURES = {"ﬁ": "fi", "ﬂ": "fl", "ﬀ": "ff", "ﬃ": "ffi", "ﬄ": "ffl", "œ": "oe", "Œ": "Oe"}


def _is_pictogram(ch: str) -> bool:
    """Emoji / pictogramme (catégorie Unicode « So ») : ❌ ✅ ❖ ✤ …"""
    return unicodedata.category(ch) == "So"


@dataclass
class Preprocessed:
    original: str
    clean: str                       # texte nettoyé, lisible (casse conservée)
    norm: str                        # minuscules, <url>, <num> : entrée des vectoriseurs
    tokens: list[str] = field(default_factory=list)
    content: list[str] = field(default_factory=list)   # tokens sans mots vides
    flags: dict = field(default_factory=dict)           # ce qui a été détecté/retiré


def clean_text(text: str, lang: str = "") -> tuple[str, dict]:
    """Nettoie les artefacts OCR / mise en page. Renvoie (texte, indicateurs)."""
    flags = {"had_bullet": False, "had_arrow": False, "had_enum": False,
             "had_url": False, "had_citation": False, "had_pictogram": False}
    t = unicodedata.normalize("NFKC", text or "")
    for a, b in _LIGATURES.items():
        t = t.replace(a, b)
    t = t.replace(" ", " ")

    if _URL.search(t):
        flags["had_url"] = True
        t = _URL.sub(" <url> ", t)
    if _CITATION.search(t):
        flags["had_citation"] = True
        t = _CITATION.sub(" ", t)
    if any(_is_pictogram(c) for c in t):
        flags["had_pictogram"] = True
        t = "".join(" " if _is_pictogram(c) else c for c in t)
    t = _MD_BOLD.sub("", t)

    # marqueurs de début de ligne (plusieurs peuvent se suivre : « - → … »)
    for _ in range(3):
        before = t
        if _BULLET.match(t):
            flags["had_bullet"] = True
            t = _BULLET.sub("", t, count=1)
        if _ARROW_LEAD.match(t):
            flags["had_arrow"] = True
            t = _ARROW_LEAD.sub("", t, count=1)
        if _ENUM_LEAD.match(t):
            flags["had_enum"] = True
            t = _ENUM_LEAD.sub("", t, count=1)
        if t == before:
            break

    # césures : en français c'est une coupure de mot (« aug- menter » -> « augmenter ») ;
    # en anglais, un vrai mot composé dont l'espace est parasite (« pre- training » -> « pre-training »)
    if lang == "fr":
        t = _HYPHEN_BREAK.sub(r"\1", t)
    else:
        t = _HYPHEN_BREAK.sub(r"\1-", t)

    t = _SPACES.sub(" ", t).strip()
    return t, flags


def normalize(clean: str) -> str:
    """Minuscules + jetons génériques pour les nombres."""
    t = clean.lower()
    t = _NUMBER.sub(" <num> ", t)
    return _SPACES.sub(" ", t).strip()


_ELISION = re.compile(r"^(l|d|j|m|n|s|t|c|qu|jusqu|lorsqu|puisqu)'(.+)$")


def tokenize(norm: str) -> list[str]:
    """Tokens ; les élisions françaises sont séparées (« d'un » -> « d », « un »)."""
    out: list[str] = []
    for m in _TOKEN.finditer(norm):
        w = m.group(0).replace("’", "'")
        e = _ELISION.match(w)
        out.extend([e.group(1), e.group(2)] if e else [w])
    return out


def preprocess(text: str, lang: str = "") -> Preprocessed:
    clean, flags = clean_text(text, lang)
    norm = normalize(clean)
    tokens = tokenize(norm)
    content = [w for w in tokens if w not in STOPWORDS and (len(w) > 1 or w.isdigit())]
    return Preprocessed(original=text, clean=clean, norm=norm, tokens=tokens,
                        content=content, flags=flags)


def content_text(text: str, lang: str = "") -> str:
    """Vue « mots » pour TF-IDF : tokens sans mots vides, joints par des espaces."""
    return " ".join(preprocess(text, lang).content)


def norm_text(text: str, lang: str = "") -> str:
    """Vue « caractères » : texte normalisé complet (mots vides conservés)."""
    return preprocess(text, lang).norm


def _demo() -> None:
    samples = [
        ("→ Use pre- trained word vectors", "en"),
        ("I We can reduce its dimension by keeping the ﬁrst k singular values", "en"),
        ("sont devenus indispensables pour aug- menter la production", "fr"),
        ("/ ❌ MAUVAIS CODE (détecté par SonarQube) public void saveUser(User user)", "fr"),
        ("- Lecture from Stanford http://cs224d.stanford.edu/lecture_notes/", "en"),
        ("Appraisal theory [Martin and White, 2005]: 3 components, 32 %", "en"),
        ("1.Créer un \"pipeline\" en tant que type de projet;", "fr"),
    ]
    for s, lang in samples:
        p = preprocess(s, lang)
        print(f"{s!r}\n  clean  : {p.clean!r}\n  norm   : {p.norm!r}\n  content: {p.content}\n  flags  : "
              f"{[k for k, v in p.flags.items() if v]}\n")


if __name__ == "__main__":
    _demo()
