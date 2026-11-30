# -*- coding: utf-8 -*-
"""Couche de connaissances structurées d'un cours (étape C, voir docs/ARCHITECTURE_CONNAISSANCES.md).

Représente ce que le cours ÉCRIT, avec sa trace vers le PDF :
  - l'arbre des sections (chapitre > section > sous-section) ;
  - les listes, avec l'ordre de leurs éléments ;
  - des unités de connaissance (définition, propriété, procédure, avantage, inconvénient,
    comparaison, exemple, valeur chiffrée, fait), ou UNKNOWN quand rien d'explicite ne permet de
    trancher ou que les indices se contredisent ;
  - les relations ÉCRITES dans le cours (définit, frère, parent, compare, étape suivante).

Ce module ne classe RIEN pour le quiz : le type de connaissance reste celui du prédicteur
(app/ml/rules.py), simplement recopié à côté quand la phrase correspond. Il n'est branché sur aucun
générateur à cette étape. Python pur : aucune bibliothèque, aucun modèle, pas d'Ollama.

Sources, sans jamais les fusionner :
  - le document Docling (`analysis["document"]`) quand il existe et que sa structure est exploitable ;
  - sinon le contenu structuré de la chaîne PyMuPDF / OCR (`analysis["structured_content"]`).

    from app.quiz.knowledge import build_knowledge
    kb = build_knowledge(analysis, classified)      # classified : sortie du prédicteur (facultatif)
    kb.to_dict()                                     # copie de relecture data/processed/<id>_knowledge.json
"""
from __future__ import annotations

import re
import time
from collections import Counter
from dataclasses import asdict, dataclass, field

from app.ml.predictor import _META_SECTION
from app.ml.rules import _DEF_HEAD_COPULA, _EN_ACTIONS, _LABEL_HEAD, _STEP_PREFIX, starts_with_action
from app.nlp.build_dataset import split_sentences
from app.nlp.feature_extraction import CUES, SECTION_CUES
from app.quiz import quality as qa
from app.quiz.distractor_generator import _NUM_UNIT, norm, split_definition

KINDS = ("DEFINITION", "PROPERTY", "PROCEDURE", "ADVANTAGE", "DISADVANTAGE", "COMPARISON", "EXAMPLE",
         "NUMERIC", "FACT", "UNKNOWN")
VERSION = 1
DOCLING_MIN_COVERAGE = 0.5      # part des mots du contenu structuré retrouvés dans le document Docling
_ORDERED_MARKER = re.compile(r"^\s*(?:\d{1,2}|[a-z])\s*[.)/-]?\s*$", re.I)
_EXAMPLE_START = re.compile(r"(?i)^\s*(?:exemples?|examples?|ex\s*\d*|e\.g\.|par exemple|for example)\s*[:.)-]")
_APPROX = re.compile(r"(?i)\b(?:environ|approximativement|presque|près de|plus de|moins de|au moins|au plus|"
                     r"jusqu['’]à|about|around|approximately|nearly|almost|over|under|more than|less than|"
                     r"at least|at most|up to)\b|[~≈<>≤≥]")
_CODE = re.compile(r"[{};=]|\b(?:public|private|class|def|return|import|SELECT\s+.+\s+FROM)\b|\w+\(.*\)")
# Mot évaluatif EXPLICITE (« avantage », « inconvénient », « limite »…). Les mots seulement colorés
# (« risque », « problème », « meilleur », « efficace ») ne suffisent pas : « Solutions aux problèmes
# de structuration » n'est pas un inconvénient. Ils restent un simple indice (`hint`).
_STRONG_ADV = re.compile(r"(?i)\b(?:avantages?|advantages?|bénéfices?|benefits?|points? forts?|pros)\b")
_STRONG_DIS = re.compile(r"(?i)\b(?:inconvénients?|disadvantages?|drawbacks?|limites?|limitations?|"
                         r"points? faibles?|cons)\b")
# comparaison EXPLICITE entre deux notions (« plus que », « similar » seuls : trop vagues)
_STRONG_CMP = re.compile(r"(?i)\b(?:vs\.?|versus|contrairement (?:à|aux?)|unlike|compared (?:to|with)|"
                         r"par rapport (?:à|aux?)|alors que|whereas|tandis que|in contrast to|à la différence d[eu])\b")
_OTHER_LABEL = re.compile(r"(?i)^\s*(?:practice|pratique|quiz|todo|to do|astuce|tip|warning|nota|n\.b\.|issue|"
                          r"response|réponse|solution|answer|(?:activité|activity|cas|case|scénario|scenario)\s*\d*)\s*$")
_META_TITLE = re.compile(r"(?i)^\W*(?:objectifs?|goals?|plan|sommaire|outline|agenda)\b")
_QUOTE_START = re.compile(r"^\s*[“\"«‘']")
_NOUN_ENDINGS = ("aire", "oire", "ure", "eur", "ère")
_VERBS_IN_URE = {"construire", "conclure", "exclure", "inclure", "détruire", "réduire", "produire", "traduire",
                 "conduire", "introduire", "instruire", "lire", "écrire", "décrire", "inscrire", "dire", "rire"}


def _action(text: str, lang: str) -> bool:
    """Consigne en tête de phrase, plus prudent que `rules.starts_with_action` (qui sert au type du quiz
    et n'est pas modifié ici) : « Gestionnaire », « Figure 32 », « Builder », « Furthermore » ne sont pas
    des infinitifs. En anglais, seule la liste de verbes d'action compte."""
    if not starts_with_action(text):
        return False
    words = re.findall(r"[A-Za-zÀ-ÿ'’-]+", _STEP_PREFIX.sub("", text))
    w = (words[1] if len(words) > 1 and words[0].lower() in ("se", "s'", "s’", "to") else words[0]).lower()
    w = re.sub(r"^[sln]['’]", "", w)
    if w in _EN_ACTIONS:
        return True
    if lang != "fr":
        return False
    return not (w.endswith(_NOUN_ENDINGS) and w not in _VERBS_IN_URE)
_VS = re.compile(r"^\s*(?P<a>[^,;:]{2,40}?)\s+(?:vs\.?|versus)\s+(?P<b>[^,;:]{2,40}?)\s*[.!?]?\s*$", re.I)


# ── Format interne ─────────────────────────────────────────────────────────────────────────────
@dataclass
class Source:
    page: int | None
    section_id: str
    section_path: list[str]
    block_index: int            # position du bloc dans la source utilisée (`engine`)
    block_type: str
    sentence_id: str | None     # phrase classée correspondante (prédicteur), si le texte est identique
    text: str                   # texte EXACT de l'unité, tel qu'il figure dans le bloc


@dataclass
class Unit:
    id: str
    kind: str
    signal: str                 # la règle qui a décidé (ou la raison d'UNKNOWN)
    text: str
    subject: str | None = None
    content: str | None = None
    polarity: str | None = None             # PROPERTY : ADVANTAGE / DISADVANTAGE
    value: str | None = None                # valeur chiffrée (toute catégorie)
    unit: str | None = None
    approx: bool = False
    hint: str | None = None                 # indice relevé mais insuffisant pour décider
    list_id: str | None = None
    position: int | None = None             # rang dans la liste (1, 2, 3…) si elle est numérotée
    predictor_type: str | None = None       # type de connaissance du prédicteur, recopié tel quel
    predictor_importance: str | None = None
    source: Source | None = None


@dataclass
class Section:
    id: str
    title: str
    level: int
    parent: str | None
    path: list[str]
    page: int | None


@dataclass
class ListGroup:
    id: str
    section_id: str
    ordered: bool
    items: list[str] = field(default_factory=list)      # identifiants d'unités, dans l'ordre


@dataclass
class Relation:
    kind: str                   # defines | sibling | parent | compares | step_order
    a: str
    b: str
    evidence: str               # identifiant de l'unité (ou de la liste) qui porte la relation


@dataclass
class KnowledgeBase:
    course_id: str
    source_file: str
    engine: str                 # "docling" | "structured_content"
    engine_reason: str
    sections: list[Section] = field(default_factory=list)
    lists: list[ListGroup] = field(default_factory=list)
    units: list[Unit] = field(default_factory=list)
    relations: list[Relation] = field(default_factory=list)
    stats: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {"version": VERSION, **asdict(self)}


# ── Lecture des deux sources (jamais fusionnées) ───────────────────────────────────────────────
def _page(value) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _words(text: str) -> int:
    return len(re.findall(r"\w+", text or ""))


def _docling_items(doc: dict) -> list[dict]:
    """Blocs du document Docling, au format commun : type, texte, page, niveau de titre, liste."""
    out = []
    for i, b in enumerate(doc.get("blocks") or []):
        t = str(b.get("type") or "")
        if t == "heading":
            out.append({"kind": "heading", "text": b.get("text") or "", "level": _page(b.get("level")) or 1,
                        "page": _page(b.get("page")), "index": i, "btype": t})
        elif t == "title":
            out.append({"kind": "doc_title", "text": b.get("text") or "", "page": _page(b.get("page")), "index": i,
                        "btype": t})
        elif t == "list":
            items = b.get("items") or []
            ordered = str(b.get("ordered")).lower() == "true"
            for k, it in enumerate(items):
                it = it if isinstance(it, dict) else {"text": str(it)}
                out.append({"kind": "list_item", "text": it.get("text") or "", "marker": it.get("marker") or "",
                            "ordered": ordered, "list_key": f"d{i}", "rank": k + 1, "page": _page(b.get("page")),
                            "index": i, "btype": t})
        elif t == "table":
            rows = b.get("rows") or []
            text = " | ".join(" ; ".join(str(c) for c in (r if isinstance(r, list) else [r])) for r in rows)
            out.append({"kind": "table", "text": text, "page": _page(b.get("page")), "index": i, "btype": t})
        elif t in ("figure", "image"):
            if (b.get("caption") or "").strip():
                out.append({"kind": "caption", "text": b["caption"], "page": _page(b.get("page")), "index": i,
                            "btype": t})
        else:
            out.append({"kind": "text", "text": b.get("text") or "", "page": _page(b.get("page")), "index": i,
                        "btype": t or "paragraph"})
    return out


def _structured_items(blocks: list[dict]) -> list[dict]:
    """Blocs du contenu structuré (PyMuPDF / OCR), au même format commun. Les éléments de liste
    consécutifs d'une même section forment une liste ; elle est numérotée si la plupart de ses
    marqueurs (ou débuts de texte) sont des numéros."""
    out, list_key = [], None
    for i, b in enumerate(blocks or []):
        b = b if isinstance(b, dict) else dict(b)
        t = str(b.get("type") or "").lower()
        text = str(b.get("content") or b.get("title") or "").strip()
        page = _page(b.get("page"))
        if t == "chapter_title":
            out.append({"kind": "heading", "text": text, "level": 1, "page": page, "index": i, "btype": t})
            list_key = None
        elif "title" in t:
            out.append({"kind": "heading", "text": text, "level": 2, "page": page, "index": i, "btype": t})
            list_key = None
        elif t == "list":
            list_key = list_key or f"l{i}"
            marker = str(b.get("marker") or "")
            out.append({"kind": "list_item", "text": text, "marker": marker, "ordered": None, "list_key": list_key,
                        "page": page, "index": i, "btype": t})
        elif t == "image":
            continue                            # pas de texte ; ne coupe pas une liste
        else:
            list_key = None
            kind = {"table": "table", "formula": "formula"}.get(t, "text")
            out.append({"kind": kind, "text": text, "page": page, "index": i, "btype": t or "paragraph"})
    groups: dict[str, list[dict]] = {}
    for it in out:
        if it["kind"] == "list_item":
            groups.setdefault(it["list_key"], []).append(it)
    for items in groups.values():
        numbered = sum(bool(_ORDERED_MARKER.match(x["marker"]) or _STEP_PREFIX.match(x["text"])) for x in items)
        ordered = len(items) >= 2 and numbered >= 2 / 3 * len(items)
        for rank, x in enumerate(items, 1):
            x["ordered"], x["rank"] = ordered, rank
    return out


def _choose_source(analysis: dict) -> tuple[str, list[dict], str]:
    sc = analysis.get("structured_content") or []
    structured = _structured_items(sc)
    doc = analysis.get("document")
    if not isinstance(doc, dict) or not doc.get("blocks"):
        return "structured_content", structured, "pas de document Docling"
    items = _docling_items(doc)
    headings = sum(1 for x in items if x["kind"] == "heading")
    texts = [x for x in items if x["kind"] in ("text", "list_item", "table") and x["text"].strip()]
    if headings == 0 or len(texts) < 3:
        return "structured_content", structured, f"document Docling incomplet ({headings} titres, {len(texts)} blocs de texte)"
    ref = sum(_words(x["text"]) for x in structured if x["kind"] != "heading")
    got = sum(_words(x["text"]) for x in texts)
    coverage = got / ref if ref else 1.0
    if coverage < DOCLING_MIN_COVERAGE:
        return "structured_content", structured, f"document Docling incomplet ({coverage:.0%} des mots)"
    return "docling", items, f"document Docling exploitable ({headings} titres, {coverage:.0%} des mots)"


# ── Catégorisation d'une unité : indices explicites seulement ─────────────────────────────────
def _head(text: str) -> str | None:
    colon = text.find(":")
    return text[:colon].strip() if 0 < colon <= 40 else None


def _evaluative(head: str) -> bool:
    return bool(CUES["cue_advantage"].fullmatch(head) or CUES["cue_disadvantage"].fullmatch(head))


def _categorize(text: str, item: dict, path: list[str], course_words: Counter, action_list: bool,
                lang: str = "fr") -> dict:
    """Renvoie kind, signal et champs. Une seule catégorie, sinon UNKNOWN ; la valeur chiffrée est un
    complément compatible avec toutes les catégories."""
    out: dict = {}
    # `_NUM_UNIT` (distractor_generator) ne reconnaît pas l'unité suivie d'un point final (« 5 minutes. ») :
    # on cherche sur une copie où le point de fin de phrase est remplacé par une espace (même longueur)
    m = _NUM_UNIT.search(re.sub(r"\.(?=\s|$)", " ", text))
    if m and m.group(2):
        before = text[max(0, m.start() - 30):m.start()]
        out.update(value=m.group(1), unit=m.group(2).strip(), approx=bool(_APPROX.search(before)))
    if item["kind"] in ("table", "formula"):
        return dict(out, kind="UNKNOWN", signal=item["kind"])
    if item["kind"] == "caption":
        return dict(out, kind="UNKNOWN", signal="légende de figure")
    noise = qa.noise_reason(text, course_words)
    if noise:
        return dict(out, kind="UNKNOWN", signal=f"bruit : {noise}")
    if qa._CITATION.search(text):
        return dict(out, kind="UNKNOWN", signal="référence bibliographique")
    if len(_CODE.findall(text)) >= 2:
        return dict(out, kind="UNKNOWN", signal="code")
    if item["btype"] == "example" or _EXAMPLE_START.match(text):
        return dict(out, kind="EXAMPLE", signal="exemple")
    if any(_META_SECTION.search(t) or _META_TITLE.match(t) for t in path):
        return dict(out, kind="UNKNOWN", signal="partie méta (plan, objectifs, références)")
    if text.rstrip().endswith("?"):
        return dict(out, kind="UNKNOWN", signal="question posée par le cours")
    if text.rstrip().endswith(":"):
        return dict(out, kind="UNKNOWN", signal="annonce d'une liste (« … : »)")
    if _QUOTE_START.match(text):
        return dict(out, kind="UNKNOWN", signal="citation (exemple cité)")

    sec = " / ".join(path)
    in_eval_section = bool(SECTION_CUES["sec_advantage"].search(sec) or SECTION_CUES["sec_disadvantage"].search(sec))
    section_pol = ("ADVANTAGE" if SECTION_CUES["sec_advantage"].search(path[-1] if path else "") else
                   "DISADVANTAGE" if SECTION_CUES["sec_disadvantage"].search(path[-1] if path else "") else None)
    found: dict[str, str] = {}
    head = _head(text)
    d = split_definition(text)
    if head and len(head.split()) <= 5 and not _LABEL_HEAD.match(head) and not _OTHER_LABEL.match(head) \
            and not _evaluative(head) and qa.weak_answer(head) is None:
        rest = text[text.find(":") + 1:].strip()
        if in_eval_section and section_pol:
            found["PROPERTY"] = "qualité en étiquette sous un titre d'évaluation"
            out.update(subject=head, content=rest, polarity=section_pol)
        elif d and not _action(rest, lang) and len(rest.split()) >= 3 and not re.search(r"->|=>|→", rest) \
                and not re.match(r"(?i)(?:définition|definition|présentation|introduction|notation)\b", rest):
            found["DEFINITION"] = "« terme : explication »"
            out.update(subject=d[0], content=d[1])
    elif _DEF_HEAD_COPULA.match(text) and d:
        found["DEFINITION"] = "« terme est un… » en tête de phrase"
        out.update(subject=d[0], content=d[1])
    if action_list or _action(text, lang) or (head and _action(text[text.find(":") + 1:], lang)):
        found["PROCEDURE"] = "élément d'une liste numérotée d'actions" if action_list else "consigne en tête de phrase"
    if CUES["cue_advantage"].search(text) or CUES["cue_disadvantage"].search(text):
        out["hint"] = "mot évaluatif faible (« risque », « meilleur »…)"
    adv, dis = _STRONG_ADV.search(text), _STRONG_DIS.search(text)
    if adv and not dis:
        found["ADVANTAGE"] = "mot évaluatif positif"
    elif dis and not adv:
        found["DISADVANTAGE"] = "mot évaluatif négatif"
    elif adv and dis:
        found["CONFLIT"] = "mots positif et négatif"
    elif section_pol and "PROPERTY" not in found and (item["kind"] == "list_item" or len(text.split()) >= 4) \
            and len(text.split()) >= 2:
        found[section_pol] = "titre de partie évaluatif"     # pas un mot isolé (« JobTracker », « d’achat »)
    if _STRONG_CMP.search(text):
        found["COMPARISON"] = "indice de comparaison explicite"
        vs = _VS.match(text)
        if vs:
            out.update(subject=vs.group("a").strip(), content=vs.group("b").strip())
    if "PROPERTY" in found:                     # la polarité vient du titre : compatible avec PROPERTY
        found.pop(section_pol or "", None)
        if (section_pol == "ADVANTAGE" and "DISADVANTAGE" in found) or (section_pol == "DISADVANTAGE" and "ADVANTAGE" in found):
            found["CONFLIT"] = "qualité et mot évaluatif opposés"

    if "CONFLIT" in found or len(found) > 1:
        return {k: v for k, v in out.items() if k in ("value", "unit", "approx")} | {
            "kind": "UNKNOWN", "signal": "indices contradictoires : " + ", ".join(sorted(found))}
    if found:
        kind, signal = next(iter(found.items()))
        return dict(out, kind=kind, signal=signal)
    complete = len(text.split()) >= 4 and qa.has_main_verb(text) and not qa.no_subject(text)
    if complete and out.get("value"):
        return dict(out, kind="NUMERIC", signal="valeur et unité dans une phrase complète")
    if complete:
        return dict(out, kind="FACT", signal="phrase complète sans autre indice")
    if item["kind"] == "list_item":
        return dict(out, kind="UNKNOWN", signal="élément de liste nominal, sans indice")
    return dict(out, kind="UNKNOWN", signal="fragment ou titre sans verbe")


# ── Construction ──────────────────────────────────────────────────────────────────────────────
def _key(text: str) -> str:
    return " ".join(norm(text).split())


def build_knowledge(analysis: dict, classified: dict | None = None) -> KnowledgeBase:
    t0 = time.perf_counter()
    course_id = str(analysis.get("course_id") or "course")
    source_file = (analysis.get("metadata") or {}).get("filename") or analysis.get("title") or ""
    engine, items, reason = _choose_source(analysis)
    kb = KnowledgeBase(course_id=course_id, source_file=source_file, engine=engine, engine_reason=reason)

    # phrases classées du prédicteur : rattachement par texte identique (même page si possible)
    by_text: dict[str, list[dict]] = {}
    for s in (classified or {}).get("sentences", []):
        by_text.setdefault(_key(s.get("text") or ""), []).append(s)
    course_words = qa.course_word_counts([x["text"] for x in items if x["kind"] != "heading"])
    lang = "fr" if str(analysis.get("language") or (classified or {}).get("language") or "fr").startswith("fr") else "en"

    # sections
    root = Section(id="s0", title="", level=0, parent=None, path=[], page=None)
    kb.sections.append(root)
    stack = [root]
    current = root
    lists: dict[str, ListGroup] = {}
    action_lists = {}
    for x in items:                             # listes d'actions (l'ordre n'a de sens que pour des actions)
        if x["kind"] == "list_item":
            action_lists.setdefault(x["list_key"], []).append(_action(x["text"], lang))
    action_lists = {k: v.count(True) >= 2 / 3 * len(v) for k, v in action_lists.items()}

    n_units = 0
    for x in items:
        if x["kind"] == "heading":
            title = re.sub(r"\s+", " ", x["text"]).strip()
            while stack and stack[-1].level >= x["level"]:
                stack.pop()
            parent = stack[-1] if stack else root
            current = Section(id=f"s{len(kb.sections)}", title=title, level=x["level"], parent=parent.id,
                              path=parent.path + [title], page=x["page"])
            kb.sections.append(current)
            stack.append(current)
            continue
        if x["kind"] == "doc_title":
            root.title = re.sub(r"\s+", " ", x["text"]).strip()
            continue
        text_block = re.sub(r"\s+", " ", x["text"]).strip()
        if not text_block:
            continue
        lg = None
        if x["kind"] == "list_item":
            lid = f"{current.id}:{x['list_key']}"
            lg = lists.get(lid)
            if lg is None:
                lg = lists[lid] = ListGroup(id=lid, section_id=current.id, ordered=bool(x.get("ordered")))
                kb.lists.append(lg)
        # un élément de liste reste UNE unité (même court : « Compilation. ») ; le reste est découpé en phrases
        pieces = [text_block] if x["kind"] in ("list_item", "table", "formula", "caption") else split_sentences(text_block)
        for piece in pieces:
            body = _STEP_PREFIX.sub("", piece).strip() if x["kind"] == "list_item" else piece
            cat = _categorize(body or piece, x, current.path, course_words,
                              action_list=bool(lg and lg.ordered and action_lists.get(x["list_key"])), lang=lang)
            n_units += 1
            match = by_text.get(_key(piece)) or by_text.get(_key(body)) or []
            linked = next((s for s in match if _page(s.get("page")) == x["page"]), match[0] if match else None)
            u = Unit(id=f"k:{course_id}:{n_units}", kind=cat.pop("kind"), signal=cat.pop("signal"), text=piece,
                     list_id=lg.id if lg else None,
                     position=(len(lg.items) + 1) if lg and lg.ordered else None,
                     predictor_type=(linked or {}).get("knowledge_type"),
                     predictor_importance=(linked or {}).get("importance"),
                     source=Source(page=x["page"], section_id=current.id, section_path=list(current.path),
                                   block_index=x["index"], block_type=x["btype"],
                                   sentence_id=(linked or {}).get("sentence_id"), text=piece),
                     **cat)
            kb.units.append(u)
            if lg is not None:
                lg.items.append(u.id)

    _relations(kb)
    kb.stats = _stats(kb, items, time.perf_counter() - t0, _original_texts(analysis, engine))
    return kb


def _original_texts(analysis: dict, engine: str) -> dict[int, str]:
    """Texte de chaque bloc tel qu'il est dans l'analyse enregistrée (éléments de liste et lignes de
    tableau Docling réunis) : sert à vérifier que chaque unité s'y retrouve mot pour mot."""
    out = {}
    if engine == "docling":
        for i, b in enumerate((analysis.get("document") or {}).get("blocks") or []):
            parts = [b.get("text") or "", b.get("caption") or ""]
            parts += [(it.get("text") if isinstance(it, dict) else str(it)) or "" for it in b.get("items") or []]
            rows = " | ".join(" ; ".join(str(c) for c in (r if isinstance(r, list) else [r])) for r in b.get("rows") or [])
            out[i] = re.sub(r"\s+", " ", " \n ".join(parts + [rows]))    # même séparateur de lignes que l'unité
    else:
        for i, b in enumerate(analysis.get("structured_content") or []):
            b = b if isinstance(b, dict) else dict(b)
            out[i] = re.sub(r"\s+", " ", str(b.get("content") or b.get("title") or ""))
    return out


def _relations(kb: KnowledgeBase) -> None:
    """Relations ÉCRITES dans le cours ; aucune n'est déduite d'une autre."""
    units = {u.id: u for u in kb.units}
    for u in kb.units:
        if u.kind == "DEFINITION" and u.subject:
            kb.relations.append(Relation("defines", u.subject, u.id, u.id))
        if u.kind == "COMPARISON" and u.subject and u.content:
            kb.relations.append(Relation("compares", u.subject, u.content, u.id))
    for lg in kb.lists:
        for a, b in zip(lg.items, lg.items[1:]):
            kb.relations.append(Relation("sibling", a, b, lg.id))
            if lg.ordered and units[a].kind == "PROCEDURE" and units[b].kind == "PROCEDURE":
                kb.relations.append(Relation("step_order", a, b, lg.id))
    by_section: dict[str, list[Unit]] = {}
    for u in kb.units:                          # glossaire : définitions d'une même partie, hors listes
        if u.kind == "DEFINITION" and not u.list_id:
            by_section.setdefault(u.source.section_id, []).append(u)
    for defs in by_section.values():
        for a, b in zip(defs, defs[1:]):
            kb.relations.append(Relation("sibling", a.id, b.id, a.source.section_id))
    for sec in kb.sections:                     # un terme défini qui figure dans le titre d'une partie
        title = f" {_key(sec.title)} "
        for u in kb.units:
            if u.kind == "DEFINITION" and u.subject and len(_key(u.subject)) >= 3 and f" {_key(u.subject)} " in title \
                    and u.source.section_id != sec.id:
                kb.relations.append(Relation("parent", u.subject, sec.id, u.id))


def _stats(kb: KnowledgeBase, items: list[dict], seconds: float, originals: dict[int, str]) -> dict:
    kinds = Counter(u.kind for u in kb.units)
    blocks_with_text = {x["index"] for x in items if x["kind"] != "heading" and x["text"].strip()}
    covered = {u.source.block_index for u in kb.units}
    verbatim = sum(1 for u in kb.units if u.source.text and u.source.text in originals.get(u.source.block_index, ""))
    n = len(kb.units) or 1
    return {
        "unites": len(kb.units), "par_categorie": dict(kinds), "unknown": kinds.get("UNKNOWN", 0),
        "unknown_raisons": dict(Counter(u.signal for u in kb.units if u.kind == "UNKNOWN").most_common()),
        "sections": len(kb.sections) - 1, "listes": len(kb.lists),
        "listes_numerotees": sum(1 for lg in kb.lists if lg.ordered),
        "relations": dict(Counter(r.kind for r in kb.relations)),
        "blocs_texte": len(blocks_with_text), "blocs_couverts": len(covered & blocks_with_text),
        "trace_page": sum(u.source.page is not None for u in kb.units) / n,
        "trace_section": sum(bool(u.source.section_path) for u in kb.units) / n,
        "trace_texte_exact": verbatim / n,
        "trace_phrase_classee": sum(u.source.sentence_id is not None for u in kb.units) / n,
        "secondes": round(seconds, 4),
    }
