# -*- coding: utf-8 -*-
"""Chatbot du cours : répond UNIQUEMENT à partir du fichier du cours choisi.

Chaîne (tout est local, aucune donnée du cours ne sort de la machine) :
  1. Index du cours, construit à partir de l'analyse OCR (`storage/results/<course_id>.json`) :
     les lignes OCR sont recollées en unités logiques (texte inchangé), puis groupées en passages
     (une section = titre + blocs qui suivent, ~700 caractères max) avec page et titre.
  2. Recherche des passages :
     - lexicale (toujours calculée) : BM25 sur les mots (FR/EN, sans mots vides, pluriels et
       variantes de même racine rapprochés, mots composés « k-means », « RandIndex ») + TF-IDF sur
       les n-grammes de caractères (robuste aux fautes d'OCR et aux accents) ;
     - RAG LlamaIndex (`vector_index.py`, si llama-index-core est installé) : embeddings locaux
       (Ollama) sauvegardés dans le VectorStore par défaut de LlamaIndex, recherche dense ou
       hybride (QueryFusionRetriever) ; modèle, découpage, méthode et nombre de passages choisis
       par `optimize_rag.py`. Si Ollama ou l'index échoue : recherche lexicale seule.
  3. Hors cours ? Deux mesures interprétables, pondérées par la rareté des mots (IDF) :
       couverture = part des mots de la question présents dans le COURS ;
       score      = part des mots de la question présents dans le MEILLEUR PASSAGE.
     Sous les seuils (réglés par `evaluate_chatbot.py`) : « Je ne trouve pas cette information
     dans ce cours. »
  4. Phrases EXACTES du cours qui répondent le mieux : phrase de définition du sujet
     (« Dockerfile : … », « Docker est … »), début de la section dont le titre est le sujet
     (« Docker - Inconvénients »), ou phrases des meilleurs passages qui partagent le plus de mots
     rares avec la question (plan, références pénalisés).
  5. Réponse :
     - mode hybride (par défaut) : un modèle de langage LOCAL (Ollama) rédige une réponse à partir
       des SEULS passages de l'étape 4 puis retrouvés, en les citant [1], [2]… ; la réponse est
       ensuite VÉRIFIÉE (≥ 75 % de ses mots et tous ses nombres présents dans les passages,
       citations valides). Sinon -> réponse extractive ;
     - mode extractif (repli, ou Ollama éteint) : les phrases de l'étape 4, avec page et section.
       Aucune invention possible.
  Les sources (passages, pages, sections) sont toujours renvoyées avec la réponse, celles qui
  ont servi à répondre en premier.

Réglages (fichier .env, facultatifs ; voir app/core/config.py) :
  CHAT_USE_LLM=true|false   CHAT_MODEL=<modèle Ollama>   CHAT_TIMEOUT=90   CHAT_TOP_K=0 (auto)
  CHAT_RAG=auto|off (RAG LlamaIndex)   CHAT_EMBED_MODEL=<modèle d'embeddings Ollama>
  CHAT_CPU=true|false (Ollama sur le processeur ; automatique si la carte graphique manque de mémoire)
"""
from __future__ import annotations

import json
import math
import os
import queue
import re
import threading
import time
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

from app.ml.predictor import _META_SECTION          # mêmes sections « méta » que pour le quiz
from app.nlp.preprocessing import STOPWORDS, preprocess

NOT_FOUND = {"fr": "Je ne trouve pas cette information dans ce cours.",
             "en": "I cannot find this information in this course."}
# mots de la QUESTION qui ne portent pas le sujet (« qu'est-ce que », « explique », « what is »…)
_QUESTION_WORDS = {
    "quest", "qu", "quoi", "quel", "quelle", "quels", "quelles", "comment", "pourquoi", "combien", "explique",
    "expliquer", "expliquez", "definir", "defini", "definition", "signifie", "signification", "veut", "dire",
    "cours", "parle", "parler", "donne", "donner", "decris", "decrire", "resume", "resumer", "role", "sert",
    "servir", "exemple", "exemples", "what", "which", "how", "why", "explain", "define", "definition", "mean",
    "meaning", "means", "course", "describe", "tell", "give", "role", "used", "use", "does", "example",
    "examples", "please", "stp", "svp", "peux", "pouvez", "can", "could", "estce", "difference", "entre",
    "compare", "comparer", "comparaison", "versus", "vs", "between", "differ", "principe", "concept", "notion",
    "concept", "idee", "idea", "work", "works", "working", "fonctionne", "fonctionnement", "marche", "existe",
    "existent", "exister", "exist", "exists", "sont", "faut", "trouve", "trouver", "mentionne", "presente",
    "presenter", "liste", "lister", "cite", "citer", "main", "principal", "principaux", "principale",
    # mots familiers ou tapés sans accent (« ça » écrit « ca ») : sans eux, « ca » comptait comme un mot
    # du SUJET absent du cours, faisait chuter la couverture (MapReduce : 1.0 -> 0.42) et la réponse était refusée
    "ca", "cela", "ceci", "cest", "koi", "kesako", "pk", "pq", "pourkoi", "cad", "truc", "machin",
    "voila", "alors", "donc", "aussi", "merci", "bonjour", "salut", "hein", "ok", "okay"}
_MAX_PASSAGE = 700
# Familles de synonymes des mots qui reviennent dans les questions des apprenants. Un mot de la
# question ABSENT du cours est complété par les membres de sa famille PRÉSENTS dans le cours :
# « Quels sont les atouts de Hadoop ? » trouve la section « Avantages » ; « points faibles » trouve
# « Inconvénients ». Formes normalisées comme `_terms` (minuscules, sans accents, sans pluriel).
_SYNONYM_FAMILIES = [
    {"avantage", "atout", "benefice", "interet", "fort", "force", "merite", "apport",
     "advantage", "benefit", "strength", "pro"},
    {"inconvenient", "limite", "limitation", "defaut", "faiblesse", "faible", "desavantage",
     "drawback", "disadvantage", "weakness", "limit", "con", "shortcoming"},
    {"etape", "phase", "stade", "step", "stage"},
    {"composant", "constituant", "element", "brique", "module", "component", "building"},
    {"objectif", "but", "finalite", "goal", "objective", "aim", "purpose"},
    {"caracteristique", "propriete", "particularite", "feature", "characteristic", "property"},
    {"type", "categorie", "sorte", "famille", "kind", "category", "variety"},
    {"risque", "danger", "menace", "risk", "threat"},
    {"outil", "logiciel", "tool", "software"},
    {"defi", "enjeu", "challenge", "difficulte", "difficulty"},
    {"metier", "profession", "poste", "job", "role"},
]
_SYNONYMS = {w: fam for fam in _SYNONYM_FAMILIES for w in fam}
# Questions qui demandent une LISTE : la réponse doit reprendre tous les éléments, pas une phrase
_LIST_Q = re.compile(r"(?i)\b(?:quel(?:le)?s\s+sont|quels?\s+(?:outils|types|étapes|composants|avantages|"
                     r"inconvénients|risques|défis|limites)|liste[rz]?|énum[èé]r|citez?|what\s+are\s+the|"
                     r"which\s+(?:are|tools|types|steps|components))\b")
# seuils « hors cours », choisis par balayage sur le jeu automatique (app/chat/evaluate_chatbot.py) :
_MIN_COVERAGE = 0.5      # part (pondérée par la rareté) des mots de la question présents dans le COURS
_MIN_SCORE = 0.5         # … et présents dans le MEILLEUR PASSAGE retrouvé
_SENT_SPLIT = re.compile(r"(?<=[.!?;])\s+(?=[A-ZÀ-Ý«\"(])")


def _strip_accents(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


def _norm_term(w: str) -> str | None:
    w = _strip_accents(w.lower())
    if not w.isalnum() or w in _QUESTION_WORDS or w in STOPWORDS:
        return None
    if len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
        w = w[:-1]
    return w


def _terms(text: str, lang: str = "") -> list[str]:
    """Mots porteurs de sens : minuscules, sans accents, sans mots vides, pluriel simple retiré.
    Un mot composé (« skip-gram ») donne ses parties ET sa forme collée (« skipgram »)."""
    out = []
    for w in preprocess(text or "", lang).content:
        parts = [x for x in re.split(r"[-_/.']", w) if x] if not w.isalnum() else [w]
        kept = [t for t in (_norm_term(x) for x in parts) if t and (len(t) > 1 or t.isdigit())]
        out += kept
        if len(parts) > 1:                       # « k-means » -> « kmean », « skip-gram » -> « skipgram »
            joined = _norm_term("".join(parts))
            if joined and len(joined) > 2:
                out.append(joined)
    return out


def question_language(question: str, default: str = "fr") -> str:
    toks = re.findall(r"[a-zà-ÿ']+", question.lower())
    fr = sum(t in {"le", "la", "les", "est", "que", "qu'est-ce", "quoi", "des", "une", "un", "du", "pourquoi",
                   "comment", "quel", "quelle", "quels", "quelles", "qui", "c'est", "et", "dans", "sur", "avec",
                   "de", "en", "au", "aux", "ce", "cette", "ces", "combien", "l'", "d'", "qu'", "t", "on", "il",
                   "sont"} for t in toks)
    fr += 2 * bool(re.search(r"[éèêàùçôî]", question.lower()))
    en = sum(t in {"the", "is", "what", "are", "of", "an", "why", "how", "which", "in", "on", "with",
                   "does", "do", "who", "when", "where", "can", "should", "there"} for t in toks)
    return "en" if en > fr else ("fr" if fr > en else default)


_DEFINITIONAL_Q = re.compile(r"(?i)qu'?est[- ]ce qu|c'est quoi|que (?:signifie|désigne|veut dire)|définition|"
                             r"^\s*(?:définis|définir|définissez)\b|\bwhat (?:is|are|does)\b|\bdefine\b|\bmeaning\b")
# « X : définition », « X est / sont / désigne … », « X is / are / refers to … »
_DEF_SENT = re.compile(r"^\s*(?:[-–•→○▪]\s*)?(?P<head>[^:.;]{1,70}?)\s*(?::(?!//)|\s(?:est|sont|désigne|désignent|"
                       r"représente|consiste|permet|is|are|refers to|means)\s)")
_ANAPHORA = re.compile(r"(?i)^\W*(?:[\w’']+[ ,]+){0,2}(?:ce terme|ce concept|il|elle|ils|elles|cela|ceci|"
                      r"it|this|they|these|such)\b")
_ARTICLES = {"le", "la", "les", "l", "un", "une", "des", "du", "the", "a", "an"}
_ENUM_START = re.compile(r"^(?:[IVXLC]{1,5}|[a-hA-H]|\d{1,2})[.)]\s")     # « III. », « b. », « 2) »
_PUA = re.compile("[\ue000-\uf8ff]")
_PUA_MAP = {"\uf0e8": " → ", "\uf0e0": " → ", "\uf0d8": "• ", "\uf0a7": "• ", "\uf0fc": "✓ ", "\uf076": "• ",
            "\uf0b7": "• ", "\uf0a8": "• "}


def _sentence_like_title(text: str) -> bool:
    """« Crise du logiciel : La crise du logiciel est associée à une baisse… » (une phrase de cours
    classée comme titre) — et non un sommaire en majuscules (« Introduction: Language Models N-gram… »)."""
    words = text.split()
    if len(words) < 9 or re.match(r"^\W*(?:chapitre|chapter)\b", text, re.I):
        return False
    caps = sum(1 for w in words[1:] if w[:1].isupper())
    return caps / (len(words) - 1) < 0.3


def _pua_char(m) -> str:
    return _PUA_MAP.get(m.group(0), " ")


_TERMINAL = re.compile(r"[.!?»)]\s*$")


# ── réponse en direct (streaming) ───────────────────────────────────────────
# Pendant une question « en direct », le fil de calcul de la réponse a un « récepteur » : chaque
# événement (cours choisi, ligne en cours d'écriture, ligne vérifiée…) lui est transmis. Sans
# récepteur (question classique), _emit ne fait rien : le chatbot fonctionne comme avant.
_SINK = threading.local()


def _emit(event: dict) -> None:
    fn = getattr(_SINK, "fn", None)
    if fn is not None:
        fn(event)


def _streaming() -> bool:
    return getattr(_SINK, "fn", None) is not None


def stream_events(compute):
    """Exécute `compute()` (qui renvoie la réponse finale, un dict) dans un fil séparé et renvoie,
    au fur et à mesure, ses événements en NDJSON (un objet JSON par ligne) :
      {"type": "course", "course": {...}}   cours qui répond (assistant de la plateforme)
      {"type": "reset"}                      nouvelle rédaction : effacer le texte en cours
      {"type": "draft", "text": "..."}       ligne en cours d'écriture par le modèle (non vérifiée)
      {"type": "line", "text": "..."}        ligne terminée ET vérifiée dans les extraits du cours
      {"type": "drop"}                       ligne terminée mais NON fondée sur le cours : retirée
      {"type": "final", ...réponse...}       réponse finale vérifiée (remplace tout le texte affiché)
      {"type": "error", "message": "..."}"""
    events: queue.Queue = queue.Queue()

    def worker() -> None:
        _SINK.fn = events.put
        try:
            events.put({"type": "final", **compute()})
        except Exception as e:  # noqa: BLE001
            events.put({"type": "error", "message": f"{type(e).__name__}: {str(e)[:300]}"})
        finally:
            _SINK.fn = None
            events.put(None)

    threading.Thread(target=worker, daemon=True, name="chat-stream").start()
    while True:
        event = events.get()
        if event is None:
            break
        yield json.dumps(event, ensure_ascii=False, default=str) + "\n"


class _LiveLines:
    """Texte du modèle reçu morceau par morceau : la ligne en cours est envoyée comme brouillon,
    chaque ligne terminée est vérifiée (mots et nombres présents dans les extraits) avant d'être
    affichée définitivement. La réponse finale, vérifiée en entier, remplace ensuite tout."""

    def __init__(self, texts: list[str], hits, lang: str):
        self.src_terms = set(t for p in texts for t in _terms(p, lang))
        self.src_stems = {t[:5] for t in self.src_terms}
        self.src_raw = " ".join(texts)
        self.hits, self.lang = hits, lang
        self.buf = ""
        self.last_draft = ""

    def _display(self, text: str) -> str:
        def cite(m):
            k = int(m.group(1))
            p = self.hits[k - 1][0] if self.hits and 1 <= k <= len(self.hits) else None
            return f" (p. {p.page})" if p is not None and p.page else ""
        text = re.sub(r"[ \t]*\[(\d+)\]", cite, text)
        text = re.sub(r"\s*\[\d*$", "", text)                     # « [1 » pas encore terminé
        return re.sub(r"(\(p\. \d+\))(?:\s*\1)+", r"\1", text).strip()

    def feed(self, piece: str) -> None:
        self.buf += piece
        while "\n" in self.buf:
            line, self.buf = self.buf.split("\n", 1)
            self._finish(line)
        draft = self._display(self.buf)
        if draft != self.last_draft:
            self.last_draft = draft
            _emit({"type": "draft", "text": draft})

    def flush(self) -> None:
        if self.buf.strip():
            self._finish(self.buf)
        self.buf = ""

    def _finish(self, line: str) -> None:
        self.last_draft = ""
        if not line.strip():
            return
        support, numbers_ok, n_words = _unit_support(line, self.src_terms, self.src_stems, self.src_raw, self.lang)
        intro = line.rstrip().endswith(":") and n_words <= 6
        if intro or (support >= _MIN_UNIT_SUPPORT and numbers_ok):
            _emit({"type": "line", "text": self._display(line)})
        else:
            _emit({"type": "drop"})


@dataclass
class Passage:
    idx: int
    section: str
    page: int | None
    text: str
    chapter: str = ""
    sentences: list[tuple[str, int | None]] = field(default_factory=list)
    lines: list[tuple[str, int | None]] = field(default_factory=list)    # unités logiques (texte exact)


class CourseIndex:
    """Index de recherche d'UN cours (BM25 mots + TF-IDF caractères)."""

    def __init__(self, analysis: dict):
        self.course_id = analysis.get("course_id") or ""
        self.title = analysis.get("title") or (analysis.get("metadata") or {}).get("filename") or ""
        # résumé du cours et fichier d'origine : servent à l'assistant de la plateforme
        # (question sur un cours entier ; même PDF publié dans plusieurs cours)
        self.summary = analysis.get("short_summary") or ""
        self.filename = (analysis.get("metadata") or {}).get("filename") or ""
        self.language = (analysis.get("language") or "fr")[:2]
        blocks = analysis.get("structured_content") or []
        self.passages = self._passages(blocks)
        self.titles = [(u["text"], u["page"]) for u in self._units(blocks) if u["title"]]
        self.doc_terms = [_terms(f"{p.chapter} {p.section} {p.text}", self.language) for p in self.passages]
        self.vocab = set(t for d in self.doc_terms for t in d)
        n = len(self.doc_terms) or 1
        df = Counter(t for d in self.doc_terms for t in set(d))
        self.idf = {t: math.log(1 + (n - c + 0.5) / (c + 0.5)) for t, c in df.items()}
        self.idf_unseen = math.log(1 + (n + 0.5) / 0.5)      # poids d'un mot absent du cours
        self.avgdl = sum(len(d) for d in self.doc_terms) / n if self.doc_terms else 1.0
        texts = [_strip_accents(f"{p.section} {p.text}".lower()) for p in self.passages]
        self.char_vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True, min_df=1)
        self.char_mat = self.char_vec.fit_transform(texts) if texts else None

    # ── construction des passages ───────────────────────────────────────────
    @staticmethod
    def _units(blocks: list[dict]) -> list[dict]:
        """Lignes OCR -> unités logiques (le texte n'est jamais modifié, seulement recollé) :
        - une ligne de paragraphe SANS puce qui prolonge une ligne non terminée (pas de « . ! ? »)
          ou qui commence par une minuscule est la suite de la ligne précédente (même page) ;
        - une ligne qui commence par une numérotation (« III. », « b. », « 2) ») est un nouvel élément ;
        - les titres (chapitre / sous-chapitre) ouvrent une nouvelle section ; un « titre » long
          (≥ 9 mots, souvent une phrase de contenu mal classée par l'OCR) est AUSSI gardé comme texte ;
        - les symboles de police Wingdings (zone Unicode privée, ex. « \uf0e8 ») deviennent « → » / « • »."""
        units: list[dict] = []
        chapter = section = ""
        for b in blocks:
            text = re.sub(r"\s+", " ", _PUA.sub(_pua_char, str(b.get("content") or ""))).strip()
            btype = str(b.get("type") or "")
            if not text or btype == "image" or text in ("[Définition]", "[Definition]"):
                continue
            pg = b.get("page") if isinstance(b.get("page"), int) else None
            if "title" in btype:
                if btype.startswith("chapter"):
                    chapter, section = text[:120], text[:120]
                else:
                    section = text[:120]
                units.append({"title": True, "text": text, "page": pg, "chapter": chapter, "section": section})
                if _sentence_like_title(text):
                    units.append({"title": False, "text": text, "page": pg, "indent": 0, "chapter": chapter,
                                  "section": section, "list": False})
                continue
            indent = int(b.get("indent_level") or 0)
            prev = units[-1] if units else None
            if (prev and not prev.get("title") and prev["page"] == pg and not b.get("marker")
                    and btype == "paragraph" and len(prev["text"]) < 600 and not _ENUM_START.match(text)
                    and (not _TERMINAL.search(prev["text"]) or text[:1].islower())):
                prev["text"] += " " + text
                continue
            units.append({"title": False, "text": text, "page": pg, "indent": indent,
                          "chapter": chapter, "section": section, "list": btype == "list"})
        return units

    @classmethod
    def _passages(cls, blocks: list[dict]) -> list[Passage]:
        units = cls._units(blocks)
        out: list[Passage] = []
        buf: list[dict] = []

        def flush():
            nonlocal buf
            body = [u for u in buf if not u["title"]]
            if body:
                first = body[0]
                p = Passage(len(out), first["section"], first["page"], " ".join(u["text"] for u in body),
                            chapter=first["chapter"], lines=[(u["text"], u["page"]) for u in body])
                for k, u in enumerate(body):
                    parts = [x.strip() for x in _SENT_SPLIT.split(u["text"]) if x.strip()]
                    # « On distingue deux catégories : » + ce qui suit (sous-puces, lignes suivantes) =
                    # une seule unité de réponse ; le texte est recollé tel quel, puces « • » entre les éléments
                    if parts and parts[-1].endswith(":"):
                        kids = []
                        for v in body[k + 1:]:
                            if v.get("indent", 0) < u.get("indent", 0) or len(kids) == 8 \
                                    or (kids and v.get("indent", 0) == u.get("indent", 0) and v.get("list")
                                        and u.get("list") and v["text"].rstrip().endswith(":")):
                                break
                            kids.append(v["text"])
                        if kids:
                            parts[-1] = parts[-1] + " " + " • ".join(kids)
                    for x in parts:
                        if len(x.split()) >= 3 or ":" in x:
                            p.sentences.append((x, u["page"]))
                out.append(p)
            buf = []

        for u in units:
            if u["title"]:
                flush()
                continue
            if buf and sum(len(v["text"]) for v in buf) + len(u["text"]) > _MAX_PASSAGE:
                flush()
            buf.append(u)
        flush()
        return out

    # ── recherche ───────────────────────────────────────────────────────────
    def _bm25(self, q: list[str], k1: float = 1.5, b: float = 0.75) -> np.ndarray:
        scores = np.zeros(len(self.passages))
        for i, d in enumerate(self.doc_terms):
            tf = Counter(d)
            dl = len(d) or 1
            for t in set(q):
                if t in tf:
                    f = tf[t]
                    scores[i] += self.idf.get(t, 0.0) * f * (k1 + 1) / (f + k1 * (1 - b + b * dl / self.avgdl))
        return scores

    def query_groups(self, question: str) -> list[list[str]]:
        """Mots de la question, rapprochés du vocabulaire du cours ; un groupe par mot :
        - un mot absent mais de même racine que des mots du cours (préfixe commun ≥ 6 lettres, qui ne
          laisse que la fin des mots) est remplacé par ces formes : « evaluated » -> « evaluation »,
          « evaluate » ;
        - deux mots consécutifs écrits collés dans le cours sont cherchés collés :
          « Rand index » -> « randindex »."""
        raw = _terms(question, self.language)
        groups: list[list[str]] = []
        for t in dict.fromkeys(raw):
            # mot absent du cours mais synonyme d'un mot du cours (« atouts » / « avantages »)
            if t not in self.vocab and t in _SYNONYMS:
                syn = sorted(w for w in _SYNONYMS[t] if w in self.vocab and w != t)
                if syn:
                    groups.append(syn[:3])
                    continue
            if t in self.vocab or len(t) < 6 or t.isdigit():
                groups.append([t])
                continue
            # même racine : « evaluated » / « evaluation » oui ; « dockerfile » / « docker » non
            def common(v: str) -> int:
                return len(os.path.commonprefix([v, t]))
            same_root = sorted((v for v in self.vocab if v[:6] == t[:6] and common(v) >= len(t) - 3
                                and common(v) >= len(v) - 4), key=lambda v: (-common(v), len(v)))
            groups.append(same_root[:3] or [t])
        glued = [(a, b) for a, b in zip(raw, raw[1:]) if a + b in self.vocab and a + b not in raw]
        drop = {x for a, b in glued for x in (a, b) if x not in self.vocab}
        return [g for g in groups if g[0] not in drop] + [[a + b] for a, b in glued]

    def query_terms(self, question: str) -> list[str]:
        return list(dict.fromkeys(t for g in self.query_groups(question) for t in g))

    def _group_share(self, groups: list[list[str]], present) -> float:
        """Part des mots de la question (pondérée par leur rareté) pour lesquels `present(mot)`.
        Un mot ABSENT du cours pèse comme le mot le plus rare : « 3V du Big Data » dans un cours
        où « 3V » n'apparaît pas -> part faible, même si « big » et « data » y sont partout."""
        if not groups:
            return 0.0
        w = [max((self.idf[t] for t in g if t in self.idf), default=self.idf_unseen) for g in groups]
        got = sum(wi for wi, g in zip(w, groups) if any(present(t) for t in g))
        return got / sum(w)

    def coverage(self, groups: list[list[str]]) -> float:
        return self._group_share(groups, lambda t: t in self.vocab)

    def definitions(self, question: str) -> list[tuple[Passage, str, int | None]]:
        """Phrases du cours qui DÉFINISSENT le sujet de la question (« X : … », « X est … »)."""
        if not _DEFINITIONAL_Q.search(question):
            return []
        q = set(self.query_terms(question))
        if not q:
            return []
        out = []
        for p in self.passages:
            # une ligne du plan (« II. Génie logiciel : Définition ») n'est pas une définition
            if _META_SECTION.search(p.section or "") and not (q & set(_terms(p.section, self.language))):
                continue
            for s, pg in p.sentences:
                m = _DEF_SENT.match(s)
                if not m or "http" in s[:80] or len(s[m.end():].split()) < 3:
                    continue
                head_list = _terms(m.group("head"), self.language)
                head = set(head_list)
                words = [w.split("'")[-1].split("’")[-1] for w in re.findall(r"[\w'’-]+", m.group("head"))]
                words = [w for w in words if w.lower() not in _ARTICLES]
                first = _norm_term(words[0]) if words else None
                w_q = sum(self.idf.get(t, 0.0) for t in q) or 1.0
                if (head and first in q and len(head - q) <= 1
                        and sum(self.idf.get(t, 0.0) for t in head & q) / w_q >= 0.6):
                    # la phrase suivante qui reprend le sujet (« Il désigne aussi… », « Ce terme… ») la complète
                    k = [x for x, _ in p.sentences].index(s)
                    nxt = p.sentences[k + 1][0] if k + 1 < len(p.sentences) else ""
                    if nxt and _ANAPHORA.match(nxt):
                        s = f"{s} {nxt}"
                    out.append((p, s, pg))
        return out

    def lexical_scores(self, question: str) -> np.ndarray:
        """Score lexical de chaque passage : 0,7 × BM25 + 0,3 × n-grammes de caractères (+ 0,5 si le
        passage contient une définition du sujet). Sert aussi de « retriever » BM25 au RAG LlamaIndex."""
        q = self.query_terms(question)
        if not self.passages or not q:
            return np.zeros(len(self.passages))
        bm = self._bm25(q)
        bm_n = bm / bm.max() if bm.max() > 0 else bm
        qv = self.char_vec.transform([_strip_accents(question.lower())])
        ch = (self.char_mat @ qv.T).toarray().ravel()
        ch_n = ch / ch.max() if ch.max() > 0 else ch
        hybrid = 0.7 * bm_n + 0.3 * ch_n
        # passage qui contient une DÉFINITION du sujet demandé : placé en tête
        for p, _, _ in self.definitions(question):
            hybrid[p.idx] += 0.5
        return hybrid

    def search(self, question: str, top_k: int = 4) -> tuple[list[tuple[Passage, float]], dict]:
        groups = self.query_groups(question)
        q = [t for g in groups for t in g]
        info = {"query_terms": q, "coverage": 0.0, "top_score": 0.0}
        if not self.passages or not q:
            return [], info
        info["coverage"] = round(self.coverage(groups), 3)
        hybrid = self.lexical_scores(question)
        order = np.argsort(-hybrid)[:top_k]
        # score du meilleur passage (pour décider « hors cours ») : part des mots de la question,
        # pondérée par leur rareté, que contient le meilleur des passages retrouvés
        info["top_score"] = round(max((self._group_share(groups, set(self.doc_terms[i]).__contains__)
                                       for i in order), default=0.0), 3)
        return [(self.passages[i], float(hybrid[i])) for i in order if hybrid[i] > 0], info

    def section_openings(self, question: str, full: bool = False) -> list[tuple[float, Passage, str]]:
        """Sections dont le TITRE est le sujet de la question (« Docker - Inconvénients »,
        « Besoin de l'intégration continue ? », « Skip-gram ») : leur début (1 à 3 phrases, texte
        exact) est souvent la meilleure réponse. `full` (question qui demande une LISTE : « Quels sont
        les atouts de Hadoop ? ») : la section ENTIÈRE, pour donner tous les éléments de la liste."""
        q = set(self.query_terms(question))
        w = sum(self.idf.get(t, 0.0) for t in q)
        out, seen = [], set()
        for p in self.passages:
            if p.section in seen or not q or not w:
                continue
            seen.add(p.section)
            st = set(_terms(p.section, self.language))
            if not st:
                continue
            got = sum(self.idf.get(t, 0.0) for t in q & st)
            # page de garde (« Chapitre 3 : La livraison continue - Docker » suivi de l'école, du bureau…)
            if p.page == 1 or re.match(r"(?i)\W*(?:chapitre|chapter|chap\.?)\s*\d", p.section):
                continue
            if got / w < 0.7 or (_META_SECTION.search(p.section) and not q & st - {"cours", "course"}):
                continue
            text = _section_text(self, p) if full else _opening(p)
            if len(set(_terms(text, self.language)) - q) >= 2:
                out.append((got / w * (0.5 + 0.5 * len(q & st) / len(st)), p, text))
        return sorted(out, key=lambda x: -x[0])[:2]

    def best_sentences(self, question: str, hits: list[tuple[Passage, float]], n: int = 2
                       ) -> list[tuple[str, int | None, str, Passage]]:
        """Les phrases EXACTES du cours qui répondent le mieux : (phrase, page, section, passage)."""
        q = set(self.query_terms(question))
        qw = sum(self.idf.get(t, 0.0) for t in q) or 1.0
        cands = []
        # 1) une phrase qui DÉFINIT le sujet (« X : … », « X est … »)
        for p, s, pg in self.definitions(question):
            cands.append((3.0 - 0.001 * len(s), s, pg, p.section, p))
        # 2) le début d'une section dont le titre est le sujet
        for sc, p, text in self.section_openings(question, full=bool(_LIST_Q.search(question))):
            cands.append((1.3 * sc, text, p.page, p.section, p))
        # 3) les phrases des meilleurs passages qui partagent le plus de mots (rares) avec la question
        for rank, (p, ps) in enumerate(hits[:5]):
            sec_terms = set(_terms(p.section, self.language))
            # plan, références, « pour aller plus loin »… pénalisés, sauf si la question porte dessus
            # (« Quels sont les objectifs du cours ? », « Comment le cours est-il évalué ? »)
            meta = bool(_META_SECTION.search(p.section or "")) and not (q & sec_terms)
            for s, pg in p.sentences or [(p.text, p.page)]:
                terms = _terms(s, self.language)
                st = set(terms)
                overlap = sum(self.idf.get(t, 0.0) for t in q & st) / qw
                # une phrase qui ne fait que répéter les mots de la question (titre de plan,
                # « Inconvénients de Hadoop ») n'apprend rien à l'étudiant
                if not overlap or not (st - q):
                    continue
                if meta:
                    continue          # une ligne du plan (« Langages de requête Hadoop ») n'explique rien
                overlap += 0.3 * sum(self.idf.get(t, 0.0) for t in (q & sec_terms) - st) / qw
                if q & set(terms[:4]):
                    overlap += 0.2                     # le sujet de la question est le sujet de la phrase
                if "http" in s:
                    overlap -= 0.5
                cands.append((overlap + 0.1 * ps - 0.03 * rank, s, pg if pg is not None else p.page, p.section, p))
        cands.sort(key=lambda x: -x[0])
        out: list[tuple[str, int | None, str, Passage]] = []
        for sc, s, pg, sec, p in cands:
            if any(s in o or o in s for o, _, _, _ in out) or (out and sc < 0.6 * cands[0][0]):
                continue
            out.append((s, pg, sec, p))
            if len(out) == n:
                break
        return out


_INDEX_CACHE: dict[str, tuple[float, CourseIndex]] = {}


def load_index(course_id: str, results_dir: Path) -> CourseIndex:
    import json
    path = results_dir / f"{course_id}.json"
    if not path.exists():
        raise FileNotFoundError(f"Analyse introuvable pour le cours {course_id}")
    mtime = path.stat().st_mtime
    cached = _INDEX_CACHE.get(course_id)
    if cached and cached[0] == mtime:
        return cached[1]
    idx = CourseIndex(json.loads(path.read_text(encoding="utf-8")))
    idx.course_id, idx.source_mtime = course_id, mtime      # utilisés par l'index vectoriel sauvegardé
    _INDEX_CACHE[course_id] = (mtime, idx)
    return idx


@dataclass
class ChatAnswer:
    answer: str
    sources: list[dict]
    mode: str                 # "llm" | "extractive" | "not_found"
    found: bool
    seconds: float
    detail: dict = field(default_factory=dict)


class CourseChatbot:
    def __init__(self, results_dir: Path | None = None, use_llm: bool | None = None):
        from app.core.config import settings
        self.settings = settings
        self.results_dir = results_dir or Path(settings.results_dir)
        self.use_llm = use_llm if use_llm is not None else bool(getattr(settings, "chat_use_llm", True))
        self.model = getattr(settings, "chat_model", None) or getattr(settings, "ollama_model", "llama3.2:latest")
        self.timeout = int(getattr(settings, "chat_timeout", 90))
        self.top_k = int(getattr(settings, "chat_top_k", 0) or 4)
        # True = Ollama sur le processeur (CHAT_CPU=true, ou automatiquement après un manque de
        # mémoire de la carte graphique)
        self.force_cpu = bool(getattr(settings, "chat_cpu", False))
        # Recherche des passages : RAG vectoriel LlamaIndex (embeddings locaux sauvegardés) si
        # llama-index-core est installé (CHAT_RAG=auto), sinon recherche lexicale seule
        from app.chat.vector_index import VectorRAG
        self.rag = VectorRAG.from_settings(settings)
        if self.rag is not None:      # nombre de passages choisi par optimize_rag, sauf CHAT_TOP_K
            self.top_k = int(getattr(settings, "chat_top_k", 0) or self.rag.cfg.get("top_k", 4))

    @staticmethod
    def _source(p: Passage, score: float) -> dict:
        return {"type": "course_passage", "title": p.section or None, "content": p.text, "page": p.page,
                "confidence": round(score, 3)}

    # ── API ────────────────────────────────────────────────────────────────
    def search(self, course_id: str, query: str, top_k: int = 5) -> list[dict]:
        idx = load_index(course_id, self.results_dir)
        hits, _ = self.retrieve(idx, query, top_k)
        return [self._source(p, s) for p, s in hits]

    def retrieve(self, idx: CourseIndex, question: str, k: int) -> tuple[list[tuple[Passage, float]], dict]:
        """Passages qui répondent à la question + mesures pour la garde hors cours.
        Recherche lexicale toujours calculée (couverture, score) ; si le RAG LlamaIndex est actif,
        c'est lui qui ORDONNE les passages (dense / hybride), sinon ordre lexical."""
        hits, info = idx.search(question, k)
        if self.rag is None:
            info["retrieval"] = "lexicale (BM25 + n-grammes) — RAG LlamaIndex non installé ou désactivé"
            return hits, info
        try:
            vhits, dense_top = self.rag.retrieve(idx, question, k)
            info["retrieval"] = self.rag.describe()
            info["dense_top"] = round(dense_top, 3)
            return vhits, info
        except Exception:  # noqa: BLE001  (Ollama éteint, modèle d'embeddings absent…) -> lexical
            info["retrieval"] = f"lexicale (RAG vectoriel indisponible : {self.rag.last_error})"
            return hits, info

    def _in_course(self, hits, info) -> bool:
        """Garde hors cours : mots de la question présents dans le cours ET dans le meilleur passage ;
        ou, si `optimize_rag` l'a retenu, passage très proche par le SENS (cosinus ≥ seuil)."""
        if not hits:
            return False
        if info["coverage"] >= _MIN_COVERAGE and info["top_score"] >= _MIN_SCORE:
            return True
        gate = self.rag.cfg.get("dense_gate") if self.rag is not None else None
        return gate is not None and info.get("dense_top", 0.0) >= float(gate)

    def ask(self, course_id: str, question: str, top_k: int | None = None) -> ChatAnswer:
        t0 = time.time()
        k = top_k or self.top_k
        idx = load_index(course_id, self.results_dir)
        lang = question_language(question, idx.language)
        # Le modèle de langage reçoit plus de passages (_LLM_PASSAGES) que l'étudiant ne voit de
        # sources (k) : une réponse complète demande souvent la suite d'une liste ou une section
        # voisine. La garde hors cours reste calculée sur les k premiers passages, comme avant.
        k_ctx = max(k, _LLM_PASSAGES) if self.use_llm else k
        context_hits, info = self.retrieve(idx, question, k_ctx)
        if k_ctx > k:
            _, info_k = idx.search(question, k)
            info["top_score"] = info_k["top_score"]
        hits = context_hits[:k]

        def done(text: str, mode: str, used: list[Passage] | None = None) -> ChatAnswer:
            found = mode != "not_found"
            srcs = _merge_sources(used or [], hits, k) if found else []
            return ChatAnswer(text, [self._source(p, sc) for p, sc in srcs], mode, found,
                              round(time.time() - t0, 2), info)

        # 1) la question porte-t-elle sur ce cours ?
        if not self._in_course(hits, info):
            # zone grise (question reformulée, mots proches du cours) : le modèle local décide à partir
            # des extraits ; sa réponse n'est gardée que s'il répond ET qu'elle est fondée sur le cours
            if self.use_llm and context_hits and self._gray_zone(info):
                text, detail = self._llm_answer(idx, question, context_hits, lang)
                info.update(detail)
                info["gray_zone"] = True
                if text is not None and text != NOT_FOUND[lang]:
                    cited = [context_hits[c - 1][0] for c in detail.get("cited", []) if 1 <= c <= len(context_hits)]
                    return done(text, "llm", cited or [p for p, _ in context_hits[:k]])
            info["reason"] = "hors cours (mots absents du cours ou du meilleur passage)"
            return done(NOT_FOUND[lang], "not_found")
        # 2) les phrases exactes du cours qui répondent le mieux (toujours calculées : elles servent
        #    de repli ET désignent les passages à donner en premier au modèle de langage)
        semantic = self._semantic_ok(info)
        # question posée avec d'autres mots que le cours (« avantages » / « Atouts ») : acceptée par le
        # sens seulement -> les phrases réponses viennent du passage trouvé par les embeddings
        paraphrase = semantic and not (info["coverage"] >= _MIN_COVERAGE and info["top_score"] >= _MIN_SCORE)
        info["paraphrase"] = paraphrase
        ext, used = self._extractive(idx, question, hits, lang, semantic=semantic, semantic_first=paraphrase)
        if ext is None and not self.use_llm:
            info["reason"] = "aucune phrase du cours ne répond à la question"
            return done(self._only_in_titles(idx, question, lang) or NOT_FOUND[lang], "not_found")
        # 3) réponse rédigée par le modèle local, acceptée seulement si elle est fondée sur les extraits
        if self.use_llm:
            context = _merge_sources(used, context_hits, k_ctx)
            text, detail = self._llm_answer(idx, question, context, lang)
            info.update(detail)
            if text is not None and text != NOT_FOUND[lang]:
                cited = [context[c - 1][0] for c in detail.get("cited", []) if 1 <= c <= len(context)]
                return done(text, "llm", cited or [p for p, _ in context])
            if text == NOT_FOUND[lang] and ext is not None:   # le modèle ne trouve pas : passage le plus proche
                ext, used = self._extractive(idx, question, hits, lang, prefix=True, semantic=semantic,
                                             semantic_first=paraphrase)
        if ext is None:
            info["reason"] = "aucune phrase du cours ne répond à la question"
            return done(self._only_in_titles(idx, question, lang) or NOT_FOUND[lang], "not_found")
        # 4) repli : les phrases exactes du cours
        return done(ext, "extractive", used)

    def rank_courses(self, question: str, courses: list[dict]) -> list[dict]:
        """Note chaque cours publié pour la question : couverture et score du meilleur passage (lexical),
        proximité de sens (RAG) pour les mieux placés, titre cité dans la question. Les cours qui passent
        la garde hors cours (« strict ») d'abord, puis par score. Utilisé par ask_all et par l'agent."""
        cands = []
        for c in courses:
            try:
                idx = load_index(str(c["python_course_id"]), self.results_dir)
            except (FileNotFoundError, OSError, ValueError):
                continue                       # analyse absente du service : cours ignoré
            hits, info = idx.search(question, self.top_k)
            title = c.get("title") or idx.title
            cands.append({"course": {**c, "title": title}, "idx": idx, "hits": hits, "info": info,
                          "title_match": _title_match(title, question, idx.language),
                          "lex": 0.5 * info["coverage"] + 0.5 * info["top_score"]})
        if not cands:
            return []
        cands.sort(key=lambda x: x["lex"] + 0.4 * x["title_match"], reverse=True)
        # proximité de SENS (RAG LlamaIndex) pour les cours les mieux placés seulement
        if self.rag is not None:
            for x in cands[:_ALL_DENSE]:
                try:
                    vhits, dense = self.rag.retrieve(x["idx"], question, self.top_k)
                    x["info"]["dense_top"] = round(dense, 3)
                    x["hits"] = vhits or x["hits"]
                except Exception:  # noqa: BLE001  (Ollama éteint…) -> notation lexicale seule
                    break
        for x in cands:
            x["strict"] = self._in_course(x["hits"], x["info"])
            x["gray"] = bool(x["hits"]) and self._gray_zone(x["info"])
            x["score"] = round(x["lex"] + 0.5 * x["info"].get("dense_top", 0.0) + 0.4 * x["title_match"], 3)
            # départage des ex æquo (« conteneur » présent dans plusieurs cours) : part des passages du
            # cours qui parlent du sujet — le cours Docker en parle partout, un autre une seule fois
            q = set(x["info"].get("query_terms") or [])
            docs = x["idx"].doc_terms
            x["density"] = round(sum(1 for d in docs if q and q <= set(d)) / len(docs), 3) if docs else 0.0
        cands.sort(key=lambda x: (x["strict"], x["score"], x["density"]), reverse=True)
        return cands

    # ── assistant de la plateforme : une question, TOUS les cours publiés ─────
    def ask_all(self, question: str, courses: list[dict], top_k: int | None = None) -> dict:
        """Répond à une question sur l'ensemble des cours publiés (panneau « Assistant » du catalogue).

        `courses` : [{"python_course_id", "course_id", "title"}], liste fournie par le backend (seuls
        les cours PUBLIÉS y figurent). Étapes :
          1. question sur le catalogue (« quels cours parlent de Docker ? ») -> liste de cours ;
          2. chaque cours est noté avec les mêmes mesures que la garde hors cours (couverture,
             score du meilleur passage, + proximité de sens si le RAG est actif, + titre du cours
             cité dans la question) ;
          3. le cours le plus pertinent répond avec le chatbot habituel (`ask`) : même vérification,
             mêmes sources ; si sa réponse est « je ne trouve pas », le 2e cours pertinent est essayé.
        """
        t0 = time.time()
        lang = question_language(question)
        known = {"course_id": None, "python_course_id": None, "title": None}

        def reply(answer: str, mode: str, course: dict | None = None, sources: list[dict] | None = None,
                  related: list[dict] | None = None, detail: dict | None = None) -> dict:
            course = course or known
            return {"answer": answer, "mode": mode, "found": mode not in ("not_found", "no_course"),
                    "course_id": course.get("course_id"), "python_course_id": course.get("python_course_id"),
                    "course_title": course.get("title"), "sources": sources or [],
                    "related": related or [], "seconds": round(time.time() - t0, 2), "detail": detail or {}}

        courses = [c for c in courses or [] if c.get("python_course_id")]
        if not courses:
            return reply(_NO_COURSE[lang], "no_course")

        # 1) notation de chaque cours (voir rank_courses)
        cands = self.rank_courses(question, courses)
        if not cands:
            return reply(_NO_COURSE[lang], "no_course")
        ranking = [{"course_id": x["course"].get("course_id"), "title": x["course"]["title"], "score": x["score"],
                    "strict": x["strict"], "gray": x["gray"]} for x in cands[:5]]
        detail = {"ranking": ranking}

        def link(x: dict) -> dict:
            return {"course_id": x["course"].get("course_id"), "python_course_id": x["course"]["python_course_id"],
                    "title": x["course"]["title"]}

        # 2) question sur le catalogue lui-même
        if _CATALOG_Q.search(question):
            topic = [t for t in _terms(question, lang) if t not in _CATALOG_WORDS]
            if not topic:
                titles = sorted(x["course"]["title"] for x in cands)
                head = {"fr": f"La plateforme propose {len(titles)} cours :",
                        "en": f"The platform offers {len(titles)} courses:"}[lang]
                return reply(head + "\n" + "\n".join(f"- {t}" for t in titles), "catalog",
                             related=[link(x) for x in cands], detail=detail)
            # le sujet seul (« Docker ») est cherché dans chaque cours, sans les mots du catalogue
            subject = " ".join(topic)
            match = []
            for x in cands:
                h, inf = x["idx"].search(subject, self.top_k)
                if self._in_course(h, inf) or x["title_match"] >= 0.5:
                    match.append((inf["coverage"] + inf["top_score"] + x["title_match"], x))
            match = [x for _, x in sorted(match, key=lambda m: -m[0])][:5]
            if match:
                head = {"fr": "Les cours qui en parlent :", "en": "Courses that cover it:"}[lang]
                return reply(head + "\n" + "\n".join(f"- {x['course']['title']}" for x in match),
                             "catalog", related=[link(x) for x in match], detail=detail)
            return reply({"fr": "Aucun cours de la plateforme ne traite ce sujet.",
                          "en": "No course on the platform covers this topic."}[lang], "not_found", detail=detail)

        # 3) question sur un cours ENTIER, désigné par son titre (« Pourquoi étudier le cours de Génie
        #    logiciel ? », « De quoi parle le cours Hadoop ? ») : objectifs / intérêt / introduction
        named = max(cands, key=lambda x: (x["title_match"], x["score"]))
        if named["title_match"] < 0.5 and _OVERVIEW_Q.search(question):
            named = self._central_course(cands, question, lang) or named
        if (named["title_match"] >= 0.5 or named.get("central")) and _OVERVIEW_Q.search(question):
            _emit({"type": "course", "course": link(named)})
            out = self._course_overview(named, question, lang)
            if out is not None:
                text, mode, used = out
                sources = [{**self._source(p, 1.0), "course_id": named["course"].get("course_id"),
                            "course_title": named["course"]["title"]} for p in used]
                return reply(text, mode, link(named), sources, detail=detail)

        # 4) le cours le plus pertinent répond (chatbot habituel : réponse vérifiée + sources)
        tried = []
        for rank, x in enumerate(cands[:2]):
            if not (x["strict"] or (rank == 0 and (x["gray"] or x["title_match"] >= 0.5))):
                break
            _emit({"type": "course", "course": link(x)})
            ans = self.ask(str(x["course"]["python_course_id"]), question, top_k)
            tried.append({"title": x["course"]["title"], "mode": ans.mode,
                          "llm_status": ans.detail.get("llm_status")})
            if ans.found:
                # autres cours qui parlent du sujet ; un même PDF publié dans plusieurs cours
                # (copies de test) n'est proposé qu'une fois
                seen_docs = {x["idx"].filename or x["course"]["python_course_id"]}
                others = []
                for o in cands:
                    doc = o["idx"].filename or o["course"]["python_course_id"]
                    if o is not x and o["strict"] and doc not in seen_docs:
                        seen_docs.add(doc)
                        others.append(link(o))
                others = others[:3]
                sources = [{**s, "course_id": x["course"].get("course_id"), "course_title": x["course"]["title"]}
                           for s in ans.sources]
                detail.update(tried=tried, retrieval=ans.detail.get("retrieval"),
                              llm_status=ans.detail.get("llm_status"), llm_error=ans.detail.get("llm_error"))
                return reply(ans.answer, ans.mode, link(x), sources, others, detail)
        detail["tried"] = tried
        # aucun cours ne répond : on indique les cours qui parlent du sujet, s'il y en a
        near = [link(x) for x in cands if x["strict"]][:3]
        return reply(_NOT_FOUND_ALL[lang], "not_found", related=near, detail=detail)

    @staticmethod
    def _central_course(cands: list[dict], question: str, lang: str) -> dict | None:
        """Cours dont le SUJET de la question (« Docker » dans « Pourquoi je dois poursuivre le cours de
        Docker ? ») est le thème central, quand son titre ne le cite pas : plus grande part de passages
        qui en parlent (au moins 15 %)."""
        subject = [t for t in _terms(question, lang) if t not in _OVERVIEW_WORDS]
        if not subject:
            return None
        best, best_share = None, 0.0
        for x in cands:
            docs = x["idx"].doc_terms
            if not docs:
                continue
            share = sum(1 for d in docs if all(t in d for t in subject)) / len(docs)
            if share > best_share:
                best, best_share = x, share
        if best is None or best_share < 0.15:
            return None
        best["central"] = True
        return best

    @staticmethod
    def overview_passages(idx: CourseIndex) -> list[Passage]:
        """Sections qui présentent le cours entier (objectifs, intérêt, compétences visées ; sinon
        définition, avantages, introduction), dans l'ordre du cours — au plus 4."""
        picks, seen = [], set()
        for pattern in (_OVERVIEW_SECTION, _OVERVIEW_MORE):
            for p in idx.passages:
                sec = p.section or ""
                if len(picks) == 4:
                    break
                if sec in seen or p.page == 1 or not pattern.search(sec) \
                        or (_META_SECTION.search(sec) and not _OVERVIEW_SECTION.search(sec)):
                    continue
                seen.add(sec)
                t = _section_text(idx, p, 400)
                if t and not (t.rstrip().endswith(":") and len(t) < 120):   # pas un simple titre
                    picks.append(p)
        picks.sort(key=lambda p: p.idx)                 # dans l'ordre du cours
        if not picks:                     # pas de section d'objectifs : début du cours (hors page de garde)
            picks = [p for p in idx.passages if p.page != 1 and not _META_SECTION.search(p.section or "")][:2]
        return picks

    def _course_overview(self, x: dict, question: str, lang: str) -> tuple[str, str, list[Passage]] | None:
        """Réponse à une question sur le cours ENTIER : sections « Objectifs », « Intérêt de… »,
        « A la validation de ce module l'étudiant sera capable de », introduction. Le modèle local
        rédige à partir de ces sections (réponse vérifiée) ; sinon résumé du cours + débuts de sections."""
        idx = x["idx"]
        picks = self.overview_passages(idx)
        title = x["course"]["title"]
        if self.use_llm and picks:
            text, detail = self._llm_answer(idx, question, [(p, 1.0) for p in picks], lang)
            if text is not None and text != NOT_FOUND[lang]:
                cited = [picks[c - 1] for c in detail.get("cited", []) if 1 <= c <= len(picks)]
                return text, "llm", cited or picks
        summary = _clean_summary(idx.summary)
        lines = []
        for p in picks:
            t = _section_text(idx, p, 400)
            if not t:
                continue
            items = [y.strip(" •-–") for x in re.split(r"\s+•\s+", t) for y in _ITEM_SPLIT.split(x)
                     if y.strip(" •-–")]
            lines += [f"- {y}" for y in items[:-1]] + [f"- {items[-1]}" + (f" (p. {p.page})" if p.page else "")]
            if len(lines) >= 6:
                break
        if not summary and not lines:
            return None
        head = {"fr": f"Le cours « {title} »", "en": f"The course « {title} »"}[lang]
        body = (f"{head} : {summary}" if summary else head + " :")
        if lines:
            body += "\n" + {"fr": "Ce que dit le cours :", "en": "What the course says:"}[lang] + "\n" + "\n".join(lines)
        return body, "extractive", picks[:3]

    def course_context(self, idx: CourseIndex, question: str, lang: str) -> tuple[list, list, dict]:
        """Passages d'UN cours pour répondre à la question, sélectionnés comme dans `ask` :
        (passages donnés au modèle, passages montrés comme sources, mesures). `info["in_course"]` :
        garde hors cours passée ; `info["gray"]` : zone grise (le modèle décide, puis vérification)."""
        k = self.top_k
        k_ctx = max(k, _LLM_PASSAGES)
        context_hits, info = self.retrieve(idx, question, k_ctx)
        if k_ctx > k:
            _, info_k = idx.search(question, k)
            info["top_score"] = info_k["top_score"]
        hits = context_hits[:k]
        info["in_course"] = self._in_course(hits, info)
        info["gray"] = bool(context_hits) and self._gray_zone(info)
        if not info["in_course"]:
            return context_hits, hits, info
        semantic = self._semantic_ok(info)
        paraphrase = semantic and not (info["coverage"] >= _MIN_COVERAGE and info["top_score"] >= _MIN_SCORE)
        # passages des phrases qui répondent le mieux en premier (même ordre que la réponse classique)
        _, used = self._extractive(idx, question, hits, lang, semantic=semantic, semantic_first=paraphrase)
        return _merge_sources(used, context_hits, k_ctx), hits, info

    @staticmethod
    def _gray_zone(info: dict) -> bool:
        """Question proche du cours sans passer la garde stricte : mots en partie présents dans le cours
        ET dans le meilleur passage (≥ 0,3 chacun), ou passage assez proche par le sens (cosinus ≥ 0,45).
        Réglage (evaluate_chatbot) : 28 questions du cours sur 38 refusées à tort passent par le modèle,
        contre 19 hors cours sur 279 — qui doivent alors être refusées par le modèle ou par la vérification."""
        lexical = info.get("coverage", 0.0) >= _GRAY_COVERAGE and info.get("top_score", 0.0) >= _GRAY_COVERAGE
        return lexical or info.get("dense_top", 0.0) >= _GRAY_DENSE

    @staticmethod
    def _only_in_titles(idx: CourseIndex, question: str, lang: str) -> str | None:
        """Sujet présent seulement dans des TITRES (page de garde, plan) : le dire, au lieu d'un
        simple « je ne trouve pas » (ex. « livraison continue » dans le titre du chapitre Docker)."""
        q = set(idx.query_terms(question))
        if not q:
            return None
        found = [(t, pg, "titre") for t, pg in idx.titles if q <= set(_terms(t, idx.language))]
        found += [(s, pg, "plan") for p in idx.passages if _META_SECTION.search(p.section or "")
                  for s, pg in p.sentences if q <= set(_terms(s, idx.language))]
        if not found:
            return None
        t, pg, kind = found[0]
        where = f" (p. {pg})" if pg else ""
        if lang == "fr":
            lieu = f"le titre « {t} »" if kind == "titre" else f"le plan du cours (« {t} »)"
            return f"Le cours ne l'explique pas : ce sujet apparaît seulement dans {lieu}{where}, sans explication."
        lieu = f"the title « {t} »" if kind == "titre" else f"the course outline (« {t} »)"
        return f"The course does not explain it: it only appears in {lieu}{where}."

    # ── réponse extractive ─────────────────────────────────────────────────
    def _semantic_ok(self, info: dict) -> bool:
        """Le meilleur passage est-il proche de la question par le SENS (cosinus ≥ seuil retenu) ?"""
        gate = self.rag.cfg.get("dense_gate") if self.rag is not None else None
        return gate is not None and info.get("dense_top", 0.0) >= float(gate)

    def _extractive(self, idx: CourseIndex, question: str, hits, lang: str,
                    prefix: bool = False, semantic: bool = False,
                    semantic_first: bool = False) -> tuple[str | None, list[Passage]]:
        n_best = 4 if _LIST_Q.search(question) else 3
        best = [] if semantic_first else idx.best_sentences(question, hits, n=n_best)
        if not best and semantic and hits:
            # question posée avec d'autres mots que le cours (« points faibles » / « inconvénients ») :
            # le passage trouvé par les embeddings est proche par le SENS -> début de ce passage
            # (texte exact, 1 à 3 phrases)
            p = hits[0][0]
            text = _opening(p)
            if text:
                best = [(text, p.page, p.section, p)]
        if not best:
            return None, []
        lead = {"fr": "Voici ce que dit le cours", "en": "Here is what the course says"}[lang]
        if prefix:
            lead = {"fr": "Le cours ne le dit pas directement ; voici le passage le plus proche",
                    "en": "The course does not say it directly; here is the closest passage"}[lang]
        # une ligne par idée (liste à puces affichée par le front office) ; les éléments d'une
        # énumération recollés par « • » redeviennent des puces
        lines, seen = [], set()
        for s, pg, sec, _ in best:
            where = f" (p. {pg})" if pg else ""
            items = [y.strip(" •-–") for x in re.split(r"\s+•\s+", s) for y in _ITEM_SPLIT.split(x)
                     if y.strip(" •-–")]
            for i, item in enumerate(items):
                key = item.lower()
                if key in seen:
                    continue
                seen.add(key)
                lines.append(f"- {item}" + (where if i == len(items) - 1 else ""))
        return lead + (" :" if lang == "fr" else ":") + "\n" + "\n".join(lines), [p for *_, p in best]

    # ── réponse rédigée par le modèle local, puis vérifiée ─────────────────
    def _llm_answer(self, idx: CourseIndex, question: str, hits, lang: str) -> tuple[str | None, dict]:
        """(réponse, détail) ; réponse None = modèle indisponible ou réponse NON fondée -> repli extractif."""
        system, user, texts = self.course_prompt(idx, question, hits, lang)
        text, detail = self.generate(system, user, texts, hits, idx.language)
        if text is None:
            return None, detail
        return self.check(text, texts, hits, lang, idx.language, detail)

    # ── les 3 étapes de la réponse rédigée (utilisées aussi par l'agent LangGraph) ──
    def course_prompt(self, idx: CourseIndex, question: str, hits, lang: str,
                      strict: bool = False) -> tuple[str, str, list[str]]:
        """Consignes + extraits numérotés [1], [2]… donnés au modèle, et textes des extraits (vérification).
        `strict` (2e essai de l'agent après une réponse non fondée) : rester au plus près des phrases."""
        extracts, texts = [], []
        for i, (p, _) in enumerate(hits, 1):
            where = ", ".join(x for x in ((f"p. {p.page}" if p.page else ""), p.section) if x)
            body = _context_text(idx, p)
            texts.append(body + " " + p.section)
            extracts.append(f"[{i}] ({where}) {body}")
        refusal = NOT_FOUND[lang]
        list_q = bool(_LIST_Q.search(question))
        system = (
            f"Tu es l'assistant pédagogique du cours « {idx.title} ». Tu aides un apprenant à bien comprendre le cours.\n"
            "Règles :\n"
            "1. Utilise UNIQUEMENT les informations des extraits fournis. N'ajoute AUCUNE connaissance extérieure, "
            "aucun exemple ni chiffre inventé.\n"
            "2. Explique clairement et complètement, avec des phrases simples ; tu peux reformuler, mais garde les "
            "termes techniques du cours.\n"
            "3. Si la question demande plusieurs éléments (avantages, inconvénients, étapes, composants, types, "
            "outils…), donne TOUS ceux des extraits, sous forme de liste : une ligne par élément commençant par « - ».\n"
            "4. Termine CHAQUE phrase et CHAQUE ligne de liste par le numéro de l'extrait utilisé entre crochets, "
            "par exemple : « HDFS est le système de fichiers distribué de Hadoop [1]. » N'écris pas les numéros de page.\n"
            f"5. Si les extraits ne permettent pas de répondre, réponds exactement : « {refusal} »\n"
            + ("6. Ta réponse précédente contenait des informations absentes des extraits : cette fois, reprends "
               "les phrases des extraits presque mot pour mot.\n" if strict else "")
            + f"Réponds en {'français' if lang == 'fr' else 'anglais'}, en 2 à 8 phrases ou lignes de liste.")
        user = ("Extraits du cours :\n" + "\n\n".join(extracts) + f"\n\nQuestion : {question}\n"
                + ("La question demande une liste : donne tous les éléments des extraits.\n" if list_q else "")
                + "Réponse (chaque phrase ou ligne se termine par [numéro de l'extrait]) :")
        return system, user, texts

    def generate(self, system: str, user: str, texts: list[str], hits, lang: str) -> tuple[str | None, dict]:
        """Appel au modèle local (Ollama). En direct (streaming) si un récepteur est actif : chaque ligne
        est vérifiée et envoyée pendant la rédaction. (texte brut, détail) ; texte None = indisponible."""
        import httpx
        base = getattr(self.settings, "ollama_base_url", "http://localhost:11434").rstrip("/")
        t0 = time.time()
        try:
            # même point d'accès que l'amélioration OCR (ocr_improver_service) : /api/generate
            # fenêtre de contexte juste suffisante (≈ 3 caractères par jeton) : 4096 jetons suffisent
            # presque toujours ; une fenêtre plus grande demande plus de mémoire et peut faire
            # échouer le chargement du modèle (erreur HTTP 500 d'Ollama)
            need = (len(system) + len(user)) // 3 + 700 + 200
            num_ctx = 4096 if need <= 4096 else 6144

            def call(cpu: bool, ctx: int) -> tuple[int, str]:
                """(code HTTP, texte de la réponse ou message d'erreur d'Ollama)."""
                options = {"temperature": 0, "num_ctx": ctx, "num_predict": 700}
                if cpu:
                    options["num_gpu"] = 0          # 0 couche sur la carte graphique = tout sur le processeur
                payload = {"model": self.model, "system": system, "prompt": user, "options": options}
                if not _streaming():
                    resp = httpx.post(f"{base}/api/generate", timeout=self.timeout, json={**payload, "stream": False})
                    return resp.status_code, (resp.json().get("response") or "") if resp.status_code < 400 else resp.text
                # réponse en direct : Ollama envoie le texte morceau par morceau (une ligne JSON par morceau)
                with httpx.stream("POST", f"{base}/api/generate", timeout=self.timeout,
                                  json={**payload, "stream": True}) as resp:
                    if resp.status_code >= 400:
                        resp.read()
                        return resp.status_code, resp.text
                    _emit({"type": "reset"})
                    live, parts = _LiveLines(texts, hits, lang), []
                    for raw in resp.iter_lines():
                        if not raw.strip():
                            continue
                        chunk = json.loads(raw)
                        piece = chunk.get("response") or ""
                        parts.append(piece)
                        live.feed(piece)
                        if chunk.get("done"):
                            break
                    live.flush()
                    return 200, "".join(parts)
            status, body = call(self.force_cpu, num_ctx)
            if status >= 500:
                err = body.lower()
                if any(x in err for x in ("out of memory", "cuda", "vram", "gpu")) and not self.force_cpu:
                    # mémoire de la carte graphique insuffisante (« cudaMalloc failed: out of memory ») :
                    # on relance sur le processeur, et on y reste pour les questions suivantes
                    self.force_cpu = True
                    status, body = call(True, 4096)
                else:
                    # moteur d'Ollama arrêté pendant un changement de modèle (embeddings -> chat),
                    # mémoire juste : un 2e essai, avec la plus petite fenêtre, passe en général
                    time.sleep(1.5)
                    status, body = call(self.force_cpu, 4096)
            if status >= 400:
                return None, {"llm_status": "unavailable", "llm_seconds": round(time.time() - t0, 2),
                              "llm_error": f"HTTP {status} : {body[:200]}"}
            text = body.strip()
        except Exception as e:  # noqa: BLE001  (Ollama éteint, délai dépassé)
            return None, {"llm_status": "unavailable", "llm_seconds": round(time.time() - t0, 2),
                          "llm_error": f"{type(e).__name__} : {str(e)[:200]}"}
        detail = {"llm_seconds": round(time.time() - t0, 2), "llm_model": self.model,
                  "llm_device": "processeur" if self.force_cpu else "auto"}
        if not text:
            return None, {**detail, "llm_status": "empty"}
        return text, detail

    def check(self, text: str, texts: list[str], hits, lang: str, src_lang: str,
              detail: dict | None = None) -> tuple[str | None, dict]:
        """Vérification d'une réponse rédigée : refus du modèle, phrases non fondées retirées, réponse
        entière contrôlée (mots, nombres, citations). (réponse affichable, détail) ; None = non fondée.
        `hits` : passages des extraits (citations [n] -> « (p. N) ») ; None pour des données (progression)."""
        detail = dict(detail or {})
        if _is_refusal(text, lang):
            return NOT_FOUND[lang], {**detail, "llm_status": "refused"}
        text = _clean_llm_text(text)
        # phrases / lignes NON fondées sur les extraits retirées (le reste de la réponse est gardé)
        text, dropped = _keep_grounded(text, texts, src_lang)
        if not text:
            return None, {**detail, "llm_status": "ungrounded", "llm_dropped": dropped}
        ok, check = grounded(text, texts, len(texts), src_lang)
        check["dropped_sentences"] = len(dropped)
        if not check["citations_ok"] and not re.search(r"\[\d+\]", text) \
                and check["grounding_support"] >= _MIN_SUPPORT and check["numbers_ok"]:
            # réponse fondée sur les extraits mais sans [n] (fréquent avec un petit modèle) : on
            # l'attribue nous-mêmes aux extraits qui contiennent le plus de ses mots, et on le signale
            a_terms = set(_terms(text, src_lang))
            share = [len(a_terms & set(_terms(t, src_lang))) / max(len(a_terms), 1) for t in texts]
            order = sorted(range(len(texts)), key=lambda i: -share[i])
            chosen = [i for i in order[:2] if share[i] >= 0.3] or order[:1]
            text = f"{text} " + " ".join(f"[{i + 1}]" for i in sorted(chosen))
            ok, check = grounded(text, texts, len(texts), src_lang)
            check["citation_added"] = True
        detail.update(check)
        if not ok:                          # réponse non fondée sur les extraits
            return None, {**detail, "llm_status": "ungrounded", "llm_rejected_answer": text[:500]}
        detail["llm_status"] = "ok"
        detail["cited"] = sorted({int(c) for c in re.findall(r"\[(\d+)\]", text)})
        # [1] -> (p. 16) : plus lisible pour l'étudiant
        def cite(m):
            k = int(m.group(1))
            p = hits[k - 1][0] if hits and 1 <= k <= len(hits) else None
            return f"(p. {p.page})" if p and p.page else ""
        out = re.sub(r"[ \t]*\[(\d+)\]", lambda m: " " + cite(m) if cite(m) else "", text).strip()
        out = re.sub(r"(\(p\. \d+\))(?:\s*\1)+", r"\1", out)          # « (p. 15) (p. 15) » -> « (p. 15) »
        return out, detail


def _opening(p: Passage, min_chars: int = 250) -> str:
    """Début d'un passage (texte exact) : phrases jusqu'à ~250 caractères, « • » entre deux puces."""
    text = ""
    for x, _ in p.sentences or [(p.text, p.page)]:
        if x in text or "http" in x:
            continue
        sep = " " if not text or re.search(r"[.!?:;]$", text) else " • "
        text = f"{text}{sep}{x}".strip()
        if len(text) >= min_chars:
            break
    return text


def _section_text(idx: "CourseIndex", p: Passage, limit: int = 1200) -> str:
    """Section ENTIÈRE à partir du passage p (texte exact, suite de la même section comprise),
    jusqu'à ~1200 caractères : une liste (« Atouts de Hadoop ») est rendue avec tous ses éléments."""
    text, j = "", p.idx
    while j < len(idx.passages) and (j == p.idx or idx.passages[j].section == p.section):
        q = idx.passages[j]
        for x, _ in q.sentences or [(q.text, q.page)]:
            if x in text or "http" in x:
                continue
            if text and len(text) + len(x) > limit:
                return text
            sep = " " if not text or re.search(r"[.!?:;]$", text) else " • "
            text = f"{text}{sep}{x}".strip()
        j += 1
    return text


# élément d'une liste écrite en un seul paragraphe : « … défaillance. La sécurité des données : … »
_ITEM_SPLIT = re.compile(r"(?<=[.!?;])\s+(?=[A-ZÀ-Ý][^.:!?•]{2,60}\s?:\s)")


def _merge_sources(used: list[Passage], hits: list[tuple[Passage, float]], k: int) -> list[tuple[Passage, float]]:
    """Passages de la réponse d'abord (score 1.0), puis les autres passages retrouvés, sans doublon."""
    out, seen = [], set()
    for p, sc in [(p, 1.0) for p in used] + list(hits):
        if p.idx not in seen:
            seen.add(p.idx)
            out.append((p, sc))
    return out[:max(k, len(used))]


def _is_refusal(text: str, lang: str) -> bool:
    t = _strip_accents(text.lower())
    return any(k in t for k in ("ne trouve pas cette information", "cannot find this information",
                                "ne permettent pas de repondre", "not in the extracts", "pas dans les extraits"))


# mots de liaison qu'un modèle ajoute pour rédiger, sans apporter d'information
_GLUE = {"permet", "permettre", "permettent", "utilise", "utiliser", "utilisent", "ainsi", "donc", "egalement",
         "notamment", "aussi", "chaque", "selon", "cours", "extrait", "extraits", "page", "section", "consiste",
         "correspond", "represente", "designe", "appelle", "appele", "type", "forme", "partie", "allows",
         "allow", "using", "also", "thus", "therefore", "according", "called", "refers", "consists", "each"}
_MIN_SUPPORT = 0.7          # part minimale des mots de la réponse présents dans les extraits
_MIN_UNIT_SUPPORT = 0.6     # … et de chaque phrase / ligne gardée
_LLM_PASSAGES = 5           # passages donnés au modèle de langage
_CONTEXT_CHARS = 1200       # longueur max d'un extrait (passage + suite de la même section)
_GRAY_COVERAGE = 0.3        # zone grise de la garde hors cours (décision laissée au modèle + vérification)
_GRAY_DENSE = 0.45
# assistant de la plateforme (tous les cours)
_ALL_DENSE = 6              # cours les mieux placés (lexical) dont on mesure aussi la proximité de sens
_NOT_FOUND_ALL = {"fr": "Je ne trouve pas cette information dans les cours de la plateforme.",
                  "en": "I cannot find this information in the platform's courses."}
_NO_COURSE = {"fr": "Aucun cours publié n'est encore disponible pour l'assistant.",
              "en": "No published course is available to the assistant yet."}
# questions sur le CATALOGUE (« quels cours parlent de… », « liste des cours », « combien de cours »)
_CATALOG_Q = re.compile(r"(?i)\b(?:quel(?:le)?s?\s+(?:sont\s+)?(?:les\s+)?(?:cours|formations)\b|"
                        r"(?:liste|ensemble)\s+des\s+(?:cours|formations)|combien\s+de\s+(?:cours|formations)|"
                        r"(?:cours|formations)\s+(?:disponibles?|existants?|propos[ée]e?s|de\s+la\s+plate-?forme)|"
                        r"dans\s+quels?\s+cours|which\s+courses?|list\s+(?:of\s+)?(?:the\s+)?courses|"
                        r"how\s+many\s+courses)")
_CATALOG_WORDS = {"formation", "disponible", "existant", "propose", "plateforme", "plate", "forme", "ensemble",
                  "parlent", "traite", "traitent", "aborde", "abordent", "explique", "expliquent", "contient",
                  "contiennent", "platform", "available", "cover", "covers", "talk", "talks", "about", "many",
                  "list", "of", "the", "il", "ya", "y", "a", "on", "peut", "trouver", "apprendre", "learn", "atil",
                  "yatil", "aton", "there", "are", "is"}
# question sur un cours entier (objectifs, intérêt, contenu, résumé)
_OVERVIEW_Q = re.compile(
    r"(?i)pourquoi\b.{0,30}?\b(?:faut|faudrait|dois|devrais|doit|devons|devez|étudier|etudier|suivre|poursuivre|"
    r"continuer|apprendre|choisir|faire|lire|commencer|ce\s+cours|le\s+cours)|"
    r"\b(?:objectifs?|buts?|intér[êe]ts?|importance|utilité|utilite|enjeux)\b|"
    r"[àa]\s+quoi\s+(?:sert|servira|bon)|(?:ça|ca|cela)\s+sert\s+[àa]\s+quoi|en\s+quoi\s+(?:ce|le)\s+cours|"
    r"de\s+quoi\s+(?:parle|traite)|r[ée]sum[ée]|qu.est[- ]ce\s+qu.on\s+(?:y\s+)?apprend|"
    r"(?:que|qu.)\s*(?:vais|va|allons)[- ]?(?:je|t[- ]on|nous)?\s+apprendre|présente(?:[- ]moi)?\s+le|"
    r"what\s+(?:is|are)\s+the\s+(?:goals?|objectives?)|why\s+(?:should|study|learn|take|follow)|what\s+will\s+i\s+learn")
# mots de ces questions qui ne désignent pas le sujet (« pourquoi je dois poursuivre le cours de Docker »)
_OVERVIEW_WORDS = {"pourquoi", "faut", "faudrait", "dois", "doi", "devrai", "devrais", "doit", "devon", "devez", "etudier",
                   "suivre", "poursuivre", "continuer", "apprendre", "choisir", "faire", "lire", "commencer", "objectif",
                   "but", "interet", "importance", "utilite", "enjeu", "sert", "servira", "bon", "quoi", "parle",
                   "traite", "resume", "apprend", "vai", "allon", "presente", "moi", "je", "on", "nous", "ce", "cet",
                   "cette", "why", "should", "study", "learn", "take", "follow", "goal", "objective", "will"}
# sections qui présentent le cours : objectifs, intérêt, compétences visées… (en priorité) ;
# puis définition, avantages, introduction (cours sans section « Objectifs », ex. « Docker - Avantages »)
_OVERVIEW_SECTION = re.compile(r"(?i)objectif|\bbuts?\b|intér[êe]t|pourquoi|motivation|capable\s+de|compétence|"
                               r"enjeu|importance|besoin|goal|objective|why|outcome")
_OVERVIEW_MORE = re.compile(r"(?i)définition|definition|avantage|atout|bénéfice|introduction|présentation|"
                            r"qu.est[- ]ce\s+qu|advantage|benefit")
_TITLE_GENERIC = {"introduction", "intro", "chapitre", "chap", "partie", "module", "formation", "seance",
                  "generalite", "notion", "base", "fondamentaux", "essentiel", "initiation", "support", "tp", "td",
                  "lecon", "part", "chapter", "basic", "fundamental", "overview"}
_GLUE |= {"important", "importante", "principal", "principale", "plusieur", "different", "differente",
          "maniere", "facon", "exemple", "notion", "concept", "definition", "defini", "definit", "signifie",
          "explique", "role", "fonction", "utilisation", "processus", "element", "permettant", "grace",
          "afin", "ensemble", "systeme", "outil", "cela", "ceci", "voici", "suivant", "suivante", "liste",
          "point", "aspect", "comme", "mean", "means", "several", "different", "important", "main", "following"}


def _context_text(idx: "CourseIndex", p: Passage, limit: int = _CONTEXT_CHARS) -> str:
    """Texte d'un passage + la suite de la MÊME section (passages découpés à ~700 caractères) :
    une liste coupée en deux passages est donnée en entier au modèle."""
    text = p.text
    j = p.idx + 1
    while j < len(idx.passages) and idx.passages[j].section == p.section:
        nxt = idx.passages[j].text
        if len(text) + len(nxt) + 1 > limit:
            break
        text = f"{text} {nxt}"
        j += 1
    return text


def _clean_summary(summary: str, limit: int = 450) -> str:
    """Résumé du cours sans mise en forme ni phrase d'annonce (« Voici un résumé… : »), ~450 caractères."""
    text = re.sub(r"(?im)^\s*(?:voici|here is)[^\n]*:\s*$", "", summary or "")
    text = re.sub(r"\*\*|^#{1,6}\s+|^\s*[-*•]\s+", "", text, flags=re.M)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= limit:
        return text
    cut = text[:limit]
    end = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "))
    return cut[:end + 1] if end > 100 else cut.rstrip() + "…"


def _title_match(title: str, question: str, lang: str = "") -> float:
    """Part des mots du TITRE d'un cours (hors mots génériques « introduction », « chapitre »…)
    cités dans la question : « Dans le cours Docker, … » désigne le cours « Introduction à Docker »."""
    t = {w for w in _terms(title or "", lang) if w not in _TITLE_GENERIC and not w.isdigit()}
    if not t:
        return 0.0
    q = set(_terms(question, lang))
    return round(len(t & q) / len(t), 3)


_UNIT_SPLIT = re.compile(r"\n+|(?<=[.!?])\s+(?=[A-ZÀ-Ý«\"(\-])")


def _unit_support(unit: str, src_terms: set, src_stems: set, src_raw: str, lang: str) -> tuple[float, bool, int]:
    body = re.sub(r"\[\d+\]", " ", unit)
    body = re.sub(r"(?i)\(\s*p\.?\s*\d+[^)]*\)|\bp\.\s*\d+|\bpages?\s+\d+", " ", body)
    words = [t for t in _terms(body, lang) if len(t) >= 3 and t not in _GLUE]
    unsupported = [t for t in words if t not in src_terms and t[:5] not in src_stems]
    numbers_ok = all(n in src_raw for n in re.findall(r"\d+(?:[.,]\d+)?", body))
    return 1 - len(unsupported) / max(len(words), 1), numbers_ok, len(words)


def _keep_grounded(answer: str, passages: list[str], lang: str = "") -> tuple[str, list[str]]:
    """Garde les phrases / lignes de la réponse fondées sur les extraits (≥ 60 % de leurs mots, tous
    leurs nombres), retire les autres. Une phrase d'introduction courte (« Voici les avantages : »)
    est gardée si une ligne qui la suit l'est. Renvoie ("", …) si moins de la moitié est fondée."""
    src_terms = set(t for p in passages for t in _terms(p, lang))
    src_stems = {t[:5] for t in src_terms}
    src_raw = " ".join(passages)
    units = [u.strip() for u in _UNIT_SPLIT.split(answer) if u and u.strip()]
    if not units:
        return "", []
    keep, dropped, informative = [], [], 0
    for u in units:
        support, numbers_ok, n_words = _unit_support(u, src_terms, src_stems, src_raw, lang)
        intro = u.rstrip().endswith(":") and n_words <= 6
        if intro or (support >= _MIN_UNIT_SUPPORT and numbers_ok):
            keep.append((u, intro))
            informative += 0 if intro else 1
        else:
            dropped.append(u)
    if not informative or informative < 0.5 * (informative + len(dropped)):
        return "", dropped
    while keep and keep[-1][1]:            # introduction sans suite
        keep.pop()
    out = []
    for u, _ in keep:
        out.append(u if u.startswith(("-", "•", "*")) or not out else u)
    # lignes de liste sur leur propre ligne, phrases à la suite
    text = ""
    for u in out:
        if u.startswith(("-", "•", "*")) or text.endswith(":"):
            text = f"{text}\n{u}" if text else u
        else:
            text = f"{text} {u}" if text else u
    return text.strip(), dropped


def _clean_llm_text(text: str) -> str:
    """Mise en forme de la réponse du modèle, sans toucher au fond :
    « Selon [1] (p. 10, Ecosystème Hadoop), HDFS est … » -> « HDFS est … [1] »."""
    t = re.sub(r"(?i)\s*\(\s*p\.?\s*\d+[^)]*\)", "", text)                  # pages écrites par le modèle
    m = re.match(r"(?i)^\s*(?:selon|d'après|d’après|according to)\s+((?:l'|l’|les?\s+)?(?:extraits?|cours|"
                 r"course|excerpts?)?\s*(?:\[\d+\][\s,et&and]*)+)\s*,?\s*", t)
    if m:
        cites = " ".join(re.findall(r"\[\d+\]", m.group(1)))
        rest = t[m.end():]
        rest = rest[:1].upper() + rest[1:]
        first_end = re.search(r"[.!?](\s|$)", rest)
        t = (rest[:first_end.start()] + f" {cites}" + rest[first_end.start():]) if first_end and cites else rest
    return t.strip()


def grounded(answer: str, passages: list[str], n_passages: int, lang: str = "") -> tuple[bool, dict]:
    """Vérifie qu'une réponse rédigée vient des extraits (sinon elle est rejetée) :
    - ≥ 75 % de ses mots porteurs de sens apparaissent dans les extraits (même racine : les
      5 premières lettres, pour accepter « exécutée » / « exécutable », « conteneurs » / « conteneur ») ;
    - tous ses nombres apparaissent dans les extraits ;
    - elle cite au moins un extrait, et seulement des extraits existants [1..n]."""
    body = re.sub(r"\[\d+\]", " ", answer)
    # les numéros de page recopiés (« (p. 10) », « page 10 ») ne sont pas des informations du cours
    body = re.sub(r"(?i)\(\s*p\.?\s*\d+[^)]*\)|\bp\.\s*\d+|\bpages?\s+\d+", " ", body)
    src_terms = set(t for p in passages for t in _terms(p, lang))
    src_stems = {t[:5] for t in src_terms}
    src_raw = " ".join(passages)
    a_terms = [t for t in _terms(body, lang) if len(t) >= 3 and t not in _GLUE]
    unsupported = [t for t in a_terms if t not in src_terms and t[:5] not in src_stems]
    support = 1 - len(unsupported) / max(len(a_terms), 1)
    numbers = re.findall(r"\d+(?:[.,]\d+)?", body)
    numbers_ok = all(n in src_raw for n in numbers)
    cites = [int(c) for c in re.findall(r"\[(\d+)\]", answer)]
    cites_ok = bool(cites) and all(1 <= c <= n_passages for c in cites)
    ok = support >= _MIN_SUPPORT and numbers_ok and cites_ok
    return ok, {"grounding_support": round(support, 3), "unsupported_terms": sorted(set(unsupported))[:12],
                "numbers_ok": numbers_ok, "citations_ok": cites_ok, "grounded": ok}


def main() -> None:
    """Démo en terminal : python -m app.chat.course_chatbot [nom du fichier du cours] [--sans-llm]"""
    import sys
    from app.quiz.evaluate_quiz import _latest_analyses
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    courses = _latest_analyses()
    names = sorted(courses)
    if args:
        names = [n for n in names if args[0].lower() in n.lower()] or names
    if len(names) > 1:
        for i, n in enumerate(names, 1):
            print(f"  {i:2d}. {n}")
        choice = input("Numéro du cours : ").strip()
        name = names[int(choice) - 1] if choice.isdigit() and 1 <= int(choice) <= len(names) else names[0]
    else:
        name = names[0]
    bot = CourseChatbot(use_llm=False if "--sans-llm" in sys.argv else None)
    print(f"\nCours : {name}  (mode {'hybride Ollama ' + bot.model if bot.use_llm else 'extractif'})")
    print(f"Recherche : {bot.rag.describe() if bot.rag else 'lexicale (LlamaIndex non installé ou CHAT_RAG=off)'}")
    print("Pose une question (Entrée vide pour quitter).")
    while True:
        q = input("\n> ").strip()
        if not q:
            break
        a = bot.ask(courses[name].stem, q)
        print(f"\n{a.answer}\n   [{a.mode} · {a.seconds} s · couverture {a.detail.get('coverage')} · "
              f"score {a.detail.get('top_score')} · {a.detail.get('llm_status', '')}"
              + (f" · Ollama {a.detail['llm_seconds']} s sur {a.detail['llm_device']}" if a.detail.get("llm_device") else "")
              + "]")
        if a.detail.get("llm_error"):
            print(f"   Ollama : {a.detail['llm_error']}")
        if a.detail.get("llm_rejected_answer"):
            print(f"   réponse d'Ollama rejetée (non fondée sur le cours) : {a.detail['llm_rejected_answer'][:300]}")
            print(f"   pourquoi : mots présents dans le cours {a.detail.get('grounding_support')} (min 0.75), "
                  f"mots absents {a.detail.get('unsupported_terms')}, nombres ok {a.detail.get('numbers_ok')}, "
                  f"citations ok {a.detail.get('citations_ok')}")
        if a.detail.get("retrieval", "").startswith("lexicale (RAG"):
            print(f"   {a.detail['retrieval']}")
        for s in a.sources[:3]:
            print(f"   - p. {s['page']} « {s['title']} » : {s['content'][:90]}…")


if __name__ == "__main__":
    main()
