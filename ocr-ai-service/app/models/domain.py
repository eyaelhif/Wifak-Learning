from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class OcrPage:
    page_number: int
    text: str
    confidence: float
    images: list[str] = field(default_factory=list)
    # Éléments de la page dans l'ordre visuel (haut -> bas) : titres, sous-titres,
    # paragraphes, images et formules, avec leur position. Permet de replacer les
    # images/formules exactement là où elles apparaissent dans le slide.
    # Chaque élément : {"kind": "heading|text|image|formula", "text": str,
    #                   "level": int, "image": str, "y": float}
    elements: list[dict] = field(default_factory=list)


@dataclass
class ExtractedDocument:
    filename: str
    mime_type: str
    pages: list[OcrPage]
    raw_text: str
    cleaned_text: str
    language: str
    improved_text: str | None = None
    created_at: datetime = field(default_factory=datetime.utcnow)
    # Faits PyMuPDF relevés pendant l'extraction (document du lecteur) ; à
    # libérer par `close()` après usage. Jamais sérialisé.
    pdf_facts: object | None = field(default=None, repr=False, compare=False)
