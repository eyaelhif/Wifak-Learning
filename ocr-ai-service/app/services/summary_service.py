"""Résumé des cours : COURT, STRUCTURÉ et ENRICHI.

Avant : une paraphrase très longue (« n'omets aucun point »), découpée tous les
6 000 caractères sans tenir compte des chapitres, et un résumé court calculé
sur les 16 000 premiers caractères seulement.

Maintenant :
  1. Le cours est découpé PAR CHAPITRE (structure déjà détectée par
     CourseStructureAnalyzer), les petits chapitres étant regroupés.
  2. MAP : pour chaque partie, le modèle ne garde que 2 à 4 idées essentielles
     (termes exacts, chiffres, sigles).
  3. REDUCE : un seul résumé de 180 à 260 mots, toujours sur le même plan :
        **En bref :** …
        ### Notions clés      (terme en gras + explication en une phrase)
        ### À retenir         (règles, étapes, chiffres)
        ### Points de vigilance (seulement si le cours en parle)
     enrichi avec les mots-clés et les définitions détectés dans le cours.
  4. Le résumé court (« En bref ») est tiré du résumé final : il couvre donc
     TOUT le cours, pas seulement son début.
Sans Ollama, un résumé extractif suit le même plan (titres des chapitres,
définitions du cours et phrases les plus représentatives).
"""
from __future__ import annotations

import re

import httpx
import structlog

from app.core.config import settings
from app.services.text_cleaner import TextCleaner

logger = structlog.get_logger()

_SYSTEM = (
    "Tu es un concepteur pédagogique dans une banque. Tu rédiges des résumés de cours "
    "courts, clairs et fidèles, en français. Tu n'inventes jamais d'information : tu "
    "utilises uniquement le contenu fourni, en gardant les termes techniques, les sigles "
    "et les chiffres exacts."
)

_PLAN = """Rédige le résumé en Markdown, EXACTEMENT selon ce plan :

**En bref :** 2 à 3 phrases : de quoi parle le cours et ce que l'apprenant saura faire après l'avoir suivi.

### Notions clés
- **<une notion réelle du cours, écrite telle qu'elle apparaît dans le cours>** : explication en une phrase.
(4 à 6 puces, uniquement des notions propres à ce cours ; ne recopie jamais ce modèle tel quel)

### À retenir
- 3 à 5 puces : règles, étapes, chiffres ou bonnes pratiques essentiels.

### Points de vigilance
- 1 à 2 puces : erreurs à éviter, risques, obligations. Omets entièrement cette section si le cours n'en parle pas.

Contraintes :
- 180 à 260 mots au total, phrases courtes et précises.
- Uniquement des informations présentes dans le contenu fourni.
- Pas de phrase d'introduction (« Voici le résumé… ») ni de conclusion."""

_SECTION_LIMITS = {"notions clés": 6, "à retenir": 5, "points de vigilance": 2}


class SummaryGenerator:
    # Taille cible d'une partie envoyée au modèle (étape MAP).
    MAX_SECTION_CHARS = 5000
    MIN_SECTION_CHARS = 1200
    MAX_SECTIONS = 10
    # En dessous, une seule passe suffit (pas de MAP).
    SINGLE_PASS_CHARS = 7000

    def __init__(self) -> None:
        self.cleaner = TextCleaner()

    # ── API ───────────────────────────────────────────────────────────
    def summarize(self, text: str, structure: dict | None = None,
                  keywords: list[str] | None = None) -> tuple[str, str]:
        """Renvoie (résumé court, résumé structuré)."""
        structure = structure or {}
        keywords = keywords or []
        detailed = ""
        if settings.enable_ocr_improvement:
            try:
                detailed = self._summarize_with_llm(text, structure, keywords)
            except Exception as e:  # noqa: BLE001
                logger.warning("ollama_summary_failed", error=str(e))
        if not self._looks_valid(detailed):
            detailed = self._extractive_summary(text, structure, keywords)
        return self._short_from(detailed, text), detailed

    # Compatibilité avec l'ancien code (un appel par résumé).
    def short_summary(self, text: str) -> str:
        return self.summarize(text)[0]

    def detailed_summary(self, text: str) -> str:
        return self.summarize(text)[1]

    # ── Résumé par le LLM (map-reduce par chapitre) ───────────────────
    def _summarize_with_llm(self, text: str, structure: dict, keywords: list[str]) -> str:
        title = (structure.get("title") or "").strip()
        sections = self._sections(text, structure)

        if len(text) <= self.SINGLE_PASS_CHARS or len(sections) <= 1:
            notes = text[: self.SINGLE_PASS_CHARS]
            source_label = "Contenu du cours"
        else:
            # MAP : 2 à 4 idées essentielles par partie.
            partials: list[str] = []
            for sec_title, body in sections:
                prompt = (
                    f"Partie du cours « {sec_title} » :\n\"\"\"\n{body}\n\"\"\"\n\n"
                    "Donne les 2 à 4 idées ESSENTIELLES de cette partie, sous forme de puces courtes "
                    "(25 mots maximum chacune). Garde les termes techniques, les sigles, les chiffres "
                    "et les définitions exactes. N'invente rien. Réponds uniquement par les puces."
                )
                partial = self._ollama(prompt, num_predict=320)
                if partial:
                    partials.append(f"## {sec_title}\n{partial}")
            notes = "\n\n".join(partials)
            source_label = "Notes extraites de chaque partie du cours"

        enrich = []
        if keywords:
            enrich.append("Mots-clés détectés dans le cours : " + ", ".join(keywords[:12]))
        definitions = self._definitions(structure)[:8]
        if definitions:
            enrich.append("Définitions présentes dans le cours :\n" + "\n".join(f"- {d}" for d in definitions))

        prompt = (
            (f"Titre du cours : {title}\n\n" if title else "")
            + (("\n\n".join(enrich) + "\n\n") if enrich else "")
            + f"{source_label} :\n\"\"\"\n{notes[: settings.ollama_num_ctx * 2]}\n\"\"\"\n\n"
            + _PLAN
        )
        return self._tidy(self._ollama(prompt, num_predict=900))

    def _ollama(self, prompt: str, num_predict: int) -> str:
        url = f"{settings.ollama_base_url.rstrip('/')}/api/generate"
        payload = {
            "model": settings.ollama_model,
            "system": _SYSTEM,
            "prompt": prompt,
            "stream": False,
            "options": {
                "temperature": 0.2,
                "top_p": 0.9,
                "repeat_penalty": 1.1,
                # num_ctx : évite la troncature silencieuse de l'entrée (défaut Ollama = 2048).
                "num_ctx": settings.ollama_num_ctx,
                "num_predict": num_predict,
            },
        }
        with httpx.Client(timeout=float(settings.ollama_timeout)) as client:
            res = client.post(url, json=payload)
            res.raise_for_status()
            return res.json().get("response", "").strip()

    # ── Découpage par chapitre ────────────────────────────────────────
    def _sections(self, text: str, structure: dict) -> list[tuple[str, str]]:
        raw: list[tuple[str, str]] = []
        for ch in structure.get("chapters") or []:
            title = (_attr(ch, "title") or "").strip() or "Partie"
            parts = [_attr(ch, "content") or ""]
            for sub in _attr(ch, "subchapters") or []:
                sub_title = (_attr(sub, "title") or "").strip()
                sub_content = _attr(sub, "content") or ""
                parts.append(f"{sub_title}\n{sub_content}" if sub_title and sub_title != "Introduction" else sub_content)
            body = "\n".join(p for p in parts if p and p.strip()).strip()
            if body:
                raw.append((title, body))

        if not raw:
            # Pas de structure : blocs de taille régulière, coupés entre deux phrases.
            raw = [(f"Partie {i + 1}", chunk) for i, chunk in enumerate(self._chunks(text, self.MAX_SECTION_CHARS))]

        # Regroupe les petits chapitres, découpe les très gros.
        merged: list[tuple[str, str]] = []
        for title, body in raw:
            if len(body) > self.MAX_SECTION_CHARS:
                for i, chunk in enumerate(self._chunks(body, self.MAX_SECTION_CHARS)):
                    merged.append((title if i == 0 else f"{title} (suite)", chunk))
            elif merged and len(merged[-1][1]) < self.MIN_SECTION_CHARS \
                    and len(merged[-1][1]) + len(body) <= self.MAX_SECTION_CHARS:
                prev_title, prev_body = merged[-1]
                merged[-1] = (f"{prev_title} / {title}", f"{prev_body}\n\n{title}\n{body}")
            else:
                merged.append((title, body))

        # Trop de parties : fusion deux à deux jusqu'à la limite.
        while len(merged) > self.MAX_SECTIONS:
            paired: list[tuple[str, str]] = []
            for i in range(0, len(merged), 2):
                if i + 1 < len(merged):
                    (t1, b1), (t2, b2) = merged[i], merged[i + 1]
                    paired.append((f"{t1} / {t2}", f"{b1}\n\n{t2}\n{b2}"[: self.MAX_SECTION_CHARS * 2]))
                else:
                    paired.append(merged[i])
            merged = paired
        return merged

    def _chunks(self, text: str, max_chars: int) -> list[str]:
        sentences = self.cleaner.sentences(text) or [text]
        chunks: list[str] = []
        current = ""
        for sentence in sentences:
            if current and len(current) + len(sentence) > max_chars:
                chunks.append(current)
                current = sentence
            else:
                current = f"{current} {sentence}".strip()
        if current:
            chunks.append(current)
        return chunks or [text[:max_chars]]

    @staticmethod
    def _definitions(structure: dict) -> list[str]:
        out = []
        for block in structure.get("definitions") or []:
            content = re.sub(r"\s+", " ", (_attr(block, "content") or "")).strip()
            title = (_attr(block, "title") or "").strip()
            if not content:
                continue
            item = f"{title} : {content}" if title and not content.lower().startswith(title.lower()) else content
            out.append(item[:220])
        return out

    # ── Mise en forme et contrôles ────────────────────────────────────
    @staticmethod
    def _tidy(summary: str) -> str:
        if not summary:
            return ""
        s = summary.replace("\r\n", "\n").strip()
        s = re.sub(r"^```(?:markdown)?\s*|\s*```$", "", s).strip()
        # Retire une éventuelle phrase d'introduction avant « En bref ».
        m = re.search(r"\*\*\s*En bref", s, re.I)
        if m and m.start() > 0:
            s = s[m.start():]
        s = re.sub(r"(?im)^\s*(?:voici|ci-dessous|en conclusion|pour conclure).*$", "", s)
        # Titres homogènes : « ## Notions clés » / « **Notions clés** » -> « ### Notions clés »
        canonical = {"notions clés": "Notions clés", "à retenir": "À retenir", "a retenir": "À retenir",
                     "points de vigilance": "Points de vigilance"}
        s = re.sub(r"(?im)^\s*(?:#{1,6}\s*|\*\*)\s*(notions clés|à retenir|a retenir|points de vigilance)\s*:?\s*(?:\*\*)?\s*:?\s*$",
                   lambda mm: "### " + canonical[mm.group(1).lower()], s)
        s = re.sub(r"(?m)^\s*[*•▪]\s+", "- ", s)

        # Puces recopiées du modèle de consigne au lieu d'une vraie notion (« **Terme du cours** : … ») :
        # constaté sur 3 résumés sur 6 lors de l'évaluation automatique -> retirées.
        s = re.sub(r"(?im)^\s*-\s*\*\*\s*<?\s*(terme du cours|une notion r[ée]elle du cours[^*]*|notion|terme)\s*>?\s*\*\*.*$\n?", "", s)

        # Limite le nombre de puces par section.
        lines, out, current, count = s.split("\n"), [], "", 0
        for line in lines:
            heading = re.match(r"^###\s+(.+)$", line.strip())
            if heading:
                current, count = heading.group(1).strip().lower(), 0
                out.append(f"### {heading.group(1).strip()}")
                continue
            if line.strip().startswith("- "):
                count += 1
                limit = _SECTION_LIMITS.get(current, 6)
                if count > limit:
                    continue
            out.append(line.rstrip())
        s = "\n".join(out)
        # Section vide (le modèle a écrit « aucun » ou rien) -> supprimée.
        s = re.sub(r"(?ims)^### points de vigilance\s*\n(?:-\s*(?:aucun|néant|non mentionné|rien)[^\n]*\n?|\s*)+(?=^###|\Z)", "", s)
        s = re.sub(r"\n*(?=^### )", "\n\n", s, flags=re.M)
        s = re.sub(r"\n{3,}", "\n\n", s).strip()
        return s

    @staticmethod
    def _looks_valid(summary: str) -> bool:
        if not summary or len(summary) < 120:
            return False
        return bool(re.search(r"en bref", summary, re.I)) and "###" in summary

    def _short_from(self, detailed: str, text: str) -> str:
        m = re.search(r"\*\*\s*En bref\s*:?\s*\*\*\s*:?\s*(.+?)(?:\n\s*\n|\n###|\Z)", detailed, re.I | re.S)
        if m:
            return re.sub(r"\s+", " ", m.group(1)).strip()
        plain = re.sub(r"[#*`>-]", " ", detailed)
        sentences = self.cleaner.sentences(plain) or self.cleaner.sentences(text)
        return " ".join(sentences[:3])[:600].strip()

    # ── Repli extractif (sans Ollama), même plan ──────────────────────
    def _extractive_summary(self, text: str, structure: dict, keywords: list[str]) -> str:
        title = (structure.get("title") or "").strip()
        chapter_titles = [
            t for t in ((_attr(ch, "title") or "").strip() for ch in structure.get("chapters") or [])
            if t and t not in ("Introduction", "Contenu principal")
        ]
        if chapter_titles:
            listed = ", ".join(chapter_titles[:4]) + (", etc" if len(chapter_titles) > 4 else "")
            brief = (f"Ce cours{(' « ' + title + ' »') if title else ''} aborde : {listed}. "
                     "Il présente les notions essentielles et les bonnes pratiques à appliquer.")
        else:
            first = self._sentences(text)[:2]
            brief = " ".join(first)[:400] or (f"Ce cours présente {title}." if title else "Présentation du cours.")

        kw_low = [k.lower() for k in keywords[:15]]
        sentences = [
            s for s in self._sentences(text)
            if 50 <= len(s) <= 240 and s[-1] in ".!?" and s.strip() != title
        ]

        notions: list[str] = []
        for d in self._definitions(structure)[:6]:
            head, _, rest = d.partition(" : ")
            if rest:
                notions.append(f"- **{head.strip()}** : {self._first_sentence(rest)}")
            else:
                notions.append(f"- {self._first_sentence(d)}")
        used_terms = {n.lower() for n in notions}
        for kw in keywords[:10]:
            if len(notions) >= 5:
                break
            if any(kw.lower() in u for u in used_terms):
                continue
            sentence = next((s for s in sentences if kw.lower() in s.lower()), None)
            if sentence:
                notions.append(f"- **{kw}** : {sentence}")
                used_terms.add(sentence.lower())

        def score(sentence: str) -> int:
            low = sentence.lower()
            return sum(1 for k in kw_low if k in low) + (1 if re.search(r"\d", sentence) else 0)

        retain: list[str] = []
        sections = self._sections(text, structure)[:6]
        per_section = max(1, -(-4 // max(1, len(sections))))   # ~4 puces au total
        for _, body in sections:
            candidates = [
                s for s in self._sentences(body)
                if 50 <= len(s) <= 240
                and all(s.lower() not in u for u in used_terms)
            ]
            for best in sorted(candidates, key=score, reverse=True)[:per_section]:
                if all(best not in r for r in retain):
                    retain.append(f"- {best}")
            if len(retain) >= 5:
                break
        retain = retain[:5]

        parts = [f"**En bref :** {brief}"]
        if notions:
            parts.append("### Notions clés\n" + "\n".join(notions[:6]))
        if retain:
            parts.append("### À retenir\n" + "\n".join(retain))
        return "\n\n".join(parts)

    @staticmethod
    def _sentences(text: str) -> list[str]:
        """Phrases « propres » : une ligne de titre n'est jamais collée à la phrase suivante."""
        out: list[str] = []
        for line in re.split(r"\n+", text or ""):
            line = re.sub(r"\s+", " ", line).strip(" -–•▪►*\t")
            for sentence in re.split(r"(?<=[.!?])\s+", line):
                sentence = sentence.strip()
                if len(sentence) > 25 and (sentence[-1] in ".!?" or len(sentence) >= 60):
                    out.append(sentence)
        return out

    @staticmethod
    def _first_sentence(text: str) -> str:
        m = re.match(r"(.{20,220}?[.!?])(\s|$)", text.strip())
        return (m.group(1) if m else text.strip()[:220]).strip()


def _attr(obj, name: str):
    """Lit un champ d'un objet Pydantic (Chapter, TextBlock) ou d'un dict."""
    if isinstance(obj, dict):
        return obj.get(name)
    return getattr(obj, name, None)
