from pathlib import Path

from PIL import Image

from app.core.logging import logger


class RegionGeometryMixin:
    @staticmethod
    def _bbox_in_regions(bbox, regions) -> bool:
        """Vrai si le centre de la ligne/zone tombe dans une des régions."""
        try:
            cy = (bbox[1] + bbox[3]) / 2.0
            cx = (bbox[0] + bbox[2]) / 2.0
        except Exception:
            return False
        for r in regions:
            if r.x0 - 1 <= cx <= r.x1 + 1 and r.y0 - 1 <= cy <= r.y1 + 1:
                return True
        return False

    def _rect_in_regions(self, rect, regions) -> bool:
        """Vrai si le centre du rectangle tombe dans une des régions."""
        try:
            bbox = (rect.x0, rect.y0, rect.x1, rect.y1)
        except Exception:
            return False
        return self._bbox_in_regions(bbox, regions)

    def _merge_regions(self, regions: list) -> list:
        """Fusionne les régions qui se chevauchent en zones distinctes."""
        if not regions:
            return []
        return self._cluster_rects(list(regions))

    def _cluster_rects(self, rects: list, margin: float = 10.0) -> list:
        """Regroupe des rectangles qui se recouvrent/se touchent en zones distinctes.

        Permet de recadrer plusieurs schémas séparés sur une même page au lieu
        d'un unique grand recadrage qui engloberait toute la page.
        """
        import fitz

        clusters: list = []
        for rect in rects:
            merged = False
            grown = fitz.Rect(rect.x0 - margin, rect.y0 - margin, rect.x1 + margin, rect.y1 + margin)
            for i, existing in enumerate(clusters):
                if existing.intersects(grown):
                    clusters[i] = existing | rect
                    merged = True
                    break
            if not merged:
                clusters.append(fitz.Rect(rect))
        return clusters

    @staticmethod
    def _overlap_ratio(a, b) -> float:
        """Fraction de la surface de `a` couverte par `b` (0.0 à 1.0)."""
        ix0, iy0 = max(a.x0, b.x0), max(a.y0, b.y0)
        ix1, iy1 = min(a.x1, b.x1), min(a.y1, b.y1)
        iw, ih = max(0.0, ix1 - ix0), max(0.0, iy1 - iy0)
        inter_area = iw * ih
        a_area = max(1e-6, a.width * a.height)
        return inter_area / a_area

    def _drop_contained_regions(self, regions: list) -> list:
        """Supprime les régions largement contenues dans une région plus grande.

        Filet de sécurité final : si, malgré la fusion (`_cluster_rects`),
        deux régions issues de mécanismes de détection différents se recoupent
        fortement sans avoir été unies (par ex. l'une englobe presque l'autre
        sans qu'elles se touchent au sens de la marge de clustering), on ne
        garde que la plus grande — jamais deux images pour le même contenu.
        """
        if len(regions) <= 1:
            return regions
        ordered = sorted(regions, key=lambda r: r.width * r.height, reverse=True)
        kept: list = []
        for r in ordered:
            if any(self._overlap_ratio(r, k) >= 0.6 for k in kept):
                continue
            kept.append(r)
        return kept

    def _region_content_signature(self, region, ordered_lines: list) -> frozenset:
        """Ensemble normalisé des textes de lignes dont le centre tombe dans
        `region`. Sert à comparer deux régions par leur CONTENU plutôt que par
        leur seule position géométrique.
        """
        import fitz

        sig: set = set()
        for text_u, bbox_u, _hf in ordered_lines:
            if bbox_u is None:
                continue
            r = fitz.Rect(bbox_u)
            cx, cy = (r.x0 + r.x1) / 2.0, (r.y0 + r.y1) / 2.0
            if region.x0 - 2 <= cx <= region.x1 + 2 and region.y0 - 2 <= cy <= region.y1 + 2:
                norm = " ".join(text_u.split()).strip().lower()
                if norm:
                    sig.add(norm)
        return frozenset(sig)

    def _drop_content_duplicate_regions(self, regions: list, ordered_lines: list) -> list:
        """Supprime une région dont le contenu textuel est presque entièrement
        déjà présent dans une région plus grande, MÊME si les deux rectangles
        ne se chevauchent pas géométriquement (ex : un second crochet fantôme
        détecté ailleurs sur la page, qui ne fait que reprendre une colonne déjà
        visible dans le tableau principal). Un vrai contenu différent (aucun
        recouvrement de texte) n'est jamais supprimé.
        """
        if len(regions) <= 1:
            return regions

        sized = [(r, self._region_content_signature(r, ordered_lines)) for r in regions]
        sized.sort(key=lambda t: t[0].width * t[0].height, reverse=True)

        kept: list = []
        kept_sigs: list = []
        for r, sig in sized:
            if sig:
                is_duplicate = any(
                    ksig and len(sig & ksig) >= max(1, int(0.8 * len(sig)))
                    for ksig in kept_sigs
                )
                if is_duplicate:
                    continue
            kept.append(r)
            kept_sigs.append(sig)
        return kept

    @staticmethod
    def _is_colored(color) -> bool:
        """Vrai si la couleur est franche (ni blanc/fond, ni noir/texte, ni gris)."""
        if color is None:
            return False
        try:
            if isinstance(color, (int, float)):
                return False
            r, g, b = float(color[0]), float(color[1]), float(color[2])
        except (TypeError, ValueError, IndexError):
            return False
        mx, mn = max(r, g, b), min(r, g, b)
        if mx > 0.92 and mn > 0.92:   # blanc / fond
            return False
        if mx < 0.12:                 # noir / texte
            return False
        return (mx - mn) > 0.12 or (mx > 0.35 and mn < 0.30)  # couleur saturée

    @staticmethod
    def _is_near_flat_crop(img: Image.Image) -> bool:
        """Vrai si l'image est quasi UNIFORME (une poignée de couleurs
        dominantes couvrent la quasi-totalité des pixels, une fois réduite à
        une petite taille) : signature d'un simple rectangle plein SANS AUCUN
        contenu (espace réservé décoratif — ex. un placeholder vidéo
        PowerPoint, qui s'exporte en PDF comme un bloc noir uni — ou un
        bandeau/accent de gabarit), et jamais d'un vrai contenu (texte, tracé,
        tableau, schéma), qui présente TOUJOURS une réelle diversité de tons
        même après une forte réduction (antialiasing des glyphes/traits).
        Filet de sécurité générique appliqué à toute image recadrée, quel que
        soit le détecteur d'origine (encadré, tableau, figure, formule, image
        raster).

        Mesure les 4 couleurs les PLUS FRÉQUENTES (pas juste le nombre total
        de couleurs distinctes) : un simple rectangle plein avec un fin
        contour anti-aliasé (bordure de la zone recadrée) produit déjà une
        vingtaine de teintes intermédiaires à la frontière, mais celles-ci
        restent marginales en nombre de pixels — seules 2 couleurs dominent
        réellement (le fond + le remplissage). Un encadré avec du texte, même
        sur fond uni, n'atteint jamais ce niveau de concentration (validé sur
        des cas réels : ≤ 92 % pour un encadré avec texte, ≥ 93 % pour un
        rectangle décoratif plein).
        """
        try:
            small = img.convert("RGB").resize((48, 48))
            total = 48 * 48
            colors = small.getcolors(total)
        except Exception:
            return False
        if colors is None or len(colors) > 40:
            return False  # beaucoup de couleurs distinctes -> contenu réel
        colors.sort(reverse=True)
        top4_ratio = sum(c for c, _ in colors[:4]) / total
        return top4_ratio >= 0.93

    def _crop_regions(
        self, page, page_pil: Image.Image, regions: list, img_dir: Path,
        course_id: str, page_num: int, tag: str, seen_hashes: dict[str, str] | None = None,
        roles: list[str | None] | None = None,
        render_sizes: dict | None = None,
    ) -> list[tuple[str, float, float, str | None]]:
        """Recadre des zones de la page (rendue), les enregistre en PNG et renvoie
        (chemin, position_y, position_x, rôle). Déduplique les recadrages
        identiques. `roles` (optionnel) associe à chaque région, par index, le
        rôle sémantique détecté (définition/exemple/remarque/attention/None).
        """
        import hashlib

        seen_hashes = seen_hashes if seen_hashes is not None else {}
        items: list[tuple[str, float, float, str | None]] = []
        page_rect = page.rect
        scale_x = page_pil.width / (page_rect.width or 1)
        scale_y = page_pil.height / (page_rect.height or 1)
        pad = 8
        for idx, r in enumerate(regions):
            try:
                crop_box = (
                    max(0, int(r.x0 * scale_x) - pad),
                    max(0, int(r.y0 * scale_y) - pad),
                    min(page_pil.width, int(r.x1 * scale_x) + pad),
                    min(page_pil.height, int(r.y1 * scale_y) + pad),
                )
                if crop_box[2] - crop_box[0] < 10 or crop_box[3] - crop_box[1] < 6:
                    continue
                cropped = page_pil.crop(crop_box)
                # Rectangle plein sans aucun contenu (ex. placeholder vidéo
                # exporté en bloc noir) : ne porte aucune information -> ignoré
                # plutôt qu'affiché comme une fausse "image de cours".
                if self._is_near_flat_crop(cropped):
                    continue
                digest = hashlib.md5(cropped.tobytes()).hexdigest()
                if digest in seen_hashes:
                    continue
                filename = f"page_{page_num}_{tag}_{idx + 1}.png"
                cropped.save(img_dir / filename, "PNG")
                path = f"storage/results/images/{course_id}/{filename}"
                seen_hashes[digest] = path
                role = roles[idx] if roles and idx < len(roles) else None
                # Centre horizontal de la région (pas le bord gauche) pour un
                # classement en colonne fiable (cohérent avec les lignes de
                # texte, voir `_parse_lines`).
                items.append((path, float(r.y0), float((r.x0 + r.x1) / 2.0), role))
                if render_sizes is not None:
                    # Dimensions réelles de la zone sur la page : servent à
                    # reconstituer une disposition côte à côte fidèle.
                    render_sizes[path] = (float(r.x1 - r.x0), float(r.y1 - r.y0))
            except Exception as exc:
                logger.warning("region_crop_failed", page=page_num, tag=tag, error=str(exc))
        return items

    def _region_contains_text(self, region, ordered_lines: list) -> bool:
        """Vrai si au moins une ligne de texte a son centre dans `region`.

        Sert à distinguer un ENCADRÉ (qui entoure du contenu) d'un simple
        tracé décoratif — flèche d'annotation, trait de séparation, cadre
        vide — dont le rectangle englobant ressemble pourtant à celui d'une
        boîte.
        """
        for entry in ordered_lines:
            bbox = entry[1] if len(entry) > 1 else None
            if bbox is None:
                continue
            if self._bbox_in_regions(bbox, [region]):
                return True
        return False
