"""Titres des PDF numériques : règles de `_line_tier` et des puces (OCR 4).

Cas réels : cours REST (« @GET, @PUT… » après un « } » de code), rapport SOX
(intitulés en italique à 11 pt pour un corps à 10 pt), cours Deep Learning
(« [MASK] »). Lancer : python -m pytest tests/test_native_headings.py
"""

from app.services.ocr_service import OCRService


def tier(size, text, body=10.0, italic=False, bold=False, marker=None, reliable=True):
    return OCRService._line_tier(OCRService.__new__(OCRService), size, body, marker, bold, reliable, text, italic)


def test_closing_code_characters_are_not_bullets():
    for ch in "})];":
        assert not OCRService._is_bullet_glyph(ch)
    for ch in "•▪–":
        assert OCRService._is_bullet_glyph(ch)


def test_short_italic_heading_slightly_bigger_is_a_subheading():
    assert tier(11.0, "Auditor Focus Under Sarbanes-Oxley", italic=True) == 2
    assert tier(14.0, "@GET", body=11.0, italic=True) == 2


def test_long_italic_lead_paragraph_is_never_a_heading():
    chapo = ("L'architecture du commerce international doit toutefois s'adapter "
             "à un monde en mutation rapide")
    assert tier(14.0, chapo, body=10.5, italic=True) == 0


def test_italic_at_body_size_is_not_a_heading():
    assert tier(10.0, "Some emphasised words", italic=True) == 0


def test_lines_without_real_words_are_never_headings():
    assert tier(6.1, "[MASK] [MASK] [MASK]", body=17.0, bold=True) == 0
    assert tier(30.0, "[MASK]", body=17.0) == 0
