# -*- coding: utf-8 -*-
"""Extraction du CONCEPT principal d'une phrase (1 à 3 mots), 100 % local, par règles.

Le concept sert à suivre la maîtrise de l'apprenant notion par notion (Phases 10-12)
et à relier chaque question à la notion qu'elle évalue.

Règles, dans l'ordre (la première qui s'applique) :
  1. forme « X : explication » (X court, au début)          -> X
  2. forme de définition « X est un… / X is a… / X désigne… » -> X
  3. titre de section spécifique (ni générique, ni une question)
     débarrassé des mots de structure (« avantages », « drawback », « qu'est-ce que »…)
  4. sigle ou nom propre de la phrase (heuristique du dataset)
Évaluation : `python -m app.nlp.concept_extraction` compare aux concepts annotés
(correspondance exacte et partielle).
"""
from __future__ import annotations

import re
import unicodedata

try:
    from app.nlp.preprocessing import preprocess
    from app.nlp.feature_extraction import SECTION_CUES
except Exception:  # noqa: BLE001
    from preprocessing import preprocess  # type: ignore
    from feature_extraction import SECTION_CUES  # type: ignore

_EVALUATIVE_HEADS = re.compile(r"^(?:drawbacks?|advantages?|avantages?|inconvénients?|limites?|limitations?|"
                               r"note|remarque|example|exemple|ex|analogie|attention|important|définition|"
                               r"definition|input|output|data|étape \d+|step \d+|forward|backward|other options?|options?|"
                               r"solutions?|idea|idée|first idea|main idea|hypothesis|hypothèse|objective|"
                               r"objectif|goal|but|principles?|principes?|problem|problème)$", re.I)
_DEF_SPLIT = re.compile(r"^(.{2,60}?)\s+(?:est une?|sont des|désigne|consiste|signifie|is an?|are|means|"
                        r"refers to|is defined as)\s", re.I)
_TITLE_NOISE = re.compile(r"(?:^|\s|-|:)(?:qu['’]est[- ]ce qu['’](?:une?|le|la)?|what is|avantages?|"
                          r"inconvénients?|drawbacks?|advantages?|limites?|limitations?|introduction|"
                          r"exemples?|examples?|définition|definition|lexique|principe|overview)(?=$|\s|:|-|\?)",
                          re.I)
_LEAD_ARTICLE = re.compile(r"^(?:le|la|les|l['’]|un|une|des|the|a|an)\s+", re.I)
_ACRONYM = re.compile(r"\b[A-Z][A-Z0-9]{1,6}\b")
_CAP = re.compile(r"\b[A-ZÀ-Ý][a-zà-ÿ]{3,}(?:\s+[A-ZÀ-Ý][a-zà-ÿ]{3,})*\b")


_FUNCTION = {"de", "des", "du", "la", "le", "les", "d", "l", "un", "une", "of", "the", "a", "an", "and", "et",
             "for", "pour", "in", "dans", "to", "à", "au", "aux", "with", "avec", "on", "sur", "by", "par"}
_GENERIC_HEAD = re.compile(r"^(?:les? |la |l['’])?(?:conséquences?|création|configuration|different ways|"
                           r"ways|types?|use|utilisation|focus|impact|role|rôle|importance|notion|"
                           r"solutions?|first idea|main idea|idea|idée|other options?|evolution|évolution|"
                           r"underlying principles|principles|principes|hypothesis|hypothèse)"
                           r"(?:\s+(?:de|du|des|d['’]|of|on|to|à|for|pour))?\s+(?:la |le |les |l['’]|un |une |the )?", re.I)


def _clean(x: str) -> str:
    x = re.sub(r"[\"“”«»()\[\]*]", " ", x)
    x = _LEAD_ARTICLE.sub("", x.strip(" -–:;,.?!"))
    x = re.sub(r"\s+", " ", x).strip(" -–:;,.?!")
    words = x.split()[:3]
    while words and words[-1].lower().strip("’'") in _FUNCTION:   # « conséquences de la » -> « conséquences »
        words.pop()
    return " ".join(words)


def _title_concept(sec: str) -> str:
    """Partie la plus spécifique d'un titre : « Création d'un projet - Job Jenkins » -> « Job Jenkins »,
    « Docker - Avantages » -> « Docker », « Les conséquences de la fragmentation » -> « fragmentation »."""
    m = re.search(r"\(([A-Z][A-Za-z0-9]{1,8})\)", sec)       # « Machines Virtuelles (VMs) » -> « VMs »
    if m:
        return m.group(1)
    parts = [p for p in re.split(r"\s+[-–]\s+|\s*:\s*", sec) if p.strip()]
    cands = []
    for part in parts:
        c = _clean(_GENERIC_HEAD.sub("", _TITLE_NOISE.sub(" ", part).strip()))
        if c:
            cands.append(c)
    if not cands:
        return ""
    named = [c for c in cands if _ACRONYM.search(c) or re.search(r"\b[A-ZÀ-Ý][a-zà-ÿ]+", c[1:] if len(c) > 1 else "")]
    return (named or cands)[-1] if len(cands) > 1 else cands[0]


def extract_concept(row: dict) -> tuple[str, str]:
    """Renvoie (concept, règle utilisée)."""
    t = preprocess(row.get("text", ""), row.get("language", "")).clean
    sec = (row.get("section_title") or "").strip()
    head = t.split(":", 1)[0] if ":" in t else ""
    if head and 0 < len(head) <= 40 and len(head.split()) <= 5:
        c = _clean(head)
        if c and not _EVALUATIVE_HEADS.match(c):
            return c, "colon_head"
    m = _DEF_SPLIT.match(t)
    if m and len(m.group(1).split()) <= 5:
        c = _clean(m.group(1))
        if c and not re.match(r"^(?:il|elle|ce|cela|it|this|they|these)$", c, re.I):
            return c, "definition_subject"
    if sec and not SECTION_CUES["sec_generic"].search(sec) and not sec.endswith("?") and len(sec.split()) <= 8:
        c = _title_concept(sec)
        if c:
            return c, "section_title"
    m = _ACRONYM.search(t)
    if m:
        return m.group(0), "acronym"
    first = t.split(" ", 1)[0] if t else ""
    caps = [c for c in _CAP.findall(t) if not t.startswith(c) or " " in c or c != first]
    caps = [c for c in caps if not (t.startswith(c) and " " not in c)]
    if caps:
        return _clean(max(caps, key=len)), "proper_noun"
    return "", "none"


def _norm(s: str) -> str:
    """Minuscules, sans accents, pluriel simple retiré (« VMs » = « VM »)."""
    s = unicodedata.normalize("NFKD", (s or "").lower())
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    words = re.sub(r"[^a-z0-9]+", " ", s).split()
    return " ".join(w[:-1] if len(w) > 3 and w.endswith("s") else w for w in words)


def match(pred: str, gold: str) -> tuple[bool, bool]:
    """(exact, partiel) après normalisation ; partiel = un mot plein en commun."""
    p, g = _norm(pred), _norm(gold)
    if not p or not g:
        return False, False
    stop = {"de", "des", "du", "la", "le", "les", "of", "the", "and", "et", "a", "an"}
    return p == g, bool((set(p.split()) - stop) & (set(g.split()) - stop))


def _evaluate(path: str = "data/datasets/annotation_v2_1_labeled.csv") -> None:
    from collections import Counter
    try:
        from app.nlp.dataset_schema import read_dataset
    except Exception:  # noqa: BLE001
        from dataset_schema import read_dataset  # type: ignore
    rows = [r for r in read_dataset(path) if r.get("importance") == "IMPORTANT" and r.get("concept")]
    ex = pa = ex_b = pa_b = 0
    rules = Counter()
    for r in rows:
        c, rule = extract_concept(r)
        rules[rule] += 1
        e, p = match(c, r["concept"])
        ex += e
        pa += p
        e, p = match(r.get("concept_suggested", ""), r["concept"])
        ex_b += e
        pa_b += p
    n = len(rows)
    print(f"{n} phrases IMPORTANT avec concept annoté")
    print(f"  extraction par règles : exact {ex / n:.1%} · partiel {pa / n:.1%}")
    print(f"  baseline (sigle / nom propre) : exact {ex_b / n:.1%} · partiel {pa_b / n:.1%}")
    print(f"  règles utilisées : {dict(rules)}")


if __name__ == "__main__":
    _evaluate()
