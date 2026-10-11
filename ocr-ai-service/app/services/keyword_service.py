"""Extraction des mots-clés PROPRES à un cours.

Avant : les 20 mots les plus fréquents de 5 lettres ou plus (« permet »,
« utilisation », « exemple »…), des mots génériques qui ne disent rien du cours.

Maintenant, en 4 étapes :
  1. Candidats : expressions de 1 à 4 mots (« gestion des risques »,
     « livraison continue »), sigles (KYC, CET1, CI/CD), termes définis dans le
     cours (« X : … », « X est un … ») et termes des titres de chapitres.
  2. Score : fréquence (atténuée) × répartition dans le cours, + bonus pour les
     termes de titres, les termes définis, les sigles et les expressions de
     plusieurs mots ; malus pour les mots génériques du discours pédagogique.
  3. Optionnel : pertinence sémantique avec un modèle d'embeddings (KeyBERT),
     si ENABLE_KEYBERT=true.
  4. Optionnel : le LLM local (Ollama) choisit les termes les plus
     représentatifs PARMI les candidats — il ne peut rien inventer.
Les doublons (singulier/pluriel, accents, terme inclus dans une expression
plus précise) sont fusionnés.
"""
from __future__ import annotations

import json
import math
import re
import unicodedata
from collections import Counter

import structlog

from app.core.config import settings

logger = structlog.get_logger()

_STOPWORDS = frozenset("""
le la les l un une des du de d et ou mais donc or ni car que qu qui quoi dont où ce cet cette ces c ça cela
ceci il elle ils elles on nous vous je j tu me m te t se s lui leur leurs y en au aux à dans par pour sur
sous avec sans entre vers chez son sa ses mon ma mes ton ta tes notre nos votre vos est sont été être était
étaient sera seront a ont avait avaient avoir fait faire ne pas plus moins très aussi bien comme si tout
tous toute toutes même autre autres peut peuvent doit doivent ainsi alors après avant chaque lorsque
quand puis cas lors selon afin non oui dès déjà encore toujours souvent fois quelques plusieurs
certains certaines leurs celui celle ceux celles soit sauf tel telle tels telles via etc
a an the and or but if then of to in on at by for with from into over under as is are was were be been
it its this that these those there here which who what when where why how you he she we they not no so
than too very can could may might must should will would just also such each other some any all both
more most only about between through during before after up down out
""".split())

# Mots du discours pédagogique ou trop vagues pour être un mot-clé à eux seuls.
_GENERIC = frozenset("""
cours chapitre chapitres partie parties section sections exemple exemples exercice exercices introduction
conclusion définition définitions notion notions concept concepts principe principes chose choses
élément éléments ensemble utilisation utiliser utilise utilisé utilisée permet permettre permettent
fonction fonctionnement manière façon niveau niveaux type types cas point points question questions
objectif objectifs résumé page pages figure tableau image slide diapositive suite suivant suivante
important importante importants nombre plan rôle importance base bases forme formes mise place travail
ensemble général générale généralement différent différents différentes nouveau nouvelle nouveaux
premier première second deuxième dernier dernière exemple vue vision aspect aspects domaine domaines
moyen moyens problème problèmes solution solutions avantage avantages inconvénient inconvénients
étape étapes processus système systèmes outil outils méthode méthodes modèle modèles donnée données
information informations chapter section example examples introduction overview part use using used
""".split())

# Verbes et adverbes courants : jamais en début ni en fin d'expression.
_BAD_EDGE = frozenset("""
permet permettent permettre utilise utilisent utiliser consiste consistent correspond correspondent
sert servent faut doit doivent peut peuvent devient deviennent existe existent concerne concernent
représente représentent contient contiennent présente présentent assure assurent garantit garantissent
voici voilà notamment également surtout seulement simplement exemple
""".split())

# Mots de liaison autorisés AU MILIEU d'une expression (« gestion des risques »).
_INNER = frozenset({"de", "des", "du", "d", "la", "le", "l", "à", "au", "aux", "en", "et", "of", "and"})

_WORD = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿ0-9][A-Za-zÀ-ÖØ-öø-ÿ0-9\-/+]*|[’']")
_ACRONYM = re.compile(r"\b(?:[A-Z][A-Z0-9]{1,6}(?:[/\-][A-Z0-9]{1,6})?)\b")
_ROMAN = re.compile(r"^(?:I|II|III|IV|V|VI|VII|VIII|IX|X|XI|XII)$")
_DEF_HEAD = re.compile(
    r"^\s*(?:[-•▪►*]\s*)?([A-Za-zÀ-ÿ0-9][^:\n]{1,50}?)\s*(?::|=|\s+est\s+(?:une?|le|la|l['’])|"
    r"\s+sont\s+des|\s+désigne|\s+signifie|\s+consiste\s+(?:à|en))\s",
    re.I | re.M,
)
_LEAD_ARTICLE = re.compile(r"^(?:les?|la|l['’]|un|une|des|du|the|a|an)\s*(?<=['’\s])", re.I)
_STRUCTURE_LABEL = re.compile(
    r"^(?:chapitre|partie|section|module|leçon|séance|page|slide|diapositive|figure|tableau|annexe|"
    r"exercice|chapter|part|step|étape)\s*[\dIVX]+\b", re.I)
_TITLE_NOISE = re.compile(
    r"^(?:chapitre|partie|section|module|leçon|séance|unité|chapter|part)\s*[\dIVX]+\s*[:.\-–]?\s*", re.I
)


def _norm(term: str) -> str:
    """Forme de comparaison : minuscules, sans accents, pluriel simple retiré."""
    t = unicodedata.normalize("NFKD", term.lower().replace("’", "'"))
    t = "".join(ch for ch in t if not unicodedata.combining(ch))
    words = re.sub(r"[^a-z0-9/+]+", " ", t).split()
    out = []
    for w in words:
        if len(w) > 4 and w.endswith("aux"):
            w = w[:-3] + "al"
        elif len(w) > 3 and w.endswith(("s", "x")) and not w.endswith("ss"):
            w = w[:-1]
        out.append(w)
    return " ".join(out)


class KeywordService:
    def __init__(self) -> None:
        self._model = None

    # ── API ───────────────────────────────────────────────────────────
    def extract(self, text: str, top_n: int = 15, structure: dict | None = None) -> list[str]:
        try:
            candidates = self._candidates(text or "", structure or {})
        except Exception as e:  # noqa: BLE001
            logger.warning("keywords_candidates_failed", error=str(e))
            return self._fallback_keywords(text or "", top_n)
        if not candidates:
            return self._fallback_keywords(text or "", top_n)

        ranked = sorted(candidates.values(), key=lambda c: c["score"], reverse=True)

        if settings.enable_keybert:
            ranked = self._rerank_semantic(text, ranked)

        selected = self._dedupe(ranked, limit=max(top_n * 2, 30))

        if settings.enable_ocr_improvement and len(selected) > top_n:
            refined = self._refine_with_llm(text, structure or {}, selected, top_n)
            if refined:
                return refined

        return [c["surface"] for c in selected[:top_n]]

    # ── 1-2. Candidats et score ───────────────────────────────────────
    def _candidates(self, text: str, structure: dict) -> dict[str, dict]:
        cands: dict[str, dict] = {}
        chunks = self._sections(text, structure)
        n_chunks = max(1, len(chunks))

        def add(surface: str, kind: str, chunk_idx: int | None = None, weight: float = 1.0) -> None:
            surface = re.sub(r"\s+", " ", surface.strip(" -–—:;,.()[]«»\"'’")).strip()
            if kind in ("title", "definition"):
                surface = _LEAD_ARTICLE.sub("", surface).strip()
            if _STRUCTURE_LABEL.match(surface):
                return
            if not surface or len(surface) < 2 or len(surface) > 60:
                return
            key = _norm(surface)
            if not key or _ROMAN.match(surface) or key.isdigit():
                return
            words = key.split()
            if words[0] in _STOPWORDS or words[-1] in _STOPWORDS:
                return
            if words[0] in _BAD_EDGE_NORM or words[-1] in _BAD_EDGE_NORM:
                return
            if len(words) == 1 and (key in _GENERIC or _norm(key) in _GENERIC_NORM or len(key) < 3):
                if kind != "acronym":
                    return
            c = cands.setdefault(key, {"key": key, "forms": Counter(), "freq": 0, "chunks": set(),
                                       "title": 0, "definition": 0, "acronym": kind == "acronym",
                                       "words": len(words)})
            c["forms"][surface] += 1
            if kind in ("ngram", "acronym"):
                c["freq"] += weight
                if chunk_idx is not None:
                    c["chunks"].add(chunk_idx)
            elif kind == "title":
                c["title"] += 1
            elif kind == "definition":
                c["definition"] += 1

        # n-grammes et sigles, section par section (pour mesurer la répartition)
        for idx, chunk in enumerate(chunks):
            for line in re.split(r"[\n.;:!?()\[\]«»\"“”•▪►|]+|,\s|\s[-–—]\s", chunk):
                for m in _ACRONYM.finditer(line):
                    if not _ROMAN.match(m.group(0)):
                        add(m.group(0), "acronym", idx)
                for phrase in self._ngrams(line):
                    add(phrase, "ngram", idx)

        # Termes des titres de chapitres / sous-chapitres
        for title in self._titles(structure):
            clean = _TITLE_NOISE.sub("", title).strip()
            for part in re.split(r"\s+[-–—:|]\s+|\s*:\s*|\(|\)", clean):
                part = re.sub(r"^(?:les?|la|l['’]|un|une|des|qu['’]est[- ]ce qu['’](?:une?)?)\s+", "",
                              part.strip(), flags=re.I)
                if 1 <= len(part.split()) <= 4:
                    add(part, "title")

        # Termes définis dans le cours
        for head in self._defined_terms(text, structure):
            add(head, "definition")

        # Score
        for c in cands.values():
            spread = len(c["chunks"]) / n_chunks
            freq_score = math.log1p(c["freq"]) * (0.6 + 0.8 * spread)
            bonus = 0.0
            if c["title"]:
                bonus += 1.6 + 0.4 * min(c["title"], 3)
            if c["definition"]:
                bonus += 1.8
            if c["acronym"]:
                bonus += 1.0
            if c["words"] >= 2:
                bonus += 0.4 * min(c["words"] - 1, 2)
            elif not (c["acronym"] or c["title"] or c["definition"]):
                bonus -= 0.7   # mot isolé sans autre indice : souvent trop vague
            # Un terme vu une seule fois et sans autre indice est du bruit.
            if c["freq"] <= 1 and not (c["title"] or c["definition"]):
                bonus -= 1.5
            c["score"] = freq_score + bonus
            c["surface"] = self._best_form(c["forms"])
        self._absorb(cands)
        return {k: c for k, c in cands.items() if c["score"] > 0.4}

    @staticmethod
    def _absorb(cands: dict[str, dict]) -> None:
        """Fusionne les expressions emboîtées selon leur usage réel dans le cours.

        « blanchiment » n'apparaît presque que dans « blanchiment d'argent » -> on garde
        l'expression complète. À l'inverse, « profil de risque » apparaît bien plus souvent
        que « profil de risque du client » -> on garde l'expression courte.
        """
        keys = sorted(cands, key=lambda k: len(k.split()))
        removed: set[str] = set()
        for a in keys:
            for b in keys:
                if a == b:
                    continue
                if len(b.split()) <= len(a.split()) or f" {a} " not in f" {b} ":
                    continue
                ca, cb = cands[a], cands[b]
                if cb["freq"] >= 0.8 * ca["freq"]:
                    if not (ca["title"] or ca["definition"]) or ca["acronym"] and cb["freq"] >= ca["freq"]:
                        removed.add(a)
                elif ca["acronym"] or (ca["words"] >= 2 and not (cb["title"] or cb["definition"])):
                    # Un mot isolé (« risque ») n'absorbe jamais ses expressions
                    # (« profil de risque », « pays à haut risque »).
                    removed.add(b)
        for k in removed:
            cands.pop(k, None)

    def _ngrams(self, line: str) -> list[str]:
        tokens = [t for t in _WORD.findall(line)]
        out: list[str] = []
        n = len(tokens)
        for i in range(n):
            if tokens[i] in ("'", "’"):
                continue
            for size in (1, 2, 3, 4, 5):
                j = i + size
                if j > n:
                    break
                words = tokens[i:j]
                if any(w in ("'", "’") for w in (words[0], words[-1])):
                    continue
                low = [w.lower() for w in words]
                if low[0] in _STOPWORDS or low[-1] in _STOPWORDS:
                    continue
                if low[0] in _BAD_EDGE or low[-1] in _BAD_EDGE:
                    continue
                if any(w.isdigit() for w in (low[0], low[-1])):
                    continue
                inner = low[1:-1]
                if any(w in _STOPWORDS and w not in _INNER and w not in ("'", "’") for w in inner):
                    continue
                # « la / le / l' » seulement après « de / à » (« gestion de la dette »)
                if any(w in ("la", "le", "l") and k > 0 and low[k - 1] not in ("de", "à", "d", "'", "’")
                       for k, w in enumerate(low[:-1]) if k > 0):
                    continue
                content_words = [w for w in low if w not in _INNER and w not in ("'", "’")]
                if len(content_words) > 3:
                    continue
                if size >= 2 and all(w in _GENERIC or w in _STOPWORDS or w in ("'", "’") for w in low):
                    continue
                if size == 1 and (len(low[0]) < 4 and not words[0].isupper()):
                    continue
                phrase = " ".join(words).replace(" ' ", "'").replace(" ’ ", "’")
                out.append(phrase)
        return out

    @staticmethod
    def _best_form(forms: Counter) -> str:
        # Forme la plus fréquente ; à égalité, celle qui garde les majuscules (sigles, noms propres).
        best = max(forms.items(), key=lambda kv: (kv[1], sum(ch.isupper() for ch in kv[0])))[0]
        if best.isupper() or any(ch.isupper() for ch in best[1:]):
            return best
        return best[0].upper() + best[1:] if best else best

    @staticmethod
    def _sections(text: str, structure: dict) -> list[str]:
        chapters = structure.get("chapters") or []
        parts: list[str] = []
        for ch in chapters:
            content = _attr(ch, "content") or ""
            subs = _attr(ch, "subchapters") or []
            sub_text = "\n".join((_attr(s, "content") or "") for s in subs)
            body = f"{content}\n{sub_text}".strip()
            if body:
                parts.append(body)
        if len(parts) >= 2:
            return parts
        # Sinon : découpage du texte en ~8 blocs de taille égale.
        size = max(1500, len(text) // 8)
        return [text[i:i + size] for i in range(0, len(text), size)] or [text]

    @staticmethod
    def _titles(structure: dict) -> list[str]:
        titles = []
        for ch in structure.get("chapters") or []:
            t = _attr(ch, "title")
            if t and t not in ("Introduction", "Contenu principal"):
                titles.append(t)
            for s in _attr(ch, "subchapters") or []:
                st = _attr(s, "title")
                if st and st != "Introduction":
                    titles.append(st)
        course_title = structure.get("title")
        if course_title:
            titles.append(course_title)
        return titles

    @staticmethod
    def _defined_terms(text: str, structure: dict) -> list[str]:
        heads = []
        for block in structure.get("definitions") or []:
            title = _attr(block, "title")
            content = _attr(block, "content") or ""
            if title and len(title.split()) <= 5:
                heads.append(title)
            m = _DEF_HEAD.match(content)
            if m and len(m.group(1).split()) <= 5:
                heads.append(m.group(1))
        for m in _DEF_HEAD.finditer(text[:60000]):
            head = m.group(1)
            if len(head.split()) <= 4 and not re.match(r"^(?:il|elle|ce|cela|on|nous|vous|it|this)\b", head, re.I):
                heads.append(head)
        return heads

    # ── 3. Pertinence sémantique (optionnelle) ────────────────────────
    def _rerank_semantic(self, text: str, ranked: list[dict]) -> list[dict]:
        try:
            from keybert import KeyBERT

            if self._model is None:
                self._model = KeyBERT(settings.embedding_model)
            pool = ranked[:80]
            scores = dict(self._model.extract_keywords(
                text[:20000], candidates=[c["surface"] for c in pool], top_n=len(pool)))
            max_base = max((c["score"] for c in pool), default=1.0) or 1.0
            for c in pool:
                sim = scores.get(c["surface"], 0.0)
                c["score"] = 0.6 * (c["score"] / max_base) + 0.4 * sim
            return sorted(pool, key=lambda c: c["score"], reverse=True) + ranked[80:]
        except Exception as e:  # noqa: BLE001
            logger.warning("keywords_semantic_rerank_failed", error=str(e))
            return ranked

    # ── Fusion des doublons ───────────────────────────────────────────
    @staticmethod
    def _dedupe(ranked: list[dict], limit: int) -> list[dict]:
        selected: list[dict] = []
        for c in ranked:
            key = c["key"]
            words = set(key.split())
            redundant = False
            for s in selected:
                skey = s["key"]
                if key == skey:
                    redundant = True
                    break
                # « risque » alors que « gestion des risques » est déjà retenu (ou l'inverse) :
                # on garde l'expression la plus précise, sauf pour les sigles.
                if not c["acronym"] and (f" {key} " in f" {skey} "):
                    redundant = True
                    break
                if not s["acronym"] and f" {skey} " in f" {key} " and c["score"] >= 0.8 * s["score"]:
                    selected.remove(s)
                    break
                # Expressions presque identiques (mêmes mots pleins)
                content_a = words - _INNER
                content_b = set(skey.split()) - _INNER
                if content_a and content_a == content_b:
                    redundant = True
                    break
            if not redundant:
                selected.append(c)
            if len(selected) >= limit:
                break
        return selected

    # ── 4. Choix final par le LLM, PARMI les candidats ────────────────
    def _refine_with_llm(self, text: str, structure: dict, selected: list[dict], top_n: int) -> list[str]:
        import httpx

        pool = [c["surface"] for c in selected[:30]]
        title = structure.get("title") or ""
        prompt = (
            f"Titre du cours : {title}\n\n"
            f"Extrait du cours :\n\"\"\"\n{text[:5000]}\n\"\"\"\n\n"
            f"Liste de termes candidats : {json.dumps(pool, ensure_ascii=False)}\n\n"
            f"Choisis les {top_n} termes de la liste qui représentent le mieux les notions SPÉCIFIQUES "
            "de ce cours (concepts métier, techniques, sigles, réglementations). Écarte les mots vagues "
            "ou génériques. Recopie les termes EXACTEMENT comme dans la liste, du plus important au "
            "moins important. Réponds uniquement par un tableau JSON de chaînes."
        )
        try:
            with httpx.Client(timeout=float(settings.ollama_timeout)) as client:
                res = client.post(
                    f"{settings.ollama_base_url.rstrip('/')}/api/generate",
                    json={
                        "model": settings.ollama_model,
                        "prompt": prompt,
                        "stream": False,
                        "format": "json",
                        "options": {"temperature": 0.1, "num_ctx": settings.ollama_num_ctx, "num_predict": 400},
                    },
                )
                res.raise_for_status()
                raw = res.json().get("response", "")
            data = json.loads(raw)
            if isinstance(data, dict):  # {"termes": [...]} ou {"keywords": [...]}
                data = next((v for v in data.values() if isinstance(v, list)), [])
            by_norm = {_norm(p): p for p in pool}
            chosen: list[str] = []
            for item in data if isinstance(data, list) else []:
                term = by_norm.get(_norm(str(item)))
                if term and term not in chosen:   # jamais de terme inventé
                    chosen.append(term)
            if len(chosen) < max(5, top_n // 2):
                return []
            # Complète avec les meilleurs candidats restants si besoin.
            for p in pool:
                if len(chosen) >= top_n:
                    break
                if p not in chosen:
                    chosen.append(p)
            return chosen[:top_n]
        except Exception as e:  # noqa: BLE001
            logger.warning("keywords_llm_refine_failed", error=str(e))
            return []

    # ── Repli minimal ─────────────────────────────────────────────────
    def _fallback_keywords(self, text: str, top_n: int) -> list[str]:
        words = re.findall(r"\b[A-Za-zÀ-ÿ][A-Za-zÀ-ÿ\-]{4,}\b", text.lower())
        counter = Counter(w for w in words if w not in _STOPWORDS and w not in _GENERIC)
        return [word for word, _ in counter.most_common(top_n)]


_GENERIC_NORM = frozenset(_norm(w) for w in _GENERIC)
_BAD_EDGE_NORM = frozenset(_norm(w) for w in _BAD_EDGE)


def _attr(obj, name: str):
    """Lit un champ d'un objet Pydantic (Chapter, TextBlock) ou d'un dict."""
    if isinstance(obj, dict):
        return obj.get(name)
    return getattr(obj, name, None)
