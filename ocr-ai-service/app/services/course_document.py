# -*- coding: utf-8 -*-
"""Document de cours hiérarchique pour le lecteur du frontoffice.

Rôle : transformer un PDF de cours en une structure FIDÈLE et HIÉRARCHIQUE
(titre du cours, sections numérotées sur trois niveaux, paragraphes, listes,
tableaux, figures avec légendes, formules, code), sans réécrire ni résumer
le contenu.

Deux moteurs produisent la MÊME sortie :

- **Docling + PyMuPDF** (par défaut quand Docling et ses modèles sont prêts) :
  Docling fournit la mise en page (titres, paragraphes, listes, tableaux,
  légendes, images, ordre de lecture) ; PyMuPDF complète avec les polices
  (taille, gras), les coordonnées, les images originales, les dimensions et
  l'orientation des pages et les métadonnées du PDF.
- **Chaîne actuelle** (secours) : les éléments déjà extraits par
  `OCRService` (couche texte PyMuPDF ou Tesseract), quand Docling est absent.

Dans les deux cas, la hiérarchie est décidée par `HierarchyResolver`, qui
combine plusieurs indices (catégorie de mise en page, numérotation 1 / 1.1 /
1.1.1, « Chapitre N », taille et graisse de la police, position, cohérence des
styles sur tout le document) et n'invente jamais de niveau : un titre dont le
niveau est incertain reste au niveau le plus sûr, et un texte qui n'a pas la
forme d'un titre reste un paragraphe.

Fonctionnement hors ligne : Docling n'est utilisé que si ses modèles sont déjà
présents dans `docling_artifacts_path` ; le téléchargement est interdit
pendant le traitement (voir `scripts/prepare_docling.py`).
"""
from __future__ import annotations

import hashlib
import os
import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.core.config import settings
from app.core.logging import logger

DOCUMENT_VERSION = 1

# ── Reconnaissance de la forme d'un titre ───────────────────────────────
_NUMBER_RE = re.compile(r"^(?P<num>\d{1,2}(?:[.\-]\d{1,2}){0,3})(?:[.)\-–—:]|\s)\s*(?P<rest>\S.*)$")
_ROMAN_RE = re.compile(r"^(?P<num>(?=[IVXLC])M{0,3}(?:C[MD]|D?C{0,3})(?:X[CL]|L?X{0,3})(?:I[XV]|V?I{0,3}))[.)\-–—:]\s*(?P<rest>\S.*)$")
_CHAPTER_RE = re.compile(
    r"^(?P<kw>chapitre|chapter|chap\.|partie|part|module|unité|unit|leçon|lesson|séance|section|annexe|appendix|article|art\.)"
    r"\s*(?P<num>\d+|[IVXLC]+|[A-Z])?\b\s*[:.\-–—]?\s*(?P<rest>.*)$",
    re.IGNORECASE,
)
_BACKMATTER = {
    "conclusion": "conclusion", "conclusion générale": "conclusion", "conclusions": "conclusion",
    "références": "references", "references": "references", "bibliographie": "references",
    "bibliography": "references", "webographie": "references", "sources": "references",
    "annexes": "appendix", "annexe": "appendix", "appendix": "appendix", "glossaire": "glossary",
    "glossary": "glossary", "introduction": "introduction", "introduction générale": "introduction",
    "sommaire": "toc", "table des matières": "toc", "plan": "toc", "contents": "toc",
    "table of contents": "toc", "résumé": "abstract", "abstract": "abstract",
}
_CODE_RE = re.compile(r"[{};]\s*$|^\s*(?:def |class |public |private |import |#include|SELECT |FROM |WHERE )|//|==|!=|=>|->")
_CALLOUT_RE = re.compile(
    r"^(?P<label>définition|definition|exemple|example|remarque|remark|note|attention|important|"
    r"à retenir|rappel|warning|astuce|tip)s?\s*(?:\d+\s*)?[:–—-]\s*(?P<rest>.*)$",
    re.IGNORECASE,
)
_CALLOUT_ROLE = {
    "définition": "definition", "definition": "definition",
    "exemple": "example", "example": "example",
    "remarque": "remark", "remark": "remark", "note": "remark", "rappel": "remark", "astuce": "remark", "tip": "remark",
    "attention": "warning", "warning": "warning", "important": "important", "à retenir": "important",
}


_FUNCTION_WORDS = {
    "entre", "et", "ou", "par", "pour", "avec", "sans", "de", "du", "des", "le", "la", "les", "a", "au", "aux",
    "en", "sur", "dans", "vers", "chez", "selon", "soit", "donc", "mais", "or", "ni", "car", "puis", "alors",
    "between", "and", "or", "by", "for", "with", "without", "of", "the", "to", "in", "on", "from", "then",
}


def _norm(text: str) -> str:
    s = unicodedata.normalize("NFKD", (text or "").lower())
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    return " ".join(re.sub(r"[^a-z0-9]+", " ", s).split())


def parse_numbering(text: str) -> dict:
    """Numérotation d'un titre : « 2.1.3 Exemple » -> depth 3, number « 2.1.3 »."""
    s = " ".join((text or "").split())
    m = _CHAPTER_RE.match(s)
    if m and m.group("num") is not None and len(s) <= 160:
        kw = m.group("kw").lower()
        kind = ("appendix" if kw in ("annexe", "appendix") else "section" if kw == "section"
                else "article" if kw in ("article", "art.") else "chapter")
        return {"kind": kind, "number": m.group("num"), "depth": 1, "label": m.group("kw"),
                "rest": m.group("rest").strip()}
    m = _NUMBER_RE.match(s)
    if m:
        num = m.group("num").replace("-", ".")
        parts = [p for p in num.split(".") if p]
        # « 2024 Rapport », « 15 minutes » : un nombre n'est un numéro de titre
        # que s'il est petit.
        rest = m.group("rest").strip()
        # « 15 minutes » : après un numéro de titre vient un intitulé, pas une minuscule.
        if parts and all(len(p) <= 2 for p in parts) and int(parts[0]) <= 50 and not rest[:1].islower():
            return {"kind": "numbered", "number": ".".join(parts), "depth": len(parts),
                    "rest": m.group("rest").strip()}
    m = _ROMAN_RE.match(s)
    if m and m.group("num"):
        return {"kind": "roman", "number": m.group("num"), "depth": 1, "rest": m.group("rest").strip()}
    key = _norm(s).rstrip(" :")
    if key in _BACKMATTER:
        return {"kind": _BACKMATTER[key], "number": None, "depth": 0, "rest": s}
    for word, kind in _BACKMATTER.items():
        # « Références bibliographiques », « Conclusion générale et perspectives »
        # (pas pour « Sommaire »/« Résumé » : « Résumé court », « Plan d'action »…)
        if kind not in ("toc", "abstract") and key.startswith(_norm(word) + " ") and len(key.split()) <= 5:
            return {"kind": kind, "number": None, "depth": 0, "rest": s}
    return {"kind": None, "number": None, "depth": 0, "rest": s}


def heading_shape_ok(text: str, numbered: bool = False) -> bool:
    """Le texte a-t-il la FORME d'un titre (et pas d'une phrase, de code…) ?"""
    s = " ".join((text or "").split())
    if not s or len(s) > 160:
        return False
    words = s.split()
    if len(words) > 22:
        return False
    if s.endswith((",", ";")):
        return False
    if s.endswith(".") and len(words) > 10 and not numbered:
        return False
    if _CODE_RE.search(s):
        return False
    letters = sum(ch.isalpha() for ch in s)
    if letters < 2 or letters < 0.4 * len(s.replace(" ", "")):
        return False
    first = s.lstrip("«\"'([ ")[:1]
    if first.islower() and not numbered:
        return False
    return True


# ── Candidats titres et résolution de la hiérarchie ─────────────────────
@dataclass
class HeadingCandidate:
    index: int                      # position dans la liste des blocs
    text: str
    page: int
    source: str                     # "title" | "section_header" | "pipeline" | "style"
    source_level: int | None = None  # niveau proposé par la source (1, 2…)
    size: float = 0.0               # taille de police (PyMuPDF)
    bold: bool = False
    y_rel: float = 0.0              # position verticale relative dans la page
    numbering: dict = field(default_factory=dict)
    recovered: bool = False         # ligne rajoutée par la garantie de fidélité
    level: int | None = None        # résultat : 0 = titre du cours, 1-3, None = pas un titre
    reason: str = ""


class HierarchyResolver:
    """Décide, pour chaque titre candidat, s'il est un vrai titre et à quel
    niveau. Ne crée jamais un niveau sans indice : en l'absence de
    numérotation ou de différence de style, tous les titres restent au même
    niveau (1)."""

    MAX_LEVEL = 3

    def __init__(self, body_size: float = 0.0, slide_pages: set[int] | None = None) -> None:
        self.body_size = body_size
        # Pages de diapositives : un seul titre (celui de la diapositive) ; les
        # autres textes courts mis en valeur sont des étiquettes de schéma.
        self.slide_pages = slide_pages or set()

    def resolve(self, cands: list[HeadingCandidate]) -> list[HeadingCandidate]:
        for c in cands:
            c.numbering = parse_numbering(c.text)
        accepted = [c for c in cands if self._accept(c)]
        if self.slide_pages:
            accepted = self._one_title_per_slide(accepted)
        for c in cands:
            if c not in accepted:
                c.level = None
        if not accepted:
            return cands
        self._levels(accepted)
        self._monotonic(accepted)
        return cands

    # 1. Accepter ou refuser un candidat ---------------------------------
    def _accept(self, c: HeadingCandidate) -> bool:
        kind = c.numbering.get("kind")
        numbered = kind in ("numbered", "chapter", "section", "roman", "appendix", "article")
        if not heading_shape_ok(c.text, numbered=numbered):
            c.reason = "forme de phrase"
            return False
        if kind == "toc":
            c.reason = "sommaire"
            return True
        if _norm(c.text).rstrip(" :") in _FUNCTION_WORDS:
            c.reason = "mot-outil seul"
            return False
        body = self.body_size or 0.0
        bigger = body > 0 and c.size >= 1.12 * body
        if c.source in ("title", "section_header", "pipeline"):
            # La mise en page propose un titre. On le refuse seulement s'il
            # n'a AUCUN signal typographique ni numérotation : texte de même
            # taille, non gras, sans numéro — un paragraphe court mal classé.
            if body and not (bigger or c.bold or numbered or kind) and c.size and c.size <= 1.02 * body:
                c.reason = "même style que le texte"
                return False
            return True
        # Candidat proposé par le style seul (manqué par la mise en page) :
        # seulement s'il est très net. Une ligne rajoutée (absente de la
        # mise en page : sommaire, schéma, liste numérotée) ne devient un
        # titre que par une taille vraiment titre.
        if c.recovered:
            if body and c.size >= 1.5 * body and len(c.text.split()) <= 10 and not numbered:
                c.reason = "nettement plus grand (ligne retrouvée)"
                return True
            return False
        if numbered and (c.bold or bigger) and len(c.text.split()) <= 14:
            c.reason = "numéroté et mis en valeur"
            return True
        # (un chapô en gros caractères n'est pas un titre : il faut le gras ou
        # une taille vraiment titre)
        if body and len(c.text.split()) <= 14 and not c.text.endswith(".") and (
                c.size >= 1.5 * body or (c.size >= 1.3 * body and c.bold)):
            c.reason = "nettement plus grand"
            return True
        return False

    def _one_title_per_slide(self, accepted: list[HeadingCandidate]) -> list[HeadingCandidate]:
        """Sur une diapositive, le titre est le premier titre de la page ; un
        autre texte mis en valeur n'est gardé comme titre que s'il est numéroté
        ou est une partie standard (« Conclusion »)."""
        kept: list[HeadingCandidate] = []
        seen_pages: set[int] = set()
        for c in accepted:
            if c.page not in self.slide_pages:
                kept.append(c)
                continue
            extra_ok = bool(c.numbering.get("kind")) and len(c.text.split()) >= 2
            if c.page not in seen_pages or extra_ok:
                seen_pages.add(c.page)
                kept.append(c)
            else:
                c.reason = "texte de diapositive (schéma, étiquette)"
        return kept

    @classmethod
    def renormalize(cls, heads: list[HeadingCandidate]) -> None:
        """Après le choix du titre du cours : le premier niveau de section est
        toujours 1 (pas de sommaire qui commence au niveau 2), sans saut."""
        levels = [h.level for h in heads if h.level]
        if not levels:
            return
        shift = min(levels) - 1
        if shift > 0:
            for h in heads:
                if h.level:
                    h.level -= shift
        cls._monotonic([h for h in heads if h.level is not None])

    # 2. Niveaux ---------------------------------------------------------
    def _minor(self, h: HeadingCandidate) -> bool:
        """Intertitre « en ligne » : libellé terminé par « : » (« Avantages : »,
        « @PathParam : ») ou titre à peine plus grand que le texte. Il se
        place SOUS les vrais titres de section."""
        if h.text.rstrip().endswith(":"):
            return True
        return bool(self.body_size and h.size and h.size < 1.25 * self.body_size)

    def _levels(self, heads: list[HeadingCandidate]) -> None:
        # Titre du cours : catégorie « title » de la mise en page sur la
        # première page ; sinon, un PDF qui ne contient qu'UN « Chapitre N »,
        # en première page, est ce chapitre : son intitulé est le titre.
        title = next((h for h in heads if h.source == "title" and h.page <= 2), None)
        chapters = [h for h in heads if h.numbering.get("kind") == "chapter"
                    and str(h.numbering.get("label", "")).lower() in ("chapitre", "chapter", "chap.")]
        if title is None and len(chapters) == 1 and chapters[0].page <= 1:
            title = chapters[0]
        has_chapters = any(h.numbering.get("kind") in ("chapter", "article") and h is not title for h in heads)
        minor_numbered: list[HeadingCandidate] = []
        for h in heads:
            kind = h.numbering.get("kind")
            depth = h.numbering.get("depth") or 0
            if h is title:
                h.level, h.reason = 0, "titre du document" if h.source == "title" else "titre du cours (chapitre unique)"
            elif kind in ("chapter", "appendix", "article"):
                h.level, h.reason = 1, "article" if kind == "article" else "chapitre"
            elif kind in ("conclusion", "references", "glossary", "introduction", "toc", "abstract"):
                h.level, h.reason = 1, "partie du cours"
            elif kind == "roman":
                h.level, h.reason = 1, "numéro romain"
            elif kind in ("numbered", "section"):
                if kind == "numbered" and depth == 1 and not has_chapters and self._minor(h):
                    # « 1. Authentification : » en petit : une étape, pas une section.
                    minor_numbered.append(h)
                    continue
                level = depth
                if has_chapters and kind == "numbered":
                    # Sous un « Chapitre N », « 1. » est une section (niveau 2) ;
                    # « 2.1 » sous le chapitre 2 garde sa profondeur.
                    level = depth if depth >= 2 else 2
                h.level, h.reason = min(max(level, 1), self.MAX_LEVEL), f"numérotation {h.numbering.get('number')}"
        # Titres sans numéro : niveau déduit du STYLE (taille, gras), aligné
        # sur les titres numérotés qui partagent ce style quand il y en a.
        unnumbered = [h for h in heads if h.level is None and h not in minor_numbered]

        def style(h: HeadingCandidate) -> tuple:
            return (round(h.size * 2) / 2 if h.size else 0.0, bool(h.bold))

        votes: dict[tuple, Counter] = defaultdict(Counter)
        for h in heads:
            if h.level is not None and h.level >= 1 and h.size:
                votes[style(h)][h.level] += 1
        major = [h for h in unnumbered if not self._minor(h) or votes.get(style(h))]
        styles = sorted({style(h) for h in major}, key=lambda s: (-s[0], not s[1]))
        style_level: dict[tuple, int] = {}
        next_level = 1
        previous_size = None
        for st in styles:
            if votes.get(st):
                style_level[st] = votes[st].most_common(1)[0][0]
                continue
            # Un style NETTEMENT plus petit que le précédent (écart de plus de
            # 15 %) descend d'un niveau ; sinon même niveau. Les tailles
            # inconnues (0) restent au niveau proposé par la source.
            if st[0] and previous_size and st[0] < 0.85 * previous_size:
                next_level = min(next_level + 1, self.MAX_LEVEL)
            style_level[st] = next_level
            previous_size = st[0] or previous_size
        for h in major:
            if not h.size and h.source_level:
                h.level = min(max(h.source_level, 1), self.MAX_LEVEL)
                h.reason = h.reason or "niveau de la mise en page"
            else:
                h.level = style_level.get(style(h), 1)
                h.reason = h.reason or "style du titre"
        # Intertitres en ligne : un niveau sous le titre de section qui les précède.
        last = 0
        for h in heads:
            if h.level is None and (h in minor_numbered or h in unnumbered):
                h.level = min(last + 1, self.MAX_LEVEL) if last else 1
                h.reason = h.reason or "intertitre (libellé ou petite taille)"
            elif h.level:
                last = h.level

    @staticmethod
    def _monotonic(heads: list[HeadingCandidate]) -> None:
        """Pas de saut de niveau : un titre ne descend que d'un cran à la fois
        (un « niveau 3 » juste après un « niveau 1 » devient niveau 2)."""
        current = 0
        for h in heads:
            if h.level is None or h.level == 0:
                continue
            if h.level > current + 1:
                h.level = current + 1
                h.reason += " (ajusté : pas de saut de niveau)"
            current = h.level


# ── PyMuPDF : polices, positions, images originales, pages, métadonnées ──
class PdfFacts:
    """Informations techniques du PDF (PyMuPDF) : pages, lignes avec police et
    position, corps du texte, métadonnées, et accès aux images d'origine.

    Deux façons de les obtenir, au résultat identique :
    - pendant l'extraction (`OCRService`), sans rouvrir le fichier :
      `PdfFacts.collecting(doc, chemin)`, puis `add_page` pour chaque page lue
      par l'extraction et `finish()` à la fin ;
    - seul, en ouvrant le fichier : `PdfFacts(chemin)` (secours, tests).
    """

    def __init__(self, pdf_path: Path | None = None, doc=None, collect: bool = False) -> None:
        import fitz

        self.path = Path(pdf_path) if pdf_path else None
        self.doc = doc if doc is not None else fitz.open(self.path)
        self.pages: list[dict] = []
        self._lines: dict[int, list[dict]] = {}
        self._sizes: Counter = Counter()
        self.body_size = 0.0
        self.metadata: dict = {}
        if not collect:
            for index, page in enumerate(self.doc):
                self.add_page(index, page)
            self.finish()

    @classmethod
    def collecting(cls, doc, pdf_path: Path | None = None) -> "PdfFacts":
        """Faits relevés au fil de la lecture d'un document DÉJÀ ouvert."""
        return cls(pdf_path, doc=doc, collect=True)

    def add_page(self, index: int, page) -> None:
        """Relève les faits d'une page (appelée dans l'ordre des pages)."""
        rect = page.rect
        self.pages.append({
            "number": index + 1,
            "width": round(float(rect.width), 1),
            "height": round(float(rect.height), 1),
            "orientation": "landscape" if rect.width > rect.height else "portrait",
            "rotation": int(page.rotation or 0),
            "has_text_layer": len("".join((page.get_text() or "").split())) >= 10,
        })
        lines: list[dict] = []
        try:
            data = page.get_text("dict")
        except Exception:
            data = {}
        for block in data.get("blocks", []):
            for line in block.get("lines", []):
                spans = [s for s in line.get("spans", []) if (s.get("text") or "").strip()]
                if not spans:
                    continue
                text = " ".join(s["text"].strip() for s in spans)
                chars = sum(len(s["text"].strip()) for s in spans)
                size = max(spans, key=lambda s: len(s["text"].strip())).get("size", 0.0)
                bold_chars = sum(len(s["text"].strip()) for s in spans
                                 if (s.get("flags", 0) & 16) or "bold" in (s.get("font", "").lower()))
                lines.append({"text": text, "size": float(size), "bold": bold_chars >= 0.6 * chars,
                              "bbox": tuple(float(v) for v in line.get("bbox", (0, 0, 0, 0)))})
                self._sizes[round(float(size))] += chars
        self._lines[index + 1] = lines

    def finish(self) -> "PdfFacts":
        """Corps du texte et métadonnées, une fois toutes les pages relevées."""
        self.body_size = float(self._sizes.most_common(1)[0][0]) if self._sizes else 0.0
        meta = self.doc.metadata or {}
        self.metadata = {k: v for k, v in {
            "title": meta.get("title"), "author": meta.get("author"), "subject": meta.get("subject"),
            "creator": meta.get("creator"), "producer": meta.get("producer"),
            "creation_date": meta.get("creationDate"), "page_count": len(self.doc),
            "encrypted": bool(self.doc.is_encrypted),
        }.items() if v not in (None, "")}
        return self

    def close(self) -> None:
        try:
            self.doc.close()
        except Exception:
            pass

    def style_at(self, page: int, bbox: tuple | None = None, text: str = "") -> tuple[float, bool]:
        """Taille et graisse dominantes du texte dans une zone (ou du texte cherché)."""
        lines = self._lines.get(page) or []
        chosen: list[dict] = []
        if bbox:
            x0, y0, x1, y1 = bbox
            for ln in lines:
                lx0, ly0, lx1, ly1 = ln["bbox"]
                ix = max(0.0, min(x1, lx1) - max(x0, lx0))
                iy = max(0.0, min(y1, ly1) - max(y0, ly0))
                area = max(1.0, (lx1 - lx0) * (ly1 - ly0))
                if ix * iy >= 0.5 * area:
                    chosen.append(ln)
        if not chosen and text:
            key = _norm(text)[:40]
            chosen = [ln for ln in lines if key and (_norm(ln["text"]).startswith(key[:20]) or key.startswith(_norm(ln["text"])[:20] or "~"))]
        if not chosen:
            return 0.0, False
        main = max(chosen, key=lambda ln: len(ln["text"]))
        bold = sum(len(ln["text"]) for ln in chosen if ln["bold"]) >= 0.6 * sum(len(ln["text"]) for ln in chosen)
        return float(main["size"]), bold

    def save_region(self, page: int, bbox: tuple, out_dir: Path, url_prefix: str, name: str,
                    seen: dict[str, str]) -> str | None:
        """Image d'une zone : l'image ORIGINALE embarquée quand elle couvre la
        zone, sinon un rendu net (×2) de la zone. Renvoie le chemin servi."""
        import fitz

        try:
            pg = self.doc[page - 1]
            rect = fitz.Rect(*bbox) & pg.rect
            if rect.is_empty or rect.width < 4 or rect.height < 4:
                return None
            data: bytes | None = None
            ext = "png"
            for info in pg.get_image_info(xrefs=True):
                xref = info.get("xref") or 0
                ib = fitz.Rect(info.get("bbox"))
                inter = ib & rect
                if xref and not inter.is_empty and inter.get_area() >= 0.85 * rect.get_area() \
                        and ib.get_area() <= 1.3 * rect.get_area():
                    raw = self.doc.extract_image(xref)
                    if raw and raw.get("image") and raw.get("ext") in ("png", "jpeg", "jpg"):
                        data, ext = raw["image"], ("jpg" if raw["ext"] in ("jpeg", "jpg") else "png")
                    break
            if data is None:
                pix = pg.get_pixmap(matrix=fitz.Matrix(2, 2), clip=rect, alpha=False)
                data = pix.tobytes("png")
            digest = hashlib.md5(data).hexdigest()
            if digest in seen:
                return seen[digest]
            out_dir.mkdir(parents=True, exist_ok=True)
            filename = f"{name}.{ext}"
            (out_dir / filename).write_bytes(data)
            path = f"{url_prefix}/{filename}"
            seen[digest] = path
            return path
        except Exception as exc:  # noqa: BLE001
            logger.warning("document_image_failed", page=page, error=str(exc))
            return None


# ── Construction du document ────────────────────────────────────────────
class CourseDocumentBuilder:
    """Construit le champ `document` de l'analyse d'un cours."""

    def build(self, file_path: Path, pages: list, course_id: str, course_title: str = "",
              keep_raw: bool = False, facts: PdfFacts | None = None) -> dict:
        """`facts` : faits PyMuPDF déjà relevés pendant l'extraction (le PDF
        n'est alors pas rouvert). Sans eux, le PDF est ouvert ici (secours).
        Dans les deux cas, ils sont libérés à la fin."""
        file_path = Path(file_path)
        if facts is None and file_path.suffix.lower() == ".pdf":
            try:
                facts = PdfFacts(file_path)
            except Exception as exc:  # noqa: BLE001
                logger.warning("document_pdf_facts_failed", error=str(exc))
        try:
            blocks, engine, note = None, "pipeline", ""
            native = {p["number"] for p in facts.pages if p.get("has_text_layer")} if facts else set()
            if facts is not None and native and getattr(settings, "docling_enabled", True):
                try:
                    blocks = DoclingSource().blocks(file_path, facts, course_id)
                    engine = "docling+pymupdf"
                    if len(native) < len(facts.pages):
                        # PDF mixte : pages natives par Docling, pages scannées
                        # par l'OCR du service, dans l'ordre des pages.
                        scanned = [pg for pg in pages if int(getattr(pg, "page_number", 0) or 0) not in native]
                        blocks = _merge_by_page(blocks, PipelineSource().blocks(scanned, facts), native)
                        engine = "docling+pymupdf+ocr"
                except DoclingUnavailable as exc:
                    note = str(exc)
                except Exception as exc:  # noqa: BLE001 - jamais bloquer l'import d'un cours
                    import traceback
                    where = " | ".join(traceback.format_exc().strip().splitlines()[-6:])
                    note = f"Docling en erreur : {type(exc).__name__}: {exc}"
                    logger.warning("docling_failed", error=str(exc), where=where[-800:])
            if blocks is None:
                blocks = PipelineSource().blocks(pages, facts)
            document = assemble(blocks, facts, engine=engine, note=note, course_title=course_title)
            if keep_raw:  # outil de mesure uniquement (jamais stocké avec un cours)
                document["_raw"] = blocks
            return document
        finally:
            if facts is not None:
                facts.close()


def _merge_by_page(docling_blocks: list[dict], ocr_blocks: list[dict], native: set[int]) -> list[dict]:
    """Blocs Docling des pages natives + blocs OCR des pages scannées."""
    by_page: dict[int, list[dict]] = defaultdict(list)
    current = 1
    for b in docling_blocks:
        current = b.get("page") or current
        if current in native:
            by_page[current].append(b)
    for b in ocr_blocks:
        by_page[b.get("page") or 0].append(b)
    return [b for page in sorted(by_page) for b in by_page[page]]


class DoclingUnavailable(RuntimeError):
    pass


def _docling_artifacts() -> Path:
    raw = getattr(settings, "docling_artifacts_path", None) or "models/docling"
    path = Path(raw)
    if not path.is_absolute():
        path = Path(__file__).resolve().parents[2] / path
    return path


_CONVERTER = None


def _patch_options_hash() -> None:
    """Compatibilité pydantic 2.9 (figé par le service pour LlamaIndex).

    Docling calcule la clé de cache de son pipeline avec
    `model_dump_json(serialize_as_any=True)`, qui lève « Circular reference
    detected » sous pydantic < 2.10. La clé ne sert qu'à réutiliser le pipeline
    pour des options identiques : en cas d'échec, on la calcule sans
    `serialize_as_any` (nos options sont toujours les mêmes). Aucun fichier de
    Docling n'est modifié."""
    try:
        import docling.document_converter as dc
    except ImportError:
        return
    original = getattr(dc, "create_pipeline_options_hash", None)
    if original is None or getattr(original, "_wifak_safe", False):
        return

    def safe_hash(pipeline_options) -> str:
        try:
            return original(pipeline_options)
        except Exception:  # noqa: BLE001
            try:
                payload = pipeline_options.model_dump_json()
            except Exception:  # noqa: BLE001
                payload = repr(pipeline_options)
            return hashlib.md5((type(pipeline_options).__qualname__ + payload).encode("utf-8")).hexdigest()

    safe_hash._wifak_safe = True  # type: ignore[attr-defined]
    dc.create_pipeline_options_hash = safe_hash


def _docling_converter():
    """Convertisseur Docling créé une fois, STRICTEMENT hors ligne."""
    global _CONVERTER
    if _CONVERTER is not None:
        return _CONVERTER
    artifacts = _docling_artifacts()
    if not artifacts.exists() or not any(artifacts.iterdir()):
        raise DoclingUnavailable(
            f"Modèles Docling absents ({artifacts}). Lancer une fois : python -m scripts.prepare_docling"
        )
    # Aucun téléchargement pendant le traitement.
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    try:
        from docling.datamodel.base_models import InputFormat
        from docling.datamodel.pipeline_options import PdfPipelineOptions, TableFormerMode
        from docling.document_converter import DocumentConverter, PdfFormatOption
    except ImportError as exc:
        raise DoclingUnavailable(f"Docling n'est pas installé ({exc}).") from exc

    options = PdfPipelineOptions(artifacts_path=str(artifacts))
    options.do_table_structure = True
    try:
        options.table_structure_options.mode = TableFormerMode.ACCURATE
        options.table_structure_options.do_cell_matching = True
    except Exception:
        pass
    options.generate_page_images = False
    options.generate_picture_images = False
    # Les pages scannées sont lues par l'OCR du service (Tesseract réglé pour
    # les cours, titres compris) : Docling ne refait pas cet OCR (pas
    # d'extraction redondante). `docling_ocr=True` le réactive si besoin.
    if getattr(settings, "docling_ocr", False):
        try:
            from docling.datamodel.pipeline_options import TesseractCliOcrOptions

            ocr = TesseractCliOcrOptions(lang=["fra", "eng"])
            if settings.tesseract_cmd:
                ocr.tesseract_cmd = settings.tesseract_cmd
            options.do_ocr = True
            options.ocr_options = ocr
        except Exception as exc:  # noqa: BLE001
            logger.warning("docling_ocr_unavailable", error=str(exc))
            options.do_ocr = False
    else:
        options.do_ocr = False
    _patch_options_hash()
    _CONVERTER = DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options)})
    return _CONVERTER


def _label(item) -> str:
    label = getattr(item, "label", "")
    return str(getattr(label, "value", label) or "").lower()


class DoclingSource:
    """Blocs bruts à partir de Docling (structure) et PyMuPDF (style, images)."""

    def blocks(self, file_path: Path, facts: PdfFacts, course_id: str) -> list[dict]:
        converter = _docling_converter()
        result = converter.convert(str(file_path))
        doc = result.document
        out_dir = settings.results_dir / "images" / course_id
        prefix = f"storage/results/images/{course_id}"
        seen: dict[str, str] = {}
        attached_captions: set[str] = set()
        raw: list[dict] = []
        list_base: int | None = None
        for n, (item, depth) in enumerate(doc.iterate_items()):
            label = _label(item)
            prov = (getattr(item, "prov", None) or [None])[0]
            page = int(getattr(prov, "page_no", 0) or 0) if prov else 0
            bbox = None
            if prov is not None and page:
                try:
                    height = doc.pages[page].size.height
                    bb = prov.bbox.to_top_left_origin(page_height=height)
                    bbox = (float(bb.l), float(bb.t), float(bb.r), float(bb.b))
                except Exception:
                    bbox = None
            text = " ".join((getattr(item, "text", "") or "").split())
            ref = str(getattr(item, "self_ref", "") or "")
            if label in ("page_header", "page_footer"):
                raw.append({"type": "furniture", "text": text, "page": page})
                continue
            if label == "caption" and ref in attached_captions:
                continue
            base = {"page": page, "bbox": bbox}
            if label in ("title", "section_header"):
                size, bold = facts.style_at(page, bbox, text)
                raw.append({**base, "type": "heading_candidate", "text": text, "source": label,
                            "source_level": int(getattr(item, "level", 1) or 1), "size": size, "bold": bold,
                            "y_rel": self._yrel(facts, page, bbox)})
            elif label == "list_item":
                if list_base is None:
                    list_base = depth
                marker = (getattr(item, "marker", "") or "").strip()
                raw.append({**base, "type": "list_item", "text": text, "level": max(0, depth - list_base),
                            "ordered": bool(getattr(item, "enumerated", False)), "marker": marker})
                continue
            elif label in ("table", "document_index"):
                rows = self._table_rows(item)
                image = facts.save_region(page, bbox, out_dir, prefix, f"doc_table_p{page}_{n}", seen) if bbox else None
                caption = self._caption(item, doc, attached_captions)
                raw.append({**base, "type": "table", "rows": rows, "image": image, "caption": caption})
            elif label in ("picture", "chart"):
                image = facts.save_region(page, bbox, out_dir, prefix, f"doc_figure_p{page}_{n}", seen) if bbox else None
                caption = self._caption(item, doc, attached_captions)
                width = None
                if bbox and facts.pages and 0 < page <= len(facts.pages):
                    width = round(min(1.0, (bbox[2] - bbox[0]) / max(facts.pages[page - 1]["width"], 1.0)), 3)
                if image:
                    raw.append({**base, "type": "figure", "image": image, "caption": caption, "width": width})
            elif label == "formula":
                image = facts.save_region(page, bbox, out_dir, prefix, f"doc_formula_p{page}_{n}", seen) if bbox else None
                raw.append({**base, "type": "formula", "text": text, "image": image})
            elif label == "code":
                code = getattr(item, "text", "") or ""
                raw.append({**base, "type": "code", "text": code})
            elif label == "caption":
                raw.append({**base, "type": "caption", "text": text})
            elif label == "footnote":
                raw.append({**base, "type": "footnote", "text": text})
            elif text:
                size, bold = facts.style_at(page, bbox, text)
                raw.append({**base, "type": "text", "text": text, "size": size, "bold": bold,
                            "y_rel": self._yrel(facts, page, bbox)})
            list_base = None if label != "list_item" else list_base
        return self._recover_missing_text(raw, facts)

    # Texte du PDF que la mise en page n'a pas restitué -------------------
    LOGO_AREA = 0.06   # image « petite » : logo, pictogramme (part de la page)

    @classmethod
    def _recover_missing_text(cls, raw: list[dict], facts) -> list[dict]:
        """Garantie de fidélité : toute ligne du texte natif (PyMuPDF) absente
        des blocs Docling est rajoutée à sa place.

        Ne sont PAS rajoutés : le mobilier de page (numéros, dates, en-têtes et
        pieds répétés) et le texte DANS un schéma ou une image de taille
        notable (étiquettes d'un diagramme), visible dans l'image. Une petite
        image (logo) qui a « avalé » un titre ne garde pas ce titre."""
        lines_by_page = getattr(facts, "_lines", {}) or {}
        if not lines_by_page:
            return raw
        by_page: dict[int, list[dict]] = defaultdict(list)
        current = 1
        for b in raw:
            current = b.get("page") or current
            by_page[current].append(b)
        text_of: dict[int, str] = {}
        for page, blocks in by_page.items():
            parts = []
            for b in blocks:
                parts += [b.get("text") or "", b.get("caption") or ""]
                parts += [" ".join(r) for r in b.get("rows") or []]
            text_of[page] = " " + " ".join(_norm(x) for x in parts if x) + " "
        # Mobilier : ligne (chiffres masqués) répétée sur au moins 3 pages.
        repeated: Counter = Counter()
        for page, lines in lines_by_page.items():
            for key in {re.sub(r"\d+", "#", _norm(ln["text"])) for ln in lines}:
                repeated[key] += 1

        out: list[dict] = []
        for page in sorted(set(by_page) | set(lines_by_page)):
            blocks = by_page.get(page, [])
            info = facts.pages[page - 1] if 0 < page <= len(facts.pages) else {}
            if not info or not info.get("has_text_layer"):
                out.extend(blocks)
                continue
            width, height = float(info.get("width", 1.0)), float(info.get("height", 1.0))
            # Présence d'une ligne : son texte figure TEL QUEL (mots consécutifs)
            # dans la sortie Docling de la page. Un paragraphe à cheval sur deux
            # pages est rattaché par Docling à une seule : pour une ligne d'au
            # moins 3 mots, les pages voisines comptent aussi.
            here = text_of.get(page, " ")
            around = text_of.get(page - 1, "") + here + text_of.get(page + 1, "")
            bag = Counter(here.split())
            pictures = []
            for b in blocks:
                if b["type"] == "figure" and b.get("bbox"):
                    x0, y0, x1, y1 = b["bbox"]
                    pictures.append((b["bbox"], (x1 - x0) * (y1 - y0) / max(width * height, 1.0)))
            missing: list[dict] = []
            for ln in lines_by_page.get(page, []):
                text = " ".join(ln["text"].split())
                words = _norm(text).split()
                if not words or len(text) < 3:
                    continue
                key_text = " ".join(words)
                # Ligne courte : sur la page même, sauf une fin de phrase en
                # minuscule (« making. ») qui peut suivre la page précédente.
                wide = len(words) >= 3 or text[:1].islower()
                if key_text in (around if wide else here):
                    continue
                found = sum(1 for w, n in Counter(words).items() for _ in range(min(n, bag[w])))
                if len(words) >= 3 and found >= 0.85 * len(words):
                    continue  # mêmes mots, simple écart d'espacement ou de coupure
                x0, y0, x1, y1 = ln["bbox"]
                key = re.sub(r"\d+", "#", _norm(text))
                margin = y1 < 0.08 * height or y0 > 0.92 * height
                if repeated[key] >= 3 or re.fullmatch(r"[#\s]+", key) or (
                        margin and len(words) <= 8 and ("#" in key or repeated[key] >= 2)):
                    continue  # mobilier de page
                cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
                inside = [a for (bx0, by0, bx1, by1), a in pictures if bx0 <= cx <= bx1 and by0 <= cy <= by1]
                if inside and max(inside) >= cls.LOGO_AREA:
                    continue  # étiquette d'un schéma : visible dans l'image
                missing.append({"type": "text", "text": text, "page": page, "bbox": tuple(ln["bbox"]),
                                "size": ln["size"], "bold": ln["bold"],
                                "y_rel": round(y0 / max(height, 1.0), 3), "recovered": True})
            merged = list(blocks)
            for m in missing:
                merged.insert(cls._insert_at(merged, m["bbox"]), m)
            out.extend(merged)
        return out

    @staticmethod
    def _insert_at(blocks: list[dict], bbox: tuple) -> int:
        """Position d'une ligne retrouvée : après le dernier bloc de la MÊME
        colonne situé au-dessus d'elle (mises en page à plusieurs colonnes),
        sinon dans l'ordre vertical."""
        x0, y0, x1, _ = bbox
        width = max(x1 - x0, 1.0)
        same_column = []
        for k, b in enumerate(blocks):
            bb = b.get("bbox")
            if not bb:
                continue
            overlap = min(x1, bb[2]) - max(x0, bb[0])
            if overlap >= 0.3 * min(width, bb[2] - bb[0]):
                same_column.append((k, bb))
        above = [k for k, bb in same_column if bb[1] <= y0]
        if above:
            return max(above) + 1
        if same_column:
            return same_column[0][0]
        for k, b in enumerate(blocks):
            bb = b.get("bbox")
            if bb and bb[1] > y0:
                return k
        return len(blocks)

    @staticmethod
    def _yrel(facts: PdfFacts, page: int, bbox) -> float:
        if not bbox or not (0 < page <= len(facts.pages)):
            return 0.0
        return round(bbox[1] / max(facts.pages[page - 1]["height"], 1.0), 3)

    @staticmethod
    def _caption(item, doc, attached: set[str]) -> str:
        try:
            for cap in getattr(item, "captions", []) or []:
                attached.add(str(getattr(cap, "cref", cap)))
            return " ".join((item.caption_text(doc) or "").split())
        except Exception:
            return ""

    @staticmethod
    def _table_rows(item) -> list[list[str]]:
        try:
            grid = item.data.grid
            rows = [[" ".join((cell.text or "").split()) for cell in row] for row in grid]
            # Lignes entièrement vides retirées.
            return [r for r in rows if any(c for c in r)]
        except Exception:
            return []


class PipelineSource:
    """Blocs bruts à partir des éléments de la chaîne actuelle (secours)."""

    def blocks(self, pages: list, facts: PdfFacts | None) -> list[dict]:
        raw: list[dict] = []
        for page in pages:
            number = int(getattr(page, "page_number", 0) or 0)
            elements = getattr(page, "elements", None) or []
            if not elements:
                for line in (getattr(page, "text", "") or "").splitlines():
                    line = line.strip()
                    if not line:
                        continue
                    level = 1 if line.startswith("# ") else (2 if line.startswith("## ") else 0)
                    text = line.lstrip("# ").strip()
                    raw.append(self._text_or_heading(text, level, number, None, facts))
                continue
            for el in elements:
                kind = el.get("kind")
                y = el.get("y")
                if kind in ("heading", "text"):
                    text = " ".join((el.get("text") or "").split())
                    if not text:
                        continue
                    if kind == "text" and (el.get("is_list") or el.get("marker")):
                        raw.append({"type": "list_item", "text": text, "page": number,
                                    "level": int(el.get("indent_level") or 0), "ordered": False,
                                    "marker": el.get("marker") or ""})
                        continue
                    level = int(el.get("level") or 0) if kind == "heading" else 0
                    raw.append(self._text_or_heading(text, level, number, y, facts, bold=bool(el.get("bold"))))
                elif kind == "image" and el.get("image"):
                    raw.append({"type": "figure", "image": el["image"], "caption": "", "page": number,
                                "width": el.get("layout_width")})
                elif kind == "table" and el.get("image"):
                    raw.append({"type": "table", "rows": [], "image": el["image"], "caption": "", "page": number})
                elif kind == "formula" and el.get("image"):
                    raw.append({"type": "formula", "text": "", "image": el["image"], "page": number})
                elif kind == "box" and el.get("image"):
                    raw.append({"type": "figure", "image": el["image"], "caption": "", "page": number,
                                "width": el.get("layout_width"), "role": el.get("role")})
        return raw

    @staticmethod
    def _text_or_heading(text: str, level: int, page: int, y, facts: PdfFacts | None, bold: bool = False) -> dict:
        size, fbold = (facts.style_at(page, None, text) if facts else (0.0, False))
        y_rel = 0.0
        if facts and y is not None and 0 < page <= len(facts.pages):
            y_rel = round(float(y) / max(facts.pages[page - 1]["height"], 1.0), 3)
        if level:
            return {"type": "heading_candidate", "text": text, "source": "pipeline", "source_level": level,
                    "size": size, "bold": fbold or bold, "page": page, "y_rel": y_rel}
        return {"type": "text", "text": text, "size": size, "bold": fbold or bold, "page": page, "y_rel": y_rel}


_META_NOISE = re.compile(
    r"^(microsoft\s+(word|powerpoint|excel)\b|powerpoint\s+presentation|pr[ée]sentation\s+powerpoint|"
    r"untitled|sans\s+titre|document\s*\d*$|diapositive\s*\d*$|slide\s*\d*$)|"
    r"\.(docx?|pptx?|xlsx?|pdf|odt|tex)\b|^\[.*\]$",
    re.IGNORECASE,
)


def _meta_title(title: str | None, raw: list[dict]) -> str:
    """Titre des métadonnées du PDF, seulement s'il est propre et qu'il figure
    VRAIMENT dans les deux premières pages (« Microsoft Word - x.docx »,
    « [Business Communication] » d'un modèle sont refusés)."""
    t = " ".join((title or "").split())
    if not t or len(t) > 160 or _META_NOISE.search(t):
        return ""
    words = [w for w in _norm(t).split() if len(w) > 2]
    if not words:
        return ""
    head = set()
    for b in raw:
        if (b.get("page") or 0) <= 2:
            head.update(_norm(b.get("text") or "").split())
    found = sum(1 for w in words if w in head)
    return t if found >= 0.75 * len(words) else ""


_BULLET_RE = re.compile(r"^\s*(?P<m>[•·▪‣◦●○■□\-–—*➢➤►✓✔])\s*(?P<rest>\S.*)$")


def _prepare_raw(raw: list[dict]) -> list[dict]:
    """Corrections communes aux deux moteurs, avant la hiérarchie :
    - une image identique répétée sur 3 pages ou plus est un logo / un décor
      de modèle (mobilier de page) ;
    - un « titre » qui commence par une puce est un élément de liste ;
    - niveau d'imbrication des listes déduit du retrait réel (bbox)."""
    pages_of: dict[str, set] = defaultdict(set)
    spot_pages: dict[tuple, set] = defaultdict(set)

    def spot(bbox) -> tuple:
        # même emplacement à ~8 pt près (logo du modèle de diapositive)
        return tuple(int(round(v / 8.0)) for v in bbox)

    for b in raw:
        if b["type"] == "figure" and b.get("image"):
            pages_of[b["image"]].add(b.get("page") or 0)
            if b.get("bbox"):
                spot_pages[spot(b["bbox"])].add(b.get("page") or 0)
    out: list[dict] = []
    for b in raw:
        repeated = b["type"] == "figure" and (
            len(pages_of.get(b.get("image"), ())) >= 3
            or (b.get("bbox") and len(spot_pages.get(spot(b["bbox"]), ())) >= 3))
        if repeated:
            out.append({"type": "furniture", "text": "", "page": b.get("page", 0), "logo": True})
            continue
        if b["type"] == "heading_candidate":
            m = _BULLET_RE.match(b["text"])
            if m:
                out.append({"type": "list_item", "text": m.group("rest").strip(), "level": 0, "ordered": False,
                            "marker": m.group("m"), "page": b.get("page", 0), "bbox": b.get("bbox")})
                continue
        out.append(b)
    # Ordre de lecture : un titre en HAUT de page (au-dessus de tout ce qui le
    # précède sur cette page) que la mise en page a lu après le contenu est
    # remis en tête de sa page.
    k = 0
    while k < len(out):
        b = out[k]
        bb = b.get("bbox")
        if b["type"] == "heading_candidate" and bb and (b.get("y_rel") or 1) < 0.2:
            start = k
            while start > 0 and out[start - 1].get("page") == b.get("page"):
                start -= 1
            before = [x for x in out[start:k] if x.get("bbox") and x["type"] != "furniture"]
            if before and all(x["bbox"][1] > bb[3] for x in before):
                out.insert(start, out.pop(k))
        k += 1
    # Retrait des listes : dans une suite d'éléments de liste d'une même page,
    # chaque bord gauche distinct (à 6 pt près) est un niveau.
    i = 0
    while i < len(out):
        if out[i]["type"] != "list_item":
            i += 1
            continue
        j = i
        while j < len(out) and out[j]["type"] == "list_item" and out[j].get("page") == out[i].get("page"):
            j += 1
        run = out[i:j]
        xs = sorted({round(b["bbox"][0]) for b in run if b.get("bbox")})
        if len(xs) > 1:
            steps: list[float] = []
            for x in xs:
                if not steps or x - steps[-1] > 6:
                    steps.append(x)
            for b in run:
                if b.get("bbox"):
                    x = b["bbox"][0]
                    level = max(k for k, sx in enumerate(steps) if x >= sx - 6) if x >= steps[0] - 6 else 0
                    b["level"] = max(int(b.get("level") or 0), min(level, 4))
        i = j
    return out


# ── Assemblage final (commun aux deux moteurs) ──────────────────────────
def assemble(raw: list[dict], facts: PdfFacts | None, engine: str, note: str = "",
             course_title: str = "") -> dict:
    body = facts.body_size if facts else 0.0
    raw = _prepare_raw(raw)
    # 1. Candidats titres : ceux de la mise en page + textes très nets par le style.
    cands: list[HeadingCandidate] = []
    for i, b in enumerate(raw):
        if b["type"] == "heading_candidate":
            cands.append(HeadingCandidate(index=i, text=b["text"], page=b.get("page", 0), source=b["source"],
                                          source_level=b.get("source_level"), size=b.get("size", 0.0),
                                          bold=b.get("bold", False), y_rel=b.get("y_rel", 0.0)))
        elif b["type"] == "text" and body and len(b["text"]) <= 160:
            cands.append(HeadingCandidate(index=i, text=b["text"], page=b.get("page", 0), source="style",
                                          size=b.get("size", 0.0), bold=b.get("bold", False),
                                          y_rel=b.get("y_rel", 0.0), recovered=bool(b.get("recovered"))))
    pages_info = facts.pages if facts else []
    slide_pages: set[int] = set()
    landscape = [p["number"] for p in pages_info if p.get("orientation") == "landscape"]
    if len(pages_info) >= 3 and len(landscape) >= 0.6 * len(pages_info):
        slide_pages = set(landscape)
    HierarchyResolver(body, slide_pages).resolve(cands)
    decided = {c.index: c for c in cands}

    # Titre du cours. Ordre de confiance : catégorie « title » de la mise en
    # page ; titre connu (titre de l'analyse, ou titre des métadonnées s'il
    # figure vraiment dans les premières pages) ; plus grand intitulé libre de
    # la première page. Un titre identique à ce titre n'est pas répété comme
    # section.
    known_title = course_title or _meta_title(facts.metadata.get("title") if facts else "", raw)
    if not any(c.level == 0 for c in cands) and known_title:
        key = _norm(known_title)
        same = next((c for c in cands if c.level is not None and c.page <= 2 and _norm(c.text) == key), None)
        if same is not None:
            same.level, same.reason = 0, "titre du cours"
    if not any(c.level == 0 for c in cands):
        # Jamais un chapitre, une section numérotée ou une partie standard
        # (« Chapitre 1 », « Introduction ») : seulement un intitulé libre,
        # nettement plus grand que tous les autres titres.
        first = [c for c in cands if c.level is not None and c.page <= 1 and c.size
                 and not parse_numbering(c.text)["kind"]]
        if first and len([c for c in cands if c.level is not None]) > 1:
            top = max(first, key=lambda c: (c.size, -c.y_rel))
            others = [c for c in cands if c.level is not None and c is not top and c.size]
            if not others or top.size >= 1.15 * max(o.size for o in others):
                top.level, top.reason = 0, "plus grand titre de la première page"
    HierarchyResolver.renormalize([c for c in cands if c.level is not None])

    blocks: list[dict] = []
    outline: list[dict] = []
    stack: list[dict] = []
    title_text = ""
    counters = Counter()
    section_id = None
    last_heading_norm = None
    pending_list: dict | None = None
    furniture = 0

    def close_list():
        nonlocal pending_list
        if pending_list is not None:
            blocks.append(pending_list)
            pending_list = None

    def add(block: dict):
        close_list()
        block["section"] = section_id
        blocks.append(block)

    for i, b in enumerate(raw):
        t = b["type"]
        if t == "furniture":
            furniture += 1
            continue
        cand = decided.get(i)
        if cand is not None and cand.level is not None:
            text = b["text"]
            if cand.level == 0:
                if not title_text:
                    title_text = text
                    close_list()
                    blocks.append({"type": "title", "text": text, "page": b.get("page", 0), "section": None})
                continue
            # Même titre répété sur des pages qui se suivent (diapositive
            # « suite ») : une seule section, le contenu continue dessous.
            norm = _norm(text)
            if norm and norm == last_heading_norm:
                continue
            last_heading_norm = norm
            counters["sections"] += 1
            sid = f"s{counters['sections']}"
            node = {"id": sid, "level": cand.level, "title": text, "page": b.get("page", 0),
                    "number": cand.numbering.get("number"), "kind": cand.numbering.get("kind"), "children": []}
            while stack and stack[-1]["level"] >= cand.level:
                stack.pop()
            (stack[-1]["children"] if stack else outline).append(node)
            stack.append(node)
            section_id = sid
            add({"type": "heading", "level": cand.level, "text": text, "number": node["number"],
                 "page": b.get("page", 0), "id": sid, "why": cand.reason})
            continue
        if t in ("heading_candidate", "text"):
            text = b["text"]
            m = _CALLOUT_RE.match(text)
            if m and m.group("rest"):
                role = _CALLOUT_ROLE.get(m.group("label").lower(), "remark")
                add({"type": "callout", "role": role, "label": m.group("label").strip().capitalize(),
                     "text": m.group("rest").strip(), "page": b.get("page", 0)})
                continue
            # Paragraphe coupé sur deux lignes : on recolle (texte inchangé).
            prev = blocks[-1] if (blocks and pending_list is None) else None
            if (prev is not None and prev["type"] == "paragraph" and prev["section"] == section_id
                    and not prev["text"].rstrip().endswith((".", "!", "?", ":", ";"))
                    and text[:1].islower()):
                joiner = "" if prev["text"].endswith("-") else " "
                prev["text"] = f"{prev['text']}{joiner}{text}"
                continue
            add({"type": "paragraph", "text": text, "page": b.get("page", 0), "bold": bool(b.get("bold"))})
            continue
        if t == "list_item":
            item = {"text": b["text"], "level": int(b.get("level") or 0), "marker": b.get("marker") or ""}
            if pending_list is None or pending_list["ordered"] != bool(b.get("ordered")):
                close_list()
                pending_list = {"type": "list", "ordered": bool(b.get("ordered")), "items": [],
                                "page": b.get("page", 0), "section": section_id}
            pending_list["items"].append(item)
            continue
        if t == "caption":
            # Légende orpheline : rattachée à la figure / au tableau qui précède.
            prev = blocks[-1] if (blocks and pending_list is None) else None
            if prev is not None and prev["type"] in ("figure", "table") and not prev.get("caption"):
                prev["caption"] = b["text"]
            else:
                add({"type": "paragraph", "text": b["text"], "page": b.get("page", 0), "is_caption": True})
            continue
        if t in ("figure", "table", "formula", "code", "footnote"):
            block = {k: v for k, v in b.items() if k not in ("bbox",)}
            add(block)
    close_list()

    if not title_text:
        title_text = known_title or ""
        if title_text:
            blocks.insert(0, {"type": "title", "text": title_text, "page": 1, "section": None, "fallback": True})

    levels = Counter(b["level"] for b in blocks if b["type"] == "heading")
    pages = pages_info
    return {
        "version": DOCUMENT_VERSION,
        "engine": engine,
        "note": note,
        "title": title_text,
        "pages": pages,
        "metadata": facts.metadata if facts else {},
        "outline": outline,
        "blocks": blocks,
        "stats": {
            "sections": sum(levels.values()),
            "levels": {str(k): v for k, v in sorted(levels.items())},
            "paragraphs": sum(1 for b in blocks if b["type"] == "paragraph"),
            "lists": sum(1 for b in blocks if b["type"] == "list"),
            "tables": sum(1 for b in blocks if b["type"] == "table"),
            "figures": sum(1 for b in blocks if b["type"] == "figure"),
            "formulas": sum(1 for b in blocks if b["type"] == "formula"),
            "code": sum(1 for b in blocks if b["type"] == "code"),
            "callouts": sum(1 for b in blocks if b["type"] == "callout"),
            "furniture_removed": furniture,
            "recovered_lines": sum(1 for b in raw if b.get("recovered")),
            "landscape_pages": sum(1 for p in pages if p.get("orientation") == "landscape"),
            "scanned_pages": sum(1 for p in pages if not p.get("has_text_layer")),
            "body_size": body,
        },
    }
