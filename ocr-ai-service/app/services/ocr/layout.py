



class LayoutMixin:
    def _detect_columns(self, ordered_lines: list, page_width: float) -> list[tuple[float, float]]:
        """Détecte si la page est en simple ou MULTI-COLONNES, et renvoie les
        bandes horizontales (x0, x1) de chaque colonne, de GAUCHE à DROITE.

        Méthode : on regarde la couverture horizontale de tout le texte de la
        page (indépendamment de la hauteur) et on cherche une "gouttière"
        (bande verticale jamais occupée par du texte) située globalement au
        centre de la page. Si elle existe, c'est une mise en page à colonnes
        et le texte doit être lu colonne par colonne (pas ligne par ligne, ce
        qui entrelacerait à tort le contenu des deux colonnes). Sans gouttière
        franche, la page est traitée comme une seule colonne pleine largeur.

        Les lignes TRÈS LARGES (ex. le titre de la slide, qui s'étend sur
        presque toute la largeur, au-dessus des 2 colonnes) sont EXCLUES de ce
        calcul : une seule ligne pleine largeur suffirait sinon à "couvrir" la
        zone centrale et à masquer complètement la gouttière entre les deux
        colonnes du corps de la slide — c'était la cause du mélange observé
        sur les slides avec un titre pleine largeur suivi d'un contenu à 2
        colonnes (texte + graphique de chaque côté).

        La détection se base sur le BORD GAUCHE (x0) de chaque ligne, PAS sur
        sa largeur totale : le bord DROIT d'un texte JUSTIFIÉ (fréquent dans
        les documents Word/articles, où l'espacement entre mots est étiré
        pour remplir toute la largeur de colonne) varie énormément d'une
        ligne à l'autre et peut déborder dans la zone de gouttière sur de
        NOMBREUSES lignes, pas juste un caractère isolé — une détection basée
        sur la couverture pleine largeur (même tolérante au bruit) échouait
        alors ENTIÈREMENT à trouver une gouttière par ailleurs très nette
        (bug observé sur une notice bilingue EN/FR entièrement justifiée : les
        deux langues ressortaient entrelacées ligne par ligne). Le bord
        GAUCHE, lui, reste stable par colonne quel que soit le remplissage.

        Le split retenu est le MILIEU de l'espace entre les deux positions de
        départ de colonne (x0 gauche et x0 droit), PAS le milieu de la
        gouttière visuelle elle-même — mais c'est mathématiquement sûr pour le
        classement par CENTRE (utilisé partout en aval) : toute ligne de la
        colonne gauche a x1 borné par le début de la colonne droite (le texte
        ne chevauche pas la colonne voisine), donc son centre (x0+x1)/2 est
        TOUJOURS inférieur au milieu (x0_gauche+x0_droit)/2 ; symétriquement
        toute ligne de la colonne droite a un centre toujours supérieur à ce
        milieu. Le split n'a donc pas besoin de coïncider visuellement avec la
        gouttière pour classer correctement chaque ligne (vérifié par test :
        cas extrême de débordement de justification jusqu'à quasi toucher la
        colonne voisine, le classement par centre reste correct).
        """
        if not ordered_lines or page_width <= 0:
            return [(0.0, page_width)]

        max_col_width = page_width * 0.55

        bins = 60
        bin_w = page_width / bins
        x0_hist = [0] * bins
        n_used = 0
        for text, bbox, _hf in ordered_lines:
            if bbox is None:
                continue
            x0, x1 = bbox[0], bbox[2]
            if (x1 - x0) > max_col_width:
                continue  # trop large pour appartenir à UNE colonne (probable titre)
            b = max(0, min(bins - 1, int(x0 / bin_w)))
            x0_hist[b] += 1
            n_used += 1
        if n_used < 6:
            return [(0.0, page_width)]

        # Un bin ne compte comme un vrai "début de colonne" que s'il regroupe
        # un nombre significatif de lignes -> filtre un x0 isolé/atypique
        # (ex. une légende exceptionnellement indentée dans un document par
        # ailleurs à une seule colonne), qui ne doit pas être pris pour le
        # départ d'une deuxième colonne.
        peak_min = max(2, n_used * 0.05)
        is_peak = [c >= peak_min for c in x0_hist]

        # Plus grande bande de bins "creux" (aucun début de colonne
        # significatif), forcément ENTOURÉE d'un pic de chaque côté (donc pas
        # en bord de page), globalement entre 20 % et 80 % de la largeur.
        gaps: list[tuple[int, int]] = []
        i = 0
        while i < bins:
            if not is_peak[i]:
                j = i
                while j < bins and not is_peak[j]:
                    j += 1
                gaps.append((i, j))
                i = j
            else:
                i += 1

        candidates: list[tuple[float, float]] = []
        for gi, gj in gaps:
            if gi == 0 or gj == bins:
                continue  # touche un bord de page -> pas une vraie gouttière
            gx0, gx1 = gi * bin_w, gj * bin_w
            mid = (gx0 + gx1) / 2.0
            if page_width * 0.20 <= mid <= page_width * 0.80:
                candidates.append((gx0, gx1))
        if not candidates:
            return [(0.0, page_width)]

        # La gouttière la plus large est retenue comme frontière entre colonnes.
        gx0, gx1 = max(candidates, key=lambda g: g[1] - g[0])
        split = (gx0 + gx1) / 2.0

        # Garde-fou : chaque colonne doit contenir un volume de texte réel
        # (sinon la "gouttière" n'est qu'un vide local, ex. une image isolée
        # d'un côté ou un simple retrait de liste, et non une vraie mise en
        # page à 2 colonnes).
        left_chars = sum(len(t) for t, bbox, _hf in ordered_lines if bbox and (bbox[0] + bbox[2]) / 2 < split)
        right_chars = sum(len(t) for t, bbox, _hf in ordered_lines if bbox and (bbox[0] + bbox[2]) / 2 >= split)
        total_chars = left_chars + right_chars
        if total_chars < 40 or min(left_chars, right_chars) < total_chars * 0.15:
            return [(0.0, page_width)]

        return [(0.0, split), (split, page_width)]

    def _assemble_elements(
        self, lines: list[dict],
        raster_items: list[tuple[str, float, float, str | None]],
        whole_items: list[tuple[str, float, float, str | None]],
        table_items: list[tuple[str, float, float, str | None]],
        math_items: list[tuple[str, float, float, str | None]],
        columns: list[tuple[float, float]] | None = None,
        page_width: float = 0.0,
        render_sizes: dict | None = None,
    ) -> list[dict]:
        """Fusionne texte, images, encadrés, tableaux et formules dans l'ordre
        visuel réel (colonne par colonne si le layout est multi-colonnes, puis
        haut -> bas), pour replacer chaque élément à sa position réelle dans
        le slide et respecter l'ordre de lecture d'origine.
        """
        elements: list[dict] = []
        # Lignes de texte / titres (on saute les repères [Formule] : ils sont
        # représentés par l'élément formule positionné ci-dessous).
        for ln in lines:
            if ln.get("kind") == "math":
                continue
            elements.append({
                "kind": ln["kind"],           # heading | text
                "text": ln["text"],
                "level": ln.get("level", 0),
                "y": float(ln.get("y", 0.0)),
                "x": float(ln.get("x", 0.0)),
                # Largeur RÉELLE de la ligne (voir `_parse_lines`, correctif
                # n° 35) : indispensable ICI AUSSI, ce tri étant un second tri
                # par colonne INDÉPENDANT de celui déjà fait dans
                # `_parse_lines` -- sans elle, ce second tri reproduisait le
                # même bug (titre pleine largeur/sous-titre étroit mal placés)
                # que celui déjà corrigé plus haut, l'annulant silencieusement.
                "width": float(ln.get("width", 0.0)),
                "indent_level": ln.get("indent_level", 0),
                "bold": bool(ln.get("bold", False)),
                # Glyphe de puce RÉEL (■ ▪ • – — ● …) tel qu'utilisé dans le PDF,
                # ou None pour un item numéroté (numéro conservé dans "text") ou
                # une ligne qui n'est pas un élément de liste.
                "marker": ln.get("marker"),
                "is_list": bool(ln.get("is_list", False)),
                # Intervalles [début, fin) en gras À L'INTÉRIEUR de "text" (mots/
                # expressions en gras dans la phrase, pas seulement toute la
                # ligne) -> permet un rendu <strong> précis côté frontend.
                "bold_ranges": ln.get("bold_ranges", []),
            })
        for path, y, x, _role in raster_items:
            elements.append({"kind": "image", "image": path, "y": float(y), "x": float(x)})
        for path, y, x, role in whole_items:
            # Un encadré dont le rôle (définition/exemple/remarque/attention) a
            # été identifié est marqué "box" (rôle préservé) ; sinon c'est une
            # figure/schéma générique -> "image".
            elements.append({"kind": "box" if role else "image", "image": path,
                             "y": float(y), "x": float(x), "role": role})
        for path, y, x, _role in table_items:
            elements.append({"kind": "table", "image": path, "y": float(y), "x": float(x)})
        for path, y, x, _role in math_items:
            elements.append({"kind": "formula", "image": path, "y": float(y), "x": float(x)})

        # TAILLE et EMPLACEMENT d'origine de chaque visuel, exprimés en
        # FRACTIONS de la largeur de page (donc indépendants de la taille
        # d'écran) : une image qui occupait un tiers de la largeur du slide,
        # alignée à gauche, doit se retrouver à un tiers de la largeur du
        # slide, alignée à gauche — et non étirée sur toute la largeur et
        # centrée comme toutes les autres. Sans cette information, toutes les
        # images sortaient à une largeur unique, ce qui écrase la hiérarchie
        # visuelle voulue par l'auteur (un petit pictogramme d'illustration
        # prenait autant de place qu'un schéma pleine largeur).
        # Le TEXTE reçoit le même traitement que les visuels : un paragraphe qui
        # occupait la moitié droite de la diapositive doit s'afficher sur la
        # moitié droite, pas sur toute la largeur. `x` étant le CENTRE de
        # l'élément (aussi bien pour une ligne de texte que pour une image, cf.
        # `_parse_lines` et `_image_xy_position`), le bord gauche se calcule de
        # façon identique dans les deux cas.
        #
        # Seules les pages comportant au moins un visuel sont concernées
        # (`render_sizes` est vide sinon) : sur une page de texte seul, la
        # présentation habituelle pleine largeur reste la plus lisible.
        if render_sizes and page_width > 0:
            for element in elements:
                image = element.get("image")
                if image:
                    size = render_sizes.get(image)
                    if not size:
                        continue
                    own_width = float(size[0])
                elif element.get("kind") == "text":
                    # Les titres sont rendus comme en-têtes de diapositive, pas
                    # comme blocs dans le flux : les positionner n'aurait aucun
                    # effet. Seul le corps de texte est concerné.
                    own_width = float(element.get("width", 0.0))
                else:
                    continue
                if own_width <= 0:
                    continue
                left = float(element.get("x", 0.0)) - own_width / 2.0
                left_ratio = min(1.0, max(0.0, left / page_width))
                width_ratio = min(1.0, own_width / page_width)
                if not image:
                    # La police de la diapositive n'a pas la même taille que
                    # celle du PDF : une largeur reprise à l'identique pourrait
                    # enfermer le texte dans une colonne bien trop étroite pour
                    # lui (une ligne courte du PDF mesure peu, alors que le même
                    # texte rendu plus grand a besoin de place). On garantit
                    # donc une largeur minimale, et on ne laisse jamais le bloc
                    # dépasser le bord droit de la page.
                    width_ratio = max(width_ratio, self.MIN_TEXT_WIDTH_RATIO)
                    width_ratio = min(width_ratio, 1.0 - left_ratio)
                element["layout_width"] = round(width_ratio, 4)
                element["layout_left"] = round(left_ratio, 4)

        # Un TITRE PLEINE LARGEUR n'est jamais rangé dans une colonne : il
        # doit toujours apparaître à sa position verticale réelle, avant le
        # contenu des deux colonnes qu'il surplombe. Sinon, un titre pleine
        # largeur dont le centre tombe côté droit de la gouttière se
        # retrouverait trié APRÈS tout le contenu de la colonne de gauche,
        # entraînant un changement de chapitre trop tardif : le contenu de la
        # NOUVELLE page se retrouvait alors attaché au chapitre PRÉCÉDENT.
        #
        # IMPORTANT (correctif n° 37) : ce tri est un SECOND tri par colonne,
        # INDÉPENDANT de celui déjà effectué dans `_parse_lines` (correctif
        # n° 35) — nécessaire ici pour intercaler correctement images/
        # tableaux/formules avec le texte. Il reproduisait pourtant EXACTEMENT
        # le même bug déjà corrigé là-bas : `kind == "heading"` forçait TOUT
        # sous-titre (même étroit, confiné à une seule colonne à mi-page) en
        # tête de page, annulant silencieusement le correctif n° 35 pour
        # toute page contenant au moins une image/un tableau (qui passe par
        # CETTE fonction). Même logique ici : seul un élément réellement
        # PLEINE LARGEUR (ratio > 0,55 de la largeur de page) ou un vrai
        # titre de chapitre (niveau 1) passe avant les deux colonnes ; un
        # sous-titre étroit (niveau 2) ou un élément de corps large (ex. un
        # chapô, dont le CENTRE peut tomber du mauvais côté d'un split de
        # colonnes calculé sur le bord gauche du texte normal) sont traités
        # comme dans `_parse_lines`.
        def col_idx(e: dict) -> int:
            if not columns or len(columns) <= 1:
                return 0
            lvl = e.get("level", 0)
            is_full_width = page_width > 0 and e.get("width", 0.0) > page_width * 0.55
            if is_full_width:
                return -1
            if e.get("kind") == "heading" and lvl == 1:
                return -1
            x = e.get("x", 0.0)
            for i, (cx0, cx1) in enumerate(columns):
                if cx0 - 5 <= x <= cx1 + 5:
                    return i
            return 0

        if columns and len(columns) > 1:
            elements.sort(key=lambda e: (col_idx(e), round(e.get("y", 0.0), 1)))
        else:
            elements.sort(key=lambda e: (round(e.get("y", 0.0), 1), e.get("x", 0.0)))
        return self._group_side_by_side(elements, render_sizes, page_width)

    @staticmethod
    def _group_side_by_side(elements: list[dict],
                            render_sizes: dict | None,
                            page_width: float) -> list[dict]:
        """Repère les éléments réellement CÔTE À CÔTE sur la page et les
        regroupe en RANGÉES, pour que la diapositive générée conserve la
        disposition de la page d'origine.

        Sans cela, tout est empilé verticalement : une image placée à droite
        d'un paragraphe se retrouvait au-dessus ou en dessous de lui, ce qui
        casse la lecture voulue par l'auteur du cours (texte explicatif en
        regard du schéma qu'il commente).

        Une rangée n'est formée que si la géométrie l'établit sans ambiguïté :
        le texte doit chevaucher VERTICALEMENT l'image et se trouver
        ENTIÈREMENT d'un même côté de celle-ci. Dès qu'une seule ligne de la
        bande chevauche aussi l'image horizontalement (texte par-dessus ou
        autour de l'image), la mise en côte à côte est abandonnée pour cette
        image et l'empilement vertical habituel est conservé — un rendu
        empilé reste lisible, un rendu faussement côte à côte, non.

        Les pages sans image ne sont jamais modifiées.
        """
        if not render_sizes or page_width <= 0:
            return elements

        def horizontal_span(e: dict) -> tuple[float, float] | None:
            """Bords gauche et droit d'un élément, en points.

            ATTENTION : `x` est le CENTRE de l'élément dans les DEUX cas —
            pour une image (`_image_xy_position`) comme pour une ligne de
            texte (`_parse_lines`, qui retient volontairement le centre et
            non le bord gauche pour fiabiliser le classement en colonne).
            Traiter `x` comme un bord gauche décalait toute l'étendue du
            texte d'une demi-largeur vers la droite et faussait donc les
            décisions de mise en côte à côte.
            """
            image = e.get("image")
            if image:
                size = render_sizes.get(image)
                if not size:
                    return None
                width = float(size[0])
            else:
                width = float(e.get("width", 0.0))
            if width <= 0:
                return None
            center = float(e.get("x", 0.0))
            return center - width / 2.0, center + width / 2.0

        rows: list[list[dict]] = []
        assigned: set[int] = set()
        for visual in elements:
            image = visual.get("image")
            if not image or id(visual) in assigned:
                continue
            size = render_sizes.get(image)
            if not size:
                continue
            v_w, v_h = size
            if v_h <= 0 or v_w <= 0:
                continue
            # `_image_xy_position` renvoie le CENTRE horizontal de l'image.
            v_cx = float(visual.get("x", 0.0))
            v_x0, v_x1 = v_cx - v_w / 2.0, v_cx + v_w / 2.0
            v_top = float(visual.get("y", 0.0))
            v_bottom = v_top + v_h

            partners: list[dict] = []
            abandon = False
            for other in elements:
                if other is visual or id(other) in assigned:
                    continue
                o_y = float(other.get("y", 0.0))
                if not (v_top <= o_y <= v_bottom):
                    continue  # pas dans la bande verticale de l'image
                span = horizontal_span(other)
                if span is None:
                    continue
                o_x0, o_x1 = span
                if o_x1 <= v_x0 or o_x0 >= v_x1:
                    # Partenaire valide : texte OU autre visuel. Deux schémas
                    # placés côte à côte (comparaison « avant / après », très
                    # fréquente dans un cours) doivent eux aussi former une
                    # rangée : les empiler laissait la moitié de la
                    # diapositive vide à chaque fois.
                    partners.append(other)
                else:
                    abandon = True  # élément superposé à l'image : on n'y touche pas
                    break
            if abandon or not partners:
                continue
            members = partners + [visual]
            for member in members:
                assigned.add(id(member))
            rows.append(members)

        if not rows:
            return elements

        # Chaque rangée reçoit un identifiant, et chaque membre sa colonne
        # (0 = le plus à gauche) ainsi que la part de largeur de page qu'il
        # occupe réellement — le rendu peut ainsi respecter les proportions
        # d'origine plutôt que de couper la diapositive en deux moitiés égales.
        row_members: dict[int, list[dict]] = {}
        for row_id, members in enumerate(rows):
            spans = {id(m): horizontal_span(m) for m in members}
            ordered = sorted(members, key=lambda m: spans[id(m)][0])

            # Les colonnes sont déduites du CHEVAUCHEMENT horizontal réel, et
            # non de la nature des éléments : plusieurs lignes de texte
            # superposées forment une seule colonne, tandis que deux schémas
            # disjoints en forment deux. Une règle fondée sur le type
            # (« image » vs « texte ») attribuait la même colonne à deux
            # images voisines, qui se retrouvaient donc empilées.
            groups: list[dict] = []
            for member in ordered:
                m_x0, m_x1 = spans[id(member)]
                if groups and m_x0 < groups[-1]["x1"]:
                    groups[-1]["members"].append(member)
                    groups[-1]["x0"] = min(groups[-1]["x0"], m_x0)
                    groups[-1]["x1"] = max(groups[-1]["x1"], m_x1)
                else:
                    groups.append({"members": [member], "x0": m_x0, "x1": m_x1})

            for col_index, group in enumerate(groups):
                col_width = (group["x1"] - group["x0"]) / page_width
                for member in group["members"]:
                    member["layout_row"] = row_id
                    member["layout_col"] = col_index
                    member["layout_width"] = round(min(1.0, max(0.05, col_width)), 4)
            row_members[row_id] = ordered

        # Les membres d'une rangée doivent être CONTIGUS dans le flux pour
        # pouvoir être rendus ensemble : chaque rangée est replacée en bloc à
        # la position de son membre le plus précoce, l'ordre général étant par
        # ailleurs inchangé.
        result: list[dict] = []
        emitted: set[int] = set()
        for element in elements:
            row_id = element.get("layout_row")
            if row_id is None:
                result.append(element)
                continue
            if row_id in emitted:
                continue
            emitted.add(row_id)
            result.extend(row_members[row_id])
        return result
