# -*- coding: utf-8 -*-
"""OCR 6 : gabarit répété des pages scannées, puces vues dans l'image, rangée de logos."""
import fitz
import numpy as np
import pytest

from app.core.config import settings
from app.services.ocr.template_mask import TemplateMaskMixin as T


def _scanned(pages):
    """PDF dont chaque page est une IMAGE (aucune couche texte), comme un scan."""
    out = fitz.open()
    for p in pages:
        pix = p.get_pixmap(dpi=100)
        q = out.new_page(width=p.rect.width, height=p.rect.height)
        q.insert_image(q.rect, pixmap=pix)
    return out


def _deck(n, title, logo=True):
    src = fitz.open()
    for i in range(1, n + 1):
        p = src.new_page(width=960, height=540)
        if logo:   # logo dessiné en coin : bloc coloré + sigle, sans texte voisin sur la ligne
            p.draw_rect(fitz.Rect(20, 20, 60, 60), color=(0, 0.3, 0.7), fill=(0, 0.3, 0.7))
            p.insert_text((66, 52), "WB", fontsize=26, fontname="hebo")
        p.insert_text((330, 55), title(i), fontsize=24, fontname="hebo")
        p.insert_text((100, 200), f"Contenu propre à la diapositive {i}", fontsize=16)
    return _scanned(src)


def _overlaps(box, x0, y0, x1, y1):
    bx0, by0, bx1, by1 = box
    return bx0 < x1 and x0 < bx1 and by0 < y1 and y0 < by1


def test_no_template_under_three_pages():
    doc = _deck(2, lambda i: f"Titre {i}")
    assert T()._compute_template_mask(doc, [0, 1]) is None


def test_corner_logo_found_and_titles_kept():
    doc = _deck(4, lambda i: ["Introduction", "Architecture", "Sécurité", "Conclusion"][i - 1])
    t = T()._compute_template_mask(doc, list(range(4)))
    assert t is not None and set(t["boxes"]) == {0, 1, 2, 3}
    for boxes in t["boxes"].values():
        assert any(_overlaps(b, 20 / 960, 20 / 540, 60 / 960, 60 / 540) for b in boxes)      # logo
        assert not any(_overlaps(b, 330 / 960, 25 / 540, 700 / 960, 60 / 540) for b in boxes)  # titre
        assert not any(_overlaps(b, 100 / 960, 180 / 540, 600 / 960, 205 / 540) for b in boxes)  # contenu


def test_repeated_title_words_are_never_erased():
    src = fitz.open()
    for i in range(1, 6):
        p = src.new_page(width=595, height=842)
        p.insert_text((60, 80), f"Chapitre {i} : La gestion des risques", fontsize=20, fontname="hebo")
        p.insert_text((60, 130), "Le risque opérationnel désigne les pertes.", fontsize=11)
    t = T()._compute_template_mask(_scanned(src), list(range(5)))
    for boxes in (t or {"boxes": {}})["boxes"].values():
        assert not any(_overlaps(b, 60 / 595, 60 / 842, 500 / 595, 135 / 842) for b in boxes)


def test_setting_off_disables_template(monkeypatch):
    monkeypatch.setattr(settings, "ocr_template_mask", False, raising=False)
    doc = _deck(4, lambda i: f"Titre {i}")
    assert T()._compute_template_mask(doc, list(range(4))) is None


def _ink_with_dot(cx, cy, r=6, shape=(200, 600)):
    ink = np.zeros(shape, np.uint8)
    yy, xx = np.ogrid[:shape[0], :shape[1]]
    ink[(yy - cy) ** 2 + (xx - cx) ** 2 <= r * r] = 1
    return ink


def test_round_dot_left_of_line_becomes_bullet():
    seg = {"text": "Gestion des dépendances.", "part": 0, "bbox": (100, 80, 400, 110), "h": 24.0}
    assert T._image_bullets(_ink_with_dot(75, 95), [seg], 1.0) == 1
    assert seg["text"] == "• Gestion des dépendances."


def test_no_dot_no_bullet_and_existing_bullet_kept():
    plain = {"text": "Gestion des dépendances.", "part": 0, "bbox": (100, 80, 400, 110), "h": 24.0}
    already = {"text": "• Déjà une puce", "part": 0, "bbox": (100, 80, 400, 110), "h": 24.0}
    assert T._image_bullets(np.zeros((200, 600), np.uint8), [plain, already], 1.0) == 0
    assert plain["text"] == "Gestion des dépendances." and already["text"] == "• Déjà une puce"


def test_bullet_misread_as_letter_e_is_restored():
    seg = {"text": "e Serveur embarqué", "part": 0, "bbox": (100, 80, 400, 110), "h": 24.0}
    assert T._image_bullets(_ink_with_dot(108, 95), [seg], 1.0) == 1
    assert seg["text"] == "• Serveur embarqué"


def _seg(text, x0, x1, y0=920, conf=50.0):
    return {"text": text, "bbox": (x0, y0, x1, y0 + 30), "conf": conf, "conf_words": conf}


def test_bottom_logo_row_is_dropped():
    segs = [_seg("GRANDES", 200, 300), _seg("Cdio", 450, 520), _seg("EUR-ACE*", 750, 880, conf=87)]
    assert T._drop_logo_strip(segs, (1000.0, 1000.0)) == 3
    assert all(s["drop"] and s["why"] == "logo" for s in segs)


def test_single_bottom_line_is_kept():
    segs = [_seg("Année universitaire", 300, 500), _seg("2025-2026", 510, 650)]
    assert T._drop_logo_strip(segs, (1000.0, 1000.0)) == 0
    assert not any(s.get("drop") for s in segs)
