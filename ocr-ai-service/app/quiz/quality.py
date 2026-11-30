# -*- coding: utf-8 -*-
"""Qualité de FORMULATION des questions du quiz (énoncés et réponses).

Règles ajoutées après relecture des quiz réellement générés pour les cours de la plateforme :

1. énoncé propre : pas de mise en forme (« ## », « ** »), de date, d'URL, d'en-tête de diapositive
   (« Modèle de présentation… ») ni de mots déformés par l'OCR (« menegement », « Tadéquat ») ;
2. réponse = une vraie notion du cours : jamais un mot générique (« Erreur », « Observation »,
   « outils »), une étiquette (« Principe n 4 », « … Syntaxe »), une affirmation
   (« Transparency is essential ») ni un mot déformé par l'OCR (« Ignes ») ;
3. bon sens de la question : une définition longue n'est pas proposée comme option ;
4. formulations variées et naturelles (rôle, définition, appellation…), sans « D'après le cours »
   répété : la référence au cours est dans l'explication affichée après la réponse ;
5. contexte (partie du cours) seulement quand il aide, titre raccourci ;
6. une seule langue par quiz (celle du cours) ;
7. reformulation facultative de l'énoncé par le modèle local (Ollama), CONTRÔLÉE : les termes
   entre guillemets, la réponse et le sens sont conservés, sinon l'énoncé d'origine est gardé ;
8. contrôles utilisés par le validateur (E13 à E17).

Aucune donnée n'est inventée : seules la formulation et le tri changent.
"""
from __future__ import annotations

import hashlib
import re
from collections import Counter

from app.quiz.distractor_generator import _ACRONYM, norm

MAX_STEM_WORDS = 45          # énoncé complet (avec la phrase citée)
MAX_QUOTE_WORDS = 30         # phrase ou description citée dans l'énoncé
MAX_OPTION_WORDS = 18        # une option plus longue n'est plus « courte et de même forme »

# ── 1. bruit dans un texte ───────────────────────────────────────────────────
_MARKDOWN = re.compile(r"(?:^|\s)#{1,6}\s|\*\*|(?<!_)__(?!_)|`|^\s*[-*]\s{2,}")   # « _____ » = le trou, pas de la mise en forme
_DATE = re.compile(r"\b\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}\b")
_URL = re.compile(r"(?i)https?://|www\.|\.(?:com|org|fr|net)\b|(?:^|\s)/[a-z]\w*")      # adresse ou chemin (« /category »)
_SLIDE_NOISE = re.compile(r"(?i)mod[eè]le de pr[ée]sentation|all rights reserved|tous droits r[ée]serv[ée]s|"
                          r"confidential|\bpage\s+\d+\s*(?:/|sur|of)\s*\d+|\bslide\s+\d+\b|copyright|©")
_ALPHA = re.compile(r"[A-Za-zÀ-ÿ]+(?:['’][A-Za-zÀ-ÿ]+)?")


def _vocab():
    """Vocabulaires français et anglais (plongements spaCy déjà présents dans models/embeddings)."""
    try:
        from app.nlp import wordvectors as wv
        if not wv.available():
            return None
        return wv._table("fr")[0], wv._table("en")[0]
    except Exception:  # noqa: BLE001  (fichiers absents : pas de contrôle des mots déformés)
        return None


def _known(word: str, course_words: Counter | None) -> bool:
    w = word.lower().strip("'’")
    if len(w) < 4 or not w.isalpha() and "'" not in w:
        return True
    if course_words and course_words.get(w, 0) >= 2:
        return True                          # terme du cours (« oozie », « dockerfile ») : répété, donc voulu
    tables = _vocab()
    if tables is None:
        return True
    fr, en = tables
    # élision (« l'orgenisetion », « d'atteindre ») : c'est le mot après l'apostrophe qui compte
    base = max(re.split(r"['’]", w), key=len)
    if len(base) < 4:
        return True
    return any(x in fr or x in en for x in {base, base.rstrip("s"), base.rstrip("x")})


def unknown_words(text: str, course_words: Counter | None = None) -> list[str]:
    """Mots inconnus des dictionnaires français et anglais (hors sigles, noms propres, termes
    répétés du cours) : signe d'un texte déformé par l'OCR."""
    out = []
    for w in _ALPHA.findall(text or ""):
        if w[:1].isupper() or _ACRONYM.fullmatch(w) or any(c.isdigit() for c in w):
            continue                         # nom propre, sigle (« Oozie », « HDFS ») : pas un contrôle fiable
        if not _known(w, course_words):
            out.append(w)
    return out


def noise_reason(text: str, course_words: Counter | None = None) -> str | None:
    """Pourquoi un texte ne peut pas être montré tel quel dans un énoncé (None = il est propre)."""
    t = text or ""
    if _MARKDOWN.search(t):
        return "mise en forme"
    if _DATE.search(t):
        return "date"
    if _URL.search(t):
        return "adresse web"
    if _SLIDE_NOISE.search(t):
        return "en-tête de diapositive"
    words = [w for w in _ALPHA.findall(t) if len(w) >= 4]
    bad = unknown_words(t, course_words)
    if len(bad) >= 2 or (bad and len(bad) >= 0.15 * max(len(words), 1)):
        return "mots déformés par l'OCR"
    return None


def course_word_counts(texts: list[str]) -> Counter:
    """Nombre de phrases du cours qui contiennent chaque mot (minuscules)."""
    c: Counter = Counter()
    for t in texts:
        c.update({w.lower() for w in _ALPHA.findall(t or "")})
    return c


# ── 2. réponse faible ────────────────────────────────────────────────────────
_GENERIC = {
    # français
    "nouveau", "nouvelle", "interprétation", "observation", "observations", "fonction", "fonctions", "coût", "coûts",
    "erreur", "erreurs", "exemple", "exemples", "condition", "conditions", "outil", "outils", "composant",
    "composants", "machine", "processus", "système", "systèmes", "donnée", "données", "information", "informations",
    "méthode", "méthodes", "modèle", "modèles", "résultat", "résultats", "type", "types", "partie", "élément",
    "éléments", "objet", "objets", "valeur", "valeurs", "problème", "problèmes", "solution", "solutions", "état",
    "niveau", "niveaux", "phase", "étape", "étapes", "tâche", "tâches", "note", "remarque", "cas", "point", "points",
    "position", "mesure", "mesures", "définition", "principe", "règle", "règles", "objectif", "objectifs",
    "avantage", "avantages", "inconvénient", "inconvénients", "limite", "limites", "intérêt", "rôle", "usage",
    "utilisation", "caractéristique", "caractéristiques", "propriété", "propriétés", "action", "actions",
    "variante", "variantes", "étiquette", "étiquettes",
    # anglais
    "variant", "variants", "label", "labels", "new", "observation", "function", "cost", "error", "example", "examples", "condition", "conditions", "tool",
    "tools", "component", "machine", "process", "system", "data", "database", "information", "method", "model",
    "result", "results", "type", "types", "part", "element", "object", "value", "problem", "solution", "state",
    "level", "phase", "step", "task", "tasks", "note", "case", "point", "position", "measure", "measures",
    "quantities", "quantity", "definition", "principle", "rule", "goal", "advantage", "advantages", "disadvantage",
    "disadvantages", "drawback", "drawbacks", "limitation", "limitations", "role", "use", "usage", "feature",
    "features", "property", "action", "training", "test", "testing", "observation", "approach",
    "description", "descriptions", "détail", "détails", "detail", "details", "explication", "explanation",
    "sous", "condition", "remarques", "notes", "summary", "overview", "aperçu", "généralités", "general",
}
_WEAK_START = re.compile(r"(?i)^(?:other|another|ten|two|three|four|five|first|second|third|new|use of|state of the art|"
                         r"some|several|autre|autres|deux|trois|quatre|premier|première|deuxième|second|seconde|"
                         r"nouveau|nouvelle|exemple de|example of)\b")
_LABEL = re.compile(r"(?i)\b(?:n|no|n°|num|#)\s*\d+\b|\bsyntaxe?\b$|\bsyntax\b$|^(?:article|principe|principle|"
                    r"étape|step|partie|part|section|chapitre|chapter|slide|page|figure|tableau|table)\s*\d+")
_VERB = re.compile(r"(?i)\b(?:is|are|was|were|has|have|can|est|sont|était|ont|peut|peuvent|doit|doivent)\b")


def weak_answer(answer: str, course_words: Counter | None = None, n_sentences: int = 0,
                allow_topic: bool = True) -> str | None:
    """Pourquoi une réponse n'est pas une notion à retenir (None = elle convient)."""
    a = (answer or "").strip(" .,;:!?«»\"“”")
    words = a.split()
    low = a.lower()
    if len(re.sub(r"[^A-Za-zÀ-ÿ0-9]", "", a)) < 2:
        return "trop courte"
    if low in _GENERIC or norm(a) in {norm(g) for g in _GENERIC}:
        return "mot générique"
    if len(words) <= 3 and words and words[0].lower() in _GENERIC and words[0][:1].islower():
        return "expression générique"          # « outils leaders »
    if 2 <= len(words) <= 3 and all(w.lower().strip(",.") in _GENERIC for w in words):
        return "expression générique"          # « Training step », « Sous conditions »
    if _WEAK_START.match(a) and len(words) >= 2:
        return "expression générique"          # « Other measure », « Ten tasks », « Use of … »
    if _LABEL.search(a):
        return "étiquette"                      # « Principe n 4 », « Alias de colonne Syntaxe »
    if len(words) >= 3 and _VERB.search(a) and not re.search(r"[.!?]$", a) and len(words) <= 8 \
            and not _ACRONYM.search(a):
        return "affirmation"                    # « Transparency is essential »
    if len(words) == 1 and unknown_words(a.lower(), course_words) and not (course_words or {}).get(low, 0) >= 2:
        return "mot déformé par l'OCR"          # « Ignes »
    if not allow_topic and course_words and n_sentences >= 10 and len(words) <= 2:
        share = max((course_words.get(w.lower(), 0) for w in words), default=0) / n_sentences
        if share >= 0.3:
            return "sujet du cours entier"      # « SQL » dans le cours SQL : trou évident
    return None


def bad_description(desc: str) -> str | None:
    """Description qui ne définit rien : liste d'exemples (« Topic classification, Sentiment
    classification, ... »), simple nom propre (« HDFS (Hadoop Distributed File System) »)."""
    d = (desc or "").strip(" «»“”\"'")
    if re.search(r"(?:\.\.\.|…|\betc\.?)\s*$", d) and not d.startswith("…"):
        return "liste d'exemples"
    words = [w for w in re.findall(r"[A-Za-zÀ-ÿ][\w'’\-]*", d)]
    if words and sum(1 for w in words if w[:1].isupper()) >= 0.6 * len(words):
        return "nom propre"
    if d.rstrip(" .").endswith("-") or d.count('"') % 2 or d.count("“") != d.count("”"):
        return "ligne coupée"                   # « Gérer le dialogue Humain- », « …representations: "Learning »
    if _FIRST_PERSON.search(d):
        return "avis personnel"                 # « Lighter, faster - and we can apply filters… »
    if _NEGATIVE_START.match(d):
        return "négation"                       # « Not in a sufficient quantity… » n'est pas une définition
    return None


_FIRST_PERSON = re.compile(r"(?i)(?:^|[\s,(])(?:i|we|je|j['’]|nous)(?=[\s,'’])|\bas far as i know\b")
_NEGATIVE_START = re.compile(r"(?i)^\s*(?:…\s+(?:\w+\s+not\b|n['’]|ne\b)|not\b|n['’]est\s+pas\b|pas\b|ne\b)")


_STATEMENT_LABEL = re.compile(r"^\s*(?:[>\-–•\"“«']|(?:\S+\s+){0,3}\S*\s*:)")


def bad_statement(text: str) -> bool:
    """Affirmation qui n'en est pas une :
    - commence par une étiquette ou une citation (« Atelier 1 : … », « Définition : … », « > micro-F1: … ») ;
    - flèche (« From ADJ lexicon-> distinguish … ») : une ligne de schéma ;
    - avis à la 1re personne (« As far as I know, … ») : ni vrai ni faux ;
    - sans sujet (« Ne connait ni l'API… », « Utilisé pour extraire… ») : incompréhensible seule ;
    - sans verbe principal (« Gestion de construction de projets avec Jenkins », « La branche
      spécifique sur laquelle Jenkins va se pointer ») : un titre ou un fragment, pas une affirmation."""
    t = (text or "").strip()
    if _STATEMENT_LABEL.match(t) or "->" in t or "→" in t or "=>" in t or _FIRST_PERSON.search(t) \
            or depends_on_slide(t) or _LIST_INTRO.search(t) or repeated(t):
        return True
    return no_subject(t) or not has_main_verb(t)


# formes conjuguées fréquentes (français) ; les terminaisons couvrent le reste (« peuvent », « gérait »)
_FR_FINITE = re.compile(
    r"(?i)(?<![\w'’])(?:est|sont|était|étaient|sera|seront|a|ont|avait|avaient|peut|peuvent|doit|doivent|fait|font|"
    r"va|vont|permet|permettent|existe|existent|contient|contiennent|devient|deviennent|reste|restent|offre|"
    r"prend|prennent|met|mettent|sert|servent|tient|vient|connait|connaît|définit|définissent|assure|utilise|"
    r"gère|représente|décrit|désigne|indique|stocke|exécute|crée|génère|garantit|fournit|propose|repose|"
    r"correspond|dépend|consiste|comprend|regroupe|traite|isole|partage|lance|envoie|reçoit|retourne|renvoie|"
    r"affiche|exige|nécessite|améliore|réduit|augmente|facilite|simplifie|limite|évite|supporte|accède|"
    r"communique|transforme|apprend|calcule|mesure|compare|associe|analyse|vérifie|implémente|hérite|appelle|"
    r"déclenche|automatise|surveille|collecte|charge|déploie|construit|compile|contrôle|lit|écrit|sépare|"
    r"intègre|inclut|dispose|possède|signifie|s['’]\w+|se\s+\w+(?<!er)(?<!ir)(?<!re))(?![\w'’])")
_FR_SUFFIX = re.compile(r"(?i)^\w{2,}(?:ent|aient|ait|ont|ons|ez|era|eront|ira|iront)$")
_FR_NOT_VERB = re.compile(r"(?i)^(?:\w*ment|souvent|client|agent|\w*férent|parent|évident|intelligent|cent|"
                          r"accident|talent|présent|récent|urgent|absent|dont|pont|mont|front|chez|assez|"
                          r"lait|trait|portrait|souhait|caméra|opéra|\w*tion|\w*sion|\w*son|\w*çon)s?$")
_EN_FINITE = re.compile(r"(?i)\b(?:is|are|was|were|be|been|has|have|had|can|could|may|might|must|should|"
                        r"will|would|does|do|did|\w{3,}(?:s|ed))\b")
_RELATIVE = re.compile(r"(?i)(?<![\w'’])(?:qui|que|qu['’]|dont|où|lequel|laquelle|lesquels|lesquelles|"
                       r"auquel|auxquels|duquel)(?![\w])")


# verbe en -e (« veille », « découpe ») : un mot en -e qui ne suit ni un déterminant ni une
# préposition, et qui n'a pas une terminaison d'adjectif ou de nom (« spécifique », « branche »)
_FR_E_VERB = re.compile(r"(?i)^[a-zà-ÿ]{3,}(?<!é)es?$")
_FR_NOT_E_VERB = re.compile(r"(?i)(?:ique|ible|able|aire|ive|elle|eure|ale|ite|iste|ide|ile|ine|ure|ome|"
                            r"ane|tre|que|ce|ge|ie|ue|nne|sse|ette)s?$")
_FR_DET = {"le", "la", "les", "l", "un", "une", "des", "de", "du", "d", "au", "aux", "à", "en", "par", "pour",
           "avec", "sur", "sous", "dans", "et", "ou", "ce", "cette", "ces", "son", "sa", "ses", "leur", "leurs",
           "chaque", "tout", "toute", "tous", "toutes", "sans", "entre", "vers", "chez", "notre", "votre", "mon", "ma"}


def _fr_verbs(text: str) -> int:
    n = len(_FR_FINITE.findall(text))
    words = re.findall(r"[A-Za-zÀ-ÿ]+", text)
    for i, w in enumerate(words):
        if _FR_FINITE.fullmatch(w):
            continue
        if _FR_SUFFIX.match(w) and not _FR_NOT_VERB.match(w):
            n += 1
        elif (i > 0 and w.islower() and _FR_E_VERB.match(w) and not _FR_NOT_E_VERB.search(w)
              and words[i - 1].lower() not in _FR_DET):
            n += 1
    return n


_CITATION = re.compile(r"(?i)\b(?:proceedings|workshop|conference|journal|et al\.|arxiv|pp\.)")
_LIST_INTRO = re.compile(r"(?i)(?:\bsuivante?s?|\bfollowing|ci-dessous|below|:)\s*[.]?\s*$")


_ANAPHORIC = re.compile(r"(?i)(?<![\w-])(?:suivante?s?|ci-dessous|ci-dessus|following|below|above)(?![\w-])")


def depends_on_slide(text: str) -> bool:
    """Phrase qui renvoie à autre chose sur la diapositive (« L'ordre SELECT suivant… », « the
    following… ») ou référence bibliographique (« In Proceedings of the 9th Workshop… ») :
    incompréhensible ou sans intérêt dans un quiz."""
    return bool(_CITATION.search(text or "") or _ANAPHORIC.search(text or ""))


def repeated(text: str) -> bool:
    """Lignes fusionnées : la même suite de 3 mots apparaît deux fois (« … souligne les fautes
    d'orthographe SonarQube souligne les fautes de code »)."""
    w = [x.lower() for x in re.findall(r"[A-Za-zÀ-ÿ0-9']+", text or "")]
    tri = [tuple(w[i:i + 3]) for i in range(len(w) - 2)]
    return len(tri) != len(set(tri))


def has_main_verb(text: str) -> bool:
    """Vrai si la phrase a un verbe conjugué hors d'une proposition relative.
    Anglais : contrôle souple (auxiliaire ou forme en -s/-ed) ; français : liste + terminaisons."""
    if re.search(r"(?i)\b(?:the|is|are|of|and|with|which)\b", text) and not re.search(
            r"(?i)\b(?:le|la|les|est|sont|des|du)\b", text):
        return bool(_EN_FINITE.search(text))
    n = _fr_verbs(text)
    if n == 0:
        return False                            # « Gestion de construction de projets (builds) avec Jenkins »
    rel = _RELATIVE.search(text)
    if rel and _fr_verbs(text[:rel.start()]) == 0 and n < 2:
        return False                            # « La branche … sur laquelle Jenkins va se pointer » : seul verbe dans la relative
    return True


_SUBJECTLESS = re.compile(
    r"(?i)^\s*(?:ne|n['’]|permet|permettent|sert|servent|est|sont|peut|peuvent|used|allows?|is|are|can|"
    r"provides?|fournit|\w+(?:é|ée|és|ées|ed)\s+(?:pour|par|dans|comme|avec|for|by|to|as|in))(?![\w'’])")


def no_subject(text: str) -> bool:
    """« Ne connait ni l'API du contrôleur… », « Utilisé pour extraire… » : la phrase n'a pas de sujet."""
    return bool(_SUBJECTLESS.match(text or ""))


_LABEL_START = re.compile(r"^\s*((?:[A-Za-zÀ-ÿ'’]+\s+){0,2}[A-Za-zÀ-ÿ'’]+)\s*:\s+(?=\S)")
_EXAMPLE_LABEL = re.compile(r"(?i)^(?:context|contexte|data|données|example|examples|exemple|exemples|ex|input|"
                            r"output|entrée|sortie|sentence|phrase|review|avis|method|méthode|result|results|"
                            r"résultat|résultats|source|dataset|corpus)$")


def strip_label(text: str) -> str | None:
    """Phrase à trous : retire l'étiquette de diapositive (« Définition : Analyser le code… » ->
    « Analyser le code… »). None si la ligne est un EXEMPLE (« Data : … », « Context : … ») ou
    contient encore plusieurs lignes fusionnées (autre étiquette, flèche)."""
    t = (text or "").strip()
    m = _LABEL_START.match(t)
    if m:
        if _EXAMPLE_LABEL.match(m.group(1).strip()):
            return None
        t = t[m.end():]
        t = t[:1].upper() + t[1:]
    if "→" in t or "->" in t or re.search(r"\w\s*:\s+\S", t):
        return None                             # « … platform: 7095 candidates », « … → Method : word2vec »
    return t


# ── 3. options courtes et de même forme ──────────────────────────────────────
def options_ok(options: list[str]) -> bool:
    lens = [len(str(o).split()) for o in options]
    return bool(lens) and max(lens) <= MAX_OPTION_WORDS


# ── 4. formulations ──────────────────────────────────────────────────────────
STEMS = {
    "fr": {
        "def": ["Quel terme désigne : « {d} » ?", "Comment appelle-t-on : « {d} » ?",
                "Quel terme correspond à cette description : « {d} » ?"],
        "def_blank": ["Quel terme complète cette définition : « {d} » ?"],
        "meaning": ["Que désigne « {t} » ?", "Qu'est-ce que « {t} » ?", "Quelle est la définition de « {t} » ?"],
        "role": ["Quel est le rôle de « {t} » ?", "À quoi sert « {t} » ?"],
        "dis": ["Quel est un inconvénient{c} ?", "Parmi ces propositions, laquelle est une limite{c} ?"],
        "adv": ["Quel est un avantage{c} ?", "Parmi ces propositions, laquelle est un atout{c} ?"],
        "not_adv": ["Lequel de ces éléments n'est PAS un avantage{c} ?"],
        "not_dis": ["Lequel de ces éléments n'est PAS un inconvénient{c} ?"],
        "stmt": ["Laquelle de ces affirmations est exacte ?", "Quelle affirmation est vraie ?"],
        "stmt_sec": ["À propos de « {sec} », laquelle de ces affirmations est exacte ?"],
        "cloze": ["Complétez : « {s} »"],
        "cloze_sec": ["Complétez (« {sec} ») : « {s} »"],
        "cloze_proc": ["Complétez cette étape : « {s} »"],
        "assoc_cat": ["Dans « {sec} », à quelle catégorie appartient « {item} » ?",
                      "Dans « {sec} », quel terme est associé à « {item} » ?"],
        "assoc_ex": ["Dans « {sec} », quel terme illustrent les exemples « {ex} » ?"],
        "of": " de {c}",
    },
    "en": {
        "def": ["Which term is defined as: “{d}”?", "What is the name for: “{d}”?",
                "Which term matches this description: “{d}”?"],
        "def_blank": ["Which term completes this definition: “{d}”?"],
        "meaning": ["What is “{t}”?", "What does “{t}” mean?", "Which definition matches “{t}”?"],
        "role": ["What is the role of “{t}”?", "What is “{t}” used for?"],
        "dis": ["What is a drawback{c}?", "Which of these is a limitation{c}?"],
        "adv": ["What is an advantage{c}?", "Which of these is a benefit{c}?"],
        "not_adv": ["Which of these is NOT an advantage{c}?"],
        "not_dis": ["Which of these is NOT a drawback{c}?"],
        "stmt": ["Which statement is correct?", "Which of these statements is true?"],
        "stmt_sec": ["About “{sec}”, which statement is correct?"],
        "cloze": ["Fill in the blank: “{s}”"],
        "cloze_sec": ["Fill in the blank (“{sec}”): “{s}”"],
        "cloze_proc": ["Complete this step: “{s}”"],
        "assoc_cat": ["In “{sec}”, which category does “{item}” belong to?",
                      "In “{sec}”, which term is associated with “{item}”?"],
        "assoc_ex": ["In “{sec}”, which term do the examples “{ex}” illustrate?"],
        "of": " of {c}",
    },
}
# définition qui décrit une ACTION (« Isole les applications… », « Gérer le dialogue… ») :
# la question naturelle est « Quel est le rôle de X ? », pas « Que désigne X ? »
_ROLE_START = re.compile(
    r"(?i)^(?:permet|permettent|permettre|isole|isolent|isoler|g[èe]re|g[ée]rer|g[èe]rent|fournit|fournir|"
    r"d[ée]finit|d[ée]finir|utilis[ée]e?s?|sert|servent|servir|assure|assurer|am[ée]liore|am[ée]liorer|garantit|"
    r"garantir|automatise|automatiser|stocke|stocker|contient|ex[ée]cute|ex[ée]cuter|cr[ée]e|cr[ée]er|"
    r"transforme|transformer|extrait|extraire|v[ée]rifie|v[ée]rifier|repr[ée]sente|repr[ée]senter|calcule|"
    r"calculer|organise|organiser|d[ée]crit|d[ée]crire|analyser|analyse|collecter|collecte|planifie|planifier|"
    r"allows?|used|provides?|manages?|isolates?|stores?|runs?|creates?|gathers?|computes?|represents?|"
    r"defines?|learns?|learning|helps?|enables?|ensures?|handles?|converts?|measures?)\b")


def pick(lang: str, key: str, seed: str) -> str:
    """Une des formulations du gabarit, choisie de façon stable (même question -> même énoncé)."""
    options = STEMS["fr" if lang == "fr" else "en"][key]
    return options[int(hashlib.md5(seed.encode()).hexdigest(), 16) % len(options)]


def meaning_key(definition: str) -> str:
    return "role" if _ROLE_START.match(definition.strip()) else "meaning"


# ── 5. contexte ──────────────────────────────────────────────────────────────
def short_section(title: str, max_chars: int = 45) -> str:
    """Titre de partie raccourci et sans numérotation (« 2. Détection des Défauts Exemples réels… »)."""
    t = re.sub(r"\s+", " ", title or "").strip()
    t = re.sub(r"^(?:[❖•▪►➢*\-–]+\s*)", "", t)
    t = re.sub(r"^(?:\d+(?:\.\d+)*[.)]?|[IVX]+[.)])\s+", "", t)
    t = t.strip(" :-–*")
    if not t or t[:1].islower() or t.count("(") != t.count(")"):
        return ""                               # titre coupé par l'OCR (« d’utilisation) demandés par… ») : pas de contexte
    if len(t) <= max_chars:
        return t
    cut = t[:max_chars].rsplit(" ", 1)[0]
    return cut.rstrip(" ,;:-–") + "…"


def needs_context(sentence: str) -> bool:
    """Une phrase courte (< 14 mots) se comprend mal seule : on rappelle la partie du cours."""
    return len((sentence or "").split()) < 14


# ── 6. langue du quiz ────────────────────────────────────────────────────────
def course_language(sentences: list[dict], declared: str | None = None) -> str:
    if declared and declared[:2] in ("fr", "en"):
        return declared[:2]
    c = Counter("fr" if (s.get("language") or "").startswith("fr") else "en" for s in sentences)
    return c.most_common(1)[0][0] if c else "fr"


# ── 7. reformulation contrôlée par le modèle local ───────────────────────────
_QUOTED = re.compile(r"«\s*([^»]+?)\s*»|“([^”]+)”")
_STEM_WORDS = {
    "fr": {"quel", "quelle", "quels", "quelles", "lequel", "laquelle", "lesquels", "parmi", "propositions", "proposition",
           "affirmation", "affirmations", "exacte", "vraie", "correcte", "terme", "désigne", "désigner", "rôle", "sert",
           "servir", "définition", "définit", "appelle", "appelle-t-on", "nomme", "nom", "correspond", "description",
           "décrit", "catégorie", "associé", "associée", "élément", "éléments", "avantage", "inconvénient", "limite",
           "atout", "cours", "selon", "dans", "partie", "pas", "n'est", "est", "sont", "une", "un", "le", "la", "les",
           "de", "du", "des", "à", "au", "aux", "ce", "cette", "ces", "qui", "que", "qu'est-ce", "quoi", "comment",
           "illustrent", "exemples", "complétez", "propos", "concernant", "parmi"},
    "en": {"which", "what", "who", "term", "is", "are", "the", "a", "an", "of", "for", "used", "role", "definition",
           "defined", "describes", "description", "matches", "name", "called", "category", "associated", "with",
           "statement", "statements", "correct", "true", "advantage", "benefit", "drawback", "limitation", "not",
           "these", "this", "in", "about", "according", "course", "does", "do", "mean", "means", "examples",
           "illustrate", "belong", "to", "from"},
}


def rewrite_ok(original: str, rewritten: str, answer: str, lang: str) -> bool:
    """La reformulation est-elle sûre ? Mêmes passages entre guillemets (mot pour mot), réponse
    absente, point d'interrogation, ≤ 30 mots, aucun mot nouveau en dehors des mots de question."""
    r = (rewritten or "").strip()
    if not r.endswith("?") or len(r.split()) > 30 or len(r) < 10 or "\n" in r:
        return False
    quotes = [q for pair in _QUOTED.findall(original) for q in pair if q]
    if any(q not in r for q in quotes):
        return False
    if norm(answer) and f" {norm(answer)} " in f" {norm(r)} " and f" {norm(answer)} " not in f" {norm(original)} ":
        return False
    allowed = set(norm(original).split()) | {norm(w) for w in _STEM_WORDS["fr" if lang == "fr" else "en"]}
    new = [w for w in norm(r).split() if w not in allowed and not w.isdigit()]
    return len(new) <= 2                        # au plus 2 mots-outils nouveaux (« donc », « ici »)


class StemRewriter:
    """Reformule l'énoncé avec Ollama (réponse courte), puis vérifie `rewrite_ok`. Désactivé pour la
    suite de l'analyse dès qu'Ollama ne répond pas (aucune attente inutile)."""

    TEMPLATES = ("definition_meaning", "evaluation_", "statement_true", "association_")

    def __init__(self, settings):
        self.settings = settings
        self.enabled = bool(getattr(settings, "quiz_rewrite_llm", True))
        self.timeout = int(getattr(settings, "quiz_rewrite_timeout", 45))
        self.model = getattr(settings, "chat_model", None) or getattr(settings, "ollama_model", "llama3.2:latest")
        self.base = getattr(settings, "ollama_base_url", "http://localhost:11434").rstrip("/")
        self.stats = Counter()

    def rewrite(self, q: dict) -> dict:
        if not self.enabled or not str(q.get("template", "")).startswith(self.TEMPLATES):
            return q
        lang = q.get("language") or "fr"
        system = ({"fr": "Tu reformules l'énoncé d'une question de quiz pour qu'il soit naturel et fluide en français. "
                         "Garde EXACTEMENT les passages entre guillemets « », garde le même sens, n'ajoute aucune "
                         "information, ne donne pas la réponse. Une seule phrase interrogative, 25 mots au maximum. "
                         "Écris seulement l'énoncé reformulé.",
                   "en": "Rewrite this quiz question so that it reads naturally in English. Keep the quoted parts "
                         "“ ” EXACTLY, keep the meaning, add no information, do not reveal the answer. One question, "
                         "25 words maximum. Write only the rewritten question."})["fr" if lang == "fr" else "en"]
        try:
            import httpx
            r = httpx.post(f"{self.base}/api/generate", timeout=self.timeout, json={
                "model": self.model, "system": system, "prompt": q["question"], "stream": False,
                "options": {"temperature": 0, "num_ctx": 1024, "num_predict": 70}})
            if r.status_code >= 400:
                raise RuntimeError(f"HTTP {r.status_code}")
            text = (r.json().get("response") or "").strip().strip('"').splitlines()
            text = text[0].strip() if text else ""
        except Exception:  # noqa: BLE001  (Ollama absent ou trop lent : énoncés des gabarits)
            self.enabled = False
            self.stats["indisponible"] += 1
            return q
        if rewrite_ok(q["question"], text, q.get("answer", ""), lang):
            q = dict(q, question_template=q["question"], question=text, rewritten=True)
            self.stats["reformulée"] += 1
        else:
            self.stats["refusée"] += 1
        return q
