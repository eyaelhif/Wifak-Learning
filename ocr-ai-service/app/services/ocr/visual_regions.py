

from app.core.config import settings


class VisualRegionMixin:
    def _detect_arrow_annotated_regions(self, page, ordered_lines: list | None = None) -> list:
        """Repère une planche ANNOTÉE DE FLÈCHES et la renvoie comme UNE zone.

        Cas visé : une diapositive qui commente une capture d'écran à l'aide de
        libellés reliés par des flèches (« Lancer un build → » pointant sur un
        menu, « Job réussi → » pointant sur un statut). Extraire séparément
        l'illustration et les libellés leur fait perdre tout leur sens : c'est
        la FLÈCHE qui dit à quoi chaque libellé se rapporte, et ni le texte ni
        l'image recadrée ne peuvent restituer cette information. Les libellés
        se retrouvaient alors flottants, sans rien désigner.

        La zone annotée entière — illustration, flèches et libellés — est donc
        renvoyée comme une seule région. Elle rejoint les régions « figure » du
        pipeline, ce qui suffit à obtenir le comportement voulu sans rien
        ajouter d'autre : recadrage en une seule image, et retrait du flux du
        texte qu'elle contient (puisqu'il est déjà visible dans l'image).

        Reconnaître une flèche sans la confondre avec un filet de séparation ou
        un soulignement repose sur un signal simple et fiable : une flèche
        d'annotation est DIAGONALE (elle relie deux points qui ne sont ni sur
        la même horizontale ni sur la même verticale), là où les traits de
        décor sont strictement horizontaux ou verticaux. On exige en plus
        plusieurs flèches sur la page (`min_arrows_for_annotation`) : une seule
        forme diagonale isolée peut n'être qu'un élément de décor.
        """
        if not settings.group_arrow_annotations:
            return []
        import fitz

        try:
            drawings = page.get_drawings()
        except Exception:
            return []

        pr = page.rect
        pw, ph = pr.width or 1.0, pr.height or 1.0

        arrows: list = []
        for d in drawings:
            rect = d.get("rect")
            if rect is None:
                continue
            if not (self._is_colored(d.get("color")) or self._is_colored(d.get("fill"))):
                continue
            span = max(rect.width, rect.height)
            # Ni un micro-tracé (puce, coche), ni un trait courant sur toute
            # la largeur de la page (filet de séparation, bandeau).
            if span < pw * 0.03 or span > pw * 0.85:
                continue
            diagonal = False
            for item in d.get("items", []):
                points = [p for p in item[1:] if hasattr(p, "x") and hasattr(p, "y")]
                if len(points) < 2:
                    continue
                dx = max(p.x for p in points) - min(p.x for p in points)
                dy = max(p.y for p in points) - min(p.y for p in points)
                if dx > 2.0 and dy > 2.0:
                    diagonal = True
                    break
            if diagonal:
                arrows.append(fitz.Rect(rect))

        if len(arrows) < max(1, settings.min_arrows_for_annotation):
            return []

        union = fitz.Rect(arrows[0])
        for arrow in arrows[1:]:
            union |= arrow

        near = pw * 0.06  # distance en deçà de laquelle un élément est « relié »

        def touches_an_arrow(rect) -> bool:
            grown = fitz.Rect(rect.x0 - near, rect.y0 - near,
                              rect.x1 + near, rect.y1 + near)
            return any(grown.intersects(arrow) for arrow in arrows)

        # Illustration(s) visée(s) par les flèches. Une image quasi pleine page
        # est un fond de gabarit, pas le sujet de l'annotation : l'inclure
        # étendrait la zone à toute la diapositive, titre compris.
        try:
            for info in page.get_images(full=True):
                for rect in page.get_image_rects(info[0]) or []:
                    if rect.width >= pw * 0.95 and rect.height >= ph * 0.95:
                        continue
                    if touches_an_arrow(rect):
                        union |= rect
        except Exception:
            pass

        # Libellés reliés aux flèches.
        for entry in ordered_lines or []:
            bbox = entry[1] if len(entry) > 1 else None
            if bbox is None:
                continue
            rect = fitz.Rect(bbox)
            if touches_an_arrow(rect):
                union |= rect

        pad = 6.0
        union = fitz.Rect(max(pr.x0, union.x0 - pad), max(pr.y0, union.y0 - pad),
                          min(pr.x1, union.x1 + pad), min(pr.y1, union.y1 + pad))
        # Une zone dérisoire ne vaut pas une image ; une zone couvrant presque
        # toute la page signifierait qu'on a mal identifié les flèches.
        if union.width < pw * 0.25 or union.height < ph * 0.12:
            return []
        if union.width * union.height > pw * ph * 0.92:
            return []
        return [union]

    def _detect_box_regions(self, page, ordered_lines: list | None = None) -> list:
        """Repère les encadrés colorés (boîtes/callouts) contenant du contenu.

        Ex : la boîte rouge « CBOW Model … » avec titre + puces + formule. On
        veut recadrer TOUTE la boîte en une seule image. On fusionne l'éventuel
        bandeau d'en-tête et le corps de la boîte en une seule zone.

        « CONTENANT DU CONTENU » est désormais vérifié, et non seulement
        annoncé : une zone colorée sans la moindre ligne de texte à
        l'intérieur est écartée. Sans ce contrôle, les FLÈCHES d'annotation
        — omniprésentes dans les diapositives qui commentent une capture
        d'écran — étaient prises pour des encadrés : une flèche est un tracé
        COLORÉ, et son rectangle englobant passe sans peine les filtres de
        dimensions. Chacune produisait donc une fausse « image de cours » :
        un rectangle blanc contenant une unique flèche bleue, inséré en plein
        milieu du contenu (observé sur `Résultat du build - Job Jenkins`).
        """
        if not settings.extract_boxed_figures:
            return []
        import fitz

        try:
            drawings = page.get_drawings()
        except Exception:
            return []

        pr = page.rect
        pw, ph = pr.width or 1.0, pr.height or 1.0
        candidates: list = []
        for d in drawings:
            rect = d.get("rect")
            if rect is None:
                continue
            colored = self._is_colored(d.get("fill")) or self._is_colored(d.get("color"))
            if not colored:
                continue
            w, h = rect.width, rect.height
            if w < pw * 0.15 or w > pw * 0.97:  # ni micro, ni pleine largeur
                continue
            if h < ph * 0.02 or h > ph * 0.80:
                continue
            candidates.append(fitz.Rect(rect))

        if not candidates:
            return []

        # Fusionne en-tête + corps d'une même boîte.
        result: list = []
        for c in self._cluster_rects(candidates):
            if c.height < ph * 0.06:      # après fusion : vraie boîte (pas un filet)
                continue
            if c.width * c.height > pw * ph * 0.72:  # pas quasi toute la page
                continue
            # Zone colorée sans aucun texte à l'intérieur -> flèche, trait ou
            # décor, pas un encadré de cours (voir la docstring).
            if ordered_lines is not None and not self._region_contains_text(c, ordered_lines):
                continue
            result.append(c)
        return result

    def _infer_box_role(self, region, ordered_lines: list) -> str | None:
        """Devine le rôle d'un encadré (définition / exemple / remarque /
        attention) à partir du texte qu'il contenait avant recadrage, pour ne
        pas perdre cette information même si le contenu part en image.
        """
        import re as _re

        text_in = " ".join(
            t for t, bbox, _hf in ordered_lines
            if bbox is not None and self._bbox_in_regions(bbox, [region])
        ).lower()
        if not text_in:
            return None
        if _re.search(r"\b(definition|défini|désigne|signifie|is defined as|refers to)\b", text_in):
            return "definition"
        if _re.search(r"\b(exemple|example|for example|par exemple)\b", text_in):
            return "example"
        if _re.search(r"\b(remarque|note bene|n\.b\.|à noter|nota bene)\b", text_in):
            return "remark"
        if _re.search(r"\b(attention|important|warning|avertissement)\b", text_in):
            return "warning"
        return None

    def _detect_bordered_box_regions(self, page, ordered_lines: list) -> list:
        """Repère les encadrés à BORDURE SEULE (contour dessiné, sans
        remplissage coloré) — ex : un simple cadre noir contenant une
        remarque/définition. `_detect_box_regions` ne couvre que les boîtes à
        fond coloré ; sans ce détecteur complémentaire, un cadre neutre (très
        courant dans les cours "texte", pas seulement dans des diapositives)
        n'est jamais reconnu comme un encadré et son contenu se retrouve
        mélangé au reste du texte de la page.
        """
        if not settings.detect_bordered_boxes:
            return []
        import fitz

        try:
            drawings = page.get_drawings()
        except Exception:
            return []

        pr = page.rect
        pw, ph = pr.width or 1.0, pr.height or 1.0
        candidates: list = []
        for d in drawings:
            rect = d.get("rect")
            if rect is None:
                continue
            # Doit avoir un TRAIT de contour (peu importe la couleur, y compris
            # noir) ; les boîtes à fond coloré sont déjà couvertes ailleurs.
            if not d.get("color"):
                continue
            w, h = rect.width, rect.height
            if w < pw * 0.15 or w > pw * 0.97:
                continue
            if h < ph * 0.04 or h > ph * 0.80:
                continue
            # Un vrai encadré referme du CONTENU : au moins 2 lignes de texte à
            # l'intérieur (sinon c'est juste un filet/trait décoratif isolé).
            r = fitz.Rect(rect)
            n_inside = sum(
                1 for _t, bbox, _hf in ordered_lines
                if bbox is not None and self._bbox_in_regions(bbox, [r])
            )
            if n_inside < 2:
                continue
            candidates.append(r)

        if not candidates:
            return []

        result: list = []
        for c in self._cluster_rects(candidates):
            if c.width * c.height > pw * ph * 0.72:
                continue
            result.append(c)
        return result

    def _detect_table_regions(self, page) -> list:
        """Détecte les VRAIS tableaux via les traits de grille dessinés (lignes
        horizontales ET verticales qui se croisent), et non via un indice
        textuel (mot "tableau"/"table" ou caractère "|") qui ne capte aucun
        tableau PDF réel construit avec des filets. Le tableau entier est
        recadré en une seule image pour ne perdre aucune cellule ni alignement
        (un tableau complexe ne doit jamais être "reconstruit" de façon
        approximative en texte, au risque d'en inverser ou d'en perdre des
        cellules).
        """
        if not settings.extract_grid_tables:
            return []
        import fitz

        try:
            drawings = page.get_drawings()
        except Exception:
            return []

        pr = page.rect
        pw, ph = pr.width or 1.0, pr.height or 1.0

        h_lines: list = []
        v_lines: list = []
        for d in drawings:
            rect = d.get("rect")
            if rect is None:
                continue
            w, h = rect.width, rect.height
            if w <= 0 or h <= 0:
                continue
            if h <= 2.5 and w >= pw * 0.03:       # trait horizontal
                h_lines.append(fitz.Rect(rect))
            elif w <= 2.5 and h >= ph * 0.015:    # trait vertical
                v_lines.append(fitz.Rect(rect))

        # Une grille de tableau a besoin d'AU MOINS 2 lignes horizontales et
        # 2 lignes verticales qui se recoupent (sinon ce n'est qu'un simple
        # soulignement ou un séparateur isolé, pas un tableau).
        if len(h_lines) < 2 or len(v_lines) < 2:
            return []

        clusters = self._cluster_rects(h_lines + v_lines, margin=6.0)
        tables: list = []
        for cluster in clusters:
            n_h = sum(1 for r in h_lines if cluster.intersects(r))
            n_v = sum(1 for r in v_lines if cluster.intersects(r))
            if n_h >= 2 and n_v >= 2:
                if cluster.width * cluster.height > pw * ph * 0.9:
                    continue  # garde-fou : pas toute la page
                tables.append(cluster)
        return tables

    def _detect_figure_regions(self, page, body_size: float = 0.0, bold_reliable: bool = True) -> list:
        """Détecte des BLOCS « figure » (ex : exemple avec accolades + math + texte)
        et renvoie la zone COMPLÈTE de chaque bloc, à recadrer en une seule image.

        Méthode ANCRÉE (pour ne jamais avaler toute une slide) :
        1. On repère des « graines » (lignes mathématiques, tracés/accolades).
        2. On les regroupe en 2D (proximité, pas seulement verticale).
        3. On étend chaque groupe en n'absorbant que les lignes de texte
           immédiatement voisines (quelques passes, marge serrée) — jamais un
           titre, qui est TOUJOURS exclu et sert de coupure dure.
        Ainsi une figure reste bornée à son voisinage réel, elle ne peut pas
        engloutir le titre de la slide ni un paragraphe éloigné.
        """
        import fitz

        try:
            data = page.get_text("dict")
        except Exception:
            return []

        pr = page.rect
        pw, ph = pr.width or 1.0, pr.height or 1.0

        # Lignes de texte, en excluant les TITRES (jamais absorbés dans une figure).
        text_items: list = []   # {"rect", "kind": text|math}
        heights: list[float] = []
        for block in data.get("blocks", []):
            for line in block.get("lines", []):
                spans = line.get("spans", [])
                text = "".join(s.get("text", "") for s in spans)
                bbox = line.get("bbox")
                if not text.strip() or bbox is None:
                    continue
                max_size = self._dominant_span_size(spans)
                bold = any((s.get("flags", 0) & 16) or "bold" in (s.get("font", "").lower()) for s in spans)
                is_heading = bool(body_size) and (
                    max_size >= body_size * 1.15
                    or (bold_reliable and bold and len(text) <= 90 and not text.endswith("."))
                )
                if is_heading:
                    continue  # jamais dans une figure : coupure dure
                r = fitz.Rect(bbox)
                heights.append(r.height)
                has_mf = any(
                    any(h in (s.get("font", "").lower()) for h in self.MATH_FONT_HINTS)
                    for s in spans
                )
                text_items.append({"rect": r, "kind": "math" if self._is_math_text(text, has_mf) else "text"})

        draw_items: list = []
        try:
            drawings = page.get_drawings()
        except Exception:
            drawings = []
        for d in drawings:
            rect = d.get("rect")
            if rect is None:
                continue
            w, h = rect.width, rect.height
            if w > pw * 0.9 and h < 4:      # filet / séparateur pleine largeur -> ignore
                continue
            if w < 6 and h < 6:             # micro-tracé
                continue
            if w > pw * 0.97 or h > ph * 0.92:
                continue
            draw_items.append(fitz.Rect(rect))

        seeds = [it["rect"] for it in text_items if it["kind"] == "math"] + draw_items
        if not seeds:
            return []

        med_h = sorted(heights)[len(heights) // 2] if heights else 14.0
        seed_margin = max(10.0, med_h * 0.9)      # regroupe les graines proches en 2D
        absorb_margin = max(6.0, med_h * 0.75)    # n'absorbe que le texte VOISIN

        clusters = self._cluster_rects(seeds, margin=seed_margin)

        # Compte les graines math par cluster (pour le critère "dense en math").
        def count_math_in(union) -> int:
            return sum(1 for it in text_items if it["kind"] == "math" and union.intersects(it["rect"]))

        def count_draw_in(union) -> int:
            return sum(1 for r in draw_items if union.intersects(r))

        regions: list = []
        for union in clusters:
            # Expansion bornée : n'absorbe que le texte immédiatement voisin,
            # sur quelques passes (jamais toute la page).
            for _ in range(3):
                grown = fitz.Rect(union.x0 - absorb_margin, union.y0 - absorb_margin,
                                  union.x1 + absorb_margin, union.y1 + absorb_margin)
                absorbed_any = False
                for it in text_items:
                    if it["kind"] != "text":
                        continue
                    if grown.intersects(it["rect"]) and not union.contains(it["rect"]):
                        union |= it["rect"]
                        absorbed_any = True
                if not absorbed_any:
                    break

            n_math = count_math_in(union)
            n_draw = count_draw_in(union)
            has_draw = n_draw > 0
            is_figure = (has_draw and n_math >= 1) or n_math >= 2
            if not is_figure:
                continue
            if union.width * union.height > pw * ph * 0.5:
                # Garde-fou : une vraie figure ne couvre pas la moitié de la slide ;
                # au-delà, c'est probablement une fausse fusion -> on ignore.
                continue
            regions.append(union)

        return self._cluster_rects(regions)
