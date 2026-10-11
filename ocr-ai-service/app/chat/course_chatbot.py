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

import math
import os
import re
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
    "presenter", "liste", "lister", "cite", "citer", "main", "principal", "principaux", "principale"}
_MAX_PASSAGE = 700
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

    def section_openings(self, question: str) -> list[tuple[float, Passage, str]]:
        """Sections dont le TITRE est le sujet de la question (« Docker - Inconvénients »,
        « Besoin de l'intégration continue ? », « Skip-gram ») : leur début (1 à 3 phrases, texte
        exact) est souvent la meilleure réponse."""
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
            text = _opening(p)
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
        for sc, p, text in self.section_openings(question):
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
        hits, info = self.retrieve(idx, question, k)

        def done(text: str, mode: str, used: list[Passage] | None = None) -> ChatAnswer:
            found = mode != "not_found"
            srcs = _merge_sources(used or [], hits, k) if found else []
            return ChatAnswer(text, [self._source(p, sc) for p, sc in srcs], mode, found,
                              round(time.time() - t0, 2), info)

        # 1) la question porte-t-elle sur ce cours ?
        if not self._in_course(hits, info):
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
        if ext is None:
            info["reason"] = "aucune phrase du cours ne répond à la question"
            return done(self._only_in_titles(idx, question, lang) or NOT_FOUND[lang], "not_found")
        # 3) réponse rédigée par le modèle local, acceptée seulement si elle est fondée sur les extraits
        if self.use_llm:
            context = _merge_sources(used, hits, k)
            text, detail = self._llm_answer(idx, question, context, lang)
            info.update(detail)
            if text is not None and text != NOT_FOUND[lang]:
                cited = [context[c - 1][0] for c in detail.get("cited", []) if 1 <= c <= len(context)]
                return done(text, "llm", cited or [p for p, _ in context])
            if text == NOT_FOUND[lang]:                # le modèle ne trouve pas : passage le plus proche
                ext, used = self._extractive(idx, question, hits, lang, prefix=True, semantic=semantic,
                                             semantic_first=paraphrase)
        # 4) repli : les phrases exactes du cours
        return done(ext, "extractive", used)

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
        best = [] if semantic_first else idx.best_sentences(question, hits)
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
        lead = {"fr": "D'après le cours", "en": "According to the course"}[lang]
        if prefix:
            lead = {"fr": "Le cours ne le dit pas directement ; passage le plus proche",
                    "en": "The course does not say it directly; closest passage"}[lang]
        parts = []
        for s, pg, sec, _ in best:
            sec = sec if len(sec) <= 60 else sec[:57].rsplit(" ", 1)[0] + "…"
            where = ", ".join(x for x in ((f"p. {pg}" if pg else ""), (f"« {sec} »" if sec else "")) if x)
            parts.append(f"« {s} »" + (f" ({where})" if where else ""))
        return lead + (" : " if lang == "fr" else ": ") + " ".join(parts), [p for *_, p in best]

    # ── réponse rédigée par le modèle local, puis vérifiée ─────────────────
    def _llm_answer(self, idx: CourseIndex, question: str, hits, lang: str) -> tuple[str | None, dict]:
        """(réponse, détail) ; réponse None = modèle indisponible ou réponse NON fondée -> repli extractif."""
        import httpx
        extracts = []
        for i, (p, _) in enumerate(hits, 1):
            where = ", ".join(x for x in ((f"p. {p.page}" if p.page else ""), p.section) if x)
            extracts.append(f"[{i}] ({where}) {p.text}")
        refusal = NOT_FOUND[lang]
        system = (
            f"Tu es l'assistant pédagogique du cours « {idx.title} ». Tu réponds UNIQUEMENT avec les informations "
            "des extraits du cours fournis. N'ajoute AUCUNE connaissance extérieure, aucun exemple inventé. "
            f"Si les extraits ne permettent pas de répondre, réponds exactement : « {refusal} » "
            "Termine CHAQUE phrase par le numéro de l'extrait utilisé entre crochets, par exemple : "
            "« HDFS est le système de fichiers distribué de Hadoop [1]. » N'écris pas toi-même les numéros de page. "
            f"Réponds en {'français' if lang == 'fr' else 'anglais'}, en 1 à 5 phrases claires.")
        user = ("Extraits du cours :\n" + "\n\n".join(extracts) + f"\n\nQuestion : {question}\n"
                "Réponse (chaque phrase se termine par [numéro de l'extrait]) :")
        base = getattr(self.settings, "ollama_base_url", "http://localhost:11434").rstrip("/")
        t0 = time.time()
        try:
            # même point d'accès que l'amélioration OCR (ocr_improver_service) : /api/generate
            def call(cpu: bool):
                options = {"temperature": 0, "num_ctx": 4096, "num_predict": 300}
                if cpu:
                    options["num_gpu"] = 0          # 0 couche sur la carte graphique = tout sur le processeur
                return httpx.post(f"{base}/api/generate", timeout=self.timeout, json={
                    "model": self.model, "system": system, "prompt": user, "stream": False, "options": options})
            r = call(self.force_cpu)
            if r.status_code >= 400 and "out of memory" in r.text.lower() and not self.force_cpu:
                # mémoire de la carte graphique insuffisante (« cudaMalloc failed: out of memory ») :
                # on relance sur le processeur, et on y reste pour les questions suivantes
                self.force_cpu = True
                r = call(True)
            if r.status_code >= 400:
                return None, {"llm_status": "unavailable", "llm_seconds": round(time.time() - t0, 2),
                              "llm_error": f"HTTP {r.status_code} : {r.text[:200]}"}
            text = (r.json().get("response") or "").strip()
        except Exception as e:  # noqa: BLE001  (Ollama éteint, délai dépassé)
            return None, {"llm_status": "unavailable", "llm_seconds": round(time.time() - t0, 2),
                          "llm_error": f"{type(e).__name__} : {str(e)[:200]}"}
        detail = {"llm_seconds": round(time.time() - t0, 2), "llm_model": self.model,
                  "llm_device": "processeur" if self.force_cpu else "auto"}
        if not text:
            return None, {**detail, "llm_status": "empty"}
        if _is_refusal(text, lang):
            return refusal, {**detail, "llm_status": "refused"}
        text = _clean_llm_text(text)
        texts = [p.text + " " + p.section for p, _ in hits]
        ok, check = grounded(text, texts, len(hits), idx.language)
        if not check["citations_ok"] and not re.search(r"\[\d+\]", text) \
                and check["grounding_support"] >= _MIN_SUPPORT and check["numbers_ok"]:
            # réponse fondée sur les extraits mais sans [n] (fréquent avec un petit modèle) : on
            # l'attribue nous-mêmes aux extraits qui contiennent le plus de ses mots, et on le signale
            a_terms = set(_terms(text, idx.language))
            share = [len(a_terms & set(_terms(t, idx.language))) / max(len(a_terms), 1) for t in texts]
            order = sorted(range(len(texts)), key=lambda i: -share[i])
            chosen = [i for i in order[:2] if share[i] >= 0.3] or order[:1]
            text = f"{text} " + " ".join(f"[{i + 1}]" for i in sorted(chosen))
            ok, check = grounded(text, texts, len(hits), idx.language)
            check["citation_added"] = True
        detail.update(check)
        if not ok:                          # réponse non fondée sur les extraits -> repli extractif
            return None, {**detail, "llm_status": "ungrounded", "llm_rejected_answer": text[:500]}
        detail["llm_status"] = "ok"
        detail["cited"] = sorted({int(c) for c in re.findall(r"\[(\d+)\]", text)})
        # [1] -> (p. 16) : plus lisible pour l'étudiant
        def cite(m):
            k = int(m.group(1))
            p = hits[k - 1][0] if 1 <= k <= len(hits) else None
            return f"(p. {p.page})" if p and p.page else ""
        out = re.sub(r"\s*\[(\d+)\]", lambda m: " " + cite(m) if cite(m) else "", text).strip()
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
_MIN_SUPPORT = 0.75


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
