"""OCR 5 : pages scannées (page tournée, texte clair sur un encadré foncé).

Pages fabriquées (texte dessiné) : les deux premiers tests ne dépendent pas de
Tesseract ; les autres sont sautés s'il n'est pas installé.
Lancer : python -m pytest tests/test_ocr_scans.py
"""
import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont

from app.core.config import settings
from app.services.ocr.ocr_fallback import OcrFallbackMixin

LINES = ["The service receives requests from the mobile application.",
         "Each request is validated, then stored in the database.",
         "A message is published so that other services are notified.",
         "Errors are logged and the client receives a clear answer."]


def font(size):
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # Pillow < 10.1
        pytest.skip("police redimensionnable indisponible")


def page(dark_box=False):
    img = Image.new("RGB", (1240, 1754), "white")
    d = ImageDraw.Draw(img)
    d.text((80, 70), "Architecture of the Payment Service", fill="black", font=font(54))
    for i in range(12):
        d.text((80, 260 + i * 50), LINES[i % 4], fill="black", font=font(28))
    if dark_box:
        d.rectangle((640, 1000, 1180, 1400), fill=(30, 80, 150))
        d.text((670, 1050), "Key point", fill="white", font=font(30))
        d.text((670, 1110), "Never store raw passwords", fill="white", font=font(26))
    return img


def gray_of(img):
    return np.asarray(img.convert("L"))


def test_dark_regions_banner_and_box_but_not_grid():
    img = page(dark_box=True)
    d = ImageDraw.Draw(img)
    for k in range(6):  # grille de tableau : des traits, pas un aplat
        d.line((80, 1450 + k * 50, 600, 1450 + k * 50), fill="black", width=3)
        d.line((80 + k * 100, 1450, 80 + k * 100, 1700), fill="black", width=3)
    boxes = OcrFallbackMixin._dark_regions(gray_of(img))
    assert len(boxes) == 1
    x, y, w, h = boxes[0]
    assert abs(x - 640) < 5 and abs(y - 1000) < 5


def test_fully_dark_page_has_no_dark_region():
    # Thème foncé : Tesseract inverse lui-même la page (mesuré : 98,5 % des
    # mots retrouvés sans rien faire) ; on ne la découpe pas en zones.
    from PIL import ImageOps
    assert OcrFallbackMixin._dark_regions(gray_of(ImageOps.invert(page()))) == []


@pytest.fixture
def ocr():
    import pytesseract
    if settings.tesseract_cmd:
        pytesseract.pytesseract.tesseract_cmd = settings.tesseract_cmd
    try:
        pytesseract.get_tesseract_version()
    except Exception:  # noqa: BLE001
        pytest.skip("Tesseract absent")
    return OcrFallbackMixin()


def text_of(result):
    return " ".join(s["text"] for s in result["segments"])


def test_rotated_page_is_straightened(ocr):
    result = ocr._ocr_page_lines(page().rotate(90, expand=True), engine="tesseract")
    assert result.get("rotation") == 90
    assert "Payment Service" in text_of(result)


def test_upright_page_is_left_alone(ocr):
    result = ocr._ocr_page_lines(page(), engine="tesseract")
    assert "rotation" not in result
    assert "Payment Service" in text_of(result)


def test_light_text_on_dark_box_is_read(ocr):
    # Encadré gris foncé, texte gris clair, scan à 150 dpi compressé en JPEG :
    # sans la relecture en négatif, Tesseract n'y lit que du bruit.
    import io
    img = Image.new("RGB", (1240, 1754), "white")
    d = ImageDraw.Draw(img)
    for i in range(8):
        d.text((80, 260 + i * 50), LINES[i % 4], fill="black", font=font(28))
    d.rectangle((700, 900, 1180, 1300), fill=(60, 60, 60))
    d.text((730, 950), "Key point", fill=(190, 190, 190), font=font(28))
    d.text((730, 1000), "Never store raw passwords", fill=(190, 190, 190), font=font(22))
    buffer = io.BytesIO()
    img.resize((620, 877)).save(buffer, "JPEG", quality=60)
    result = ocr._ocr_page_lines(Image.open(buffer).convert("RGB"), engine="tesseract")
    assert "passwords" in text_of(result)
