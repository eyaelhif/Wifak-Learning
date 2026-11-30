"""Titres retrouvés sur une page lue par OCR (sans couche texte).

Les segments sont construits à la main (texte, hauteur des lettres, épaisseur
des traits, position) : ces tests vérifient le CLASSEMENT, sans dépendre de
Tesseract. Lancer : python -m pytest tests/test_ocr_headings.py
"""

from app.services.ocr.ocr_fallback import OcrFallbackMixin


def seg(key, text, y, h=24.0, sw=4.6, x0=100.0, x1=1500.0, conf=93.0, n_parts=1):
    return {"key": key, "part": 0, "n_parts": n_parts, "text": text, "h": h, "sw": sw,
            "bbox": (x0, y, x1, y + h), "conf": conf}


BODY = "Le Stagiaire peut rompre la convention de stage après avoir obtenu l'accord du maître de stage."


def convention_page():
    """Disposition de la convention de stage (capture de 1600 x 2300 px)."""
    segs = [
        seg((1, 1, 1), "Convention de Stage", 150, h=34, sw=7.4, x0=560, x1=960),
        seg((1, 1, 1), "esprit”", 100, h=97, sw=7.6, x0=1290, x1=1580, n_parts=2),
        seg((3, 1, 1), "Entre :", 300, sw=4.8, x0=100, x1=200),
        seg((4, 1, 1), "1- L'ÉCOLE SUPERIEURE PRIVÉE D'INGENIERIE ET DE TECHNOLOGIES , ESPRIT", 380),
        seg((8, 1, 1), "Il a été arrêté et convenu ce qui suit :", 960, sw=5.7, x1=650),
        seg((9, 1, 1), "ARTICLE 1 : Objet de la Convention", 1060, sw=5.7, x1=630),
        seg((9, 1, 2), BODY, 1095),
        seg((10, 1, 1), "ARTICLE 5 : Résiliation", 1780, sw=5.7, x1=450),
        seg((10, 1, 2), "5.1 Rupture à l'initiative du Stagiaire", 1835, x1=570),
        seg((10, 1, 3), BODY, 1870),
        seg((10, 1, 4), "5,2 Suspension ou Rupture pour raisons médicales", 1970, x1=760),
        seg((10, 1, 5), BODY, 2010),
    ]
    # La première ligne du titre et le logo sont sur la même bande Tesseract.
    segs[0]["n_parts"] = 2
    return {"segments": segs, "size": (1600.0, 2300.0), "confidence": 90.0, "unit": 1.0}


def headings(page):
    mixin = OcrFallbackMixin()
    mixin._ocr_assign_levels([page])
    elements, text = mixin._ocr_elements(page)
    return [(e["level"], e["text"]) for e in elements if e["kind"] == "heading"], text


def test_convention_titles_and_articles():
    found, text = headings(convention_page())
    assert found == [
        (1, "Convention de Stage"),
        (2, "ARTICLE 1 : Objet de la Convention"),
        (2, "ARTICLE 5 : Résiliation"),
        (2, "5.1 Rupture à l'initiative du Stagiaire"),
        (2, "5.2 Suspension ou Rupture pour raisons médicales"),
    ]
    # Le logo n'est ni un titre ni du contenu ; « 5,2 » est corrigé en « 5.2 ».
    assert "esprit" not in text
    assert "## 5.2 Suspension" in text
    assert text.startswith("# Convention de Stage")


def test_intro_lines_ending_with_colon_are_not_titles():
    found, _ = headings(convention_page())
    titles = [t for _, t in found]
    assert "Il a été arrêté et convenu ce qui suit :" not in titles
    assert "Entre :" not in titles


def test_two_line_title_is_merged():
    page = {
        "segments": [
            seg((1, 1, 1), "Chapitre 2 : Ingénierie", 800, h=80, sw=12, x0=600, x1=1800),
            seg((1, 1, 2), "des exigences", 900, h=80, sw=12, x0=900, x1=1500),
            seg((2, 1, 1), BODY, 1300, h=30, sw=5),
            seg((2, 1, 2), BODY, 1340, h=30, sw=5),
            seg((2, 1, 3), BODY, 1380, h=30, sw=5),
        ],
        "size": (3000.0, 2250.0), "confidence": 90.0, "unit": 1.0,
    }
    found, _ = headings(page)
    assert found == [(1, "Chapitre 2 : Ingénierie des exigences")]


def test_bullets_code_and_sentences_are_not_titles():
    page = {
        "segments": [
            seg((1, 1, 1), "Le langage SQL", 100, h=45, sw=8, x1=900),
            seg((2, 1, 1), "° MapReduce1", 700, h=40, sw=5),
            seg((2, 1, 2), "° Exemple", 800, h=40, sw=5),
            seg((3, 1, 1), "int result = calc.add(2, 3);", 1000, h=24, sw=7),
            seg((4, 1, 1), "partiel ou total, ou à une indemnisation, de l'employeur", 1100),
            seg((5, 1, 1), "Section 404 requires a company's independent auditor to attest", 1200),
            seg((6, 1, 1), BODY, 1300),
            seg((6, 1, 2), BODY, 1330),
            seg((6, 1, 3), BODY, 1360),
        ],
        "size": (1600.0, 2300.0), "confidence": 90.0, "unit": 1.0,
    }
    found, _ = headings(page)
    assert found == [(1, "Le langage SQL")]


def test_logo_repeated_on_every_page_is_removed():
    pages = []
    for n in range(4):
        pages.append({
            "segments": [
                seg((1, 1, 1), "aWws", 10, h=90, sw=9, x0=700, x1=900),
                seg((2, 1, 1), f"Article {n + 1} : Objet", 400, sw=5.7, x1=500),
                seg((3, 1, 1), BODY, 450),
                seg((3, 1, 2), BODY, 480),
            ],
            "size": (1600.0, 2300.0), "confidence": 90.0, "unit": 1.0,
        })
    mixin = OcrFallbackMixin()
    mixin._ocr_assign_levels(pages)
    for n, page in enumerate(pages):
        elements, text = mixin._ocr_elements(page)
        assert "aWws" not in text
        assert [(e["level"], e["text"]) for e in elements if e["kind"] == "heading"] == [
            (2, f"Article {n + 1} : Objet")
        ]


def test_text_fixes_are_safe():
    fix = OcrFallbackMixin._ocr_fix_text
    assert fix("de lEntreprise.") == "de l'Entreprise."
    assert fix("rEtudiant conserve") == "l'Etudiant conserve"
    assert fix("jQuery et iOS") == "jQuery et iOS"
    assert fix("5,2 Suspension") == "5.2 Suspension"
    assert fix("coûte 5,25 euros") == "coûte 5,25 euros"
    assert fix("informé le Responsable. =") == "informé le Responsable."


def test_visuals_are_placed_between_lines():
    text = [{"kind": "heading", "y": 10.0}, {"kind": "text", "y": 100.0}, {"kind": "text", "y": 300.0}]
    image = {"kind": "image", "image": "a.png", "y": 200.0}
    merged = OcrFallbackMixin._interleave_visuals(text, [image])
    assert [e.get("image") for e in merged] == [None, None, "a.png", None]


# ── PaddleOCR : boîtes de lignes regroupées comme chez Tesseract ─────────
import numpy as np  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402


def _blank_maps(width=1600, height=1200):
    binary = np.full((height, width), 255, np.uint8)
    return OcrFallbackMixin._stroke_maps(binary)


def test_paddle_boxes_rows_and_reading_order():
    mixin = OcrFallbackMixin()
    units = [
        {"text": "Wifak Bank", "conf": 95, "x0": 460, "y0": 500, "x1": 600, "y1": 530},
        {"text": "2- La Société :", "conf": 95, "x0": 100, "y0": 500, "x1": 300, "y1": 530},
        {"text": "Adresse :", "conf": 95, "x0": 150, "y0": 545, "x1": 270, "y1": 575},
        {"text": "Avenue Habib Bourguiba", "conf": 95, "x0": 460, "y0": 545, "x1": 900, "y1": 575},
    ]
    segs, _ = mixin._units_to_segments(units, _blank_maps(), 1.0)
    page = {"segments": segs, "size": (1600.0, 1200.0), "confidence": 95.0, "unit": 1.0}
    mixin._ocr_assign_levels([page])
    _elements, text = mixin._ocr_elements(page)
    assert text.splitlines() == ["2- La Société : Wifak Bank", "Adresse : Avenue Habib Bourguiba"]


def test_figure_is_kept_and_logo_removed():
    image = Image.new("RGB", (1600, 1200), "white")
    draw = ImageDraw.Draw(image)
    # Schéma au milieu : plusieurs boîtes reliées par des traits.
    for x in (300, 700, 1100):
        draw.rectangle((x, 500, x + 250, 650), outline="black", width=4)
        for k in range(6):
            draw.line((x + 20, 520 + 20 * k, x + 230, 520 + 20 * k), fill="black", width=2)
    draw.line((550, 575, 700, 575), fill="black", width=4)
    draw.line((950, 575, 1100, 575), fill="black", width=4)
    # Petit logo dans le coin haut droit.
    for k in range(10):
        draw.ellipse((1450 + 3 * k, 30 + 2 * k, 1560 - 3 * k, 110 - 2 * k), outline="red", width=3)
    mixin = OcrFallbackMixin()
    figures = mixin._find_figures(image, [])
    page = {"segments": [], "size": (1600.0, 1200.0), "figures": figures}
    mixin._mark_logos([page])
    kinds = sorted((f["kind"], round(f["bbox"][0] / 100)) for f in figures)
    assert ("figure", 3) in kinds
    assert all(kind == "logo" for kind, x in kinds if x >= 14)


def test_paddle_layout_zones_keep_two_columns_apart():
    mixin = OcrFallbackMixin()
    left = ["How long does Amazon store", "your personal data?", "Amazon keeps your data as long as"]
    right = ["Combien de temps vos données", "sont-elles conservées ?", "Amazon conserve vos données tant que"]
    units = []
    for k, (a, b) in enumerate(zip(left, right)):
        y = 300 + 40 * k
        units.append({"text": a, "conf": 95, "x0": 100, "y0": y, "x1": 760, "y1": y + 30})
        units.append({"text": b, "conf": 95, "x0": 790, "y0": y, "x1": 1450, "y1": y + 30})
    regions = [(90, 290, 770, 375), (780, 290, 1460, 375), (90, 380, 770, 420), (780, 380, 1460, 420)]
    segs, _ = mixin._units_to_segments(units, _blank_maps(), 1.0, regions)
    page = {"segments": segs, "size": (1600.0, 1200.0), "confidence": 95.0, "unit": 1.0}
    mixin._ocr_assign_levels([page])
    _elements, text = mixin._ocr_elements(page)
    lines = text.splitlines()
    assert "How long does Amazon store your personal data?" in lines
    assert "Combien de temps vos données sont-elles conservées ?" in lines
    assert not any("store Combien" in line or "store your personal Combien" in line for line in lines)
