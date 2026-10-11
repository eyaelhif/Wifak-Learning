



class FormulaMixin:
    def _detect_math_regions(self, page, ordered_lines: list | None = None) -> list:
        """Repère les zones de la page contenant une écriture mathématique.

        S'appuie sur les polices mathématiques (ex: Cambria Math, CMMI…) et sur
        la présence de symboles/équations. Retourne des rectangles (coordonnées
        PDF) à recadrer en image.
        """
        import re as _re
        import fitz

        if self._EQUATION_RE is None:
            # '=' isolé (affectation/équation) MAIS pas =>, ==, <=, >=, !=, :=, +=…
            type(self)._EQUATION_RE = _re.compile(r"(?<![<>=!:+\-*/])=(?![=>])")

        if ordered_lines is None:
            ordered_lines = self._page_lines_with_bbox(page)
        if not ordered_lines:
            return []

        math_rects: list = []
        for text, bbox, has_math_font in ordered_lines:
            if bbox and self._is_math_text(text, has_math_font):
                math_rects.append(fitz.Rect(bbox))

        # Détection des MATRICES/VECTEURS : rangées consécutives alignées.
        # - "ligne de matrice" (>=2 nombres/variables sur la même ligne) : 2 lignes suffisent.
        # - VECTEUR COLONNE (1 seul nombre par ligne, un sous chaque autre, ex:
        #   15 / 0.286 / 0.792 / -0.177 / …) : on exige >= 4 lignes pour éviter les
        #   faux positifs (numéros de liste, dates isolées, etc.).
        def close_run(start: int, end: int, multi_token: bool) -> None:
            min_len = 2 if multi_token else 4
            if end - start < min_len:
                return
            union = fitz.Rect(ordered_lines[start][1])
            for j in range(start + 1, end):
                union |= fitz.Rect(ordered_lines[j][1])
            # Étend vers le HAUT pour englober l'éventuel en-tête du tableau
            # (ligne des libellés de colonnes + ligne de titre "xxx =") posé
            # juste au-dessus de la grille -> le tableau part en UNE seule image
            # au lieu d'être coupé (titre/en-tête en texte, grille en image).
            union = self._extend_up_for_header(union, ordered_lines)
            math_rects.append(union)

        run_start = None
        run_has_multi = False
        for i, (text, bbox, _hf) in enumerate(ordered_lines):
            if bbox is None:
                continue
            is_multi_row = self._looks_like_matrix_row(text)
            is_single_entry = self._looks_like_vector_entry(text)
            is_row = is_multi_row or is_single_entry
            if is_row and run_start is None:
                run_start = i
                run_has_multi = is_multi_row
            elif is_row and run_start is not None:
                run_has_multi = run_has_multi or is_multi_row
            elif not is_row and run_start is not None:
                close_run(run_start, i, run_has_multi)
                run_start = None
                run_has_multi = False
        if run_start is not None:
            close_run(run_start, len(ordered_lines), run_has_multi)

        # Détection par les CROCHETS/PARENTHÈSES de la matrice/vecteur (traits
        # dessinés, pas du texte) : bien plus fiable que l'analyse ligne par
        # ligne quand le tableau mélange libellés de lignes/colonnes et nombres
        # (ex : une table de cooccurrence). On étend la zone trouvée pour
        # couvrir tout le contenu réel (largeur ajustée sur les lignes voisines)
        # et on englobe l'en-tête juste au-dessus.
        for bracket_region in self._detect_bracket_regions(page, ordered_lines):
            math_rects.append(self._extend_up_for_header(bracket_region, ordered_lines))

        if not math_rects:
            return []

        # Rattache un éventuel LIBELLÉ situé juste à gauche d'un vecteur/matrice
        # (ex : "linguistics =") à sa région, pour qu'il parte dans la MÊME image
        # au lieu d'être affiché séparément en texte.
        math_rects = [self._attach_left_label(r, ordered_lines) for r in math_rects]

        # Regroupe les lignes de formule proches en blocs.
        regions = self._cluster_rects(math_rects)
        page_area = page.rect.width * page.rect.height or 1.0
        cleaned: list = []
        total = 0.0
        for r in regions:
            if r.width < 12 or r.height < 8:
                continue
            cleaned.append(r)
            total += r.width * r.height
        # Si "presque toute la page" est marquée math, c'est une fausse détection.
        if total > page_area * 0.6:
            return []
        return cleaned

    def _is_math_text(self, text: str, has_math_font: bool) -> bool:
        import re as _re
        # GARDE-FOU PRIORITAIRE anti « phrase transformée en image » :
        # une ligne contenant plusieurs vrais mots est de la PROSE, même si elle
        # comporte une flèche, un « = » ou une lettre en police mathématique
        # (ex : "counts → predict", "keeping the first k singular values").
        real_words = _re.findall(r"[A-Za-zÀ-ÿ]{3,}", text)
        if len(real_words) >= 4:
            return False
        if has_math_font:
            return True
        # Un symbole "fort" (opérateur/relation/ensemble) suffit.
        if any(ch in self.MATH_STRONG for ch in text):
            return True
        # Signe "=" d'équation, en EXCLUANT les flèches/comparaisons/affectations
        # de code : =>, ->, ==, <=, >=, !=, :=  (ex: "x => y" n'est PAS une formule).
        has_eq = bool(self._EQUATION_RE and self._EQUATION_RE.search(text))
        n_supersub = sum(1 for ch in text if ch in self.MATH_SUPERSUB)
        n_greek = sum(1 for ch in text if ch in self.MATH_GREEK)
        has_pow = ("^" in text) or ("√" in text)
        has_op = any(c in text for c in "+*/^√")  # '-' exclu (trop fréquent en prose/code)
        # Équation avec un vrai marqueur mathématique (exposant, grecque, puissance).
        if has_eq and (n_supersub >= 1 or n_greek >= 1 or has_pow):
            return True
        # Expression avec exposant unicode et opérateur (ex: a² + b²).
        if n_supersub >= 1 and has_op:
            return True
        # Plusieurs lettres grecques combinées à un signe = ou un opérateur.
        if n_greek >= 2 and (has_eq or has_op):
            return True
        return False

    def _looks_like_matrix_row(self, text: str) -> bool:
        import re as _re
        if self._MATRIX_TOKEN_RE is None:
            type(self)._MATRIX_TOKEN_RE = _re.compile(r"^-?\d+(?:[.,]\d+)?$")
        tokens = [t.strip("[](){}|⎡⎢⎣⎤⎥⎦") for t in text.strip().split()]
        tokens = [t for t in tokens if t]
        if len(tokens) < 2:
            return False
        n_numeric = sum(1 for t in tokens if self._MATRIX_TOKEN_RE.match(t))
        # Au moins 2 nombres, et ils forment la majorité de la ligne (le seul
        # jeton non-numérique toléré est le libellé de ligne en tête).
        return n_numeric >= 2 and n_numeric >= len(tokens) - 1

    def _looks_like_vector_entry(self, text: str) -> bool:
        import re as _re
        if self._VECTOR_ENTRY_RE is None:
            type(self)._VECTOR_ENTRY_RE = _re.compile(
                r"^[\[\(\|⎡⎢⎣⎤⎥⎦]?\s*-?\d+(?:[.,]\d+)?\s*[\]\)\|⎤⎥⎦]?$"
            )
        return bool(self._VECTOR_ENTRY_RE.match(text.strip()))

    def _attach_left_label(self, region, ordered_lines: list) -> object:
        """Étend `region` pour englober un éventuel libellé court situé à sa
        GAUCHE, sur la même hauteur (ex : "linguistics =" devant un vecteur/
        matrice), afin qu'il parte dans la même image plutôt que d'être laissé
        seul en texte.
        """
        import re as _re
        import fitz

        label_re = getattr(self, "_LABEL_RE", None)
        if label_re is None:
            label_re = _re.compile(r"^[A-Za-zÀ-ÿ][A-Za-zÀ-ÿ0-9_ ]{0,24}=\s*$")
            type(self)._LABEL_RE = label_re

        best = None
        for text, bbox, _hf in ordered_lines:
            if bbox is None or not label_re.match(text.strip()):
                continue
            r = fitz.Rect(bbox)
            cy = (r.y0 + r.y1) / 2.0
            if not (region.y0 - 4 <= cy <= region.y1 + 4):
                continue
            if r.x1 > region.x0 + 2:   # doit être à gauche (ou juste au contact)
                continue
            gap = region.x0 - r.x1
            if gap > 90:               # trop loin -> pas le même libellé
                continue
            if best is None or gap < best[0]:
                best = (gap, r)
        if best is not None:
            return region | best[1]
        return region

    def _looks_like_label_header(self, text: str) -> bool:
        """Vrai si la ligne ressemble à un EN-TÊTE court (titre de tableau ou
        ligne de libellés de colonnes), et non à une phrase de prose normale.
        Utilisé pour rattacher l'en-tête d'une matrice/table au-dessus d'elle.
        """
        s = text.strip()
        if not s or len(s) > 110:
            return False
        if s.endswith((".", "!", "?")):
            # Exception : un « . » isolé (jeton court, ex. libellé de colonne
            # "fin de phrase" dans une table de cooccurrence) n'est pas une
            # vraie fin de phrase -> on ne rejette pas dans ce cas.
            tokens = s.split()
            last = tokens[-1].rstrip(".!?") if tokens else ""
            if len(last) > 2:
                return False
        return True

    def _extend_up_for_header(self, region, ordered_lines: list, max_passes: int = 40) -> object:
        """Étend `region` (une grille de matrice/table) vers le HAUT pour
        englober l'éventuel titre (« nom = ») et la ligne de libellés de
        colonnes juste au-dessus, afin que tout le tableau parte en UNE seule
        image (au lieu d'être coupé : en-tête en texte, grille en image).

        Recherche par PROXIMITÉ (pas par index) : fonctionne aussi bien pour une
        région issue de rangées de texte que pour une région issue d'un tracé
        de crochet. Plusieurs passes : chaque ligne absorbée peut révéler une
        autre ligne d'en-tête encore au-dessus. `max_passes` est volontairement
        généreux car certains en-têtes sont écrits en colonnes EMPILÉES (un mot
        par ligne, ex : libellés de colonnes tournés verticalement) — la boucle
        s'arrête de toute façon dès qu'une vraie phrase de prose est rencontrée
        (`_looks_like_label_header` la rejette), donc rester généreux ici est sûr.
        """
        import fitz

        cur = region
        for _ in range(max_passes):
            best = None
            for text_u, bbox_u, _hf in ordered_lines:
                if bbox_u is None:
                    continue
                ru = fitz.Rect(bbox_u)
                if ru.y1 > cur.y0 + 2:        # doit être AU-DESSUS de la région courante
                    continue
                gap = cur.y0 - ru.y1
                if gap < -2 or gap > 40:      # doit être juste au-dessus (petit écart)
                    continue
                if ru.x1 < cur.x0 - 60 or ru.x0 > cur.x1 + 60:
                    continue                  # pas dans l'alignement horizontal du tableau
                if not self._looks_like_label_header(text_u):
                    continue
                if best is None or gap < best[0]:
                    best = (gap, ru)
            if best is None:
                break
            cur = cur | best[1]
        return cur

    def _detect_bracket_regions(self, page, ordered_lines: list) -> list:
        """Détecte les grands CROCHETS/PARENTHÈSES dessinés (traits, pas du
        texte) qui entourent une matrice/un vecteur, ex : les [ ] d'un bmatrix
        LaTeX. Bien plus fiable que l'analyse ligne par ligne quand le contenu
        mélange libellés de lignes/colonnes et nombres. Renvoie la zone
        complète (largeur ajustée sur le contenu réel trouvé entre les crochets).
        """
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
            w, h = rect.width, rect.height
            if w <= 0 or h <= 0:
                continue
            if w > pw * 0.06:           # doit rester un trait étroit
                continue
            if h < ph * 0.05:           # doit être assez haut (plusieurs rangées)
                continue
            if h / w < 3.0:             # forme très verticale (crochet, pas un tiret)
                continue
            candidates.append(fitz.Rect(rect))

        if not candidates:
            return []

        candidates.sort(key=lambda r: r.y0)
        used = [False] * len(candidates)
        regions: list = []
        for i, r in enumerate(candidates):
            if used[i]:
                continue
            group = [r]
            used[i] = True
            for j in range(i + 1, len(candidates)):
                if used[j]:
                    continue
                r2 = candidates[j]
                overlap = min(r.y1, r2.y1) - max(r.y0, r2.y0)
                min_h = min(r.height, r2.height) or 1.0
                if overlap > 0.6 * min_h:   # même bande verticale -> même matrice
                    group.append(r2)
                    used[j] = True

            x0 = min(g.x0 for g in group)
            x1 = max(g.x1 for g in group)
            y0 = min(g.y0 for g in group)
            y1 = max(g.y1 for g in group)

            # Élargit x0/x1 sur tout le contenu RÉEL de la même bande verticale
            # (libellés de lignes à GAUCHE du crochet ouvrant, colonnes de
            # nombres pouvant déborder à droite, etc.) — que la paire de
            # crochets ait été trouvée complète ou un seul côté seulement.
            # Sans cela, une colonne de nombres ou les libellés de lignes/
            # colonnes peuvent rester hors du recadrage et ressortir comme
            # des fragments séparés inutiles.
            band_x0, band_x1 = x0, x1
            for text_u, bbox_u, _hf in ordered_lines:
                if bbox_u is None:
                    continue
                if not self._looks_like_label_header(text_u):
                    continue  # ignore les vraies phrases de prose (garde-fou)
                ru = fitz.Rect(bbox_u)
                cy = (ru.y0 + ru.y1) / 2.0
                if y0 - 4 <= cy <= y1 + 4:
                    band_x0 = min(band_x0, ru.x0)
                    band_x1 = max(band_x1, ru.x1)

            # Garde-fou : ne pas dépasser 85% de la largeur de page (évite
            # d'avaler tout le slide si une ligne non filtrée s'y est glissée).
            max_span = pw * 0.85
            if band_x1 - band_x0 > max_span:
                band_x0 = max(band_x0, x0 - max_span / 2)
                band_x1 = min(band_x1, x1 + max_span / 2)

            regions.append(fitz.Rect(band_x0, y0, band_x1, y1))

        return regions
