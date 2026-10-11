from collections import Counter
from pathlib import Path

from PIL import Image

from app.core.config import settings
from app.core.logging import logger


class ImageMixin:
    def _compute_template_xrefs(self, doc) -> set[int]:
        """xrefs d'images présentes sur une grande partie des pages (logos/décor)."""
        counter: Counter[int] = Counter()
        page_count = len(doc)
        for page in doc:
            seen_on_page = set()
            try:
                for img_info in page.get_images(full=True):
                    seen_on_page.add(img_info[0])
            except Exception:
                continue
            for xref in seen_on_page:
                counter[xref] += 1
        if page_count < 3:
            return set()
        threshold = max(3, int(page_count * 0.4))
        return {xref for xref, count in counter.items() if count >= threshold}

    def _extract_page_images(
        self,
        doc,
        page,
        page_num: int,
        page_pil: Image.Image,
        img_dir: Path,
        course_id: str,
        template_xrefs: set[int] | None = None,
        seen_hashes: dict[str, str] | None = None,
        render_sizes: dict | None = None,
        skip_regions: list | None = None,
    ) -> list[tuple[str, float, float, str | None]]:
        import hashlib

        template_xrefs = template_xrefs or set()
        seen_hashes = seen_hashes if seen_hashes is not None else {}
        page_images: list[tuple[str, float, float, str | None]] = []
        seen_xrefs_on_page: set[int] = set()

        # 1. Images raster embarquées (hors logos/décor de gabarit)
        import fitz  # PyMuPDF

        try:
            for img_idx, img_info in enumerate(page.get_images(full=True)):
                xref = img_info[0]
                # img_info[1] = xref du masque de transparence (SMask) associé,
                # 0 si l'image n'a pas de canal alpha séparé. De nombreux logos
                # exportés depuis PowerPoint/Illustrator stockent leur transparence
                # de cette façon : le "plan couleur" de base contient alors des
                # pixels NOIRS (ou une couleur arbitraire) aux endroits censés
                # être transparents, et seul le SMask indique où ces pixels
                # doivent réellement être visibles. `doc.extract_image(xref)`
                # ignore ce SMask et renvoie ce plan couleur brut tel quel : sans
                # recomposition, le logo apparaît donc avec un fond NOIR au lieu
                # d'un fond blanc/transparent (confirmé par extraction réelle :
                # pixels de coin (0,0,0) sur le plan de base, masque à 0 au même
                # endroit et 255 sur le logo visible).
                smask_xref = img_info[1] if len(img_info) > 1 else 0
                # Ignore les images de gabarit répétées (logos, bandeaux, décor).
                if xref in template_xrefs:
                    continue
                # Même image utilisée deux fois sur la MÊME page -> une seule fois.
                if xref in seen_xrefs_on_page:
                    continue
                seen_xrefs_on_page.add(xref)
                # ── Importance de l'image ──────────────────────────────────
                # Critère PRINCIPAL : la taille à laquelle l'image est
                # réellement AFFICHÉE sur la page, pas sa définition source.
                # Une icône très définie mais affichée minuscule reste une
                # décoration ; une capture peu définie mais affichée en grand
                # est une vraie figure de cours. Le filtrage sur les seuls
                # pixels source (unique critère jusqu'ici) se trompait dans
                # les deux sens. Voir les seuils commentés dans `config.py`.
                # Image DÉJÀ contenue dans une zone recadrée en bloc (planche
                # annotée de flèches, encadré, tableau) : la réextraire seule
                # produirait un doublon — la même illustration affichée une
                # fois dans la planche complète et une fois isolée.
                if skip_regions:
                    position = self._image_xy_position(page, xref)
                    render = self._image_render_rect(page, xref)
                    if render is not None:
                        center_x, top = position
                        probe = (center_x - render[0] / 2.0, top,
                                 center_x + render[0] / 2.0, top + render[1])
                        if self._bbox_in_regions(probe, skip_regions):
                            continue

                render_rect = self._image_render_rect(page, xref)
                if render_rect is not None:
                    rw, rh = render_rect
                    if rw < settings.min_image_render_pt or rh < settings.min_image_render_pt:
                        continue
                    page_area = float(getattr(page.rect, "width", 0.0) or 0.0) * float(
                        getattr(page.rect, "height", 0.0) or 0.0
                    )
                    if page_area > 0 and (rw * rh) / page_area < settings.min_image_page_ratio:
                        continue
                    aspect = max(rw, rh) / max(1.0, min(rw, rh))
                    if aspect > settings.max_image_aspect_ratio:
                        continue  # filet / bandeau / barre de séparation
                else:
                    # Repli quand la position d'affichage est indisponible :
                    # ancien critère sur les pixels source (comportement
                    # historique conservé tel quel).
                    src_w, src_h = img_info[2], img_info[3]
                    if src_w < 80 or src_h < 80:  # icônes / puces / filets
                        continue
                    ratio = max(src_w, src_h) / max(1, min(src_w, src_h))
                    if ratio > settings.max_image_aspect_ratio:
                        continue
                try:
                    base_image = doc.extract_image(xref)
                    image_bytes = base_image["image"]
                    image_ext = base_image["ext"]
                    if smask_xref:
                        try:
                            base_pix = fitz.Pixmap(doc, xref)
                            # Ramène toute image (CMYK, gris, etc.) en RGB et
                            # retire un éventuel canal alpha déjà présent : le
                            # constructeur Pixmap(pix, mask) exige un pixmap de
                            # base SANS alpha pour lui appliquer le masque.
                            if base_pix.colorspace is None or base_pix.colorspace.n != 3:
                                base_pix = fitz.Pixmap(fitz.csRGB, base_pix)
                            if base_pix.alpha:
                                base_pix = fitz.Pixmap(base_pix, 0)
                            mask_pix = fitz.Pixmap(doc, smask_xref)
                            if mask_pix.colorspace is not None and mask_pix.colorspace.n != 1:
                                mask_pix = fitz.Pixmap(fitz.csGRAY, mask_pix)
                            if mask_pix.width == base_pix.width and mask_pix.height == base_pix.height:
                                composed = fitz.Pixmap(base_pix, mask_pix)
                                composed_img = Image.frombytes(
                                    "RGBA" if composed.alpha else "RGB",
                                    (composed.width, composed.height),
                                    composed.samples,
                                )
                                if composed_img.mode == "RGBA":
                                    # Aplatit sur fond blanc : les diapositives
                                    # sont affichées sur un fond de carte clair,
                                    # pas de vrai alpha côté frontend.
                                    flat = Image.new("RGB", composed_img.size, (255, 255, 255))
                                    flat.paste(composed_img, (0, 0), composed_img)
                                    composed_img = flat
                                import io as _io
                                _buf = _io.BytesIO()
                                composed_img.save(_buf, "PNG")
                                image_bytes = _buf.getvalue()
                                image_ext = "png"
                        except Exception:
                            # En cas d'échec de la recomposition (dimensions
                            # incompatibles, colorspace inattendu...), on
                            # retombe sur les octets bruts plutôt que d'échouer
                            # toute l'extraction de la page.
                            pass
                    if len(image_bytes) < settings.min_image_bytes:
                        continue
                    # Image intégrée mais quasi UNIFORME (ex. vignette noire
                    # d'un placeholder vidéo PowerPoint) : aucune information
                    # visuelle réelle -> ignorée plutôt qu'affichée comme une
                    # fausse "image de cours".
                    try:
                        import io
                        with Image.open(io.BytesIO(image_bytes)) as _probe:
                            _probe.load()
                            if self._is_near_flat_crop(_probe):
                                continue
                    except Exception:
                        pass
                    x0, y0 = self._image_xy_position(page, xref)
                    # Déduplication globale : image identique déjà extraite ailleurs
                    # -> on ne la réenregistre pas et on ne la ré-affiche pas.
                    digest = hashlib.md5(image_bytes).hexdigest()
                    if digest in seen_hashes:
                        continue
                    filename = f"page_{page_num}_raster_{img_idx + 1}.{image_ext}"
                    (img_dir / filename).write_bytes(image_bytes)
                    path = f"storage/results/images/{course_id}/{filename}"
                    seen_hashes[digest] = path
                    page_images.append((path, y0, x0, None))
                    if render_sizes is not None and render_rect is not None:
                        render_sizes[path] = render_rect
                except Exception:
                    continue
        except Exception as exc:
            logger.warning("raster_image_extraction_failed", page=page_num, error=str(exc))

        # 2. Schémas / diagrammes vectoriels : on regroupe les tracés en zones et
        #    on recadre l'image rendue de la page. Désactivé par défaut (décors).
        if not settings.extract_vector_diagrams:
            return page_images
        try:
            drawings = page.get_drawings()
            page_rect = page.rect
            rects = []
            for draw in drawings:
                rect = draw.get("rect")
                if rect is None:
                    continue
                # Ignore le cadre plein-page et les micro-tracés (bordures de texte)
                if rect.width > page_rect.width * 0.95 and rect.height > page_rect.height * 0.95:
                    continue
                if rect.width < 20 or rect.height < 20:
                    continue
                rects.append(rect)

            for group_idx, cluster in enumerate(self._cluster_rects(rects)):
                if not (30 < cluster.width < page_rect.width * 0.98):
                    continue
                if not (30 < cluster.height < page_rect.height * 0.98):
                    continue
                scale_x = page_pil.width / page_rect.width
                scale_y = page_pil.height / page_rect.height
                pad = 6
                crop_box = (
                    max(0, int(cluster.x0 * scale_x) - pad),
                    max(0, int(cluster.y0 * scale_y) - pad),
                    min(page_pil.width, int(cluster.x1 * scale_x) + pad),
                    min(page_pil.height, int(cluster.y1 * scale_y) + pad),
                )
                cropped = page_pil.crop(crop_box)
                if self._is_near_flat_crop(cropped):
                    continue
                filename = f"page_{page_num}_diagram_{group_idx + 1}.png"
                cropped.save(img_dir / filename, "PNG")
                page_images.append((
                    f"storage/results/images/{course_id}/{filename}",
                    float(cluster.y0), float((cluster.x0 + cluster.x1) / 2.0), None,
                ))
        except Exception as exc:
            logger.warning("vector_drawing_extraction_failed", page=page_num, error=str(exc))

        return page_images

    @staticmethod
    def _image_render_rect(page, xref: int) -> tuple[float, float] | None:
        """Dimensions (largeur, hauteur) en POINTS PDF de la zone où l'image
        est réellement affichée sur la page, ou None si la position n'a pas pu
        être déterminée. Sert à distinguer une figure de cours d'un simple
        élément décoratif (voir les seuils `min_image_render_pt` /
        `min_image_page_ratio` dans `config.py`) : c'est la taille perçue par
        le lecteur, et non la définition en pixels du fichier d'origine, qui
        détermine si une image porte du contenu.

        Quand la même image est placée plusieurs fois sur la page, on retient
        la plus GRANDE occurrence : si un logo minuscule est réutilisé en
        grand format comme illustration, c'est bien cette occurrence-là qui
        décide de son importance.
        """
        try:
            rects = page.get_image_rects(xref)
            if not rects:
                return None
            biggest = max(rects, key=lambda r: abs(r.width * r.height))
            return float(abs(biggest.width)), float(abs(biggest.height))
        except Exception:
            return None

    @staticmethod
    def _image_xy_position(page, xref: int) -> tuple[float, float]:
        """Position (centre_x, y0) de l'image sur la page (coord. PDF), utilisée
        pour le placement inline ET l'assignation de colonne. Le CENTRE
        horizontal (pas le bord gauche) est utilisé pour rester cohérent avec
        les lignes de texte (`_parse_lines`) : une image sensiblement plus
        étroite ou décalée par rapport au texte de sa colonne doit quand même
        être classée dans la bonne colonne d'après sa position réelle."""
        try:
            rects = page.get_image_rects(xref)
            if rects:
                top = min(rects, key=lambda r: r.y0)
                return float((top.x0 + top.x1) / 2.0), float(top.y0)
        except Exception:
            pass
        return 0.0, 0.0
