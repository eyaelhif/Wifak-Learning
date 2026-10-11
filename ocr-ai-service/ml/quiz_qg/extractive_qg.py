# -*- coding: utf-8 -*-
"""Génération de questions EXTRACTIVE (100 % locale, sans LLM).

Chaque question est construite directement à partir d'une phrase du cours :
la réponse est un fragment RÉELLEMENT présent dans le texte, donc la question
est ancrée par construction (aucune hallucination possible).

Types produits :
  - « texte à trous » (cloze) : on masque un terme-clé de la phrase ;
  - « factuelle » : pour un nombre (ex. « 32 bits »), une question « Combien… ».

On sélectionne comme réponses candidates : les sigles (TCP, DNS, IPv4…), les
nombres avec unité (32 bits, sept couches…) et les termes-clés (KeyBERT, sinon
n-grams via select_answers).

    from extractive_qg import generate_items
    items = generate_items(passage, per_sentence=2)
    # -> [{"question", "answer", "context", "qtype"}, ...]
"""
from __future__ import annotations

import re

from qg_infer import select_answers

BLANK = "_____"

# Sigles / acronymes : TCP, UDP, DNS, OSI, HTTP, IPv4, IPv6, HTML...
_ACRONYM = re.compile(r"\b(?:[A-ZÀ-Ý]{2,}[a-z]?\d*|[A-ZÀ-Ý]{2,}(?:\d+)?)\b")
# Nombres avec unité éventuelle (français).
_NUMBER = re.compile(
    r"\b\d+(?:[.,]\d+)?\s?(?:%|bits?|octets?|Go|Mo|ko|Ko|km|cm|mm|m|ms|s|"
    r"couches?|ans?|années?|jours?|heures?|minutes?)?\b"
)
# Nombres écrits en toutes lettres (petits).
_NUM_WORDS = re.compile(
    r"\b(?:un|deux|trois|quatre|cinq|six|sept|huit|neuf|dix|onze|douze)\b", re.I
)

_STOP = set(
    "le la les un une des du de d au aux et ou mais donc or ni car ce cet cette ces "
    "que qui quoi dont où a à en dans par pour sur sous avec sans est sont être ont il "
    "elle ils elles nous vous se sa son ses leur leurs ne pas plus comme on cela".split()
)


def split_sentences(text: str) -> list[str]:
    text = re.sub(r"\s+", " ", text.replace("\r\n", "\n")).strip()
    parts = re.split(r"(?<=[.!?])\s+", text)
    return [p.strip() for p in parts if len(p.strip()) >= 40]


def _trivial(s: str) -> bool:
    s = s.strip()
    if len(s) < 2:
        return True
    return all(w.lower() in _STOP for w in s.split())


def _clean_phrase(kw: str, max_words: int = 3) -> str:
    """Nettoie un terme-clé : retire les mots vides en tête/queue, limite la
    longueur. Évite les blancs maladroits qui incluent des verbes/mots vides."""
    words = (kw or "").split()
    while words and words[0].lower() in _STOP:
        words.pop(0)
    while words and words[-1].lower() in _STOP:
        words.pop()
    if len(words) > max_words:
        words = words[:max_words]
    return " ".join(words).strip()


def _overlaps(a: str, b: str) -> bool:
    """Vrai si a et b partagent un mot significatif (pour éviter les doublons
    du type 'TCP' et 'protocole TCP garantit' dans la même phrase)."""
    wa = {w for w in a.lower().split() if w not in _STOP}
    wb = {w for w in b.lower().split() if w not in _STOP}
    return bool(wa & wb)


def _candidate_answers(sentence: str, max_kw: int = 3) -> list[str]:
    """Réponses candidates d'une phrase : nombres, sigles, puis termes-clés."""
    cands: list[str] = []

    # 1) nombres (avec unité) — souvent d'excellentes questions factuelles.
    for m in _NUMBER.finditer(sentence):
        val = m.group(0).strip()
        if any(ch.isdigit() for ch in val):
            cands.append(val)

    # 2) sigles / acronymes.
    for m in _ACRONYM.finditer(sentence):
        tok = m.group(0).strip()
        # évite les mots en début de phrase juste capitalisés (ex. "Le")
        if len(tok) >= 2 and tok.upper() == tok and any(c.isalpha() for c in tok):
            cands.append(tok)

    # 3) termes-clés (KeyBERT si dispo, sinon n-grams) présents dans la phrase.
    for kw in select_answers(sentence, max_kw):
        kw = _clean_phrase(kw)
        if kw and kw.lower() in sentence.lower() and not _trivial(kw):
            cands.append(kw)

    # dédup en gardant l'ordre, et en évitant les inclusions triviales.
    seen, out = set(), []
    for c in cands:
        k = c.lower().strip()
        if not k or k in seen or _trivial(c):
            continue
        seen.add(k)
        out.append(c.strip())
    return out


def _is_numeric(answer: str) -> bool:
    return any(ch.isdigit() for ch in answer) or bool(_NUM_WORDS.fullmatch(answer.strip()))


def _make_cloze(sentence: str, answer: str) -> dict | None:
    """Remplace la 1re occurrence de la réponse par un blanc."""
    idx = sentence.find(answer)
    if idx < 0:
        low = sentence.lower().find(answer.lower())
        if low < 0:
            return None
        idx = low
    blanked = sentence[:idx] + BLANK + sentence[idx + len(answer):]
    if BLANK not in blanked:
        return None
    return {
        "question": "Complétez : " + blanked,
        "answer": answer,
        "context": sentence,
        "qtype": "cloze",
    }


def _make_factual_number(sentence: str, answer: str) -> dict | None:
    """Pour un nombre, tourne la phrase en question 'Combien…'. Fallback = cloze."""
    # Question factuelle simple et toujours grammaticale : on demande la valeur
    # manquante avec le reste de la phrase comme contexte.
    idx = sentence.find(answer)
    if idx < 0:
        return _make_cloze(sentence, answer)
    reste = (sentence[:idx] + sentence[idx + len(answer):]).strip(" .")
    reste = re.sub(r"\s+", " ", reste)
    if len(reste) < 15:
        return _make_cloze(sentence, answer)
    return {
        "question": f"Quelle valeur complète : « {sentence[:idx]}{BLANK}{sentence[idx + len(answer):]} » ?",
        "answer": answer,
        "context": sentence,
        "qtype": "factuelle",
    }


def generate_items(passage: str, per_sentence: int = 2) -> list[dict]:
    """Génère des items QCM ancrés à partir d'un passage."""
    items: list[dict] = []
    for sent in split_sentences(passage):
        used, chosen = 0, []
        for ans in _candidate_answers(sent):
            if used >= per_sentence:
                break
            # évite deux réponses qui se chevauchent dans la même phrase.
            if any(_overlaps(ans, c) for c in chosen):
                continue
            it = _make_factual_number(sent, ans) if _is_numeric(ans) else _make_cloze(sent, ans)
            if it:
                items.append(it)
                chosen.append(ans)
                used += 1
    return items


if __name__ == "__main__":
    demo = ("Le protocole TCP garantit la livraison des paquets dans l'ordre. "
            "La version IPv4 utilise des adresses de 32 bits. "
            "Le système DNS traduit les noms de domaine en adresses IP.")
    for it in generate_items(demo):
        print(f"[{it['qtype']}] {it['question']}  -> {it['answer']}")
