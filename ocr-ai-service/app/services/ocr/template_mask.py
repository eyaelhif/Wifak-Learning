# -*- coding: utf-8 -*-
"""Gabarit répété des pages scannées : logo, décors et pied de page effacés AVANT l'OCR (OCR 6).

Problème : sur un diaporama exporté en images (aucune couche texte), le logo de l'école, les
triangles décoratifs, la puce rouge devant le titre et le pied de page sont dessinés au même
endroit sur chaque diapositive. Tesseract les lit comme des lettres et les colle au titre
(« eSDr 7 D Plan du chapitre », « D> Spring Boot… », « Se former autrement »).

Méthode :
  1. sur chaque page scannée (réduite à 800 px de large), on découpe les ÉLÉMENTS dessinés
     (une ligne entière, un logo, un triangle) situés ENTIÈREMENT dans un coin du haut ou du
     bas (emplacement des logos), ou petits et collés à un bord (décors) ;
  2. un élément fait partie du gabarit s'il se retrouve, presque identique (corrélation ≥ 0,85),
     au même endroit (à 3 % près, les exports ne sont pas alignés au pixel) sur au moins la
     moitié des pages scannées, et au moins 3 ;
  3. avant l'OCR, ces éléments ENTIERS sont recouverts par la couleur du fond qui les entoure.

Garde-fous : rien n'est fait sous 3 pages scannées ; le centre de la page (contenu, puces) n'est
jamais examiné ; un titre ou un texte qui déborde d'un coin n'est jamais candidat (des titres
répétés d'une page à l'autre, « Chapitre 1 / Chapitre 2 : La gestion des risques », restent
intacts) ; le pied de page répété reste traité par le retrait des en-têtes / pieds de page. Désactivable par `ocr_template_mask` (False = comportement précédent).
"""
from __future__ import annotations

import re

import cv2
import numpy as np
from PIL import Image

from app.core.config import settings
from app.core.logging import logger

_WORK_WIDTH = 800        # largeur des pages réduites utilisées pour la recherche
_TOP_BAND = 0.17         # part de la hauteur : bande du haut (logo, puce du titre, filet)
_BOTTOM_BAND = 0.12      # bande du bas (pied de page, décors)
_EDGE = 0.01             # élément « collé au bord » (triangles décoratifs)
_CORNER = 0.27           # largeur d'un coin (part de la largeur) : emplacement des logos
_SHIFT = 0.03            # décalage toléré d'une page à l'autre (part de la largeur)
_MATCH = 0.85            # corrélation minimale pour « même élément »


class TemplateMaskMixin:
    @staticmethod
    def _template_enabled() -> bool:
        return bool(getattr(settings, "ocr_template_mask", True))

    @staticmethod
    def _small_page(page) -> np.ndarray:
        import fitz  # PyMuPDF

        zoom = _WORK_WIDTH / max(page.rect.width, 1.0)
        pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
        return np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, 3).copy()

    @staticmethod
    def _page_elements(rgb: np.ndarray) -> list[tuple[int, int, int, int]]:
        """Éléments dessinés (x0, y0, x1, y1) des bandes du haut / du bas et des bords."""
        h, w = rgb.shape[:2]
        gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY).astype(np.int16)
        background = cv2.medianBlur(gray.astype(np.uint8), 31).astype(np.int16)
        colour = rgb.max(axis=2).astype(np.int16) - rgb.min(axis=2).astype(np.int16)
        drawn = ((np.abs(gray - background) > 30) | (colour > 70)).astype(np.uint8)
        raw = drawn.copy()
        # mots d'une même ligne regroupés : une ligne de titre est un seul élément, comparé EN ENTIER
        # (deux titres qui partagent des mots ne se ressemblent pas pour autant)
        drawn = cv2.dilate(drawn, np.ones((3, max(3, w // 60)), np.uint8))
        count, _labels, stats, _ = cv2.connectedComponentsWithStats(drawn, connectivity=8)
        comps = [tuple(int(v) for v in stats[label]) for label in range(1, count) if stats[label][4] >= 12]

        def single_shape(c) -> bool:
            # un seul tracé plein, COLORÉ et pas rond : décor (triangle rouge devant le titre), pas
            # un mot (plusieurs lettres séparées), ni un chiffre noir (« 1 »), ni une puce ronde « • »
            x, y, cw, ch, _a = c
            part = raw[y:y + ch, x:x + cw]
            n, lab, st, _c = cv2.connectedComponentsWithStats(part, connectivity=8)
            blobs = [k for k in range(1, n) if st[k][4] >= 3]
            if len(blobs) != 1:
                return False
            k = blobs[0]
            bw, bh, area = st[k][2], st[k][3], st[k][4]
            round_dot = 0.75 <= bw / max(bh, 1) <= 1.33 and area >= 0.7 * bw * bh
            coloured = float(colour[y:y + ch, x:x + cw][lab == k].mean()) > 70
            return coloured and not round_dot

        def same_text_line(c) -> bool:
            # voisin immédiat, sur la même ligne et de même hauteur : c'est un mot d'une ligne de
            # texte (« Chapitre » de « Chapitre 2 : … »), jamais un élément du gabarit
            x, y, cw, ch, _a = c
            if single_shape(c):
                return False
            for n in comps:
                if n is c or single_shape(n):
                    continue
                nx, ny, nw, nh, _na = n
                gap = max(nx - (x + cw), x - (nx + nw))
                if (0 <= gap <= 0.04 * w and 0.75 <= nh / max(ch, 1) <= 1.33
                        and abs((ny + nh / 2) - (y + ch / 2)) <= 0.25 * ch):
                    return True
            return False

        out = []
        for c in comps:
            x, y, cw, ch, area = c
            if cw * ch > 0.25 * w * h or same_text_line(c):
                continue
            in_band = y + ch < _TOP_BAND * h or y > (1 - _BOTTOM_BAND) * h
            # coin : élément ENTIÈREMENT dans le quart gauche ou droit (logo) ; un titre ou un texte
            # de pied de page qui déborde vers le centre n'est jamais candidat
            in_corner = x + cw <= _CORNER * w or x >= (1 - _CORNER) * w
            at_edge = (x <= _EDGE * w or y <= _EDGE * h or x + cw >= (1 - _EDGE) * w
                       or y + ch >= (1 - _EDGE) * h)
            # un élément collé au bord doit rester petit (triangle décoratif) : une large zone sombre
            # le long du bord (vignettage) contient le début des lignes et les puces
            if (in_band and in_corner) or (at_edge and cw * ch <= 0.04 * w * h):
                out.append((x, y, x + cw, y + ch))
        return out

    def _compute_template_mask(self, doc, scanned: list[int]) -> dict | None:
        """{indice de page: [boîtes à effacer, en proportions de la page]} ou None."""
        if not self._template_enabled() or len(scanned) < 3:
            return None
        try:
            smalls = {i: self._small_page(doc[i]) for i in scanned}
            grays = {i: cv2.cvtColor(img, cv2.COLOR_RGB2GRAY) for i, img in smalls.items()}
            need = max(3, int(np.ceil(0.5 * len(scanned))))
            boxes: dict[int, list[tuple[float, float, float, float]]] = {}
            for i in scanned:
                h, w = grays[i].shape
                shift = int(_SHIFT * w)
                for (x0, y0, x1, y1) in self._page_elements(smalls[i]):
                    patch = grays[i][y0:y1, x0:x1]
                    if patch.size == 0 or float(patch.std()) < 4.0:
                        continue
                    found = 1
                    hits: list[tuple[int, int, int]] = []
                    for j in scanned:
                        if j == i:
                            continue
                        g = grays[j]
                        if g.shape != grays[i].shape:
                            g = cv2.resize(g, (w, h), interpolation=cv2.INTER_AREA)
                        a0, b0 = max(0, x0 - shift), max(0, y0 - shift)
                        a1, b1 = min(w, x1 + shift), min(h, y1 + shift)
                        window = g[b0:b1, a0:a1]
                        if window.shape[0] < patch.shape[0] or window.shape[1] < patch.shape[1]:
                            continue
                        res = cv2.matchTemplate(window, patch, cv2.TM_CCOEFF_NORMED)
                        _mn, score, _ml, loc = cv2.minMaxLoc(res)
                        if score >= _MATCH:
                            found += 1
                            hits.append((j, a0 + loc[0], b0 + loc[1]))
                    if found >= need:
                        # l'élément est effacé ici ET à l'endroit exact où il a été retrouvé sur les
                        # autres pages (sur une page, il peut être collé à un trait voisin et ne pas
                        # être découpé seul)
                        pad, pw, ph = 2, x1 - x0, y1 - y0
                        for page_index, px, py in [(i, x0, y0), *hits]:
                            boxes.setdefault(page_index, []).append(
                                ((px - pad) / w, (py - pad) / h, (px + pw + pad) / w, (py + ph + pad) / h))
            boxes = {k: sorted(set(v)) for k, v in boxes.items()}
            if not boxes:
                return None
            logger.info("ocr_template_mask", pages=len(scanned),
                        elements=sum(len(v) for v in boxes.values()))
            return {"boxes": boxes}
        except Exception as exc:  # noqa: BLE001  (le gabarit est une aide : jamais bloquant)
            logger.warning("ocr_template_mask_failed", error=str(exc))
            return None

    @staticmethod
    def _apply_template_mask(image: Image.Image, template: dict | None, page_index: int) -> Image.Image:
        """Copie de la page où chaque élément du gabarit est recouvert par le fond qui l'entoure."""
        if not template or page_index not in template["boxes"]:
            return image
        page = np.asarray(image.convert("RGB")).copy()
        h, w = page.shape[:2]
        for (fx0, fy0, fx1, fy1) in template["boxes"][page_index]:
            x0, y0 = max(0, int(fx0 * w)), max(0, int(fy0 * h))
            x1, y1 = min(w, int(np.ceil(fx1 * w))), min(h, int(np.ceil(fy1 * h)))
            if x1 <= x0 or y1 <= y0:
                continue
            ring = max(3, (y1 - y0) // 6)
            rx0, ry0, rx1, ry1 = max(0, x0 - ring), max(0, y0 - ring), min(w, x1 + ring), min(h, y1 + ring)
            around = page[ry0:ry1, rx0:rx1].reshape(-1, 3)
            inner = np.zeros((ry1 - ry0, rx1 - rx0), bool)
            inner[y0 - ry0:y1 - ry0, x0 - rx0:x1 - rx0] = True
            border = around[~inner.reshape(-1)]
            # couleur la plus claire du pourtour : le fond, pas un trait voisin
            fill = np.percentile(border, 75, axis=0) if len(border) else np.array([255, 255, 255])
            page[y0:y1, x0:x1] = fill.astype(np.uint8)
        return Image.fromarray(page)

    @staticmethod
    def _image_bullets(ink: np.ndarray, segments: list[dict], scale: float) -> int:
        """Puces rondes « • » vues dans l'IMAGE, que Tesseract a ignorées ou mal lues.

        Pour la première partie de chaque ligne, on regarde la zone juste à sa gauche : si elle ne
        contient qu'UN petit point plein, à peu près rond et centré sur la ligne, c'est une puce et
        la ligne commence par « • ». Une ligne qui commence déjà par une puce n'est pas modifiée.
        `ink` : 1 = encre, à l'échelle de lecture (`scale`). Rend le nombre de puces ajoutées."""
        added = 0
        H, W = ink.shape[:2]
        for seg in segments:
            text = seg.get("text") or ""
            if seg.get("part", 0) != 0 or not text or re.match(r"^[-•▪■●◦–—*+>»·]\s", text):
                continue
            x0, y0, x1, y1 = (v * scale for v in seg["bbox"])
            h = max(seg.get("h", 0.0) * scale, 1.0)
            line_h = max(y1 - y0, h)
            misread = re.match(r"^[eoc°©¢]\s+(?=[A-ZÀ-ÖØ-Þ])", text)
            if misread:
                # puce lue comme une lettre (« e Configuration… ») : la puce est DANS la ligne, au début
                wx0, wx1 = int(x0), int(min(W, x0 + 1.0 * h))
                wy0, wy1 = int(max(0, y0 - 0.1 * line_h)), int(min(H, y1 + 0.1 * line_h))
                window = ink[wy0:wy1, wx0:wx1].astype(np.uint8)
                count, _labels, stats, _ = cv2.connectedComponentsWithStats(window, connectivity=8)
                blobs = [stats[k] for k in range(1, count) if stats[k][4] >= 4]
                if len(blobs) == 1:
                    bw, bh, area = (float(v) for v in blobs[0][2:5])
                    if (0.15 * h <= bw <= 0.8 * h and 0.6 <= bw / max(bh, 1.0) <= 1.6
                            and area >= 0.6 * bw * bh):
                        seg["text"] = "• " + text[misread.end():]
                        added += 1
                continue
            wx0, wx1 = int(max(0, x0 - 3.0 * h)), int(max(0, x0 - 0.15 * h))
            wy0, wy1 = int(max(0, y0 - 0.1 * line_h)), int(min(H, y1 + 0.1 * line_h))
            if wx1 - wx0 < 3 or wy1 - wy0 < 3:
                continue
            window = ink[wy0:wy1, wx0:wx1].astype(np.uint8)
            count, _labels, stats, _ = cv2.connectedComponentsWithStats(window, connectivity=8)
            blobs = [stats[k] for k in range(1, count) if stats[k][4] >= 4]
            if len(blobs) != 1:
                continue
            bx, by, bw, bh, area = (float(v) for v in blobs[0])
            round_dot = (0.15 * h <= bw <= 0.8 * h and 0.15 * h <= bh <= 0.8 * h
                         and 0.6 <= bw / max(bh, 1.0) <= 1.6 and area >= 0.55 * bw * bh)
            centre = wy0 + by + bh / 2.0
            if round_dot and y0 + 0.15 * line_h <= centre <= y1 - 0.05 * line_h:
                seg["text"] = "• " + text
                added += 1
        return added

    @staticmethod
    def _drop_logo_strip(segments: list[dict], size: tuple[float, float]) -> int:
        """Rangée de logos en bas de page (partenaires, labels : « EUR-ACE », « cdio »…).

        Dans la bande du bas (15 % de la hauteur), les lignes sont regroupées en blocs séparés
        horizontalement. Au moins 3 blocs distincts, avec une lecture globalement peu sûre
        (confiance moyenne des mots < 85) : c'est une rangée de logos, son texte est écarté.
        Une ligne isolée en bas de page (« Année universitaire 2025-2026 ») reste intacte."""
        width, height = size
        band = [s for s in segments if s["bbox"][1] > 0.85 * height and not s.get("drop")]
        if len(band) < 3:
            return 0
        spans = sorted((s["bbox"][0], s["bbox"][2]) for s in band)
        clusters = 1
        right = spans[0][1]
        for x0, x1 in spans[1:]:
            if x0 > right + 0.05 * width:
                clusters += 1
            right = max(right, x1)
        confidence = float(np.mean([s.get("conf_words", s.get("conf", 0.0)) for s in band]))
        if clusters < 3 or confidence >= 85:
            return 0
        for seg in band:
            seg["drop"], seg["why"] = True, "logo"
        return len(band)
