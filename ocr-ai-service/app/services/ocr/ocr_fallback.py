"""Lecture OCR (Tesseract) d'une page sans couche texte, avec ses titres.

Une page scannée, une photo ou une capture d'écran ne porte aucune
information typographique exploitable : il faut la retrouver sur l'image.
Ce module fait, en UNE seule passe Tesseract :

1. la lecture du texte, sur une image en niveaux de gris agrandie (et non
   binarisée : la binarisation d'Otsu effaçait les traits fins et les
   apostrophes, d'où des fautes comme « 5.1 Ruplure » ou « disciptine ») ;
2. la mesure, pour chaque ligne lue, de la hauteur des lettres et de
   l'épaisseur des traits (gras) ;
3. le classement des lignes en titre (niveau 1), sous-titre (niveau 2) ou
   texte, à l'échelle du DOCUMENT entier, comme pour la couche texte native.

Avant, une page lue par OCR ne fournissait qu'un texte brut : seuls les
titres numérotés « 5.1 » étaient reconnus (par leur numéro), jamais le titre
du document ni les « ARTICLE 1 », pourtant en gras.
"""

import re
from collections import defaultdict

import cv2
import numpy as np
import pytesseract
from PIL import Image

from app.core.config import settings
from app.core.logging import logger

# Lecteur PaddleOCR (chargé à la première utilisation, voir `_paddle_reader`).
_PADDLE_READER = None
# Modèle de mise en page PaddleOCR (PP-DocLayout), chargé à la première utilisation.
_LAYOUT_MODEL = None

# Étiquettes de PP-DocLayout et leur rôle dans le cours.
_LAYOUT_TITLE = {"doc_title": 1, "paragraph_title": 2}
_LAYOUT_FIGURE = {"image", "chart", "table"}
_LAYOUT_LOGO = {"seal", "header_image", "footer_image"}
_LAYOUT_FURNITURE = {"header", "footer", "number", "footnote"}


# « Chapitre 2 », « Chapitre2 – … », « Partie II », « Chapter 3: … ». Le
# numéro romain est en MAJUSCULES (sans quoi « partiel » serait « Part I »).
_CHAPTER_RE = re.compile(r"^(?i:chapitre|chapter|chap\.|partie|part)\s*(\d+|[IVXLC]+)\b(?!['’])")
# « ARTICLE 1 : Objet… », « Section 2 – … » ; pas « Section 404 requires… »
_ARTICLE_RE = re.compile(
    r"^(?i:article|section)\s+(\d+|[IVXLC]+)\s*(?:$|[:.\-–—)]|(?=[A-ZÀ-ÖØ-Þ«\"]))"
)
# Titre numéroté à deux niveaux ou plus : « 5.1 Rupture… », « 2.3.1 Les… »
# (pas « 3.5 jours : coder », où le nombre est une quantité)
_SUBNUMBER_RE = re.compile(r"^\d{1,2}(\.\d{1,2})+\.?\s+[A-ZÀ-ÖØ-Þ«\"]")
# Puce ou décor lu comme un signe isolé en début de ligne (« > », « ° », « ¢ »).
_GLYPH_TOKEN_RE = re.compile(r"^[^\w\s«\"'(\[]{1,3}$")
# Lignes de code, de formule ou de tableau : jamais des titres.
_CODE_RE = re.compile(
    r"[=;{}|]|//|\(\)"
    r"|^(?:SELECT|FROM|WHERE|GROUP BY|ORDER BY|INSERT|UPDATE|DELETE|CREATE|JOIN|HAVING)(?:\s+[A-Z*]|$)"
    # ligne de sommaire : « APPENDIX J—SAMPLE … ......104 »
    r"|\.{3,}\s*\d+\s*$"
)
# Tesseract lit parfois « 5.2 » comme « 5,2 » en début de ligne.
_MISREAD_BULLET_RE = re.compile(r"^[¢°©®]\s+")
# Puce « • » lue comme « * », « + » ou « _ » (OCR 6) : seulement devant une majuscule, pour ne
# pas toucher à « + 50 points » ou à une formule.
_MISREAD_BULLET2_RE = re.compile(r"^(?:[*+]|_{1,2})\s+(?=[A-ZÀ-ÖØ-Þ])")
_COMMA_NUMBER_RE = re.compile(r"^(\d{1,2}),(\d{1,2})(?=\s+[A-ZÀ-ÖØ-Þ])")
_ELISION_RE = re.compile(r"(?<![\w'’])([cdjlmnst])([AEIOUÉÈÊÀÂÎÔH][a-zà-öø-ÿ]{3,})")
_ELISION_R_RE = re.compile(r"(?<![\w'’])r([AEIOUÉÈÊÀÂÎÔ][a-zà-öø-ÿ]{3,})")


class OcrFallbackMixin:
    # Côté le plus long de l'image transmise à Tesseract. Mesuré sur 92 pages
    # de cours : en dessous, les petites captures (500-800 px) perdaient des
    # lettres ; au-dessus, aucun gain et un temps de calcul qui double.
    OCR_TARGET_SIDE = 2400
    # Une ligne est coupée en deux segments si l'espace entre deux mots
    # dépasse 3 fois la hauteur des lettres (titre + logo sur la même bande,
    # ou deux colonnes d'un formulaire).
    OCR_GAP_SPLIT = 3.0
    # OCR 5 (scans) : médiane de gris sous laquelle la page est « sombre » ;
    # confiance sous laquelle on vérifie l'orientation de la page.
    OCR_DARK_PAGE = 100
    OCR_ROTATE_CHECK = 65.0
    # Seuils de classement (rapport à la hauteur / l'épaisseur du corps).
    OCR_SIZE_HEADING = 1.35
    OCR_BOLD_RATIO = 1.25
    OCR_LEVEL_GAP = 1.15

    # ── Lecture ──────────────────────────────────────────────────────
    def _ocr_image(self, image: Image.Image, page_number: int) -> tuple[str, float]:
        """Texte brut et confiance moyenne d'une image (sans les titres).

        Conservé pour l'évaluation de l'OCR (`app/evaluation/ocr_eval.py`) :
        mêmes réglages et même lecture que le pipeline principal.
        """
        result = self._ocr_page_lines(image)
        for seg in result["segments"]:
            seg["text"] = self._ocr_fix_text(seg["text"])
        return self._ocr_plain_text(result["segments"]), result["confidence"]

    def _prepare_for_ocr(self, image: Image.Image) -> tuple[np.ndarray, np.ndarray, float]:
        """Image en niveaux de gris agrandie (pour Tesseract) et sa version
        binarisée (servant UNIQUEMENT à mesurer l'épaisseur des traits)."""
        gray = cv2.cvtColor(np.array(image.convert("RGB")), cv2.COLOR_RGB2GRAY)
        height, width = gray.shape[:2]
        scale = 1.0
        if max(height, width) < self.OCR_TARGET_SIDE:
            scale = self.OCR_TARGET_SIDE / max(height, width)
            gray = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_LANCZOS4)
        smooth = cv2.bilateralFilter(gray, 5, 40, 40)
        _, binary = cv2.threshold(smooth, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        return gray, binary, scale

    @staticmethod
    def _stroke_maps(binary: np.ndarray) -> tuple:
        """Cartes de distance calculées UNE fois par page : l'épaisseur d'un
        trait vaut deux fois la distance mesurée sur son axe central."""
        ink = (binary == 0).astype(np.uint8)
        kernel = np.ones((3, 3), np.uint8)
        dist = cv2.distanceTransform(ink, cv2.DIST_L2, 3)
        ridge = (dist >= cv2.dilate(dist, kernel) - 1e-6) & (dist > 0)
        # Texte clair sur fond foncé (bandeau de titre) : on mesure le fond.
        dist_inv = cv2.distanceTransform(1 - ink, cv2.DIST_L2, 3)
        ridge_inv = (dist_inv >= cv2.dilate(dist_inv, kernel) - 1e-6) & (dist_inv > 0)
        return ink, dist, ridge, dist_inv, ridge_inv

    @staticmethod
    def _word_stroke(maps: tuple, box: tuple[int, int, int, int]) -> float:
        ink, dist, ridge, dist_inv, ridge_inv = maps
        x, y, w, h = box
        window = (slice(max(0, y), y + h), slice(max(0, x), x + w))
        if ink[window].size == 0:
            return 0.0
        if ink[window].mean() > 0.6:
            values = dist_inv[window][ridge_inv[window]]
        else:
            values = dist[window][ridge[window]]
        return float(2 * np.median(values)) if values.size else 0.0

    @staticmethod
    def _scan_fixes() -> bool:
        return bool(getattr(settings, "ocr_scan_fixes", True))

    def _ocr_page_lines(self, image: Image.Image, engine: str | None = None) -> dict:
        """Lit une image (voir `_read_page_once`) ; OCR 5 : si la lecture est
        mauvaise, vérifie l'orientation de la page et la relit redressée."""
        result = self._read_page_once(image, engine)
        if not self._scan_fixes() or result["confidence"] >= self.OCR_ROTATE_CHECK:
            return result
        angle = self._osd_rotation(image)
        if not angle:
            return result
        turned = image.rotate(-angle, expand=True)
        second = self._read_page_once(turned, engine)

        def chars(r: dict) -> int:
            return sum(sum(c.isalnum() for c in s["text"]) for s in r["segments"])

        # Gardée seulement si la page redressée se lit NETTEMENT mieux.
        if second["confidence"] >= result["confidence"] + 10 and chars(second) >= 0.8 * chars(result):
            second["rotation"] = angle
            logger.info("ocr_page_rotated", angle=angle,
                        before=round(result["confidence"], 1), after=round(second["confidence"], 1))
            return second
        return result

    @staticmethod
    def _osd_rotation(image: Image.Image) -> int:
        """Angle (90, 180, 270, sens horaire) pour redresser la page, selon la
        détection d'orientation de Tesseract ; 0 si droite ou indécidable."""
        try:
            gray = image.convert("L")
            side = max(gray.size)
            if side > 2000:
                gray = gray.resize((round(gray.width * 2000 / side), round(gray.height * 2000 / side)))
            if float(np.median(np.asarray(gray))) < OcrFallbackMixin.OCR_DARK_PAGE:
                from PIL import ImageOps
                gray = ImageOps.invert(gray)
            osd = pytesseract.image_to_osd(gray, config="--psm 0 -c min_characters_to_try=5",
                                           output_type=pytesseract.Output.DICT)
        except Exception:  # noqa: BLE001 - trop peu de texte, osd.traineddata absent…
            return 0
        angle = int(osd.get("rotate", 0) or 0) % 360
        return angle if angle in (90, 180, 270) else 0

    def _read_page_once(self, image: Image.Image, engine: str | None = None) -> dict:
        """Lit une image et renvoie ses segments de ligne mesurés.

        Chaque segment : texte, hauteur des lettres, épaisseur des traits,
        boîte (en pixels de l'image ORIGINALE), confiance (0-100), clé
        (bloc, paragraphe, ligne) et rangée. Le moteur de lecture se choisit
        avec le réglage `ocr_engine` (« tesseract » ou « paddle ») : la
        détection des titres qui suit est la même pour les deux.
        """
        wanted = (engine or getattr(settings, "ocr_engine", "tesseract") or "tesseract").lower()
        gray, binary, scale = self._prepare_for_ocr(image)
        maps = self._stroke_maps(binary)
        used = "tesseract"
        engine_error = ""
        segments: list[dict] = []
        confidences: list[float] = []
        layout_wanted = "+layout" in wanted or bool(getattr(settings, "ocr_layout", False))
        layout: list[dict] = []
        if layout_wanted:
            try:
                layout = self._layout_regions(image)
            except Exception as exc:  # noqa: BLE001 - modèle absent ou en erreur
                logger.warning("paddle_layout_unavailable", error=str(exc))
                engine_error = f"layout {type(exc).__name__}: {exc}"
        if wanted.startswith("paddle"):
            try:
                segments, confidences = self._paddle_segments(image, maps, scale, layout)
                used = "paddle"
            except Exception as exc:  # noqa: BLE001 - moteur absent ou en erreur
                logger.warning("paddle_ocr_unavailable", error=str(exc))
                engine_error = (engine_error + f" | {type(exc).__name__}: {exc}").strip(" |")
        if used == "tesseract":
            segments, confidences = self._tesseract_segments(gray, maps, scale)
            if self._scan_fixes():
                segments, confidences = self._dark_region_segments(gray, maps, scale, segments, confidences)
            if getattr(settings, "ocr_template_mask", True):
                # OCR 6 : puces rondes vues dans l'image (template_mask.py)
                from app.services.ocr.template_mask import TemplateMaskMixin as _OCR6
                _OCR6._image_bullets(maps[0], segments, scale)
                _OCR6._drop_logo_strip(segments, image.size)

        width, height = image.size
        confidence = float(np.mean(confidences)) if confidences else 0.0
        result = {"segments": segments, "size": (float(width), float(height)),
                  "confidence": confidence, "engine": used, "engine_error": engine_error}
        if layout:
            result["layout"] = layout
        if result.get("layout"):
            result["figures"] = self._layout_figures(image, result["layout"])
        else:
            result["figures"] = self._find_figures(image, segments)
        return result

    # ── Mise en page PaddleOCR (PP-DocLayout) ────────────────────────
    @staticmethod
    def _layout_model():
        global _LAYOUT_MODEL
        if _LAYOUT_MODEL is None:
            from paddleocr import LayoutDetection  # dépendance facultative

            name = getattr(settings, "paddle_layout_model", "PP-DocLayout_plus-L") or "PP-DocLayout_plus-L"
            try:
                _LAYOUT_MODEL = LayoutDetection(model_name=name, enable_mkldnn=False)
            except (TypeError, ValueError):
                _LAYOUT_MODEL = LayoutDetection(model_name=name)
        return _LAYOUT_MODEL

    def _layout_regions(self, image: Image.Image) -> list[dict]:
        """Zones étiquetées de la page (titre, texte, image, tableau,
        en-tête…), en pixels de l'image d'origine."""
        bgr = cv2.cvtColor(np.array(image.convert("RGB")), cv2.COLOR_RGB2BGR)
        regions: list[dict] = []
        for res in self._layout_model().predict(bgr, batch_size=1, layout_nms=True) or []:
            data = res if isinstance(res, dict) else {}
            if not data and hasattr(res, "json"):
                raw = res.json
                data = raw.get("res", raw) if isinstance(raw, dict) else {}
            for box in data.get("boxes") or []:
                coords = [float(v) for v in (box.get("coordinate") or [])][:4]
                if len(coords) != 4:
                    continue
                regions.append({"label": str(box.get("label", "")), "score": float(box.get("score", 0.0)),
                                "bbox": tuple(coords)})
        return regions

    def _layout_figures(self, image: Image.Image, regions: list[dict]) -> list[dict]:
        rgb = image.convert("RGB")
        width, height = rgb.size
        figures: list[dict] = []
        for region in regions:
            label = region["label"]
            if label not in _LAYOUT_FIGURE and label not in _LAYOUT_LOGO:
                continue
            x0, y0, x1, y1 = region["bbox"]
            if (x1 - x0) < 8 or (y1 - y0) < 8:
                continue
            crop = rgb.crop((int(x0), int(y0), int(x1), int(y1)))
            figures.append({
                "bbox": (x0, y0, x1, y1), "crop": crop, "hash": self._dhash(crop),
                "area": (x1 - x0) * (y1 - y0) / float(width * height),
                "kind": "logo" if label in _LAYOUT_LOGO else "figure",
                "source": "layout", "label": label,
            })
        return figures

    def _apply_layout(self, page: dict) -> None:
        """Les étiquettes de PP-DocLayout tranchent titre / texte / mobilier.

        Les garde-fous sont appliqués à la zone « titre » ENTIÈRE (un titre sur
        deux lignes est jugé d'un bloc), pas ligne par ligne.
        """
        regions = page.get("layout") or []
        if not regions:
            return
        height = page["size"][1]
        assigned: list[tuple[dict, int]] = []
        for seg in page["segments"]:
            if seg.get("drop"):
                continue
            x0, y0, x1, y1 = seg["bbox"]
            area = max(1.0, (x1 - x0) * (y1 - y0))
            best, best_overlap = None, 0.0
            for index, region in enumerate(regions):
                rx0, ry0, rx1, ry1 = region["bbox"]
                overlap = max(0.0, min(x1, rx1) - max(x0, rx0)) * max(0.0, min(y1, ry1) - max(y0, ry0))
                if overlap > best_overlap:
                    best, best_overlap = index, overlap
            if best is not None and best_overlap >= 0.5 * area:
                assigned.append((seg, best))

        # Verdict par zone « titre ».
        members: dict[int, list[dict]] = defaultdict(list)
        for seg, best in assigned:
            if regions[best]["label"] in _LAYOUT_TITLE:
                members[best].append(seg)
        accepted: dict[int, bool] = {}
        for best, segs in members.items():
            text = " ".join(s["text"].strip() for s in segs)
            words = len(text.split())
            first = segs[0]
            bullet = first.get("glyph") and first["bbox"][1] > 0.25 * height
            sentence = (
                words > 20 or len(text) > 150 or (text.endswith(".") and words > 8)
                or bool(_CODE_RE.search(text))
            )
            not_heading = (
                text.endswith((",", ";"))
                # plus petit que le texte courant : texte d'une capture d'écran
                or max(s.get("ratio", 1.0) for s in segs) < 0.9
                # élément de liste numéroté par un tiret (« 3- L'Étudiant »)
                or bool(re.match(r"^\d{1,2}\s*-\s", text))
            )
            accepted[best] = not (bullet or sentence or not_heading)

        for seg, best in assigned:
            label = regions[best]["label"]
            if label in _LAYOUT_TITLE:
                if not accepted.get(best):
                    if seg.get("why") in ("taille", "gras"):
                        seg["level"], seg["why"] = 0, ""
                    continue
                if seg.get("why") in ("chapitre", "article", "numéro"):
                    seg["layout_region"] = best
                    continue
                if seg.get("why") == "taille" and seg.get("ratio", 0) >= 1.6:
                    # Grand titre : son niveau se décide par la taille, comme
                    # les autres grands titres du document.
                    seg["layout_region"] = best
                    continue
                seg["level"], seg["why"], seg["layout_region"] = _LAYOUT_TITLE[label], "layout", best
            elif label in _LAYOUT_FURNITURE and seg.get("ratio", 1.0) < self.OCR_SIZE_HEADING:
                seg["level"], seg["why"], seg["drop"] = 0, "mobilier", True
            elif seg.get("why") == "gras" or (seg.get("why") == "taille" and seg.get("ratio", 0) < 1.6):
                # Zone de texte selon la mise en page : un simple gras ou une
                # taille à peine plus grande n'en font pas un titre ; une très
                # grande taille (titre de couverture) reste un titre.
                seg["level"], seg["why"] = 0, ""

    def _tesseract_segments(self, gray: np.ndarray, maps: tuple, scale: float,
                            offset: tuple[int, int] = (0, 0), psm: int | None = None,
                            block_base: int = 0) -> tuple[list, list]:
        """Segments de ligne lus par Tesseract. `offset` / `block_base` servent
        à relire une zone découpée (fond foncé) : ses boîtes sont replacées
        dans la page et ses blocs numérotés à part."""
        config = f"--oem 3 --psm {psm or settings.tesseract_psm}"
        data = pytesseract.image_to_data(
            Image.fromarray(gray), lang=settings.tesseract_langs,
            config=config, output_type=pytesseract.Output.DICT,
        )
        ox, oy = offset
        if ox or oy:
            data["left"] = [v + ox for v in data["left"]]
            data["top"] = [v + oy for v in data["top"]]

        by_line: dict[tuple, list[int]] = defaultdict(list)
        for i, token in enumerate(data.get("text", [])):
            if token and token.strip():
                key = (block_base + data["block_num"][i], data["par_num"][i], data["line_num"][i])
                by_line[key].append(i)

        def conf_of(i: int) -> float:
            try:
                return float(data["conf"][i])
            except (TypeError, ValueError):
                return -1.0

        segments: list[dict] = []
        confidences: list[float] = []
        for key in sorted(by_line):
            ids = sorted(by_line[key], key=lambda i: data["left"][i])
            letter_h = float(np.median([data["height"][i] for i in ids]))
            groups = [[ids[0]]]
            for prev, cur in zip(ids, ids[1:]):
                gap = data["left"][cur] - (data["left"][prev] + data["width"][prev])
                if gap > self.OCR_GAP_SPLIT * letter_h:
                    groups.append([cur])
                else:
                    groups[-1].append(cur)
            for part, group in enumerate(groups):
                confs = [conf_of(i) for i in group if conf_of(i) >= 0]
                confidences.extend(confs)
                x0 = min(data["left"][i] for i in group)
                y0 = min(data["top"][i] for i in group)
                x1 = max(data["left"][i] + data["width"][i] for i in group)
                y1 = max(data["top"][i] + data["height"][i] for i in group)
                segments.append({
                    "key": key,
                    "row": key,
                    "part": part,
                    "n_parts": len(groups),
                    "text": " ".join(data["text"][i].strip() for i in group),
                    "h": float(np.median([data["height"][i] for i in group])) / scale,
                    "sw": float(np.median([
                        self._word_stroke(maps, (data["left"][i], data["top"][i],
                                                 data["width"][i], data["height"][i]))
                        for i in group
                    ])) / scale,
                    "bbox": (x0 / scale, y0 / scale, x1 / scale, y1 / scale),
                    "conf": float(np.mean(confs)) if confs else 0.0,
                    # Confiance des seuls vrais mots (2 caractères ou plus) : un
                    # décor lu comme « D » devant un titre ne doit pas le disqualifier.
                    "conf_words": float(np.mean([
                        conf_of(i) for i in group
                        if conf_of(i) >= 0 and sum(c.isalnum() for c in data["text"][i]) >= 2
                    ] or [np.mean(confs) if confs else 0.0])),
                })
        return segments, confidences

    @staticmethod
    def _dark_regions(gray: np.ndarray) -> list[tuple[int, int, int, int]]:
        """Grandes zones pleines et sombres contenant un peu de clair : bandeaux
        de titre, encadrés foncés (texte clair sur fond foncé)."""
        height, width = gray.shape[:2]
        page = float(height * width)
        if float(np.median(gray)) < OcrFallbackMixin.OCR_DARK_PAGE:
            return []  # page entière sombre (thème foncé) : Tesseract l'inverse lui-même
        mask = (gray < 110).astype(np.uint8)
        n, _labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
        found = []
        for i in range(1, n):
            x, y, w, h, area = (int(v) for v in stats[i])
            rect = float(w * h)
            if rect < 0.005 * page or rect > 0.6 * page or h < 20 or w < 60:
                continue
            if area / rect < 0.55:
                continue  # cadre, grille de tableau, traits : pas un aplat
            # Pixels nettement plus clairs que le fond de la zone (le texte,
            # même flou ou gris clair sur un scan compressé).
            roi = gray[y:y + h, x:x + w]
            light = float((roi > float(np.median(roi)) + 50).mean())
            if not 0.002 <= light <= 0.45:
                continue  # aplat vide ou image claire
            found.append((rect, (x, y, w, h)))
        found.sort(reverse=True)
        return [box for _r, box in found[:8]]

    def _dark_region_segments(self, gray: np.ndarray, maps: tuple, scale: float,
                              segments: list, confidences: list) -> tuple[list, list]:
        """OCR 5 : relit chaque zone sombre en NÉGATIF (texte clair → texte
        foncé). Sa lecture remplace celle de la page seulement si elle est
        nettement meilleure (plus de lettres lues avec une bonne confiance)."""
        regions = self._dark_regions(gray)
        if not regions:
            return segments, confidences

        def score(segs: list) -> float:
            return sum(sum(c.isalnum() for c in s["text"]) * max(s["conf_words"], 0.0) for s in segs)

        changed = False
        for r, (x, y, w, h) in enumerate(regions):
            pad = 12
            crop = 255 - gray[y:y + h, x:x + w]
            # Contraste étiré : le fond (ex-foncé) devient blanc comme la marge
            # ajoutée, sinon Tesseract sépare la marge du fond et non le texte.
            lo, hi = (float(v) for v in np.percentile(crop, (1, 80)))
            if hi - lo >= 20:
                crop = np.clip((crop.astype(np.float32) - lo) * 255.0 / (hi - lo), 0, 255).astype(np.uint8)
            crop = cv2.copyMakeBorder(crop, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=255)
            try:
                new, _ = self._tesseract_segments(crop, maps, scale, offset=(x - pad, y - pad),
                                                  psm=6, block_base=1000 * (r + 1))
            except Exception as exc:  # noqa: BLE001
                logger.warning("ocr_dark_region_failed", error=str(exc))
                continue
            # Seules les lignes de vrais mots, lues avec assurance : les
            # étiquettes d'un graphique foncé (« 2005 », « 130 ») et le bruit
            # d'une photo sont écartés.
            new = [s for s in new if s["conf_words"] >= 70 and sum(c.isalpha() for c in s["text"]) >= 3]
            if not new:
                continue
            x0, y0, x1, y1 = x / scale, y / scale, (x + w) / scale, (y + h) / scale

            def inside(s: dict) -> bool:
                bx0, by0, bx1, by1 = s["bbox"]
                cx, cy = (bx0 + bx1) / 2.0, (by0 + by1) / 2.0
                return x0 <= cx <= x1 and y0 <= cy <= y1

            old = [i for i, s in enumerate(segments) if inside(s)]
            if score(new) <= 1.15 * score([segments[i] for i in old]):
                continue
            if old:
                at = old[0]
            else:
                at = next((i for i, s in enumerate(segments) if s["bbox"][1] >= y0), len(segments))
            keep = [s for i, s in enumerate(segments) if i not in set(old)]
            at -= sum(1 for i in old if i < at)
            segments = keep[:at] + new + keep[at:]
            changed = True
        if changed:
            # Confiance de la page recalculée sur les lignes gardées.
            confidences = [s["conf"] for s in segments for _ in range(max(1, len(s["text"].split())))]
        return segments, confidences

    # ── PaddleOCR ────────────────────────────────────────────────────
    @staticmethod
    def _paddle_reader():
        """Lecteur PaddleOCR créé une seule fois (chargement des modèles)."""
        global _PADDLE_READER
        if _PADDLE_READER is None:
            from paddleocr import PaddleOCR  # import tardif : dépendance facultative

            lang = getattr(settings, "paddle_lang", "fr") or "fr"
            try:
                # PaddleOCR 3.x
                # oneDNN (MKLDNN) désactivé : avec PaddlePaddle 3.x sous Windows,
                # il fait échouer les modèles PP-OCRv5 (« ConvertPirAttribute2Runtime
                # Attribute not support »).
                # Modèle de DÉTECTION « mobile » : le modèle « server » par défaut
                # prend plusieurs minutes par page sur un processeur sans oneDNN.
                options = dict(
                    lang=lang,
                    use_doc_orientation_classify=False,
                    use_doc_unwarping=False,
                    use_textline_orientation=False,
                    enable_mkldnn=False,
                )
                det_model = getattr(settings, "paddle_det_model", "PP-OCRv5_mobile_det")
                if det_model:
                    options["text_detection_model_name"] = det_model
                _PADDLE_READER = PaddleOCR(**options)
            except (TypeError, ValueError):
                # PaddleOCR 2.x
                _PADDLE_READER = PaddleOCR(lang=lang, use_angle_cls=True, show_log=False)
        return _PADDLE_READER

    @classmethod
    def _paddle_raw_lines(cls, bgr: np.ndarray) -> list[tuple[list, str, float]]:
        """(polygone, texte, score 0-1) pour chaque ligne lue, quelle que
        soit la version de PaddleOCR installée."""
        reader = cls._paddle_reader()
        lines: list[tuple[list, str, float]] = []
        if hasattr(reader, "predict"):
            for res in reader.predict(bgr) or []:
                data = res if isinstance(res, dict) else {}
                if not data and hasattr(res, "json"):
                    raw = res.json
                    data = raw.get("res", raw) if isinstance(raw, dict) else {}
                texts = data.get("rec_texts") or []
                scores = data.get("rec_scores") or []
                polys = data.get("rec_polys")
                if polys is None or len(polys) == 0:
                    polys = data.get("dt_polys") or []
                for poly, text, score in zip(polys, texts, scores):
                    lines.append((np.asarray(poly).tolist(), str(text), float(score)))
        else:
            for page in reader.ocr(bgr, cls=True) or []:
                for item in page or []:
                    poly, (text, score) = item[0], item[1]
                    lines.append((np.asarray(poly).tolist(), str(text), float(score)))
        return lines

    def _paddle_segments(
        self, image: Image.Image, maps: tuple, scale: float, layout: list[dict] | None = None,
    ) -> tuple[list, list]:
        """Segments au même format que Tesseract, à partir des lignes de
        PaddleOCR. PaddleOCR ne donne ni bloc ni paragraphe : on les
        reconstruit (rangées, puis lignes empilées de même taille)."""
        rgb = np.array(image.convert("RGB"))
        if scale != 1.0:
            rgb = cv2.resize(rgb, None, fx=scale, fy=scale, interpolation=cv2.INTER_LANCZOS4)
        bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)

        units: list[dict] = []
        for poly, text, score in self._paddle_raw_lines(bgr):
            text = " ".join(text.split())
            if not text or not poly:
                continue
            xs = [float(p[0]) for p in poly]
            ys = [float(p[1]) for p in poly]
            units.append({"text": text, "conf": 100.0 * score,
                          "x0": min(xs), "y0": min(ys), "x1": max(xs), "y1": max(ys)})
        # Zones de la mise en page (PP-DocLayout), ramenées à l'image agrandie :
        # elles disent quelles lignes vont ensemble (colonnes, paragraphes).
        regions = [tuple(v * scale for v in r["bbox"]) for r in (layout or [])]
        return self._units_to_segments(units, maps, scale, regions)

    @staticmethod
    def _glyph_height(maps: tuple, box: tuple[int, int, int, int]) -> float:
        """Hauteur des lettres d'une ligne détectée par PaddleOCR.

        La boîte de PaddleOCR est élargie autour du texte et sa hauteur varie
        avec les lettres présentes : elle ne mesure pas la taille de police.
        On mesure donc les caractères eux-mêmes (80e centile des hauteurs des
        taches d'encre), comme la hauteur d'un mot chez Tesseract.
        """
        ink = maps[0]
        x, y, w, h = box
        crop = ink[max(0, y):y + h, max(0, x):x + w]
        if crop.size == 0:
            return 0.0
        if crop.mean() > 0.6:  # texte clair sur fond foncé
            crop = 1 - crop
        count, _labels, stats, _ = cv2.connectedComponentsWithStats(crop.astype(np.uint8))
        heights = [int(stats[i, 3]) for i in range(1, count)
                   if stats[i, 3] >= 3 and stats[i, 3] < 0.98 * crop.shape[0]]
        if not heights:
            return 0.0
        return float(np.percentile(heights, 80))

    @staticmethod
    def _region_of(box: dict, regions: list[tuple]) -> int | None:
        """Indice de la zone de mise en page qui contient l'essentiel de la boîte."""
        area = max(1.0, (box["x1"] - box["x0"]) * (box["y1"] - box["y0"]))
        best, best_overlap = None, 0.0
        for index, (rx0, ry0, rx1, ry1) in enumerate(regions):
            overlap = (max(0.0, min(box["x1"], rx1) - max(box["x0"], rx0))
                       * max(0.0, min(box["y1"], ry1) - max(box["y0"], ry0)))
            if overlap > best_overlap:
                best, best_overlap = index, overlap
        return best if best_overlap >= 0.5 * area else None

    def _units_to_segments(
        self, units: list[dict], maps: tuple, scale: float, regions: list[tuple] | None = None,
    ) -> tuple[list, list]:
        """Regroupe des boîtes de texte en rangées, lignes et paragraphes.

        Coordonnées d'entrée : pixels de l'image agrandie (`scale`)."""
        if not units:
            return [], []
        regions = regions or []
        for u in units:
            u["h"] = max(1.0, u["y1"] - u["y0"])
            u["region"] = self._region_of(u, regions) if regions else None

        # 1. Rangées : boîtes qui se recouvrent verticalement.
        units.sort(key=lambda u: (u["y0"] + u["y1"]) / 2.0)
        rows: list[list[dict]] = []
        for u in units:
            placed = False
            for row in rows[-4:]:
                if any(
                    min(u["y1"], ref["y1"]) - max(u["y0"], ref["y0"]) >= 0.5 * min(u["h"], ref["h"])
                    for ref in row
                ):
                    row.append(u)
                    placed = True
                    break
            if not placed:
                rows.append([u])

        # 2. Dans une rangée : morceaux d'une même ligne recollés ; un grand
        #    espace sépare deux segments (titre + logo, colonnes).
        lines: list[dict] = []
        for r_index, row in enumerate(rows):
            row.sort(key=lambda u: u["x0"])
            merged: list[dict] = [dict(row[0])]
            for u in row[1:]:
                last = merged[-1]
                gap = u["x0"] - last["x1"]
                # Un espace de moins d'une demi-hauteur de ligne sépare deux mots ;
                # au-delà, ce sont deux blocs (deux colonnes, titre et logo).
                # Jamais deux zones différentes de la mise en page (deux colonnes).
                same_zone = u["region"] == last.get("region")
                if same_zone and gap < 0.6 * max(last["h"], u["h"]):
                    total = len(last["text"]) + len(u["text"])
                    last["conf"] = (last["conf"] * len(last["text"]) + u["conf"] * len(u["text"])) / max(total, 1)
                    last["text"] = f"{last['text']} {u['text']}"
                    last["x1"] = max(last["x1"], u["x1"])
                    last["y0"] = min(last["y0"], u["y0"])
                    last["y1"] = max(last["y1"], u["y1"])
                    last["h"] = max(1.0, last["y1"] - last["y0"])
                else:
                    merged.append(dict(u))
            for part, u in enumerate(merged):
                u["row"] = ("rang", r_index)
                u["part"] = part
                u["n_parts"] = len(merged)
                lines.append(u)

        # 3. Paragraphes : lignes empilées, proches, de même taille, alignées.
        lines.sort(key=lambda u: (u["y0"], u["x0"]))
        paragraphs: list[list[dict]] = []
        # Avec la mise en page : un paragraphe = une zone (texte, titre…).
        zoned: dict[int, list[dict]] = {}
        for u in lines:
            if u["region"] is not None:
                zoned.setdefault(u["region"], []).append(u)
        zone_pars = set()
        for zone in sorted(zoned, key=lambda z: (regions[z][1], regions[z][0])):
            paragraphs.append(zoned[zone])
            zone_pars.add(id(zoned[zone]))
        for u in lines:
            if u["region"] is not None:
                continue
            best, best_gap = None, None
            for par in paragraphs:
                if id(par) in zone_pars:
                    continue
                last = par[-1]
                gap = u["y0"] - last["y1"]
                tall = max(u["h"], last["h"])
                if not (-0.2 * tall <= gap < 0.9 * tall):
                    continue
                if not (0.75 <= u["h"] / last["h"] <= 1.33):
                    continue
                overlap = min(u["x1"], last["x1"]) - max(u["x0"], last["x0"])
                aligned = abs(u["x0"] - last["x0"]) <= 1.5 * tall
                if overlap <= 0.3 * min(u["x1"] - u["x0"], last["x1"] - last["x0"]) and not aligned:
                    continue
                if best_gap is None or gap < best_gap:
                    best, best_gap = par, gap
            if best is None:
                paragraphs.append([u])
            else:
                best.append(u)

        # 4. Ordre de lecture. Un vrai paragraphe en colonne (3 lignes ou
        #    plus, lignes larges) se lit d'un bloc ; le reste (formulaire,
        #    libellé + valeur) se lit rangée par rangée, de gauche à droite.
        page_width = max(u["x1"] for u in lines) - min(u["x0"] for u in lines)
        items: list[tuple[float, float, float, list[tuple[int, int, dict]]]] = []
        for p_index, par in enumerate(paragraphs, 1):
            # Texte suivi : lignes de largeur régulière (justifiées ou presque),
            # que la colonne soit large ou étroite (mise en page à 3 colonnes).
            longest = max(u["x1"] - u["x0"] for u in par)
            regular = sum(1 for u in par if u["x1"] - u["x0"] >= 0.8 * longest)
            column = len(par) >= 3 and regular >= 0.6 * len(par) and longest >= 0.15 * page_width
            if id(par) in zone_pars and len(par) >= 2:
                column = True  # zone de la mise en page : se lit d'un bloc
            entries = [(p_index, l_index, u) for l_index, u in enumerate(par, 1)]
            if column:
                items.append((par[0]["y0"], par[-1]["y1"], par[0]["x0"], entries))
            else:
                for entry in entries:
                    u = entry[2]
                    items.append((u["y0"], u["y1"], u["x0"], [entry]))
        items.sort(key=lambda it: it[0])
        ordered: list[tuple[int, int, dict]] = []
        band: list = []
        band_bottom = None
        for item in items:
            first_h = item[3][0][2]["h"]
            if band and item[0] < band_bottom - 0.5 * first_h:
                band.append(item)
                continue
            for it in sorted(band, key=lambda it: it[2]):
                ordered.extend(it[3])
            band, band_bottom = [item], item[1]
        for it in sorted(band, key=lambda it: it[2]):
            ordered.extend(it[3])

        segments: list[dict] = []
        confidences: list[float] = []
        if True:
            for p_index, l_index, u in ordered:
                confidences.append(u["conf"])
                box = (int(u["x0"]), int(u["y0"]), int(u["x1"] - u["x0"]), int(u["y1"] - u["y0"]))
                letters_h = self._glyph_height(maps, box) or u["h"]
                segments.append({
                    "key": (p_index, 1, l_index),
                    "row": u["row"],
                    "part": u["part"],
                    "n_parts": u["n_parts"],
                    "text": u["text"],
                    "h": letters_h / scale,
                    "sw": self._word_stroke(maps, box) / scale,
                    "bbox": (u["x0"] / scale, u["y0"] / scale, u["x1"] / scale, u["y1"] / scale),
                    "conf": u["conf"],
                })
        return segments, confidences

    # ── Images de la page (figures) et logos ────────────────────────
    # Une figure couvre au moins cette part de la page ; en dessous, c'est
    # une icône, une puce ou un décor.
    FIGURE_MIN_AREA = 0.015
    # Un logo : petit visuel (moins de 5 % de la page) dans un coin, ou un
    # visuel répété au même endroit sur beaucoup de pages.
    LOGO_MAX_AREA = 0.05

    def _find_figures(self, image: Image.Image, segments: list[dict]) -> list[dict]:
        """Zones dessinées de la page qui ne sont pas du texte (schéma,
        photo, capture d'écran, logo), en pixels de l'image d'origine.

        Les contours de l'image sont cherchés APRÈS avoir effacé les lignes
        de texte lues : ce qui reste et forme une zone assez grande et assez
        riche en traits est un visuel. Un simple cadre ou un bandeau de
        couleur unie (peu de traits à l'intérieur) n'en est pas un.
        """
        rgb = np.array(image.convert("RGB"))
        height, width = rgb.shape[:2]
        if height < 20 or width < 20:
            return []
        shrink = min(1.0, 1200.0 / max(height, width))
        small = cv2.resize(rgb, None, fx=shrink, fy=shrink, interpolation=cv2.INTER_AREA) if shrink < 1.0 else rgb
        gray = cv2.cvtColor(small, cv2.COLOR_RGB2GRAY)
        sh, sw = gray.shape[:2]
        edges = cv2.Canny(gray, 50, 150)
        for seg in segments:
            x0, y0, x1, y1 = (v * shrink for v in seg["bbox"])
            pad = 0.25 * seg["h"] * shrink
            edges[max(0, int(y0 - pad)):int(y1 + pad) + 1, max(0, int(x0 - pad)):int(x1 + pad) + 1] = 0
        k = max(3, int(0.015 * max(sh, sw)))
        joined = cv2.dilate(edges, np.ones((k, k), np.uint8))
        count, labels, stats, _ = cv2.connectedComponentsWithStats(joined)
        page_area = float(sh * sw)
        # Morceaux de dessin (icônes, traits, cadres) à leur boîte exacte ;
        # les morceaux voisins d'un même schéma sont ensuite regroupés.
        pieces: list[list[int]] = []
        for i in range(1, count):
            bx, by, bw, bh, _area = stats[i]
            if bw * bh < 0.001 * page_area:
                continue
            inside = (labels[by:by + bh, bx:bx + bw] == i) & (edges[by:by + bh, bx:bx + bw] > 0)
            ys, xs = np.nonzero(inside)
            if xs.size == 0:
                continue
            pieces.append([bx + int(xs.min()), by + int(ys.min()),
                           bx + int(xs.max()) + 1, by + int(ys.max()) + 1, int(xs.size)])
        reach = 0.04 * max(sh, sw)
        merged = True
        while merged and len(pieces) > 1:
            merged = False
            for a in range(len(pieces)):
                for b in range(a + 1, len(pieces)):
                    p, q = pieces[a], pieces[b]
                    dx = max(q[0] - p[2], p[0] - q[2], 0)
                    dy = max(q[1] - p[3], p[1] - q[3], 0)
                    if dx <= reach and dy <= reach:
                        pieces[a] = [min(p[0], q[0]), min(p[1], q[1]), max(p[2], q[2]),
                                     max(p[3], q[3]), p[4] + q[4]]
                        pieces.pop(b)
                        merged = True
                        break
                if merged:
                    break

        # Les libellés courts collés au dessin (« Jenkins C.I Server ») font
        # partie du schéma : la boîte de la figure les englobe.
        heights = [seg["h"] for seg in segments]
        typical_h = float(np.median(heights)) if heights else 0.0
        labels_px = [
            [v * shrink for v in seg["bbox"]] + [seg["h"] * shrink] for seg in segments
            if len(seg["text"].split()) <= 6 and seg["h"] <= 1.2 * typical_h
            # pas les pieds ni les en-têtes de page (date, numéro, titre du module)
            and 0.06 * sh < seg["bbox"][1] * shrink and seg["bbox"][3] * shrink < 0.94 * sh
        ]
        for piece in pieces:
            if (piece[2] - piece[0]) * (piece[3] - piece[1]) < self.FIGURE_MIN_AREA * page_area:
                continue
            for lx0, ly0, lx1, ly1, lh in labels_px:
                dx = max(lx0 - piece[2], piece[0] - lx1, 0)
                dy = max(ly0 - piece[3], piece[1] - ly1, 0)
                # Libellé dans le prolongement du dessin : il le chevauche en
                # largeur (dessous / dessus) ou en hauteur (à côté).
                over_x = min(lx1, piece[2]) - max(lx0, piece[0])
                over_y = min(ly1, piece[3]) - max(ly0, piece[1])
                aligned = over_x >= 0.5 * (lx1 - lx0) or over_y >= 0.5 * (ly1 - ly0)
                if dx <= lh and dy <= lh and aligned:
                    piece[0], piece[1] = min(piece[0], int(lx0)), min(piece[1], int(ly0))
                    piece[2], piece[3] = max(piece[2], int(lx1) + 1), max(piece[3], int(ly1) + 1)

        figures: list[dict] = []
        for x0, y0, x1, y1, n_edges in pieces:
            w, h = x1 - x0, y1 - y0
            if w * h < self.FIGURE_MIN_AREA * page_area or w * h > 0.9 * page_area:
                continue
            if w < 0.04 * sw or h < 0.04 * sh or max(w / max(h, 1), h / max(w, 1)) > 10:
                continue
            # Trop peu de traits pour le périmètre : cadre vide ou aplat.
            if n_edges < 1.5 * 2 * (w + h):
                continue
            box = (x0 / shrink, y0 / shrink, x1 / shrink, y1 / shrink)
            crop = image.convert("RGB").crop(tuple(int(round(v)) for v in box))
            figures.append({"bbox": box, "crop": crop, "hash": self._dhash(crop),
                            "area": (w * h) / page_area, "kind": "figure",
                            "grid": self._has_grid(crop)})
        return figures

    @staticmethod
    def _has_grid(crop: Image.Image) -> bool:
        """Vrai si la zone est un tableau : au moins 3 traits horizontaux et
        2 traits verticaux qui la traversent presque entièrement."""
        gray = np.asarray(crop.convert("L"))
        h, w = gray.shape[:2]
        if h < 20 or w < 20:
            return False
        ink = (gray < 200).astype(np.uint8)
        horizontal = cv2.morphologyEx(ink, cv2.MORPH_OPEN, np.ones((1, max(10, int(0.5 * w))), np.uint8))
        vertical = cv2.morphologyEx(ink, cv2.MORPH_OPEN, np.ones((max(10, int(0.5 * h)), 1), np.uint8))
        rows = cv2.connectedComponents(horizontal)[0] - 1
        cols = cv2.connectedComponents(vertical)[0] - 1
        return rows >= 3 and cols >= 2

    @staticmethod
    def _dhash(crop: Image.Image) -> int:
        small = np.asarray(crop.convert("L").resize((9, 8)), dtype=np.int16)
        bits = (small[:, 1:] > small[:, :-1]).flatten()
        return int("".join("1" if b else "0" for b in bits), 2)

    @staticmethod
    def _inside(seg: dict, box: tuple, margin: float = 0.0) -> bool:
        x0, y0, x1, y1 = seg["bbox"]
        cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
        return box[0] - margin <= cx <= box[2] + margin and box[1] - margin <= cy <= box[3] + margin

    def _mark_logos(self, pages: list[dict]) -> None:
        """Repère les logos parmi les visuels et retire le texte qu'ils
        contiennent (« esprit », « HONORIS UNITED UNIVERSITIES »)."""
        located: list[tuple[int, dict]] = []
        for index, page in enumerate(pages):
            for fig in page.get("figures") or []:
                located.append((index, fig))
        need = max(2, int(0.4 * len(pages)))
        for index, fig in located:
            width, height = pages[index]["size"]
            x0, y0, x1, y1 = fig["bbox"]
            cx, cy = (x0 + x1) / 2.0 / width, (y0 + y1) / 2.0 / height
            corner = (cx < 0.3 or cx > 0.7) and (cy < 0.18 or cy > 0.82)
            same = {
                other_index for other_index, other in located
                if bin(other["hash"] ^ fig["hash"]).count("1") <= 8
                and abs((other["bbox"][1] + other["bbox"][3]) / 2.0 / pages[other_index]["size"][1] - cy) < 0.05
            }
            repeated = len(pages) >= 2 and len(same) >= need
            if (corner and fig["area"] < self.LOGO_MAX_AREA) or repeated:
                fig["kind"] = "logo"
        for page in pages:
            for fig in page.get("figures") or []:
                if fig["kind"] != "logo":
                    continue
                margin = 0.02 * max(page["size"])
                for seg in page["segments"]:
                    if self._inside(seg, fig["bbox"], margin):
                        seg["drop"], seg["why"] = True, "logo"

    def _reconcile_figures(self, page: dict) -> None:
        """Le texte écrit DANS une figure (libellés d'un schéma) reste dans
        l'image et sort du flux de texte. Une « figure » qui contient un
        titre, ou qui est surtout du texte, est en réalité un encadré de
        texte : on la laisse tomber et on garde son texte."""
        for fig in page.get("figures") or []:
            if fig["kind"] != "figure":
                continue
            inner = [s for s in page["segments"] if not s.get("drop") and self._inside(s, fig["bbox"])]
            x0, y0, x1, y1 = fig["bbox"]
            area = max(1.0, (x1 - x0) * (y1 - y0))
            text_area = sum((s["bbox"][2] - s["bbox"][0]) * (s["bbox"][3] - s["bbox"][1]) for s in inner)
            # Seul un VRAI titre (grande taille, « Chapitre », « Article ») trahit
            # un encadré de texte ; un libellé en gras d'un schéma n'en est pas un.
            # Encadré de texte : UN titre en haut de la zone suivi de phrases, ou
            # beaucoup de texte suivi. Un schéma (courts libellés, même grands)
            # ou un tableau (grille) reste une figure.
            words = [len(s["text"].split()) for s in inner]
            prose = bool(words) and float(np.median(words)) >= 5
            titles = [s for s in inner if s.get("level") and s.get("why") != "gras"]
            boxed_title = (
                len(titles) == 1 and titles[0]["bbox"][1] <= y0 + 0.25 * (y1 - y0) and prose
            )
            if fig.get("grid") or fig.get("source") == "layout":
                boxed_title = prose = False
            if boxed_title or (text_area > 0.4 * area and prose):
                fig["kind"] = "text_box"
                continue
            for seg in inner:
                seg["drop"], seg["why"] = True, "figure"

    # ── Classement des titres (document entier) ─────────────────────
    @staticmethod
    def _weighted_median(values: list[float], weights: list[float]) -> float:
        if not values:
            return 0.0
        order = np.argsort(values)
        v = np.asarray(values, dtype=float)[order]
        w = np.asarray(weights, dtype=float)[order]
        cumulative = np.cumsum(w)
        return float(v[int(np.searchsorted(cumulative, cumulative[-1] / 2.0))])

    @staticmethod
    def _ocr_fix_text(text: str) -> str:
        """Corrections SÛRES d'erreurs de lecture récurrentes de Tesseract."""
        s = " ".join(text.split())
        # « 5,2 Suspension… » en début de ligne -> « 5.2 Suspension… »
        s = _COMMA_NUMBER_RE.sub(r"\1.\2", s)
        # Apostrophe d'élision perdue : « lEntreprise » -> « l'Entreprise »,
        # « dEntreprise » -> « d'Entreprise ». Une minuscule collée à une
        # MAJUSCULE VOYELLE suivie d'un mot n'existe pas en français ; la
        # restriction aux voyelles épargne les noms techniques (« jQuery »).
        s = _ELISION_RE.sub(r"\1'\2", s)
        # « l'É » lu « rE » (le « l' » fusionné en « r ») : « rEtudiant ».
        s = _ELISION_R_RE.sub(r"l'\1", s)
        # Marque isolée après une fin de phrase (« …Enseignement. = ») : trace
        # de tampon ou de trait, pas du texte.
        s = re.sub(r"(?<=[.!?»])\s+[^\w\s«»\"'()]{1,2}$", "", s)
        return s

    @staticmethod
    def _looks_like_heading(text: str) -> bool:
        s = text.strip()
        if not s or len(s) > 110:
            return False
        words = s.split()
        if len(words) > 16:
            return False
        # Une ligne qui continue une phrase n'est pas un titre ; une ligne qui
        # annonce une suite (« Il a été convenu ce qui suit : ») non plus,
        # sauf un intitulé court (« Description : », « Architecture REST : »).
        if s.endswith((",", ";")):
            return False
        if s.endswith(":") and len(words) > 5:
            return False
        if s.endswith(".") and len(words) > 8:
            return False
        if _CODE_RE.search(s):
            return False
        letters = sum(ch.isalpha() for ch in s)
        return letters >= 2 and letters >= 0.5 * len(s.replace(" ", ""))

    @staticmethod
    def _is_noise(seg: dict) -> bool:
        """Lecture parasite : tampon, décor, bout de logo (confiance basse)."""
        text = seg["text"]
        letters = sum(ch.isalpha() for ch in text)
        if seg["conf"] < 45:
            return True
        return seg["conf"] < 60 and letters < 3

    @staticmethod
    def _is_debris(seg: dict) -> bool:
        """Morceaux de dessin lus comme du texte (« > V 4 ») : aucun mot de
        trois lettres et une lecture peu sûre."""
        has_word = any(sum(c.isalpha() for c in w) >= 3 for w in seg["text"].split())
        has_number = bool(re.search(r"\d{2,}", seg["text"]))
        return not has_word and not has_number and seg["conf"] < 75

    @staticmethod
    def _is_garbage(seg: dict) -> bool:
        """Fragment illisible typique d'un logo ou d'un dessin."""
        letters = sum(ch.isalpha() for ch in seg["text"])
        return seg["conf"] < 60 or letters < 2

    @staticmethod
    def _strip_glyph(text: str) -> tuple[str, bool]:
        """Retire une puce / un décor lu en tête de ligne (« > Docker »)."""
        words = text.split()
        stripped = False
        while len(words) > 1 and _GLYPH_TOKEN_RE.match(words[0]):
            words = words[1:]
            stripped = True
        return " ".join(words), stripped

    @staticmethod
    def _logo_word(text: str) -> bool:
        """Un seul mot court (5 lettres au plus) : forme typique d'un logo."""
        words = [w for w in text.split() if sum(c.isalpha() for c in w) >= 2]
        return len(words) == 1 and sum(c.isalpha() for c in words[0]) <= 5

    @staticmethod
    def _norm_key(text: str) -> str:
        return "".join(ch for ch in text.lower() if ch.isalnum())

    def _ocr_assign_levels(self, pages: list[dict]) -> None:
        """Attribue `level` (0, 1 ou 2) et `drop` à chaque segment.

        `pages` : résultats de `_ocr_page_lines`, avec en plus `unit`
        (facteur pixels -> points, le même pour toutes les pages d'un PDF).
        Les tailles sont comparées sur TOUT le document, pour qu'un même
        style de titre donne le même niveau sur chaque page.
        """
        all_h: list[float] = []
        all_sw: list[float] = []
        weights: list[float] = []
        for page in pages:
            unit = page.get("unit", 1.0)
            for seg in page["segments"]:
                seg["text"] = self._ocr_fix_text(seg["text"])
                if self._is_noise(seg):
                    continue
                all_h.append(seg["h"] * unit)
                all_sw.append(seg["sw"] * unit)
                weights.append(max(1, len(seg["text"])))
        doc_h = self._weighted_median(all_h, weights) or 1.0
        doc_sw = self._weighted_median(all_sw, weights) or 1.0

        # Mobilier de page : même texte, même hauteur, sur plusieurs pages,
        # dans la bande du haut ou du bas (logo, en-tête de lettre).
        furniture = self._repeated_furniture(pages, doc_h)

        self._mark_logos(pages)
        for page in pages:
            self._classify_page(page, doc_h, doc_sw, furniture)
            self._apply_layout(page)
            page["segments"] = self._merge_heading_lines(page["segments"])
            self._reject_after_merge(page)
            self._reconcile_figures(page)

        headings = [seg for page in pages for seg in page["segments"] if seg.get("level")]
        self._strip_decoration_prefix(headings)

        # Niveau des titres repérés par la taille. La hauteur mesurée d'un
        # même style varie (jambages, décor collé au premier mot) : on ne
        # distingue deux niveaux que si un style est NETTEMENT plus grand que
        # les autres (titre de couverture au-dessus des titres de diapositive).
        sized = [seg for seg in headings if seg.get("why") == "taille"]
        if sized:
            top = max(seg["ratio"] for seg in sized)
            typical = float(np.median([seg["ratio"] for seg in sized]))
            has_chapters = any(seg.get("why") == "chapitre" for seg in headings)
            if top >= 1.3 * typical:
                for seg in sized:
                    seg["level"] = 1 if seg["ratio"] * self.OCR_LEVEL_GAP >= top else 2
            else:
                # Un seul style : niveau 1, sauf s'il existe des « Chapitre N »
                # qui jouent déjà ce rôle.
                for seg in sized:
                    seg["level"] = 2 if has_chapters else 1

    @staticmethod
    def _strip_decoration_prefix(headings: list[dict]) -> None:
        """Retire un décor lu comme une lettre devant les titres.

        Une puce graphique placée devant chaque titre de diapositive est lue
        comme une lettre collée au titre (« DHadoop », « DPlan »). Si la même
        lettre précède une majuscule dans au moins 3 titres et la moitié des
        titres du document, ce n'est pas du texte : on la retire.
        """
        prefix_re = re.compile(r"^(\S) ?(?=[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ])")
        counts: dict[str, int] = defaultdict(int)
        sized = [seg for seg in headings if seg.get("why") in ("taille", "gras")]
        for seg in sized:
            match = prefix_re.match(seg["text"])
            if match:
                counts[match.group(1)] += 1
        for letter, count in counts.items():
            # « A », « I », « Y », « O » sont de vrais mots d'une lettre.
            if letter in "AÀIYOaàiyo":
                continue
            if count >= 3 and count >= 0.5 * len(sized):
                for seg in sized:
                    match = prefix_re.match(seg["text"])
                    if match and match.group(1) == letter:
                        seg["text"] = seg["text"][match.end():]

    def _repeated_furniture(self, pages: list[dict], doc_h: float) -> set[tuple[str, int]]:
        """(texte, bande) répétés en haut ou en bas de nombreuses pages.

        Un titre de section répété sur plusieurs diapositives n'en fait pas
        partie : seul un texte de petite taille, ou collé au bord de la page
        (logo d'en-tête), est retenu comme mobilier.
        """
        if len(pages) < 3:
            return set()
        entries: list[tuple[str, int, int]] = []
        for index, page in enumerate(pages):
            _w, height = page["size"]
            unit = page.get("unit", 1.0)
            for seg in page["segments"]:
                y0, y1 = seg["bbox"][1], seg["bbox"][3]
                if not (y1 < height * 0.12 or y0 > height * 0.88):
                    continue
                small = seg["h"] * unit < self.OCR_SIZE_HEADING * doc_h
                at_edge = y0 < height * 0.04 or y1 > height * 0.96
                if small or at_edge:
                    band = int(10 * y0 / max(height, 1.0))
                    key = self._norm_key(seg["text"])
                    if key:
                        entries.append((key, band, index))
        # Le même logo n'est pas toujours lu pareil d'une page à l'autre
        # (« aWws », « aws ») : textes rapprochés par ressemblance.
        from difflib import SequenceMatcher

        need = max(3, int(0.4 * len(pages)))
        furniture: set[tuple[str, int]] = set()
        for key, band, _index in entries:
            if (key, band) in furniture:
                continue
            where = {
                other_index for other_key, other_band, other_index in entries
                if other_band == band and (
                    other_key == key or SequenceMatcher(None, key, other_key).ratio() >= 0.7
                )
            }
            if len(where) >= need:
                furniture.add((key, band))
        return furniture

    def _classify_page(self, page: dict, doc_h: float, doc_sw: float, furniture: set) -> None:
        unit = page.get("unit", 1.0)
        width, height = page["size"]
        segs = page["segments"]
        kept = [s for s in segs if not self._is_noise(s)]
        # Corps de la page : on ne s'écarte de la référence du document que
        # si la page porte assez de texte pour une mesure fiable.
        body_h, body_sw = doc_h, doc_sw
        if sum(len(s["text"]) for s in kept) >= 200:
            lens = [max(1, len(s["text"])) for s in kept]
            page_h = self._weighted_median([s["h"] * unit for s in kept], lens)
            page_sw = self._weighted_median([s["sw"] * unit for s in kept], lens)
            if page_h and abs(page_h - doc_h) / doc_h > 0.4:
                body_h, body_sw = page_h, page_sw or doc_sw
        bold_share = (
            float(np.mean([s["sw"] * unit >= self.OCR_BOLD_RATIO * body_sw for s in kept]))
            if kept else 0.0
        )
        # Un logo ou une illustration produit des fragments illisibles collés
        # au mot lisible qu'il contient (« espr » entouré de « I », « > »…).
        garbage = [s for s in segs if self._is_garbage(s)]

        def beside_garbage(seg: dict) -> bool:
            x0, y0, x1, y1 = seg["bbox"]
            reach = 1.5 * max(seg["h"], 1.0)
            for other in garbage:
                if other is seg:
                    continue
                ox0, oy0, ox1, oy1 = other["bbox"]
                dx = max(ox0 - x1, x0 - ox1, 0.0)
                dy = max(oy0 - y1, y0 - oy1, 0.0)
                if dx <= reach and dy <= reach:
                    return True
            return False

        for seg in segs:
            in_logo = seg.get("why") == "logo" and seg.get("drop")
            seg["level"], seg["why"], seg["glyph"] = 0, "logo" if in_logo else "", False
            seg["drop"] = bool(in_logo) or self._is_noise(seg) or self._is_debris(seg)
            seg["ratio"] = seg["h"] * unit / body_h
            seg["bold"] = seg["sw"] * unit >= self.OCR_BOLD_RATIO * body_sw
            if seg["drop"]:
                continue
            x0, y0, x1, y1 = seg["bbox"]
            band = int(10 * y0 / max(height, 1.0))
            if (self._norm_key(seg["text"]), band) in furniture:
                seg["drop"], seg["why"] = True, "mobilier"
                continue
            text, had_glyph = self._strip_glyph(seg["text"])
            seg["glyph"] = had_glyph
            ratio = seg["ratio"]
            in_margin = (y1 > height * 0.95 or y0 < height * 0.05) and ratio < 1.15
            if in_margin:
                if re.fullmatch(r"\d{1,4}|\d{1,4}\s*/\s*\d{1,4}", text):
                    # Numéro de page (« 5 », « 5 / 14 ») : pas du contenu.
                    seg["drop"], seg["why"] = True, "mobilier"
                continue
            short = len(text) <= 120 and len(text.split()) <= 14
            if _CHAPTER_RE.match(text) and short:
                seg["level"], seg["why"] = 1, "chapitre"
            elif _ARTICLE_RE.match(text) and short:
                seg["level"], seg["why"] = 2, "article"
            elif not self._looks_like_heading(text):
                continue
            elif seg.get("conf_words", seg["conf"]) < 60:
                continue
            elif ", " in text and len(text.split()) > 8:
                # Phrase avec virgules : du texte mis en valeur, pas un titre.
                continue
            elif had_glyph and y0 > height * 0.25:
                # Ligne à puce hors de la zone de titre : élément de liste.
                continue
            elif ratio >= self.OCR_SIZE_HEADING:
                seg["level"], seg["why"] = 2, "taille"
            elif _SUBNUMBER_RE.match(text) and not text.endswith(".") and ratio >= 0.9:
                seg["level"], seg["why"] = 2, "numéro"
            elif (
                bold_share < 0.4 and seg["bold"] and not had_glyph
                and len(text.split()) <= 14 and not text.endswith(".")
                and seg["n_parts"] == 1
            ):
                seg["level"], seg["why"] = 2, "gras"
            if seg["level"] and had_glyph:
                seg["text"] = text
            if seg["why"] in ("taille", "gras") and self._logo_word(text) and beside_garbage(seg):
                # Mot court isolé au milieu d'un logo (« espr », « ESDT ») :
                # du décor, ni titre ni contenu.
                seg["level"], seg["why"], seg["drop"] = 0, "logo", True

        # Plusieurs lignes repérées commençant par une puce : c'est une liste
        # (« ° MapReduce1 », « ° Exemple »…), pas une suite de titres.
        bulleted = [s for s in segs if s["level"] and s["glyph"] and s["why"] == "taille"]
        if len(bulleted) >= 2:
            for seg in bulleted:
                seg["level"], seg["why"] = 0, ""

        # Logo écrit en grand à côté du titre (« esprit » en haut à droite) :
        # fragment de 1-2 mots détaché par un grand espace, dans un coin.
        for seg in segs:
            if seg["drop"] or seg["n_parts"] < 2:
                continue
            x0, y0, x1, y1 = seg["bbox"]
            centre = (x0 + x1) / 2.0
            corner_x = centre < width * 0.25 or centre > width * 0.75
            corner_y = y1 < height * 0.15 or y0 > height * 0.85
            siblings = [s for s in segs if s.get("row", s["key"]) == seg.get("row", seg["key"]) and s is not seg]
            if (
                corner_x and corner_y and len(seg["text"].split()) <= 2
                and any(s["level"] for s in siblings)
            ):
                seg["drop"] = True
                seg["level"], seg["why"] = 0, "logo"

    @staticmethod
    def _merge_heading_lines(segments: list[dict]) -> list[dict]:
        """Un titre écrit sur plusieurs lignes redevient un seul titre.

        La ligne suivante est rattachée si elle est juste en dessous, de
        hauteur et de graisse proches, et soit repérée elle aussi comme
        titre, soit visiblement une suite (« Chapitre 3 : » puis l'intitulé,
        ou une ligne qui commence en minuscule).
        """
        merged: list[dict] = []
        for seg in segments:
            prev = next((m for m in reversed(merged) if not m.get("drop")), None)
            # Première ligne d'un titre restée juste sous le seuil de taille,
            # suivie de sa fin repérée (« Evaluation of opinion detection » /
            # « systems ») : la paire forme le titre.
            promote = (
                prev is not None and not prev.get("level") and not seg.get("drop")
                and seg.get("why") == "taille" and seg["text"][:1].islower()
                and prev["conf"] >= 60 and prev.get("ratio", 0.0) >= 1.15
                and not prev.get("glyph")
                and OcrFallbackMixin._looks_like_heading(prev["text"])
            )
            if (
                prev is not None and not seg.get("drop") and seg.get("level")
                and prev.get("layout_region") is not None
                and prev.get("layout_region") == seg.get("layout_region")
            ):
                # Même zone « titre » de la mise en page : une seule ligne de titre.
                prev["text"] = f"{prev['text']} {seg['text']}"
                prev["bbox"] = (
                    min(prev["bbox"][0], seg["bbox"][0]), prev["bbox"][1],
                    max(prev["bbox"][2], seg["bbox"][2]), seg["bbox"][3],
                )
                continue
            if (
                prev is not None and not seg.get("drop") and (prev.get("level") or promote)
                and prev.get("why") != "numéro" and seg.get("why") != "numéro"
                and seg.get("why") not in ("chapitre", "article")
                and seg["conf"] >= 50
                and len(prev["text"]) + len(seg["text"]) <= 160
            ):
                gap = seg["bbox"][1] - prev["bbox"][3]
                tall = max(seg["h"], prev["h"], 1.0)
                overlap = min(seg["bbox"][2], prev["bbox"][2]) - max(seg["bbox"][0], prev["bbox"][0])
                # Les capitales n'ont ni jambage ni hampe : l'interligne
                # mesuré entre deux lignes de capitales paraît plus grand.
                # Lignes en capitales : interligne apparent plus grand encore.
                caps = all(t.upper() == t for t in (prev["text"], seg["text"]))
                close = -0.6 * tall <= gap < (1.35 if caps else 1.2) * tall and overlap > 0
                prev_open = prev["text"].rstrip().endswith((":", "-", "–", "—", "&"))
                continuation = (
                    (seg["text"][:1].islower() or prev_open)
                    and not _CODE_RE.search(seg["text"])
                    and not seg["text"].rstrip().endswith((",", ";"))
                )
                if prev.get("why") in ("chapitre", "article"):
                    similar = 0.6 <= seg["h"] / max(prev["h"], 1.0) <= 2.0
                else:
                    similar = (
                        0.75 <= seg["h"] / max(prev["h"], 1.0) <= 1.33
                        and abs(seg["sw"] - prev["sw"]) <= 0.3 * max(prev["sw"], 1.0)
                    )
                if promote:
                    attach = True
                elif prev.get("why") in ("chapitre", "article"):
                    # « Chapitre 3 » puis un grand sous-titre : deux titres ;
                    # « Chapitre 2 : Ingénierie » puis « des exigences » : un seul.
                    attach = continuation
                else:
                    attach = bool(seg.get("level")) or continuation
                if close and similar and attach:
                    prev["text"] = f"{prev['text']} {seg['text']}"
                    prev["bbox"] = (
                        min(prev["bbox"][0], seg["bbox"][0]), prev["bbox"][1],
                        max(prev["bbox"][2], seg["bbox"][2]), seg["bbox"][3],
                    )
                    prev["ratio"] = max(prev.get("ratio", 0.0), seg.get("ratio", 0.0))
                    if promote:
                        prev["level"], prev["why"] = seg["level"], seg["why"]
                    continue
            merged.append(dict(seg))
        return merged

    @staticmethod
    def _reject_after_merge(page: dict) -> None:
        """Après fusion, une ligne repérée qui commence en minuscule est la
        fin d'une phrase ou une étiquette de schéma, pas un titre.

        Exception : le plus grand texte du haut de la page, à la place du
        titre de diapositive, dont la majuscule a été mangée par le décor
        (« atrons d'architecture » pour « Patrons d'architecture »).
        """
        _width, height = page["size"]
        sized = [s for s in page["segments"] if s.get("level") and s.get("why") == "taille"]
        top = max((s["ratio"] for s in sized), default=0.0)
        for seg in page["segments"]:
            if seg.get("level") and seg.get("why") in ("taille", "gras"):
                first = seg["text"].lstrip("«\"'([ ")[:1]
                title_slot = (
                    seg.get("why") == "taille" and seg["bbox"][1] < 0.2 * height
                    and seg["ratio"] >= 0.9 * top
                )
                if first.islower() and not title_slot:
                    seg["level"], seg["why"] = 0, ""

    # ── Sorties ──────────────────────────────────────────────────────
    @staticmethod
    def _ocr_plain_text(segments: list[dict]) -> str:
        """Texte lu, ligne par ligne, paragraphes séparés par une ligne vide."""
        out: list[str] = []
        prev_key = None
        for seg in segments:
            key = seg["key"]
            if prev_key is not None and key == prev_key:
                out[-1] = f"{out[-1]} {seg['text']}"
            else:
                if prev_key is not None and key[:2] != prev_key[:2]:
                    out.append("")
                out.append(seg["text"])
            prev_key = key
        return "\n".join(out).strip()

    def _ocr_elements(self, page: dict) -> tuple[list[dict], str]:
        """Éléments (titres / texte) d'une page OCR et son texte balisé
        (« # » / « ## », comme la couche native)."""
        unit = page.get("unit", 1.0)
        elements: list[dict] = []
        lines: list[str] = []
        current: dict | None = None
        prev_key = None
        prev_bottom = 0.0
        prev_right = 0.0
        prev_row = None
        # Bord droit du texte de la page : une ligne qui l'atteint a été
        # coupée par la largeur de la page et continue à la ligne suivante.
        rights = sorted(s["bbox"][2] for s in page["segments"] if not s.get("drop"))
        text_right = rights[int(0.95 * (len(rights) - 1))] if rights else 0.0

        def close() -> None:
            nonlocal current
            if current is not None:
                elements.append(current)
                lines.append(current["text"])
            current = None

        for seg in page["segments"]:
            if seg.get("drop"):
                continue
            text = seg["text"].strip()
            if not text:
                continue
            x0, y0, x1, y1 = seg["bbox"]
            level = int(seg.get("level") or 0)
            if level:
                close()
                elements.append({
                    "kind": "heading", "text": text, "level": level,
                    "y": y0 * unit, "x": (x0 + x1) / 2.0 * unit, "width": (x1 - x0) * unit,
                    "indent_level": 0, "bold": seg.get("why") == "gras",
                    "marker": None, "is_list": None, "bold_ranges": [],
                })
                lines.append(("# " if level == 1 else "## ") + text)
                prev_key = seg["key"]
                prev_row = None
                continue
            key = seg["key"]
            # Puce lue comme un signe voisin (« ¢ », « ° », « © ») : rétablie.
            text = _MISREAD_BULLET_RE.sub("• ", text)
            if getattr(settings, "ocr_template_mask", True):
                text = _MISREAD_BULLET2_RE.sub("• ", text)
            starts_item = bool(re.match(r"^([-•▪■●◦–—*]|\d{1,2}[.)-])\s", text))
            same_line = current is not None and (
                key == prev_key or (seg.get("row") is not None and seg.get("row") == prev_row)
            )
            wrapped = prev_right >= 0.85 * text_right or text[:1].islower()
            same_par = current is not None and not starts_item and (
                (key[:2] == prev_key[:2] and wrapped)
                # Phrase coupée entre deux paragraphes Tesseract : la ligne
                # suivante reprend en minuscule, la précédente n'est pas finie.
                or (text[:1].islower()
                    and not current["text"].endswith((".", ":", "!", "?"))
                    and 0 <= y0 - prev_bottom < 1.2 * max(seg["h"], 1.0))
            )
            if same_line:
                current["text"] = f"{current['text']} {text}"
                current["width"] = max(current["width"], (x1 - x0) * unit)
            elif same_par:
                joiner = "" if current["text"].endswith("-") else " "
                current["text"] = f"{current['text']}{joiner}{text}"
                current["width"] = max(current["width"], (x1 - x0) * unit)
            else:
                close()
                current = {
                    "kind": "text", "text": text, "level": 0,
                    "y": y0 * unit, "x": (x0 + x1) / 2.0 * unit, "width": (x1 - x0) * unit,
                    "indent_level": 0, "bold": False,
                    "marker": None, "is_list": None, "bold_ranges": [],
                }
            prev_right = max(prev_right, x1) if same_line else x1
            prev_key = key
            prev_row = seg.get("row")
            prev_bottom = y1
        close()
        return elements, "\n".join(lines).strip()

    # ── Intégration au pipeline ─────────────────────────────────────
    def _finish_ocr_pages(self, pages: list, pending: list) -> None:
        """Termine les pages lues par OCR, une fois TOUT le document lu.

        `pending` : (indice de la page, résultat de `_ocr_page_lines`,
        tailles affichées des visuels de la page). Les titres sont classés
        sur l'ensemble des pages OCR, puis chaque page reçoit son texte
        balisé (« # » / « ## ») et ses éléments (titres, paragraphes,
        visuels) dans l'ordre de lecture.
        """
        if not pending:
            return
        self._ocr_assign_levels([result for _index, result, _sizes in pending])
        for index, result, render_sizes in pending:
            page = pages[index]
            text_elements, text = self._ocr_elements(result)
            visuals = list(page.elements or [])
            # Page scannée : l'image de la page ENTIÈRE est la page elle-même.
            # Une fois son texte lu, l'afficher en plus le répéterait.
            area = float(result.get("page_area") or 0.0)
            full_page = {
                path for path, (w, h) in (render_sizes or {}).items()
                if area > 0 and float(w) * float(h) >= 0.85 * area
            }
            if full_page and len(text) >= 40:
                visuals = [v for v in visuals if v.get("image") not in full_page]
                page.images = [p for p in page.images if p not in full_page]
                full_page = set()
            if not full_page:
                # Les vraies images de la page (schémas, photos), découpées
                # dans la page lue ; les logos ne sont pas gardés.
                figure_visuals = self._save_figures(result)
                visuals.extend(figure_visuals)
                page.images = list(page.images) + [v["image"] for v in figure_visuals]
            page.elements = self._interleave_visuals(text_elements, visuals)
            page.text = text

    def _save_figures(self, result: dict) -> list[dict]:
        """Enregistre les figures retenues d'une page OCR et renvoie leurs
        éléments (position et taille d'origine en fraction de la page)."""
        img_dir = result.get("img_dir")
        course_id = result.get("course_id")
        if img_dir is None or not course_id:
            return []
        import hashlib
        import io
        from pathlib import Path

        unit = result.get("unit", 1.0)
        width, height = result["size"]
        seen = result.get("seen_hashes")
        seen = seen if seen is not None else {}
        page_number = result.get("page_number", 1)
        visuals: list[dict] = []
        for k, fig in enumerate(f for f in result.get("figures") or [] if f["kind"] == "figure"):
            buffer = io.BytesIO()
            fig["crop"].save(buffer, "PNG")
            data = buffer.getvalue()
            digest = hashlib.md5(data).hexdigest()
            if digest in seen:
                continue
            filename = f"page_{page_number}_ocr_figure_{k + 1}.png"
            Path(img_dir).mkdir(parents=True, exist_ok=True)
            (Path(img_dir) / filename).write_bytes(data)
            path = f"storage/results/images/{course_id}/{filename}"
            seen[digest] = path
            x0, y0, x1, y1 = fig["bbox"]
            visuals.append({
                "kind": "image", "image": path,
                "y": y0 * unit, "x": (x0 + x1) / 2.0 * unit,
                "layout_width": round(min(1.0, (x1 - x0) / max(width, 1.0)), 4),
                "layout_left": round(min(1.0, max(0.0, x0 / max(width, 1.0))), 4),
            })
        return visuals

    @staticmethod
    def _interleave_visuals(text_elements: list[dict], visuals: list[dict]) -> list[dict]:
        """Place chaque visuel avant la première ligne lue située plus bas
        que lui : le texte garde l'ordre de lecture de Tesseract."""
        result = list(text_elements)
        for visual in sorted(visuals, key=lambda v: float(v.get("y", 0.0))):
            y = float(visual.get("y", 0.0))
            position = next(
                (i for i, el in enumerate(result)
                 if el.get("kind") in ("heading", "text") and float(el.get("y", 0.0)) > y),
                len(result),
            )
            result.insert(position, visual)
        return result

    def _ocr_single_image(
        self, image: Image.Image, img_dir=None, course_id: str | None = None,
    ) -> tuple[str, float, list[dict], list[str]]:
        """Image seule (photo, capture d'écran) : texte balisé, confiance,
        éléments (titres, texte, figures) et chemins des figures gardées."""
        result = self._ocr_page_lines(image)
        result.update({"unit": 1.0, "img_dir": img_dir, "course_id": course_id,
                       "page_number": 1, "seen_hashes": {}})
        self._ocr_assign_levels([result])
        elements, text = self._ocr_elements(result)
        figures = self._save_figures(result)
        elements = self._interleave_visuals(elements, figures)
        return text, result["confidence"], elements, [f["image"] for f in figures]
