# -*- coding: utf-8 -*-
"""Phase 8 — Génération de questions QCM à partir des phrases classées (Phase 7).

Aucun modèle génératif, aucune API externe : des GABARITS (templates) par type de
connaissance, remplis avec le texte du cours, et des distracteurs tirés du même cours.
Chaque question reste reliée à sa source (course_id, sentence_id, section, page, texte).

Gabarit choisi selon le type (avec repli si le gabarit ne s'applique pas) :

| Type / sous-type       | Gabarit                                   | Réponse           | Distracteurs                          |
|------------------------|-------------------------------------------|-------------------|---------------------------------------|
| DEFINITION (« X : … ») | « Quel terme correspond à : « … » ? »     | le terme X        | autres termes définis du cours        |
| DISADVANTAGE           | « Lequel est un inconvénient de C ? »     | la phrase         | avantages du cours (vrais mais hors sujet) |
| ADVANTAGE              | « Lequel est un avantage de C ? »         | la phrase         | inconvénients du cours                |
| FACT, PROCESS, autres  | phrase à compléter (« … _____ … »)        | terme / nombre    | termes proches du cours / variantes numériques |
| toute phrase avec un terme du cours | « Laquelle de ces affirmations est exacte ? » | la phrase du cours | la même phrase où le terme est remplacé par un autre terme du cours |

Phrases candidates : d'abord les phrases IMPORTANT (Phase 7) et les mieux classées de chaque cours
(`quiz_candidate`, top 10 % par score d'importance, voir `predictor.py`) ; puis, pour couvrir tout le
cours, des phrases « secondaires » : non retenues par le modèle d'importance mais avec le
meilleur score, hors titres, questions, sections méta et phrases trop courtes. Elles sont
marquées `priority = secondary` et ne passent qu'après les phrases IMPORTANT au moment du choix.
Ajout après le premier test dans l'application : le modèle d'importance, strict, ne gardait
que 11 phrases sur 118 dans « LectureSentimentAnalysis_Intro », presque toutes sur une page.

Usage :
    python -m app.quiz.question_generator --latest
    python -m app.quiz.question_generator --classified data/processed/<id>_classified.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
from pathlib import Path

try:
    from app.nlp.feature_extraction import CUES, SECTION_CUES
    from app.nlp.concept_extraction import _title_concept
    from app.nlp.preprocessing import STOPWORDS, preprocess
    from app.quiz.distractor_generator import (CourseVocabulary, norm, numeric_distractors,
                                               split_definition, term_kind, _ACRONYM, _NUM_UNIT)
except Exception:  # noqa: BLE001
    raise

N_OPTIONS = 4
BLANK = "_____"

T = {
    "fr": {"def": "Quel terme correspond à la description suivante ?\n« {d} »",
           "dis": "D'après le cours, laquelle de ces propositions est un inconvénient ou une limite{c} ?",
           "adv": "D'après le cours, laquelle de ces propositions est un avantage{c} ?",
           "cloze": "Complétez la phrase du cours :\n« {s} »",
           "cloze_sec": "Complétez (partie « {sec} » du cours) :\n« {s} »",
           "stmt": "D'après le cours (partie « {sec} »), laquelle de ces affirmations est exacte ?",
           "stmt_nosec": "D'après le cours, laquelle de ces affirmations est exacte ?",
           "cloze_proc": "Complétez cette étape :\n« {s} »",
           "assoc_cat": "D'après le cours (partie « {sec} »), quel terme est associé à « {item} » ?",
           "assoc_ex": "D'après le cours (partie « {sec} »), à quel terme correspondent les exemples « {ex} » ?",
           "of": " de {c}", "expl": "D'après le cours (p. {p}, « {sec} ») : « {t} »"},
    "en": {"def": "Which term matches the following description?\n“{d}”",
           "dis": "According to the course, which of these statements is a drawback or limitation{c}?",
           "adv": "According to the course, which of these statements is an advantage{c}?",
           "cloze": "Fill in the blank:\n“{s}”",
           "cloze_sec": "Fill in the blank (course part “{sec}”):\n“{s}”",
           "stmt": "According to the course (part “{sec}”), which statement is correct?",
           "stmt_nosec": "According to the course, which statement is correct?",
           "cloze_proc": "Complete this step:\n“{s}”",
           "assoc_cat": "According to the course (part “{sec}”), which term is associated with “{item}”?",
           "assoc_ex": "According to the course (part “{sec}”), which term do the examples “{ex}” illustrate?",
           "of": " of {c}", "expl": "From the course (p. {p}, “{sec}”): “{t}”"},
}


def _lang(s: dict) -> str:
    return "fr" if (s.get("language") or "").startswith("fr") else "en"


def _clean(text: str, lang: str) -> str:
    return preprocess(text, lang).clean


def _qid(sentence_id: str, template: str) -> str:
    return hashlib.sha1(f"{sentence_id}|{template}".encode()).hexdigest()[:12]


def _mask(text: str, term: str) -> str:
    """Cache le terme (et ses variantes simples) dans un texte, sans toucher au reste."""
    pat = re.escape(term.strip())
    return re.sub(rf"(?i)(?<!\w){pat}s?(?!\w)", "…", text)


def _assemble(s: dict, template: str, question: str, answer: str, distractors: list[str], lang: str,
              target: str = "") -> dict:
    """`target` : élément interrogé quand une même phrase donne plusieurs questions
    (« Hate-speech (emotion) Condescension (interpersonal stance) »)."""
    options = [answer] + distractors[: N_OPTIONS - 1]
    rng = random.Random(int(hashlib.md5(f"{s['sentence_id']}|{target}".encode()).hexdigest(), 16))
    rng.shuffle(options)
    return {
        "question_id": _qid(f"{s['sentence_id']}|{target}" if target else s["sentence_id"], template),
        "template": template, "target": target or None,
        "question": question, "options": options, "answer": answer, "answer_index": options.index(answer),
        "explanation": T[lang]["expl"].format(p=s.get("page", "?"), sec=s.get("section_title", ""),
                                               t=_clean(s["text"], lang)),
        # traçabilité
        "course_id": s.get("course_id"), "sentence_id": s["sentence_id"], "section_id": s.get("section_id"),
        "section_title": s.get("section_title"), "page": s.get("page"), "source_text": s["text"],
        "concept": s.get("concept"), "knowledge_type": s.get("knowledge_type"),
        "knowledge_subtype": s.get("knowledge_subtype"), "difficulty": s.get("difficulty"), "language": lang,
    }


# ── Gabarits ─────────────────────────────────────────────────────────────────
def q_definition(s: dict, vocab: CourseVocabulary) -> dict | None:
    lang = _lang(s)
    d = split_definition(_clean(s["text"], lang))
    if not d:
        return None
    term, definition = d
    if _GARBLED.search(definition) or _truncated(definition) or _formula(definition) \
            or "→" in definition or definition.count(":") >= 2:
        return None                             # plusieurs lignes fusionnées (« … → Nouveau password : sonar … »)
    if _weak_term(term, _clean(s["text"], lang), vocab):
        return None
    desc = _mask(definition, term).rstrip(" ,;:")
    if re.match(r"(?i)^(?:est|sont|désigne|consiste|signifie|is|are|means|refers)\b", desc):
        desc = "… " + desc                     # « … est une méthode légère … »
    if len(desc.split()) < 3 or desc.count("…") > 1 or ("…" in desc and not desc.startswith("… ")):
        return None                             # « permet de configurer l’…. », « garantie d’une … maximale »
    def ok(t: str) -> bool:                    # pas un exemple (« window ») comme distracteur
        src = vocab.defined_src.get(norm(t)) or {}
        return not _weak_term(t, _clean(src.get("text", ""), _lang(src)) if src else t, vocab)
    others = [t for t in vocab.defined_terms() if norm(t) != norm(term) and ok(t)]
    # d'abord les autres termes DÉFINIS (même nature), les plus proches du contexte
    ranked = [t for t in vocab.similar_terms(term, s["text"], k=12, same_kind=False) if ok(t)]
    dis = [t for t in ranked if t in others][:3]
    if len(dis) < 3:
        dis += [t for t in ranked if t not in dis][: 3 - len(dis)]
    if len(dis) < 3:
        return None
    return _assemble(s, "definition_term", T[lang]["def"].format(d=desc), term, dis, lang)


def _formula(text: str) -> bool:
    """« NP (Noun Phrase) = DET ADJ NN ADJ » : un motif / une formule, pas une définition."""
    toks = re.findall(r"[A-Za-zÀ-ÿ]+", text)
    caps = sum(1 for t in toks if len(t) >= 2 and t.isupper())
    return "=" in text or (len(toks) > 0 and caps / len(toks) >= 0.5)


def _weak_term(term: str, text: str, vocab: CourseVocabulary) -> bool:
    """Terme qui n'en est pas un :
    - adverbe final (« Hedging appropriately is a pragmatic competence ») : une affirmation, pas une définition ;
    - forme « x is a … » avec un mot courant en minuscules cité une seule fois dans le cours
      (« window is a meronym of building ») : un EXEMPLE, pas une notion du cours."""
    if re.search(r"(?i)\w{3,}ly$", term):
        return True
    colon_form = re.match(rf"\s*{re.escape(term)}\s*:", text, re.I) is not None
    if not colon_form and re.fullmatch(r"[a-zà-ÿ][\w\-]*", term):
        n = sum(len(re.findall(rf"(?i)(?<!\w){re.escape(term)}s?(?!\w)", t)) for t in vocab.texts)
        return n < 2
    return False


def _definitions(vocab: CourseVocabulary) -> dict[str, str]:
    """Définitions du cours utilisables comme options (complètes, lisibles)."""
    out = {}
    for k, d in vocab.defined.items():
        src = vocab.defined_src.get(k) or {}
        if _weak_term(vocab.terms.get(k, k), _clean(src.get("text", ""), _lang(src)), vocab):
            continue                            # « A meronym of building » (définit un exemple, « window »)
        # « est une méthode légère … » -> « Une méthode légère … »
        d = re.sub(r"(?i)^(?:est|sont|désigne|consiste en|signifie|is|are|means|refers to|is defined as)\s+", "",
                   d.strip()).rstrip(" ,;:")
        if 3 <= len(d.split()) <= 30 and not _GARBLED.search(d) and not _truncated(d) and not _formula(d):
            out[k] = d[:1].upper() + d[1:]
    return out


def q_meaning(s: dict, vocab: CourseVocabulary) -> dict | None:
    """Sens inverse de `q_definition` : « Que désigne « X » ? » -> la définition du cours ;
    distracteurs = définitions d'AUTRES termes du même cours (même nature de réponse).
    Ajouté pour varier les cours de type glossaire (Docker : 13 définitions)."""
    lang = _lang(s)
    if polarity(s):
        return None                             # « Flexible : … » est une qualité listée, pas un terme à définir
    d = split_definition(_clean(s["text"], lang))
    if not d:
        return None
    term, _ = d
    if _weak_term(term, _clean(s["text"], lang), vocab):
        return None
    defs = _definitions(vocab)
    answer = defs.get(norm(term))
    if not answer:
        return None
    stems = {w[:5] for w in norm(term).split() if len(w) >= 5}
    if f" {norm(term)} " in f" {norm(answer)} " or any(w[:5] in stems for w in norm(answer).split()):
        return None                             # la définition redonne (un mot du) terme : réponse évidente
    # distracteurs : d'abord les définitions de la MÊME section (le « Lexique » Docker : Image,
    # Conteneur, Registry…), puis les autres ; jamais la description d'un avantage ou d'un
    # inconvénient (« Léger : les conteneurs partagent l'OS… »), qui peut être vraie du terme interrogé
    sec = s.get("section_id")
    ok = {k: x for k, x in defs.items() if k != norm(term) and not polarity(vocab.defined_src.get(k, {}))}
    same = [x for k, x in ok.items() if vocab.defined_src.get(k, {}).get("section_id") == sec]
    ranked = [ok[norm(t)] for t in vocab.similar_terms(term, s["text"], k=12, same_kind=False) if norm(t) in ok]
    dis = []
    for x in same + ranked + list(ok.values()):
        # un distracteur qui contient le terme interrogé (« Set of synonyms » pour « Synonyms »)
        # serait un piège : il semble parler du terme alors qu'il définit autre chose
        if any(w[:5] in stems for w in norm(x).split()):
            continue
        if x not in dis and norm(x) != norm(answer):
            dis.append(x)
    dis = dis[:3]
    if len(dis) < 3:
        return None
    q = {"fr": "D'après le cours, que désigne « {t} » ?", "en": "According to the course, what does “{t}” refer to?"}
    return _assemble(s, "definition_meaning", q[lang].format(t=term), answer, dis, lang)


def q_evaluation(s: dict, pool: dict, polarity: str) -> dict | None:
    lang = _lang(s)
    opposite = "ADVANTAGE" if polarity == "DISADVANTAGE" else "DISADVANTAGE"
    answer = _eval_text(s)
    if _truncated(answer) or _GARBLED.search(answer):
        return None
    # distracteurs : énoncés de polarité opposée SUR LE MÊME SUJET (sinon la réponse se devine
    # au sujet : « inconvénient des VMs » avec trois avantages des conteneurs). Pas assez -> repli.
    topics = {t for t in (_topic(s), norm(s.get("concept") or "")) if t}
    dis = [x["text"] for x in pool.get(opposite, [])
           if norm(x["text"]) != norm(answer) and (x["topics"] & topics)
           and not _truncated(x["text"]) and not _GARBLED.search(x["text"])][:3]
    if len(dis) < 3:
        return None
    c = s.get("concept") or ""
    ctext = T[lang]["of"].format(c=c) if c else ""
    key = "dis" if polarity == "DISADVANTAGE" else "adv"
    return _assemble(s, f"evaluation_{polarity.lower()}", T[lang][key].format(c=ctext), answer, dis, lang)


# puces « o » ou « I » d'OCR au milieu d'une ligne (« target I The model »), symboles en série,
# formules (« xshirt −xclothing xchair −xfurniture »)
_GARBLED = re.compile(r"(?:^|\s)o\s+[A-Z]|(?<=\w)\s+I\s+[A-Z][a-z]|\s{2,}|[^\w\s]{4,}|−.*−")
# une ligne coupée par la mise en page se termine par un mot-outil (« qui gère les », « sur différentes »)
_TRUNC_END = re.compile(r"(?i)\b(?:le|la|les|l|un|une|des|de|du|d|au|aux|à|et|ou|en|sur|sous|dans|par|pour|avec|"
                        r"qui|que|dont|son|sa|ses|leur|leurs|ce|cette|ces|différentes?|plusieurs|permettant|"
                        r"est|sont|être|the|a|an|of|to|in|on|for|with|by|and|or|which|that|its|their|from|as|at|"
                        r"is|are|be|was|were)\s*$")


_FRAGMENT_START = re.compile(r"^(?:de|du|des|d['’]|la|le|les|et|ou|qui|que|à|en|of|the|and|or|to|which|that|with|for|in)\s", )
_EXAMPLE_LINE = re.compile(r"(?i)^\s*(?:ex\s*\d*\s*[:\-]|ex\d+\b|example\b|exemple\b|e\.g\.|analogie\b|analogy\b)")


def _fragment(text: str) -> bool:
    """Début de ligne coupée (« de commande permettant aux utilisateurs… »), jeton de prétraitement
    (<url>, <num>) ou ligne d'exemple (« Ex1 -> … ») : pas une phrase à interroger."""
    return bool(_FRAGMENT_START.match(text) or text[:1].islower() or "<url>" in text or "<num>" in text
                or _EXAMPLE_LINE.match(text) or "`" in text or " = " in text or "#" in text)


def _truncated(text: str) -> bool:
    """Ligne coupée par la mise en page : finit par un mot-outil, parenthèse non fermée, ou par un
    nombre nu sans ponctuation (« Kirobo: the Japanese robot who left 18 » ; la suite « months in
    space » est sur une autre ligne)."""
    t = text.strip()
    return (bool(_TRUNC_END.search(t.rstrip(" .,;:…"))) or t.count("(") != t.count(")")
            or bool(re.search(r"(?<![\w.,])\d+$", t)))


def _expands(acronym: str, text: str) -> bool:
    """Vrai si le texte contient le développement du sigle (BIO <- Beginning Inside Outside)."""
    letters = acronym.rstrip("s").upper()
    words = re.findall(r"[A-Za-zÀ-ÿ]+", text)
    return len(letters) >= 2 and any("".join(w[0].upper() for w in words[i:i + len(letters)]) == letters
                                     for i in range(len(words)))


_LABEL_NUMBER = re.compile(r"(?:#|\b(?:task|step|étape|phase|chapter|chapitre|part|partie|level|niveau|version|"
                           r"lecture|cours|slide|page|tp|td|exercice|exercise|ligne|lignes|line|lines)\s*)$", re.I)


def _cloze_target(text: str, vocab: CourseVocabulary, allow_numbers: bool = True,
                  strong_only: bool = False) -> tuple[str, str] | None:
    """Choisit ce qu'on cache : un nombre (avec unité), sinon un terme du cours présent dans la phrase."""
    citation = bool(re.search(r"\b(?:1[5-9]|20)\d\d\b", text)) and bool(re.search(r"[\"“”«»]", text))
    for m in ([] if citation or not allow_numbers else _NUM_UNIT.finditer(text)):   # pas de trou dans une référence bibliographique
        val = m.group(0).strip()
        if _LABEL_NUMBER.search(text[:m.start()]) or re.search(r"(?:[−\-+*/=^_]|\b[a-zA-Z])\s*$", text[:m.start()]):
            continue                            # « m − 1 », « x_2 » : une formule, pas une valeur à retenir
        if not m.group(2) and not text[m.end():].strip() and not re.search(r"[.!)]\s*$", text):
            continue                            # « … the Japanese robot who left 18 » : ligne coupée, la suite manque
        if re.match(r"\s*[-–]\s*\d", text[m.end():]) or re.search(r"\d\s*[-–]\s*$", text[:m.start()]):
            continue                            # « lignes 45-65 » : borne d'un intervalle, pas un fait
        prev = re.findall(r"[A-Za-zÀ-ÿ]+", text[:m.start()][-25:])
        if (not m.group(2) and re.fullmatch(r"\d", val) and prev and prev[-1].lower() not in STOPWORDS
                and re.search(r"[\s(]$", text[:m.start()]) and not text[:m.start()].rstrip().endswith(":")):
            continue                            # « doc 1 », « layer 2 » : un indice, pas un fait                            # « Task#2 », « Étape 3 » : un numéro d'étiquette, pas un fait
        # un nombre isolé du genre « 1. » (numérotation) ou une année de citation n'est pas une bonne cible
        # évaluation humaine (round quiz) : 2 phrases à trous numériques sur 9 acceptables ; les 2 bonnes
        # avaient une UNITÉ (« 5 minutes », « 55 % »). Sans unité (« _____ Bugs détectés »,
        # « _____ candidates »), le nombre est une anecdote : on ne l'interroge plus.
        if not m.group(2):
            continue
        if len(re.sub(r"\D", "", val)) >= 1 and not re.fullmatch(r"(?:19|20)\d\d", val):
            return val, "number"
    low = f" {norm(text)} "
    cands = []
    for key, disp in vocab.terms.items():
        if len(key) < 3 or f" {key} " not in low:
            continue
        if strong_only and key not in vocab.defined and not _ACRONYM.fullmatch(disp):
            continue
        if not re.search(rf"(?i)(?<!\w){re.escape(disp)}(?!\w)", text):
            continue
        score = (2 if key in vocab.defined else 0) + (1.5 if _ACRONYM.fullmatch(disp) else 0) + 0.3 * len(disp.split())
        cands.append((score, disp))
    if not cands:
        return None
    return max(cands, key=lambda x: (x[0], len(x[1])))[1], "term"


def _term_position_ok(text: str, term: str, allow_head: bool = True) -> bool:
    """Refuse un terme qu'on ne peut pas cacher ou échanger sans ambiguïté :
    - en tête de phrase quand `allow_head` est faux (souvent une étiquette : « VMs dans le Cloud… ») ;
    - dans une énumération (« CPU, RAM, disque ») : une autre valeur serait aussi vraie ;
    - dans un nom composé (« Docker API ») : le trou ou l'échange donne un non-sens."""
    m = re.search(rf"(?<!\w){re.escape(term)}(?!\w)", text)
    if not m:
        return False
    before, after = text[:m.start()], text[m.end():]
    if not allow_head and not before.strip():
        return False
    if re.search(r"[(,]\s*$", before) and re.match(r"\s*,", after) or re.match(r"\s*,\s*[^,]{1,25},", after):
        return False
    if re.search(r"\(\s*$", before) and re.match(r"\s*\)", after):
        return False                            # « Wordnet Libre du Français (WOLF) » : le sigle entre parenthèses EST la réponse du développement
    if re.search(r"/\s*$", before) or re.match(r"\s*/", after):
        return False                            # « (SOURCE/TARGET/APPR) » : énumération avec des barres obliques
    if re.match(r"\s+(?:[A-Z]{2,}|[A-Z][a-z]+)\b", after) or re.search(r"\b(?:[A-Z]{2,}|[A-Z][a-z]+)\s+$", before):
        return False
    return True


def q_cloze(s: dict, vocab: CourseVocabulary, strong_only: bool = False) -> dict | None:
    """Phrase à trous. `strong_only` (phrases secondaires) : seuls les termes définis dans le cours
    ou les sigles peuvent être cachés — un concept approximatif (« Isolation au niveau ») donnait
    des trous sans réponse unique."""
    lang = _lang(s)
    text = _clean(s["text"], lang)
    if len(text.split()) < 6 or _GARBLED.search(text) or _truncated(text) or _fragment(text):
        return None
    tgt = _cloze_target(text, vocab, strong_only=strong_only)
    if not tgt:
        return None
    answer, kind = tgt
    if kind == "term":
        if not _term_position_ok(text, answer, allow_head=not strong_only) or _weak_term(answer, text, vocab):
            return None
        if re.search(rf"(?<!\w){re.escape(answer)}\s*\d", text):
            return None                         # « STEP 1 : … » : une étiquette numérotée, pas une notion
        if _ACRONYM.fullmatch(answer) and _expands(answer, text):
            return None                         # « BIO (Beginning Inside Outside) » : réponse dans la phrase
    blanked = re.sub(rf"(?<!\w){re.escape(answer)}(?!\w)", BLANK, text, count=1)
    if BLANK not in blanked or len(blanked.replace(BLANK, "").split()) < 5:
        return None
    if kind == "number":
        dis = numeric_distractors(answer)
    else:
        dis = vocab.similar_terms(answer, text, k=3)
    if len(dis) < 3:
        return None
    sec = _section_label(s)
    if s.get("knowledge_type") == "PROCESS":
        qtext = T[lang]["cloze_proc"].format(s=blanked)
    elif sec:
        qtext = T[lang]["cloze_sec"].format(s=blanked, sec=sec)   # le contexte aide à comprendre la phrase
    else:
        qtext = T[lang]["cloze"].format(s=blanked)
    return _assemble(s, f"cloze_{kind}", qtext, answer, dis, lang)


def _section_label(s: dict) -> str:
    """Titre de section affichable (vide s'il est générique ou identique à la phrase)."""
    sec = re.sub(r"\s+", " ", (s.get("section_title") or "")).strip(" :-–")
    if not sec or SECTION_CUES["sec_generic"].fullmatch(sec) or norm(sec) == norm(s.get("text", "")):
        return ""
    return sec[:70]


def q_statement(s: dict, vocab: CourseVocabulary) -> dict | None:
    """« Laquelle de ces affirmations est exacte ? » : la phrase du cours + 3 variantes fausses
    où un terme du cours est remplacé par un autre terme du cours (même nature, même thème).
    Vérifie la compréhension de la relation exprimée, pas seulement un mot isolé."""
    lang = _lang(s)
    text = _clean(s["text"], lang).rstrip(" ,;:")
    n = len(text.split())
    if n < 6 or n > 25:
        return None                             # au-delà : souvent plusieurs lignes de diapositive fusionnées
    if _GARBLED.search(text) or _truncated(text) or _fragment(text) or re.search(r"[‘“]", text):
        return None                             # exemples cités dans la phrase (« ‘I am sad’ ») : lignes fusionnées
    if n < 8:
        return None
    # seuls les termes « forts » (définis dans le cours ou sigles) sont échangés : un concept
    # approximatif (« Isolation au niveau ») donnait des variantes absurdes ; un nombre aussi
    tgt = _cloze_target(text, vocab, allow_numbers=False, strong_only=True)
    if not tgt:
        return None
    term, kind = tgt
    pat = re.compile(rf"(?<!\w){re.escape(term)}(?!\w)")
    # refus : terme en tête (étiquette), dans une énumération, dans un nom composé (« Docker API »
    # -> « RAM API »), ou sigle développé dans la phrase (réponse évidente)
    if not _term_position_ok(text, term, allow_head=False):
        return None
    if _ACRONYM.fullmatch(term) and _expands(term, text):
        return None
    # même nature seulement (sigle <-> sigle, expression <-> expression) : « Un projet dans Étapes du
    # build » à la place de « Un projet dans CI » serait éliminé sans lire la phrase
    # évaluation humaine : « le code SOURCE » échangé avec « BON », « JAMAIS » (mots en capitales pris pour des
    # sigles) donnait des affirmations absurdes -> seulement des termes DÉFINIS ou cités au moins 2 fois
    def solid(a: str) -> bool:
        return norm(a) in vocab.defined or sum(t.count(a) for t in vocab.texts) >= 2
    alts = [a for a in vocab.similar_terms(term, text, k=10) if term_kind(a) == term_kind(term) and solid(a)][:3]
    if len(alts) < 3:
        return None
    false = [pat.sub(a, text, count=1) for a in alts]
    if any(f == text for f in false):
        return None
    sec = _section_label(s)
    q = T[lang]["stmt"].format(sec=sec) if sec else T[lang]["stmt_nosec"]
    out = _assemble(s, "statement_true", q, text, false, lang)
    out["swapped_term"] = term
    return out


# ── Association : listes « élément (catégorie) » / « terme (exemples) » ─────────
# Ajout après le test sur « LectureSentimentAnalysis_Intro » : une grande partie du contenu
# de ce type de diaporama est une liste structurée, pas des phrases complètes :
#     Hate-speech (emotion)   Condescension (interpersonal stance)   Likes and dislikes (attitude)
#     Binary classification (positive, negative)   Multi-class classification (fear, anger, joy)
# La relation élément -> catégorie (ou exemples -> terme) est écrite dans le cours : on peut
# l'interroger sans rien inventer. Les autres catégories de la MÊME liste sont les distracteurs.
_PAIR = re.compile(r"\s*(?:[-–•*▪]|o(?=\s))?\s*(?P<item>[A-ZÀ-Ý][\w'’\-/]*(?:\s+[\w'’\-/]+){0,3}?)"
                   r"\s*\((?P<label>[^()\d]{2,60})\)")
MIN_LIST = 3                    # au moins 3 éléments de même forme dans la même section


def _pairs(text: str) -> list[tuple[str, str]]:
    """Paires (élément, étiquette) qui se suivent depuis le début du texte, sinon []."""
    out, pos = [], 0
    while True:
        m = _PAIR.match(text, pos)
        if not m:
            break
        out.append((m.group("item").strip(), m.group("label").strip(" .…")))
        pos = m.end()
    return out


def _label_parts(label: str) -> list[str]:
    parts = [p.strip(" .…") for p in label.split(",")]
    return [p for p in parts if p and not re.fullmatch(r"(?i)etc|…", p)]


_CODE_LIKE = re.compile(r"[(){};=<>\[\]]|\b(?:public|private|void|return|String|int|def|class)\b|['\"‘’“”]")


def _valid_pair(item: str, label: str) -> bool:
    if _CODE_LIKE.search(item) or _CODE_LIKE.search(label):
        return False                            # « public String getUserName (User user) » : du code, pas une liste du cours
    if _ACRONYM.fullmatch(label) or _ACRONYM.fullmatch(item):
        return False                            # « Amazon Web Services (AWS) » : un sigle, pas une catégorie
    if any(_expands(a, label) for a in _ACRONYM.findall(item)):
        return False                            # « Docker CLI (Command Line Interface) »
    if _SUBORD_START.match(item) or any(_SUBORD_START.match(p) for p in _label_parts(label)):
        return False                            # « We will (where relevant) » : une phrase, pas une liste
    return all(1 <= len(p.split()) <= 4 for p in _label_parts(label))


_SUBORD_START = re.compile(r"(?i)^(?:also|and|or|but|to|with|mais|et|ou|avec|pour|also known|we|you|i|it|they|he|she|"
                           r"nous|vous|je|il|elle|ils|elles|on|where|when|if|lorsque|quand|si|par|by|as|comme|"
                           r"détecté|detected|see|voir|cf)\b")


def _fill(vocab: CourseVocabulary, answer: str, source: str, exclude: set[str], k: int,
          lower: bool) -> list[str]:
    """Complète les distracteurs avec des termes du cours proches du contexte."""
    out = []
    for t in vocab.similar_terms(answer, source, k=12, same_kind=False):
        n = norm(t)
        if n not in vocab.defined:
            continue                            # seulement des termes DÉFINIS dans le cours (même nature qu'une catégorie)
        if not n or n in exclude or any(n in e or e in n for e in exclude):
            continue
        out.append(t.lower() if lower and not _ACRONYM.fullmatch(t) else t)
        exclude = exclude | {n}
        if len(out) == k:
            break
    return out


def _head_fill(item: str, texts: list[str], exclude: set[str], k: int) -> list[str]:
    """Autres expressions du cours ayant le même nom tête que l'élément
    (« Multi-class classification » -> « text classification ») : même nature, donc plausibles."""
    words = item.split()
    if len(words) < 2 or len(words[-1]) < 4:
        return []
    head = words[-1]
    out = []
    for t in texts:
        for m in re.finditer(rf"(?i)(?<![\w\-])([A-Za-zÀ-ÿ][\w\-]{{2,}})\s+({re.escape(head)})\b", t):
            mod = m.group(1)
            if mod.lower() in STOPWORDS:
                continue
            phrase = f"{mod[:1].upper()}{mod[1:]} {m.group(2).lower() if words[-1][:1].islower() else m.group(2)}"
            n = norm(phrase)
            if n in exclude or any(n in e or e in n for e in exclude):
                continue
            out.append(phrase)
            exclude = exclude | {n}
            if len(out) == k:
                return out
    return out


def association_questions(sentences: list[dict], vocab: CourseVocabulary) -> list[dict]:
    # tout le texte du cours (lignes structurées + phrases classées) pour chercher les expressions de même nom tête
    texts = [_clean(s.get("text") or "", _lang(s)) for s in sentences] + list(vocab.texts)
    groups: dict[str, list[tuple[dict, str, str]]] = {}
    for s in sentences:
        if s.get("importance_rule") == "meta_section" or "title" in (s.get("block_type") or ""):
            continue
        text = _clean(s["text"], _lang(s))
        if not (s.get("section_title") or "").strip():
            continue                            # liste sans titre de section : question sans contexte (« partie «  » »)
        for item, label in _pairs(text):
            if _valid_pair(item, label):
                groups.setdefault(str(s.get("section_id") or s.get("page")), []).append((s, item, label))
    out = []
    for pairs in groups.values():
        cat = [(s, i, l) for s, i, l in pairs if len(_label_parts(l)) == 1]
        ex = [(s, i, l) for s, i, l in pairs if len(_label_parts(l)) >= 2]
        # élément -> catégorie : il faut au moins 2 catégories différentes dans la liste
        labels = {norm(l): l for _, _, l in cat}
        # au moins 3 catégories différentes : sinon 2 distracteurs sur 3 viendraient d'ailleurs
        if len(cat) >= MIN_LIST and len(labels) >= 3:
            for s, item, label in cat:
                lang = _lang(s)
                dis = [l for k, l in labels.items() if k != norm(label)]
                excl = set(labels) | {norm(i) for _, i, _ in cat}
                dis += _fill(vocab, label, s["text"], excl, 3 - len(dis), lower=label[:1].islower())
                if len(dis) < 3:
                    continue
                sec = _section_label(s) or s.get("concept") or ""
                out.append(_assemble(s, "association_category", T[lang]["assoc_cat"].format(sec=sec, item=item),
                                     label, dis[:3], lang, target=item))
        # exemples -> terme
        items = {norm(i): i for _, i, _ in ex}
        if len(ex) >= MIN_LIST and len(items) == len(ex):
            for s, item, label in ex:
                lang = _lang(s)
                dis = [i for k, i in items.items() if k != norm(item)]
                excl = set(items) | {norm(p) for _, _, l in ex for p in _label_parts(l)}
                # uniquement des expressions du cours de même nom tête ; sinon pas de question
                # (un terme d'une autre partie du cours serait éliminé sans réfléchir)
                dis += _head_fill(item, texts, excl, 3 - len(dis))
                if len(dis) < 3:
                    continue
                sec = _section_label(s) or s.get("concept") or ""
                out.append(_assemble(s, "association_examples",
                                     T[lang]["assoc_ex"].format(sec=sec, ex=", ".join(_label_parts(label))),
                                     item, dis[:3], lang, target=item))
    return out


# ── Listes d'avantages / d'inconvénients sous un sous-titre (« ML advantages », « ML drawback ») ──
_POL_WORDS = re.compile(r"(?i)\b(?:advantages?|drawbacks?|disadvantages?|limitations?|limits?|benefits?|pros|cons|"
                        r"avantages?|inconv[ée]nients?|limites?|atouts?|of|the|de|des|du|les)\b")
_TRAIL_CONNECTOR = re.compile(r"(?i)\s+(?:while|whereas|and|or|but|mais|et|ou|alors que|tandis que)\s*$")


def inline_polarity_items(sentences: list[dict]) -> list[tuple[dict, str, str]]:
    """(phrase, polarité, sujet) pour les éléments listés sous un sous-titre court d'avantages ou
    d'inconvénients, dans la même section et sur la même page."""
    out, cur = [], None
    for s in sentences:
        t = _clean(s.get("text") or "", _lang(s)).strip()
        n = len(t.split())
        key = (s.get("section_id"), s.get("page"))
        if n <= 4 and not t.endswith("."):
            pol = ("DISADVANTAGE" if CUES["cue_disadvantage"].search(t) else
                   "ADVANTAGE" if CUES["cue_advantage"].search(t) else None)
            if pol:
                cur = (pol, re.sub(r"\s+", " ", _POL_WORDS.sub(" ", t)).strip(" :-–"), key)
                continue
        if not cur or key != cur[2] or "title" in (s.get("block_type") or ""):
            cur = None
            continue
        if 3 <= n <= 30 and not _GARBLED.search(t):
            out.append((s, cur[0], cur[1]))
    return out


# ── Orchestration ────────────────────────────────────────────────────────────
def polarity(s: dict) -> str | None:
    """ADVANTAGE / DISADVANTAGE d'une phrase importante, par indices (phrase OU titre de section).
    Utilisé pour constituer le réservoir de distracteurs des questions d'évaluation : une
    qualité listée sous « Docker - Avantages » (« Léger : … ») est un avantage même si son
    type principal est DEFINITION."""
    if s.get("knowledge_subtype") in ("ADVANTAGE", "DISADVANTAGE"):
        return s["knowledge_subtype"]
    t, sec = s.get("text", ""), s.get("section_title", "") or ""
    if CUES["cue_disadvantage"].search(t) or SECTION_CUES["sec_disadvantage"].search(sec):
        return "DISADVANTAGE"
    if CUES["cue_advantage"].search(t) or SECTION_CUES["sec_advantage"].search(sec):
        return "ADVANTAGE"
    return None


def _topic(s: dict) -> str:
    """Sujet d'une phrase d'après son titre de section (« Docker - Avantages » -> « docker »)."""
    return norm(_title_concept(s.get("section_title") or ""))


def _eval_text(s: dict) -> str:
    """Énoncé d'avantage / d'inconvénient sans étiquette (« Léger : Les conteneurs … » -> « Les conteneurs … »),
    identique qu'il soit la bonne réponse ou un distracteur (sinon l'étiquette trahit la réponse)."""
    txt = _clean(s["text"], _lang(s))
    d = split_definition(txt)
    if d and len(d[0].split()) <= 3:
        txt = d[1][:1].upper() + d[1][1:]
    return _TRAIL_CONNECTOR.sub("", txt.rstrip(" ,;:")).rstrip(" ,;:")


def evaluation_pool(sentences: list[dict], extra: list[tuple[dict, str, str]] = ()) -> dict[str, list[dict]]:
    pool: dict[str, list[dict]] = {"ADVANTAGE": [], "DISADVANTAGE": []}
    for s, pol, topic in extra:
        pool[pol].append({"text": _eval_text(s),
                          "topics": {t for t in (_topic(s), norm(topic)) if t}})
    for s in sentences:
        if s.get("importance") == "IMPORTANT" or s.get("quiz_candidate"):
            pol = polarity(s)
            if pol:
                txt = _eval_text(s)            # « Léger : Les conteneurs … » -> « Les conteneurs … »
                if any(norm(x["text"]) == norm(txt.rstrip(" ,;:")) for x in pool[pol]):
                    continue
                pool[pol].append({"text": txt.rstrip(" ,;:"),
                                  "topics": {t for t in (_topic(s), norm(s.get("concept") or "")) if t}})
    return pool


def _safe(make):
    """Une phrase mal formée ne doit jamais faire échouer tout le quiz : elle est ignorée."""
    try:
        return make()
    except Exception:  # noqa: BLE001
        return None


SECONDARY_MIN_SCORE = 0.10      # probabilité d'importance minimale d'une phrase secondaire
SECONDARY_MAX_SHARE = 0.25      # au plus 25 % des phrases du cours comme candidates secondaires
SECONDARY_MAX_WORDS = 25        # au-delà, les lignes sont souvent des blocs d'OCR mélangés


def secondary_candidates(sentences: list[dict]) -> list[dict]:
    """Phrases non retenues par le modèle mais les mieux notées, pour couvrir tout le cours."""
    cands = []
    for s in sentences:
        t = (s.get("text") or "").strip()
        if (s.get("importance") == "IMPORTANT" or s.get("quiz_candidate") or s.get("importance_rule") == "meta_section"
                or "title" in (s.get("block_type") or "") or t.endswith("?") or len(t.split()) < 6
                or len(t.split()) > SECONDARY_MAX_WORDS or _GARBLED.search(t)
                or (s.get("importance_score") or 0) < SECONDARY_MIN_SCORE):
            continue
        cands.append(s)
    cands.sort(key=lambda s: -(s.get("importance_score") or 0))
    return cands[: max(10, int(SECONDARY_MAX_SHARE * len(sentences)))]


def structure_lines(blocks: list[dict], course_id: str, language: str) -> list[dict]:
    """Lignes du cours telles que l'OCR les a structurées (un élément de liste = une ligne), y compris
    les lignes courtes que le jeu de données écarte (< 4 mots : « Hate-speech (emotion) »,
    « ML advantages »). Utilisées UNIQUEMENT par les questions structurelles (listes) ; les
    sections méta (organisation du cours, objectifs) sont exclues comme dans `predictor`."""
    from app.ml.predictor import _META_SECTION, _META_SENTENCE
    lines, sec_title, sec_id = [], "", 0
    for i, b in enumerate(blocks or []):
        btype = str(b.get("type") or "")
        text = re.sub(r"\s+", " ", str(b.get("content") or b.get("title") or "")).strip()
        if not text:
            continue
        if "title" in btype:
            sec_title, sec_id = text, sec_id + 1
        if _META_SECTION.search(sec_title) or _META_SENTENCE.match(text):
            continue
        lines.append({"sentence_id": f"{course_id}::blk{i:04d}", "course_id": course_id, "text": text,
                      "section_id": f"blk{sec_id}", "section_title": sec_title, "page": b.get("page"),
                      "block_type": btype, "language": language, "importance": "NON_IMPORTANT",
                      "concept": _title_concept(sec_title) if sec_title else None})
    return lines


def generate_questions(classified: dict, blocks: list[dict] | None = None) -> list[dict]:
    """Une question (au plus) par phrase candidate, gabarit selon le type, avec replis.
    `blocks` (structured_content de l'analyse OCR), si fourni, sert aux questions sur les listes."""
    from app.ml.difficulty import prior_difficulty
    sentences = classified.get("sentences", [])
    vocab = CourseVocabulary(sentences)
    lines = structure_lines(blocks, classified.get("course_id") or "course",
                            (sentences[0].get("language") if sentences else "") or "") if blocks else sentences
    listed = inline_polarity_items(lines)
    pool = evaluation_pool(sentences, listed)
    out = []
    for s in sentences:
        if s.get("importance") != "IMPORTANT" and not s.get("quiz_candidate"):
            continue
        kt, sub = s.get("knowledge_type"), s.get("knowledge_subtype")
        if kt == "DEFINITION":
            # alternance terme -> définition / définition -> terme (variété sur les cours « glossaire »)
            n_def = sum(1 for q in out if q["template"].startswith("definition"))
            first, second = (q_meaning, q_definition) if n_def % 2 else (q_definition, q_meaning)
            chain = [lambda s=s, f=first: f(s, vocab), lambda s=s, f=second: f(s, vocab),
                     lambda s=s: q_cloze(s, vocab), lambda s=s: q_statement(s, vocab)]
        elif kt == "EVALUATION" and sub in ("ADVANTAGE", "DISADVANTAGE"):
            chain = [lambda s=s, sub=sub: q_evaluation(s, pool, sub), lambda s=s: q_statement(s, vocab),
                     lambda s=s: q_cloze(s, vocab)]
        else:
            # alternance : une phrase sur deux commence par l'affirmation exacte (variété)
            first = q_statement if len(out) % 2 else q_cloze
            second = q_cloze if first is q_statement else q_statement
            chain = [lambda s=s, f=first: f(s, vocab), lambda s=s, f=second: f(s, vocab),
                     lambda s=s: q_definition(s, vocab)]
        for make in chain:
            q = _safe(make)
            if q:
                q["priority"] = "primary"
                out.append(q)
                break
    for s in secondary_candidates(sentences):
        s2 = dict(s)
        if not s2.get("difficulty"):
            s2["knowledge_type"] = s2.get("knowledge_type") or "FACT"
            s2["difficulty"] = prior_difficulty(s2, s2["knowledge_type"])[0]
        # pas de question de définition sur une phrase secondaire : une ligne « Nom : description » que le
        # modèle n'a pas jugée importante est le plus souvent une anecdote (« Berenson: Art lover robot… »)
        for make in (lambda: q_statement(s2, vocab), lambda: q_cloze(s2, vocab, strong_only=True)):
            q = _safe(make)
            if q:
                q["priority"] = "secondary"
                out.append(q)
                break
    # questions « structurelles » : listes du cours (associations, avantages / inconvénients listés)
    structural = [lambda: association_questions(lines, vocab)]
    for s, pol, topic in listed:
        s2 = dict(s, knowledge_type="EVALUATION", knowledge_subtype=pol, concept=topic or s.get("concept"))
        s2["difficulty"] = s.get("difficulty") or prior_difficulty(s2, "EVALUATION")[0]
        structural.append(lambda s2=s2, pol=pol: [q_evaluation(s2, pool, pol)])
    for make in structural:
        for q in _safe(make) or []:
            if not q:
                continue
            if not q.get("difficulty"):
                src = next((x for x in lines if x["sentence_id"] == q["sentence_id"]), {})
                q["knowledge_type"] = q.get("knowledge_type") or "FACT"
                q["difficulty"] = prior_difficulty(dict(src, knowledge_type=q["knowledge_type"]),
                                                   q["knowledge_type"])[0]
            q["priority"] = "secondary"
            out.append(q)
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description="Génère les questions d'un cours classé (Phases 8-9).")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--classified", help="data/processed/<id>_classified.json")
    g.add_argument("--latest", action="store_true", help="classe puis génère pour la dernière analyse")
    ap.add_argument("--results-dir", default="storage/results")
    ap.add_argument("--out", default="data/processed")
    args = ap.parse_args()
    from app.quiz.validator import validate_quiz, write_quiz_outputs
    if args.latest:
        from app.ml.predictor import CoursePredictor
        files = list(Path(args.results_dir).glob("*.json"))
        if not files:
            raise SystemExit(f"Aucune analyse dans {args.results_dir}")
        path = max(files, key=lambda f: f.stat().st_mtime)
        analysis = json.loads(path.read_text(encoding="utf-8"))
        classified = CoursePredictor.load().classify(analysis)
        blocks = analysis.get("structured_content")
    else:
        classified = json.loads(Path(args.classified).read_text(encoding="utf-8"))
        blocks = None
    questions = generate_questions(classified, blocks)
    valid, report = validate_quiz(questions)
    paths = write_quiz_outputs(classified, valid, report, Path(args.out))
    n_imp = classified["summary"]["n_important"]
    print(f"[quiz] {classified.get('source_file')} : {n_imp} phrases IMPORTANT -> {len(questions)} questions "
          f"générées -> {len(valid)} validées")
    print(f"[quiz] gabarits : {report['by_template']}")
    print(f"[quiz] rejets : {report['rejections'] or 'aucun'}")
    for q in valid[:6]:
        print(f"\n  [{q['template']}, {q['difficulty']}, p.{q['page']}] {q['question']}")
        for i, o in enumerate(q["options"]):
            print(f"     {'✔' if i == q['answer_index'] else ' '} {chr(65 + i)}. {o}")
    for p in paths:
        print(f"[quiz] -> {p}")


if __name__ == "__main__":
    main()
