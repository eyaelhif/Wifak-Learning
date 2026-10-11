
import cv2
import numpy as np
import pytesseract
from PIL import Image

from app.core.config import settings


class OcrFallbackMixin:
    def _ocr_image(self, image: Image.Image, page_number: int) -> tuple[str, float]:
        processed = self._preprocess(image)
        config = f"--oem 3 --psm {settings.tesseract_psm}"
        text = pytesseract.image_to_string(processed, lang=settings.tesseract_langs, config=config)
        data = pytesseract.image_to_data(
            processed,
            lang=settings.tesseract_langs,
            output_type=pytesseract.Output.DICT,
            config=config,
        )

        confidences: list[float] = []
        for token, confidence in zip(data.get("text", []), data.get("conf", [])):
            token = token.strip()
            try:
                conf = float(confidence)
            except ValueError:
                conf = -1.0
            if token and conf >= 0:
                confidences.append(conf)

        avg_confidence = sum(confidences) / len(confidences) if confidences else 0.0
        return text, avg_confidence

    def _preprocess(self, image: Image.Image) -> Image.Image:
        """Prétraitement léger.

        Un prétraitement agressif (débruitage fort + égalisation + binarisation)
        détruit le texte fin des diapositives. On se limite à un redimensionnement
        et une binarisation d'Otsu, seulement utile pour les pages réellement
        scannées (les PDF numériques passent par la couche texte native).
        """
        array = np.array(image)
        gray = cv2.cvtColor(array, cv2.COLOR_RGB2GRAY)

        # Agrandit les petites images pour améliorer la reconnaissance
        height, width = gray.shape[:2]
        if max(height, width) < 1600:
            scale = 1600 / max(height, width)
            gray = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)

        # Débruitage léger puis binarisation d'Otsu (robuste, sans réglage manuel)
        gray = cv2.bilateralFilter(gray, 5, 40, 40)
        _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        return Image.fromarray(binary)
