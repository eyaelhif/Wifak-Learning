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
| idem (Quiz 1)          | « Vrai ou faux ? « … » »                  | Vrai / Faux       | (phrase montrée vraie, ou fausse avec un terme DÉFINI échangé) |
| liste numérotée d'étapes (Quiz 1) | « Remettez dans l'ordre : (A) … (B) … » | « B → C → A » | ordres voisins (2 étapes échangées, inversé, décalé) |

Phrases candidates : d'abord les phrases IMPORTANT (Phase 7) et les mieux classées de chaque cours
(`quiz_candidate`, top 10 % par score d'importance, voir `predictor.py`) ; puis, pour couvrir tout le
cours, des phrases « secondaires » : non retenues par le modèle d'importance mais avec le
meilleur score, hors titres, questions, sections méta et phrases trop courtes. Elles sont
marquées `priority = secondary` et ne passent qu'après les phrases IMPORTANT au moment du choix.
Ajout après le premier test dans l'application : le modèle d'importance, strict, ne gardait
que 11 phrases sur 118 dans « LectureSentimentAnalysis_Intro », presque toutes sur une page.

Formulation des énoncés, choix des réponses et contrôles anti-bruit : `app/quiz/quality.py`
(formulations variées sans « D'après le cours », contexte seulement s'il aide, une langue par quiz,
réponses génériques ou déformées par l'OCR écartées, « Lequel n'est PAS un avantage ? »).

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
from collections import Counter
from pathlib import Path

try:
    from app.nlp.feature_extraction import CUES, SECTION_CUES
    from app.nlp.concept_extraction import _title_concept
    from app.nlp.preprocessing import STOPWORDS, preprocess
    from app.quiz.distractor_generator import (_BAD_TERM, CourseVocabulary, norm, numeric_distractors,
                                               split_definition, term_kind, _ACRONYM, _NUM_UNIT)
    from app.quiz import quality as qa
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
           "of": " de {c}", "expl": "D'après le cours (p. {p}, « {sec} ») : « {t} »",
           "tf": "Vrai ou faux ?\n« {s} »", "tf_sec": "Vrai ou faux (partie « {sec} » du cours) ?\n« {s} »",
           "true": "Vrai", "false": "Faux", "tf_proof": " — et le cours dit aussi : « {t} »",
           "order": "Remettez dans l'ordre les étapes de « {sec} » : {items}",
           "order_nosec": "Remettez ces étapes dans l'ordre du cours : {items}",
           "order_expl": "D'après le cours (p. {p}, « {sec} ») : {t}"},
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
           "of": " of {c}", "expl": "From the course (p. {p}, “{sec}”): “{t}”",
           "tf": "True or false?\n“{s}”", "tf_sec": "True or false (course part “{sec}”)?\n“{s}”",
           "true": "True", "false": "False", "tf_proof": " — and the course also says: “{t}”",
           "order": "Put the steps of “{sec}” in the right order: {items}",
           "order_nosec": "Put these steps in the order given in the course: {items}",
           "order_expl": "From the course (p. {p}, “{sec}”): {t}"},
}


def _lang(s: dict) -> str:
    return "fr" if (s.get("language") or "").startswith("fr") else "en"


def _clean(text: str, lang: str) -> str:
    return preprocess(text, lang).clean


def _weak(answer: str, vocab: CourseVocabulary, allow_topic: bool = True) -> bool:
    """Réponse qui n'est pas une notion à retenir (quality.weak_answer) : « Erreur », « Principe n 4 »…"""
    return qa.weak_answer(answer, getattr(vocab, "course_words", None), getattr(vocab, "n_sentences", 0),
                          allow_topic=allow_topic) is not None


def _noisy(text: str, vocab: CourseVocabulary) -> bool:
    """Texte qu'on ne peut pas montrer dans un énoncé : mise en forme, date, mots déformés par l'OCR…"""
    return qa.noise_reason(text, getattr(vocab, "course_words", None)) is not None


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
    if _weak_term(term, _clean(s["text"], lang), vocab) or _weak(term, vocab):
        return None
    desc = _mask(definition, term).rstrip(" ,;:")
    if re.match(r"(?i)^(?:est|sont|désigne|consiste|signifie|is|are|means|refers)\b", desc):
        desc = "… " + desc                     # « … est une méthode légère … »
    if len(desc.split()) < 3 or desc.count("…") > 1 or ("…" in desc and not desc.startswith("… ")):
        return None                             # « permet de configurer l’…. », « garantie d’une … maximale »
    desc = re.sub(r"\s+([.,;:])", r"\1", desc).strip().strip("\"“”«»").strip()
    if len(desc.split()) > qa.MAX_QUOTE_WORDS or _noisy(desc, vocab) or qa.bad_description(desc):
        return None                             # description trop longue ou bruitée (« 7 milliards de dollars Erreur : … »)
    def ok(t: str) -> bool:                    # pas un exemple (« window ») comme distracteur
        src = vocab.defined_src.get(norm(t)) or {}
        return not _weak_term(t, _clean(src.get("text", ""), _lang(src)) if src else t, vocab)
    singular = lang == "fr" and re.match(r"(?i)^…\s+est\b", desc) and not _plural_fr(term)
    def ok(t: str, _ok=ok) -> bool:            # « … est une instance de UP » : pas « Méthodes agiles » (pluriel)
        return _ok(t) and not (singular and _plural_fr(t))
    others = [t for t in vocab.defined_terms() if norm(t) != norm(term) and ok(t)]
    # d'abord les autres termes DÉFINIS (même nature), les plus proches du contexte
    ranked = [t for t in vocab.similar_terms(term, s["text"], k=12, same_kind=False) if ok(t)]
    dis = [t for t in ranked if t in others and not _weak(t, vocab)][:3]
    if len(dis) < 3:
        dis += [t for t in ranked if t not in dis and not _weak(t, vocab)][: 3 - len(dis)]
    if len(dis) < 3:
        return None
    key = "def_blank" if desc.startswith("… ") else "def"
    return _assemble(s, "definition_term", qa.pick(lang, key, s["sentence_id"]).format(d=desc), term, dis, lang)


_SINGULAR_S = {"processus", "corpus", "virus", "accès", "acces", "cas", "temps", "succès", "succes", "progrès", "bus",
               "os", "fois", "index", "prix", "choix", "flux"}


def _plural_fr(term: str) -> bool:
    """Groupe nominal français nettement au PLURIEL : nom ET mot suivant au pluriel (« Méthodes agiles »,
    « Tests unitaires »). Un seul mot en -s (« Jenkins », « Kubernetes ») ou un sigle : pas tranché."""
    w = [x.lower() for x in re.findall(r"[A-Za-zÀ-ÿ]+", term)]
    if len(w) < 2 or _ACRONYM.fullmatch(term.strip()):
        return False
    return all(len(x) > 3 and x[-1] in "sx" and x not in _SINGULAR_S for x in w[:2])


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
    if _weak_term(term, _clean(s["text"], lang), vocab) or _weak(term, vocab):
        return None                             # « Que désigne « Erreur » ? », « … « Ten tasks » ? »
    defs = _definitions(vocab)
    answer = defs.get(norm(term))
    if not answer or qa.bad_description(answer):
        return None                             # « Stockage des données » -> « HDFS (…) » : sens inversé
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
        if any(w[:5] in stems for w in norm(x).split()) or qa.bad_description(x):
            continue
        if x not in dis and norm(x) != norm(answer):
            dis.append(x)
    dis = dis[:3]
    if len(dis) < 3:
        return None
    # options = des définitions : courtes et de même forme, sinon la question est posée dans l'autre sens
    if not qa.options_ok([answer, *dis]) or any(_noisy(x, vocab) for x in [answer, *dis]):
        return None
    stem = qa.pick(lang, qa.meaning_key(answer), s["sentence_id"]).format(t=term)
    return _assemble(s, "definition_meaning", stem, answer, dis, lang)


def q_evaluation(s: dict, pool: dict, polarity: str, vocab: CourseVocabulary | None = None) -> dict | None:
    lang = _lang(s)
    opposite = "ADVANTAGE" if polarity == "DISADVANTAGE" else "DISADVANTAGE"
    answer = _eval_text(s)
    if _truncated(answer) or _GARBLED.search(answer):
        return None
    # distracteurs : énoncés de polarité opposée SUR LE MÊME SUJET (sinon la réponse se devine
    # au sujet : « inconvénient des VMs » avec trois avantages des conteneurs). Pas assez -> repli.
    if any(norm(x["text"]) == norm(answer) for x in pool.get(opposite, [])):
        return None                             # la réponse est aussi rangée dans l'autre polarité : conflit
    topics = {t for t in (_topic(s), norm(s.get("concept") or "")) if t}
    cand = [x for x in pool.get(opposite, [])
            if norm(x["text"]) != norm(answer) and (x["topics"] & topics)
            and not _truncated(x["text"]) and not _GARBLED.search(x["text"])]
    # d'abord la liste opposée de la MÊME partie (« Cascade : avantages / inconvénients ») : un sujet trop
    # large (« modèle de cycle ») mêlerait les listes du modèle en V, en spirale…
    cand.sort(key=lambda x: (x["src"] or {}).get("section_id") != s.get("section_id"))
    dis = [x["text"] for x in cand][:3]
    if len(dis) < 3:
        return None
    if not qa.options_ok([answer, *dis]) or any(_noisy(x, vocab or _NoVocab()) for x in [answer, *dis]):
        return None
    key = "dis" if polarity == "DISADVANTAGE" else "adv"
    stem = qa.pick(lang, key, s["sentence_id"]).format(c=_concept_of(s, lang))
    return _assemble(s, f"evaluation_{polarity.lower()}", stem, answer, dis, lang)


class _NoVocab:
    course_words = None
    n_sentences = 0




def _concept_of(s: dict, lang: str) -> str:
    """« de Docker » si le concept est un vrai nom de sujet ; rien s'il est tronqué ou générique
    (« de Modèle de cycle », « de VMs dans le »)."""
    c = re.sub(r"\s+", " ", (s.get("concept") or "")).strip(" :-–")
    if not c or len(c.split()) > 4 or _TRUNC_END.search(c) or qa.weak_answer(c) is not None:
        return ""
    return qa.STEMS["fr" if lang == "fr" else "en"]["of"].format(c=c)


# puces « o » ou « I » d'OCR au milieu d'une ligne (« target I The model »), symboles en série,
# formules (« xshirt −xclothing xchair −xfurniture »)
_GARBLED = re.compile(r"(?:^|\s)o\s+[A-Z]|(?<=\w)\s+I\s+[A-Z][a-z]|\s{2,}|[^\w\s]{4,}|−.*−")
# une ligne coupée par la mise en page se termine par un mot-outil (« qui gère les », « sur différentes »)
_TRUNC_END = re.compile(r"(?i)\b(?:le|la|les|l|un|une|des|de|du|d|au|aux|à|et|ou|en|sur|sous|dans|par|pour|avec|"
                        r"qui|que|dont|son|sa|ses|leur|leurs|ce|cette|ces|différentes?|plusieurs|permettant|"
                        r"est|sont|être|the|a|an|of|to|in|on|for|with|by|and|or|which|that|its|their|from|as|at|"
                        r"is|are|be|was|were|depuis|vers|entre|selon|than|into)\s*$")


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
        if (re.match(r"\s*(?:à|a|to|et|and|ou|or)\s+\d", text[m.end():], re.I)
                or re.search(r"\d\s*\w{0,8}\s+(?:à|to|et|and|ou|or)\s*$", text[:m.start()], re.I)):
            continue                            # Quiz 1 : « de 2 semaines à 2 mois », « de 3 à 4 semaines » : borne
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
    text = qa.strip_label(_clean(s["text"], lang))
    if not text or qa.repeated(text) or qa.depends_on_slide(text):
        return None                             # ligne d'exemple (« Data : … ») ou lignes fusionnées
    if len(text.split()) < 6 or _GARBLED.search(text) or _truncated(text) or _fragment(text):
        return None
    tgt = _cloze_target(text, vocab, strong_only=strong_only)
    if not tgt:
        return None
    answer, kind = tgt
    if len(text.split()) > qa.MAX_QUOTE_WORDS or _noisy(text, vocab):
        return None                             # phrase trop longue ou bruitée (OCR, mise en forme)
    if kind == "term":
        if not _term_position_ok(text, answer, allow_head=not strong_only) or _weak_term(answer, text, vocab):
            return None
        if _weak(answer, vocab, allow_topic=False):
            return None                         # « machine », « outils », « SQL » dans le cours SQL : trou sans intérêt
        m = re.search(rf"(?<!\w){re.escape(answer)}(?!\w)", text)
        if m and (text[m.end():m.end() + 1] in "-/_" or text[max(m.start() - 1, 0):m.start()] in "-/_"):
            return None                         # « JAX-RS » : le trou couperait un nom composé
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
        before = blanked.split(BLANK, 1)[0]
        dis = [d for d in vocab.similar_terms(answer, text, k=12)
               if _fits_article(before, d, vocab, lang) and not _weak(d, vocab)][:3]   # pas « outils », « Erreur »
    if len(dis) < 3:
        return None                             # pas trois mauvaises réponses correctes : pas de question
    sec = qa.short_section(_section_label(s))
    if s.get("knowledge_type") == "PROCESS":
        qtext = qa.pick(lang, "cloze_proc", s["sentence_id"]).format(s=blanked)
    elif sec and qa.needs_context(blanked):
        # contexte seulement pour une phrase courte, qui se comprend mal seule
        qtext = qa.pick(lang, "cloze_sec", s["sentence_id"]).format(s=blanked, sec=sec)
    else:
        qtext = qa.pick(lang, "cloze", s["sentence_id"]).format(s=blanked)
    return _assemble(s, f"cloze_{kind}", qtext, answer, dis, lang)


_VOWEL = re.compile(r"^[aeiouyàâäéèêëîïôöùûüœh]", re.I)


def _attested(vocab: CourseVocabulary, article: str, term: str) -> int:
    pat = re.compile(rf"(?i)(?<!\w){article}\s+{re.escape(term)}(?!\w)")
    return sum(len(pat.findall(t)) for t in vocab.texts)


def _fits_article(before: str, candidate: str, vocab: CourseVocabulary, lang: str = "fr") -> bool:
    """Une mauvaise réponse doit entrer dans le trou SANS faute de grammaire, sinon elle se repère :
    « l'_____ » demande une voyelle, « le / la _____ » une consonne ; le genre (le / la, un / une) est
    vérifié d'après les emplois du terme dans le cours ; « an / a _____ » en anglais. Sans indice, accepté."""
    arts = r"(?:l|d|qu)['’]|le|la|un|une|du|au" if lang == "fr" else r"an|a"      # « a » : verbe en français
    m = re.search(rf"(?i)(?:^|[\s(«“\"'’])({arts})\s*$", before)
    if not m:
        return True
    art = m.group(1).lower().replace("’", "'")
    if _ACRONYM.fullmatch(candidate):
        # sigle : on ne tranche que sur les lettres dont le son est sûr. « l'_____ » + « SQL » (« esse ») : oui,
        # + « BPMN » (« bé ») : non ; « le _____ » + « UML » (« u ») : non. F, H, L, M, N, R, S, X, Y : sigle
        # lu lettre par lettre (« l'HTML ») ou comme un mot (« le RUP ») selon l'usage : accepté.
        if lang != "fr":
            return True
        first = candidate[:1].upper()
        if art in ("l'", "d'", "qu'"):
            return first not in "BCDGJKPQTVWZ"
        if art in ("le", "la", "du", "au"):
            return first not in "AEIOU"
        return True
    vowel = bool(_VOWEL.match(candidate))
    if art in ("l'", "d'", "qu'"):
        return vowel
    if art in ("du", "au"):                     # contraction de « le » : nom masculin, sans élision
        if re.match(r"(?i)^[aeiouyàâäéèêëîïôöùûüœ]", candidate):
            return False                        # « du entrepôt » : il faudrait « de l'entrepôt » (« du Hadoop » : oui)
        return not (_attested(vocab, "la", candidate) and not _attested(vocab, "le", candidate))
    if art in ("le", "la"):
        if vowel:
            return False
        other = "la" if art == "le" else "le"
        return not (_attested(vocab, other, candidate) and not _attested(vocab, art, candidate))
    if art in ("un", "une"):
        other = "une" if art == "un" else "un"
        return not (_attested(vocab, other, candidate) and not _attested(vocab, art, candidate))
    if art == "an":
        return vowel
    if art == "a":
        return not vowel or candidate[:1].lower() in "hu"
    return True


def _section_label(s: dict) -> str:
    """Titre de section affichable (vide s'il est générique ou identique à la phrase)."""
    sec = re.sub(r"\s+", " ", (s.get("section_title") or "")).strip(" :-–")
    if not sec or SECTION_CUES["sec_generic"].fullmatch(sec) or norm(sec) == norm(s.get("text", "")):
        return ""
    return sec[:70]


# ── Affirmations fausses DÉMONTRÉES (affirmation exacte, vrai / faux) ─────────────
# Remplacer un terme par un autre ne rend pas une phrase fausse (« Un projet utilisant Nouveau est
# composé de sprints », « architecture GET (Representational State Transfer) » au rejeu des 31 cours).
# Une variante fausse n'est donc produite que si le COURS la contredit explicitement :
#   - « definition » : la phrase définit T (« T : D », « T est un D ») et l'autre terme T' a sa PROPRE
#     définition D' dans le cours, différente de D et sans lien avec T (sinon « T' est D » pourrait être vrai) ;
#   - « number » : la phrase donne une valeur chiffrée AVEC unité, sans « environ / au moins / jusqu'à » :
#     toute autre valeur est contredite par le cours.
# La preuve (phrase du cours qui contredit) accompagne la question (`falsity_evidence`) ; sans preuve,
# pas de question (contrôle E18 du validateur).
_APPROX_BEFORE = re.compile(r"(?i)(?:environ|près de|presque|plus de|moins de|au moins|au plus|jusqu['’]à|"
                            r"jusqu'a|about|around|approximately|nearly|almost|over|under|more than|less than|"
                            r"at least|at most|up to|~|≈|>|<|≥|≤)\s*$")
# « environ toutes les 5 minutes » : l'approximation peut précéder le nombre de quelques mots
_APPROX_NEAR = re.compile(r"(?i)\b(?:environ|approximativement|presque|about|around|approximately|nearly|roughly)\b")
DEF_OVERLAP_MAX = 0.4           # au-delà, les deux définitions se recouvrent : la variante pourrait être vraie


def _overlap(a: str, b: str) -> float:
    ta = {w for w in norm(a).split() if len(w) > 2 and w not in STOPWORDS}
    tb = {w for w in norm(b).split() if len(w) > 2 and w not in STOPWORDS}
    return len(ta & tb) / max(1, min(len(ta), len(tb)))


def _definition_contradictions(text: str, vocab: CourseVocabulary, k: int) -> tuple[str, list] | None:
    d = split_definition(text)
    if not d or not re.match(r"^[^:]{2,40}:\s", text):
        return None                             # glossaire « T : D » seulement (« X are Y » : souvent une ligne de tableau)
    term, definition = d
    key = norm(term)
    if key not in vocab.defined or _weak(term, vocab, allow_topic=False) or _weak_term(term, text, vocab):
        return None
    head = re.search(rf"(?<!\w){re.escape(term)}(?!\w)", text)
    if not head or head.start() != 0:
        return None                             # terme en tête, sans article (« La Stockage des données : … »)
    if _ACRONYM.fullmatch(term) and _initials_of(term, definition):
        return None                             # « BERT : Bi-directional Encoder Representations… » : se devine
    own = vocab.defined_src.get(key) or {}
    out = []
    for alt in vocab.similar_terms(term, text, k=25, same_kind=False):
        ka = norm(alt)
        other = vocab.defined.get(ka)
        if not other or ka == key or _weak(alt, vocab, allow_topic=False) or _BAD_TERM.match(alt):
            continue
        src = vocab.defined_src.get(ka) or {}
        # FRÈRES seulement : définis dans la MÊME partie du cours (« Lexique Docker », « Avantages ») et de
        # même nature (une qualité « Léger » n'est pas un logiciel). Deux éléments d'une même liste ont
        # des définitions qui s'excluent : c'est ce qui rend la variante démontrablement fausse.
        if src.get("section_id") != own.get("section_id") or bool(polarity(src)) != bool(polarity(own)):
            continue
        if f" {ka} " in f" {norm(own.get('section_title') or '')} ":
            continue                            # notion PARENTE (« conteneurisation » sous « … : la conteneurisation ») :
                                                # ce qui est vrai d'un élément l'est souvent de son parent
        alt_text = _clean(src.get("text", ""), _lang(src)) if src else ""
        if not alt_text or _weak_term(alt, alt_text, vocab) or not _statement_text(dict(src), vocab):
            continue                            # la preuve elle-même doit être une phrase propre du cours
        if _overlap(other, definition) >= DEF_OVERLAP_MAX:
            continue
        if f" {ka} " in f" {norm(definition)} " or f" {key} " in f" {norm(other)} ":
            continue                            # l'une des notions sert à définir l'autre : lien, pas contradiction
        false = alt + text[head.end():]
        out.append((false, {"kind": "definition", "swapped": [term, alt],
                            "contradicted_by": src.get("text") or f"{alt} : {other}",
                            "sentence_id": src.get("sentence_id"), "page": src.get("page")}))
        if len(out) == k:
            break
    return (term, out) if out else None


def _initials_of(acronym: str, text: str) -> bool:
    """Les lettres du sigle sont les initiales, dans l'ordre, des mots en majuscule du texte."""
    letters = acronym.rstrip("s").upper()
    caps = "".join(w[0] for w in re.findall(r"[A-ZÀ-Ý][\w-]*", text))
    it = iter(caps.upper())
    return len(letters) >= 2 and all(ch in it for ch in letters)


def _number_contradictions(text: str, vocab: CourseVocabulary, k: int) -> tuple[str, list] | None:
    if len(re.findall(r"\d+(?:[.,]\d+)*", text)) != 1:
        return None                             # une seule valeur : sinon des statistiques mêlées (« 884,647 tokens… »)
    tgt = _cloze_target(text, vocab, allow_numbers=True)
    if not tgt or tgt[1] != "number":
        return None
    value = tgt[0]
    if re.search(r"\d[,.]\d{3}(?!\d)", value):
        return None                             # « 10,250 hours » : séparateur de milliers ou décimale ? ambigu
    m = re.search(rf"(?<![\w.]){re.escape(value)}(?![\w.])", text)
    if not m or _APPROX_BEFORE.search(text[:m.start()]) or _APPROX_NEAR.search(text[max(0, m.start() - 30):m.start()]):
        return None
    out = []
    for alt in numeric_distractors(value, k=k):
        out.append((text[:m.start()] + alt + text[m.end():],
                    {"kind": "number", "swapped": [value, alt], "contradicted_by": text}))
    return (value, out) if out else None


def _statement_text(s: dict, vocab: CourseVocabulary) -> str | None:
    """Phrase du cours utilisable telle quelle comme affirmation (vraie)."""
    lang = _lang(s)
    text = _clean(s["text"], lang).rstrip(" ,;:")
    n = len(text.split())
    if n < 6 or n > 25:
        return None                             # au-delà : souvent plusieurs lignes de diapositive fusionnées
    if _GARBLED.search(text) or _truncated(text) or _fragment(text) or re.search(r"[‘“\"]", text) \
            or _noisy(text, vocab) or _DOC_REFERENCE.search(text) or not text[:1].isalnum() \
            or qa._CITATION.search(text):
        return None                             # citation, référence, puce « > » : pas une affirmation à juger
    if qa.bad_statement(text) and not split_definition(text):
        return None                             # une définition « X : … » reste une affirmation vérifiable
    if _ACRONYM.search(text) and any(_expands(a, text) for a in _ACRONYM.findall(text)):
        return None                             # « REST (Representational State Transfer) » : la réponse se lit
    return text


def _falsifications(s: dict, vocab: CourseVocabulary, k: int):
    text = _statement_text(s, vocab)
    if not text:
        return None
    found = _definition_contradictions(text, vocab, k) or _number_contradictions(text, vocab, k)
    return (text, *found) if found else None


def q_statement(s: dict, vocab: CourseVocabulary) -> dict | None:
    """« Laquelle de ces affirmations est exacte ? » : la phrase du cours + 3 variantes que le cours
    CONTREDIT (voir plus haut). Pas trois contradictions démontrées -> pas de question."""
    found = _falsifications(s, vocab, 3)
    if not found or len(found[2]) < 3:
        return None
    text, target, variants = found
    lang = _lang(s)
    sec = qa.short_section(_section_label(s))
    q = (qa.pick(lang, "stmt_sec", s["sentence_id"]).format(sec=sec) if sec and qa.needs_context(text)
         else qa.pick(lang, "stmt", s["sentence_id"]))
    out = _assemble(s, "statement_true", q, text, [v for v, _e in variants], lang)
    out["swapped_term"] = target
    out["falsity_evidence"] = [e for _v, e in variants]
    return out


# Phrase qui parle du document lui-même, pas de la matière : rien à apprendre en vrai / faux.
_DOC_REFERENCE = re.compile(r"(?i)\b(?:figures?|fig\.|appendix|appendices|annexes?|tableau \d|table \d|"
                            r"(?:this|the following|these) (?:publication|document|paper|report|section|chapter)s?|"
                            r"(?:ce|cette|ces) (?:document|publication|chapitre|section|partie)s?|"
                            r"ci-dessous|ci-après|(?:sections?|chapters?) (?:that )?follows?|as follows|see (?:below|above))\b")


def q_true_false(s: dict, vocab: CourseVocabulary) -> dict | None:
    """« Vrai ou faux ? » sur une phrase du cours. Seulement si une version fausse DÉMONTRÉE existe
    (sinon presque toutes les réponses seraient « Vrai ») ; vraie ou fausse : pile ou face stable.
    Version fausse : la preuve (phrase du cours qui la contredit) est gardée et citée dans l'explication."""
    found = _falsifications(s, vocab, 1)
    if not found:
        return None
    text, _target, variants = found
    lang = _lang(s)
    rng = random.Random(int(hashlib.md5(f"{s['sentence_id']}|tf".encode()).hexdigest(), 16))
    truth = rng.random() >= 0.5
    shown, evidence = (text, None) if truth else variants[0]
    sec = qa.short_section(_section_label(s))
    question = (T[lang]["tf_sec"].format(sec=sec, s=shown) if sec and qa.needs_context(shown)
                else T[lang]["tf"].format(s=shown))
    yes, no = T[lang]["true"], T[lang]["false"]
    out = _assemble(s, "true_false", question, yes if truth else no, [no if truth else yes], lang)
    out.update(options=[yes, no], answer_index=0 if truth else 1, shown_statement=shown)
    if evidence:
        out["falsity_evidence"] = [evidence]
        if evidence["kind"] == "definition":    # la phrase du cours qui définit l'autre terme
            out["explanation"] += T[lang]["tf_proof"].format(t=_clean(evidence["contradicted_by"], lang))
    return out


# ── Quiz 1 — « Remettre dans l'ordre » (en QCM) ────────────────────────────────
# Seulement les listes NUMÉROTÉES du cours (« 1. Création du job. 2. Configuration… ») dont l'ordre a
# un sens : la plupart des éléments commencent par une action (« Créer », « Compilation », « define »),
# ou la partie parle d'étapes / de cycle / de pipeline et les éléments ne sont pas des définitions
# (« URI : … », « Ressource : … » : une liste numérotée n'est pas toujours une suite d'étapes).
_STEP = re.compile(r"^\s*(?:(?:étape|step|phase)\s*(\d{1,2})\s*[:.)\-–]?|(\d{1,2})\s*[.)]|(\d{1,2})\s*[-–]\s)"
                   r"\s*(?P<rest>\S.*)$", re.I)
_ORDER_CUE = re.compile(r"\b(?:étapes?|steps?|processus|process|procédure|procedure|cycle|pipeline|workflow|"
                        r"algorithm\w*|algorithme|déroulement|démarche|how to)\b", re.I)
_EN_ACTIONS = {"define", "compute", "create", "build", "run", "install", "configure", "train", "update",
               "initialize", "initialise", "choose", "select", "apply", "repeat", "calculate", "deploy", "test",
               "write", "add", "open", "start", "stop", "check", "collect", "split", "load", "save", "evaluate",
               "iterate", "send", "read", "fetch", "push", "pull", "commit", "compile", "package", "launch",
               "set", "get", "remove", "clean", "prepare", "validate", "analyse", "analyze", "measure"}
_NOT_VERB = {"premier", "dernier", "entier", "leur", "notre", "votre", "autre", "entre", "contre", "pour",
             "cluster", "docker", "master", "serveur", "dossier", "fichier", "cahier", "papier", "clavier",
             "métier", "plaisir", "avenir", "désir", "loisir", "noir", "soir", "miroir", "espoir", "titre",
             "filtre", "centre", "ordre", "nombre", "membre", "chiffre", "livre", "libre", "propre", "lettre",
             "paramètre", "registre", "container", "conteneur", "manager", "worker", "user", "owner", "layer",
             "mètre", "fenêtre", "maître", "autour", "après", "parmi", "other", "under", "after", "never"}
ORDER_MIN, ORDER_MAX, ORDER_ITEM_WORDS = 3, 5, 14


def _is_action(item: str) -> bool:
    words = re.findall(r"[A-Za-zÀ-ÿ'’]+", item)
    if not words:
        return False
    w = words[0].lower()
    if w in ("se", "s'", "s’", "to") and len(words) > 1:
        w = words[1].lower()
    w = re.sub(r"^[sl]['’]", "", w)
    if w in _EN_ACTIONS:
        return True
    if len(w) > 5 and w.endswith(("tion", "sion", "ment", "age")):
        return True                             # « Compilation », « Lancement », « Nettoyage »
    return len(w) >= 5 and w.endswith(("er", "ir", "re")) and w not in _NOT_VERB   # infinitif


def _step_runs(lines: list[dict]) -> list[list[tuple[int, str, dict]]]:
    """Suites numérotées 1, 2, 3… consécutives dans une même partie du cours."""
    runs, cur = [], []
    for ln in lines:
        text = re.sub(r"\s+", " ", ln.get("text") or "").strip()
        if "title" in str(ln.get("block_type") or ""):
            if cur:
                runs.append(cur)
            cur = []
            continue
        m = _STEP.match(text)
        if not m:
            if cur and "image" not in str(ln.get("block_type") or ""):
                runs.append(cur)
                cur = []
            continue
        k = int(next(g for g in m.groups()[:3] if g))
        item = (k, m.group("rest").strip().rstrip(" ;.,"), ln)
        if cur and k == cur[-1][0] + 1 and ln.get("section_title") == cur[-1][2].get("section_title"):
            cur.append(item)
        elif k == 1:
            if cur:
                runs.append(cur)
            cur = [item]
        elif cur:
            runs.append(cur)
            cur = []
    if cur:
        runs.append(cur)
    return [r for r in runs if len(r) >= ORDER_MIN]


def order_questions(lines: list[dict], vocab: CourseVocabulary) -> list[dict]:
    """« Remettez dans l'ordre les étapes… » : les étapes sont montrées mélangées (A, B, C…), les
    options sont des ordres (« B → C → A »), un seul est celui du cours. Distracteurs : l'ordre du
    cours avec deux étapes voisines échangées, inversé ou décalé (plausibles, jamais justes)."""
    from itertools import permutations
    out, seen = [], set()
    for run in _step_runs(lines):
        items = [t for _k, t, _ln in run]
        key = tuple(norm(t) for t in items)
        if key in seen or len(set(key)) != len(key):
            continue
        seen.add(key)
        first = run[0][2]
        lang = _lang(first)
        section = first.get("section_title") or ""
        actions = sum(_is_action(t) for t in items) / len(items)
        defs = sum(bool(re.match(r"^[^:]{1,40}\s[:→]\s", t)) for t in items) / len(items)
        if not (actions >= 2 / 3 or (_ORDER_CUE.search(section) and defs < 0.5)):
            continue
        if any(len(t.split()) > ORDER_ITEM_WORDS or len(t) < 3 or _noisy(t, vocab) for t in items):
            continue
        rng = random.Random(int(hashlib.md5(f"{first['sentence_id']}|order".encode()).hexdigest(), 16))
        size = min(len(items), ORDER_MAX)
        start = rng.randrange(len(items) - size + 1)
        steps = items[start:start + size]
        shown = list(range(size))
        while shown == sorted(shown):
            rng.shuffle(shown)
        letter = {idx: chr(65 + pos) for pos, idx in enumerate(shown)}    # étape -> lettre affichée

        def seq(order):
            return " → ".join(letter[i] for i in order)

        truth = list(range(size))
        cands = []
        for i in range(size - 1):                   # deux étapes voisines échangées
            o = truth[:]
            o[i], o[i + 1] = o[i + 1], o[i]
            cands.append(o)
        cands += [truth[::-1], truth[1:] + truth[:1], truth[-1:] + truth[:-1]]
        if size <= 4:
            cands += [list(p) for p in permutations(truth)]
        answer = seq(truth)
        dis = []
        for o in cands:
            if seq(o) != answer and seq(o) not in dis:
                dis.append(seq(o))
        head, tail = dis[:max(0, size - 1)], dis[max(0, size - 1):]
        rng.shuffle(head)
        dis = (head + tail)[:3]
        if len(dis) < 3:
            continue
        sec = qa.short_section(_section_label(first))
        listing = " ; ".join(f"({letter[i]}) {steps[i]}" for i in shown)
        question = (T[lang]["order"].format(sec=sec, items=listing) if sec
                    else T[lang]["order_nosec"].format(items=listing))
        s = dict(first, text=" ; ".join(steps), knowledge_type="PROCESS")
        q = _assemble(s, "order_steps", question, answer, dis, lang)
        q["explanation"] = T[lang]["order_expl"].format(
            p=first.get("page", "?"), sec=first.get("section_title", ""),
            t=" ; ".join(f"{n + 1}. {t}" for n, t in enumerate(steps)))
        q["source_text"] = " ; ".join(steps)
        out.append(q)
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
                sec = qa.short_section(_section_label(s) or s.get("concept") or "")
                if not sec or _weak(label, vocab):
                    continue
                stem = qa.pick(lang, "assoc_cat", f"{s['sentence_id']}|{item}").format(sec=sec, item=item)
                out.append(_assemble(s, "association_category", stem, label, dis[:3], lang, target=item))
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
                sec = qa.short_section(_section_label(s) or s.get("concept") or "")
                if not sec or _weak(item, vocab):
                    continue
                stem = qa.pick(lang, "assoc_ex", f"{s['sentence_id']}|{item}").format(
                    sec=sec, ex=", ".join(_label_parts(label)))
                out.append(_assemble(s, "association_examples", stem, item, dis[:3], lang, target=item))
    return out


# ── Listes d'avantages / d'inconvénients sous un sous-titre (« ML advantages », « ML drawback ») ──
_POL_WORDS = re.compile(r"(?i)\b(?:advantages?|drawbacks?|disadvantages?|limitations?|limits?|benefits?|pros|cons|"
                        r"avantages?|inconv[ée]nients?|limites?|atouts?|of|the|de|des|du|les)\b")
_TRAIL_CONNECTOR = re.compile(r"(?i)\s+(?:while|whereas|and|or|but|mais|et|ou|alors que|tandis que)\s*$")
# sous-titre « Problème : » / « Problem: » seul : présente le problème qu'une solution résout (« Patron MVC »),
# ce ne sont pas des inconvénients (audit des distracteurs : 3 « pourrait être juste » sur MVC)
_PROBLEM_HEADER = re.compile(r"(?i)\s*(?:le |the )?(?:probl[eè]mes?|problems?)(?: pos[ée]s?)?\s*[:.\-–]?\s*")


def inline_polarity_items(sentences: list[dict]) -> list[tuple[dict, str, str]]:
    """(phrase, polarité, sujet) pour les éléments listés sous un sous-titre court d'avantages ou
    d'inconvénients, dans la même section et sur la même page."""
    out, cur = [], None
    for s in sentences:
        t = _clean(s.get("text") or "", _lang(s)).strip()
        n = len(t.split())
        key = (s.get("section_id"), s.get("page"))
        if n <= 4 and not t.endswith("."):
            if _PROBLEM_HEADER.fullmatch(t):
                cur = None                      # « Problème : » (MVC) : l'énoncé du problème résolu, pas des inconvénients
                continue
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
        pool[pol].append({"text": _eval_text(s), "src": s, "label": topic or s.get("concept") or "",
                          "topics": {t for t in (_topic(s), norm(topic)) if t}})
    # liste du cours sous un sous-titre « Avantages » / « Inconvénients » : elle fait foi. Une phrase que le
    # classifieur range dans l'autre polarité (« N'est pas efficace lorsque … », lu comme un avantage à cause
    # de « efficace ») n'entre pas dans le réservoir : sinon la bonne réponse serait fausse.
    listed = {pol: {norm(x["text"]) for x in items} for pol, items in pool.items()}
    for s in sentences:
        if s.get("importance") == "IMPORTANT" or s.get("quiz_candidate"):
            pol = polarity(s)
            if pol:
                txt = _eval_text(s)            # « Léger : Les conteneurs … » -> « Les conteneurs … »
                if any(norm(x["text"]) == norm(txt.rstrip(" ,;:")) for x in pool[pol]):
                    continue
                if norm(txt.rstrip(" ,;:")) in listed["DISADVANTAGE" if pol == "ADVANTAGE" else "ADVANTAGE"]:
                    continue
                pool[pol].append({"text": txt.rstrip(" ,;:"), "src": s, "label": s.get("concept") or "",
                                  "topics": {t for t in (_topic(s), norm(s.get("concept") or "")) if t}})
    return pool


def negative_evaluation_questions(pool: dict, vocab: CourseVocabulary) -> list[dict]:
    """« Lequel de ces éléments n'est PAS un avantage de Docker ? » : trois avantages du cours sur le
    même sujet + un inconvénient du même sujet (la bonne réponse), et inversement. L'apprenant doit
    connaître toute la liste, pas seulement reconnaître une phrase."""
    out = []
    for target, others, key, tpl in (("DISADVANTAGE", "ADVANTAGE", "not_adv", "evaluation_not_advantage"),
                                     ("ADVANTAGE", "DISADVANTAGE", "not_dis", "evaluation_not_disadvantage")):
        topics = Counter(t for x in pool.get(others, []) for t in x["topics"])
        for topic, n in topics.items():
            if n < 3:
                continue
            same = [x for x in pool[others] if topic in x["topics"] and not _truncated(x["text"])
                    and not _GARBLED.search(x["text"])][:3]
            odd = [x for x in pool.get(target, []) if topic in x["topics"] and not _truncated(x["text"])
                   and not _GARBLED.search(x["text"])]
            if len(same) < 3 or not odd:
                continue
            ans = odd[0]
            src = ans.get("src") or {}
            if not src.get("sentence_id"):
                continue
            texts = [ans["text"], *(x["text"] for x in same)]
            if len({norm(t) for t in texts}) < 4 or not qa.options_ok(texts) or any(_noisy(t, vocab) for t in texts):
                continue
            lang = _lang(src)
            s = dict(src, concept=ans.get("label") or src.get("concept"))
            stem = qa.pick(lang, key, f"{src['sentence_id']}|{key}").format(c=_concept_of(s, lang))
            q = _assemble(s, tpl, stem, ans["text"], [x["text"] for x in same], lang, target=key)
            what = {"fr": ("un inconvénient", "un avantage"), "en": ("a drawback", "an advantage")}[lang]
            kind = what if key == "not_adv" else what[::-1]
            q["explanation"] = ({"fr": f"« {ans['text']} » est {kind[0]}, pas {kind[1]}. ",
                                 "en": f"“{ans['text']}” is {kind[0]}, not {kind[1]}. "}[lang] + q["explanation"])
            out.append(q)
    return out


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
    # une seule langue par quiz : celle du cours (une ligne anglaise dans un cours français ne
    # donne plus une question en anglais au milieu des autres)
    lang = qa.course_language(classified.get("sentences", []), classified.get("language"))
    sentences = [dict(s, language=lang) for s in classified.get("sentences", [])]
    vocab = CourseVocabulary(sentences)
    vocab.course_words = qa.course_word_counts([s.get("text") or "" for s in sentences])
    vocab.n_sentences = len(sentences)
    lines = structure_lines(blocks, classified.get("course_id") or "course", lang) if blocks else sentences
    listed = inline_polarity_items(lines)
    pool = evaluation_pool(sentences, listed)
    out = []
    for s in sentences:
        if s.get("importance") != "IMPORTANT" and not s.get("quiz_candidate"):
            continue
        kt, sub = s.get("knowledge_type"), s.get("knowledge_subtype")
        if kt == "DEFINITION":
            # alternance terme -> définition / définition -> terme (variété sur les cours « glossaire »)
            n_def = sum(1 for q in out if q["template"].startswith(("definition", "true_false")))
            first, second = (q_meaning, q_definition) if n_def % 2 else (q_definition, q_meaning)
            chain = [lambda s=s, f=first: f(s, vocab), lambda s=s, f=second: f(s, vocab),
                     lambda s=s: q_cloze(s, vocab), lambda s=s: q_statement(s, vocab)]
            if n_def % 3 == 2:
                # variété : une définition sur trois en « Vrai ou faux » (seulement si un terme FRÈRE
                # défini dans la même partie la contredit, sinon on passe au gabarit suivant)
                chain.insert(0, lambda s=s: q_true_false(s, vocab))
        elif kt == "EVALUATION" and sub in ("ADVANTAGE", "DISADVANTAGE"):
            chain = [lambda s=s, sub=sub: q_evaluation(s, pool, sub, vocab), lambda s=s: q_statement(s, vocab),
                     lambda s=s: q_cloze(s, vocab)]
        else:
            # rotation (variété) : phrase à trous, affirmation exacte, vrai ou faux (Quiz 1)
            rot = [q_cloze, q_statement, q_true_false]
            k = len(out) % 3
            order = rot[k:] + rot[:k]
            chain = [lambda s=s, f=f: f(s, vocab) for f in order] + [lambda s=s: q_definition(s, vocab)]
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
    # questions « structurelles » : listes du cours (associations, avantages / inconvénients listés,
    # « lequel n'est PAS un avantage ? »)
    structural = [lambda: association_questions(lines, vocab), lambda: negative_evaluation_questions(pool, vocab),
                  lambda: order_questions(lines, vocab) if blocks else []]
    for s, pol, topic in listed:
        s2 = dict(s, knowledge_type="EVALUATION", knowledge_subtype=pol, concept=topic or s.get("concept"))
        s2["difficulty"] = s.get("difficulty") or prior_difficulty(s2, "EVALUATION")[0]
        structural.append(lambda s2=s2, pol=pol: [q_evaluation(s2, pool, pol, vocab)])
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
