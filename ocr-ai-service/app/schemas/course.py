from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class AnalysisStatus(str, Enum):
    completed = "COMPLETED"
    failed = "FAILED"


class TextBlock(BaseModel):
    type: str
    title: str | None = None
    content: str
    page: int | None = None
    confidence: float | None = None
    images: list[str] = Field(default_factory=list)
    # Niveau d'imbrication (0 = pas une liste, 1 = premier niveau de puce,
    # 2 = sous-puce, 3 = sous-sous-puce…), pour préserver la hiérarchie
    # visuelle des listes imbriquées du PDF d'origine au lieu de tout aplatir.
    indent_level: int = 0
    # Vrai si le texte est en gras dans le PDF d'origine : préserve
    # l'information de mise en évidence SANS la traiter comme un titre
    # (le gras seul s'est avéré peu fiable pour détecter des sous-titres,
    # cf. AMELIORATIONS_PIPELINE.md).
    is_bold: bool = False
    # Glyphe de puce RÉEL tel qu'il apparaît dans le PDF (■ ▪ • – — ● …), pour
    # un rendu fidèle par item plutôt qu'un symbole générique déduit du seul
    # niveau d'imbrication. None pour une puce numérotée (numéro conservé dans
    # `content`) ou un bloc qui n'est pas un élément de liste.
    marker: str | None = None
    # Intervalles [début, fin) en caractères, DANS `content`, correspondant à
    # du texte en GRAS dans le PDF d'origine (mots/expressions en gras à
    # l'intérieur d'une phrase, pas seulement une ligne entièrement grasse).
    # `content` reste toujours du texte pur (aucun marquage inséré) : ce champ
    # est la seule source utilisée pour un rendu <strong> précis côté client.
    bold_ranges: list[tuple[int, int]] = Field(default_factory=list)
    # ── Disposition d'origine (côte à côte) ────────────────────────────────
    # Renseignés uniquement quand la page comporte une image et que le texte se
    # trouve RÉELLEMENT à côté d'elle (et non au-dessus ou en dessous). Les
    # blocs partageant un même `layout_row` doivent alors être rendus sur une
    # même rangée, dans l'ordre de `layout_col`, afin de conserver la
    # disposition voulue par l'auteur du cours (texte explicatif en regard du
    # schéma qu'il commente). `None` = empilement vertical habituel.
    layout_row: int | None = None
    layout_col: int | None = None
    # Part de la largeur de page réellement occupée (0-1), pour respecter les
    # proportions d'origine au lieu de couper la diapositive en deux moitiés.
    # Renseigné aussi pour TOUT visuel (image, figure, tableau, encadré), même
    # hors rangée : c'est la taille à laquelle il s'affichait dans le PDF.
    layout_width: float | None = None
    # Position du bord GAUCHE du visuel, en part de la largeur de page (0-1) :
    # restitue son alignement d'origine (collé à gauche, centré, à droite)
    # au lieu de centrer systématiquement toutes les images.
    layout_left: float | None = None


class Chapter(BaseModel):
    title: str
    order: int
    summary: str | None = None
    content: str = ""
    subchapters: list["Chapter"] = Field(default_factory=list)
    important_points: list[str] = Field(default_factory=list)
    images: list[str] = Field(default_factory=list)


class QuizQuestion(BaseModel):
    question: str
    options: list[str]
    correct_answer: str
    explanation: str
    difficulty: str = "medium"
    # notion évaluée (partie du cours) et page source : servent à la maîtrise par notion
    concept: str | None = None
    page: int | None = None


class CourseAnalysisResponse(BaseModel):
    course_id: str
    source_course_id: str | None = None
    status: AnalysisStatus
    title: str
    language: str
    confidence: float
    short_summary: str
    detailed_summary: str
    keywords: list[str]
    chapters: list[Chapter]
    definitions: list[TextBlock]
    lists: list[TextBlock]
    tables: list[TextBlock]
    examples: list[TextBlock]
    important_concepts: list[str]
    quiz: list[QuizQuestion]
    structured_content: list[TextBlock]
    metadata: dict[str, Any]
    created_at: datetime
    # Document hiérarchique pour le lecteur du frontoffice (titres sur 3
    # niveaux, paragraphes, listes, tableaux, figures, légendes), voir
    # app/services/course_document.py. Absent des analyses plus anciennes.
    document: dict[str, Any] | None = None


class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=1000)
    top_k: int = Field(default=5, ge=1, le=10)


class AskResponse(BaseModel):
    course_id: str
    question: str
    answer: str
    sources: list[TextBlock]


# ── assistant de la plateforme : questions sur TOUS les cours publiés ──────────
class CourseRef(BaseModel):
    """Cours publié transmis par le backend : identifiant de l'analyse (service IA) + cours (base)."""
    python_course_id: str
    course_id: int | str | None = None
    title: str | None = None


class AskAllRequest(BaseModel):
    question: str = Field(min_length=3, max_length=1000)
    courses: list[CourseRef] = Field(default_factory=list)
    top_k: int | None = Field(default=None, ge=1, le=10)


class CourseLink(BaseModel):
    course_id: int | str | None = None
    python_course_id: str | None = None
    title: str | None = None


class AskAllSource(TextBlock):
    course_id: int | str | None = None
    course_title: str | None = None


class AskAllResponse(BaseModel):
    question: str
    answer: str
    found: bool
    mode: str                                   # llm | extractive | catalog | not_found | no_course
    course: CourseLink | None = None            # cours qui a servi à répondre
    sources: list[AskAllSource] = Field(default_factory=list)
    related: list[CourseLink] = Field(default_factory=list)   # autres cours qui parlent du sujet


class SearchResponse(BaseModel):
    course_id: str
    query: str
    results: list[TextBlock]

