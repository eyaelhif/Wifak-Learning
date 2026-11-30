from collections import Counter




class LineAnalysisMixin:
    def _parse_lines(self, page, body_size: float, math_regions: list,
                     box_regions: list | None = None,
                     columns: list[tuple[float, float]] | None = None,
                     bold_reliable: bool = True,
                     heading_levels: dict[int, int] | None = None,
                     global_body_size: float = 0.0) -> list[dict]:
        """Retourne les lignes de la page avec niveau (0 corps, 1 titre, 2 sous-titre),
        position (bbox) et marqueur formule, DANS L'ORDRE DE LECTURE réel (colonne
        par colonne si `columns` indique une mise en page multi-colonnes, sinon
        haut -> bas). Une seule analyse sert au texte ET au placement inline des
        images. Les lignes situées dans un encadré/tableau/figure déjà recadré en
        image sont ignorées (elles sont déjà dans cette image). Le niveau de
        titre repose PRINCIPALEMENT sur la taille de police ; `bold_reliable`
        sert de repli restreint pour les sous-titres à taille normale mais
        entièrement gras (voir `_line_tier`).
        """
        box_regions = box_regions or []
        try:
            data = page.get_text("dict")
        except Exception:
            return []

        import re as _re

        page_height = getattr(getattr(page, "rect", None), "height", 0.0) or 0.0
        raw: list[tuple[str, float, bool, object, str | None, bool, list, bool, bool]] = []
        # Index du bloc PyMuPDF d'origine de chaque entrée de `raw`, tenu en
        # parallèle (et non dans le tuple, pour ne pas en changer la forme là
        # où il est déstructuré). Un bloc correspond en pratique à une zone de
        # texte : c'est le garde-fou qui autorise à recoller les mots d'une
        # même ligne justifiée sans risquer de recoller deux colonnes
        # voisines, qui appartiennent toujours à des blocs distincts.
        # Voir `_merge_justified_word_fragments`.
        raw_block_ids: list[int] = []
        local_sizes: list[int] = []
        # Certains exports (PowerPoint notamment, et certains modèles Beamer)
        # placent le GLYPHE DE PUCE seul sur sa propre ligne, séparé du texte
        # qui le suit (indentation gérée par un objet distinct). Sans ce
        # repérage, la puce seule produisait une ligne "puce vide" et le texte
        # qui suit arrivait orphelin, sans aucun marqueur de liste. On mémorise
        # désormais le GLYPHE RÉEL (pas juste un booléen) pour pouvoir le
        # reproduire tel quel sur la ligne de texte qui suit.
        pending_marker: str | None = None
        for block_index, block in enumerate(data.get("blocks", [])):
            for line in block.get("lines", []):
                spans = line.get("spans", [])
                tokens = [
                    (s.get("text", ""), bool((s.get("flags", 0) & 16) or "bold" in (s.get("font", "").lower())))
                    for s in spans if s.get("text")
                ]
                tokens = self._trim_token_edges(tokens)
                if not tokens:
                    continue
                bbox = line.get("bbox")
                # Ligne située dans un encadré coloré/tableau déjà recadré en
                # image -> on la saute, SAUF si elle a la taille d'un vrai
                # TITRE (>= 1,45x le corps, seuil du palier 1 de `_line_tier`).
                # Cause réelle observée (`DevOps 3 - Livraison continue_
                # Docker.pdf`, pages 5 à 8) : un bandeau/rectangle coloré
                # derrière un titre de section ("La virtualisation", "La
                # Virtualisation lourde", 72pt rouge) est géométriquement une
                # "boîte colorée" au sens de `_detect_box_regions` (couleur de
                # fond + dimensions plausibles) -> le TITRE tombait dans
                # `box_regions` et disparaissait ENTIÈREMENT du flux, sans
                # même être garanti d'apparaître dans l'image recadrée (le
                # recadrage peut lui-même être rejeté comme "quasi uniforme"
                # par `_is_near_flat_crop`, auquel cas le titre n'existe plus
                # NULLE PART en sortie). Conséquence : plusieurs sections
                # entières se retrouvaient fondues dans le sous-chapitre
                # précédent, sans plus aucune limite entre elles. Un TITRE ne
                # doit jamais être avalé silencieusement par un encadré/
                # diagramme qu'il surplombe -- contrairement au contenu d'un
                # vrai encadré-callout (corps de texte normal), pour lequel
                # cette exclusion reste indispensable (voir docstring de
                # `_detect_box_regions`).
                dominant_size_probe = self._dominant_span_size(spans)
                is_title_sized = body_size > 0 and dominant_size_probe >= body_size * 1.45
                if (
                    box_regions and bbox is not None and not is_title_sized
                    and self._bbox_in_regions(bbox, box_regions)
                ):
                    continue

                plain_probe_margin = "".join(t for t, _ in tokens)
                # Élément de MARGE de page (numéro de page, nom de revue,
                # "running header" répétant le nom court de l'article…) :
                # jamais du vrai contenu, retiré du flux avant même toute
                # analyse de taille/gras (voir `_is_page_margin_line`). La
                # taille dominante (déjà calculée juste au-dessus pour le test
                # d'encadré) est transmise : sans elle, un TITRE de diapositive
                # placé tout en haut du gabarit était retiré comme un simple
                # numéro de page (voir le garde-fou de taille de la méthode).
                # Le garde-fou de taille de `_is_page_margin_line` (une ligne
                # plus grande que le corps n'est jamais du mobilier de page)
                # doit se comparer au corps GLOBAL du document, pas au corps
                # recalé de CETTE page : sur une slide de transition dominée
                # par un très grand titre (ex. p.30 « Jobs/builds distribués ! »
                # à 60pt), le corps de page est gonflé à 60, si bien qu'un vrai
                # titre plus petit placé en haut (« La suite » à 44pt) passait
                # sous le seuil 1,15x et se faisait jeter comme un numéro de page.
                if self._is_page_margin_line(
                    bbox, page_height, plain_probe_margin,
                    dominant_size_probe, global_body_size or body_size,
                ):
                    continue

                plain_probe = "".join(t for t, _ in tokens)
                # Ligne composée UNIQUEMENT d'un symbole de puce (rien d'autre) :
                # ne pas la garder telle quelle (elle produirait un point vide),
                # mais mémoriser le GLYPHE pour le rattacher à la PROCHAINE ligne
                # de texte réel (reproduit tel quel, pas remplacé par un tiret
                # générique).
                if len(plain_probe) <= 2 and all(self._is_bullet_glyph(ch) for ch in plain_probe):
                    pending_marker = plain_probe[0] if plain_probe else None
                    continue

                # Taille de police DOMINANTE de la ligne : celle du span contenant
                # le PLUS de caractères, pas le simple maximum. De nombreux cours
                # (notamment LaTeX/Beamer) dessinent leur puce (❖ ◦ ▪ ♦ …) dans un
                # span à part, parfois dans une taille plus grande que le corps du
                # texte -> un simple max() ferait alors classer TOUTE la ligne
                # (souvent une puce de contenu normal) comme titre/sous-titre à
                # tort, à cause du seul symbole d'un caractère.
                max_size = self._dominant_span_size(spans)
                bold = any(
                    (span.get("flags", 0) & 16) or "bold" in (span.get("font", "").lower())
                    for span in spans
                )
                # Ligne ENTIÈREMENT grasse (tous les spans, pas un seul mot) :
                # signal distinct de `bold` (qui est vrai dès qu'UN SEUL mot
                # est en gras, utilisé pour l'emphase inline). Sert de repère
                # de sous-titre de repli pour les articles/PDF à 2 colonnes où
                # les intitulés de section ("2.1 Related Work") ont la MÊME
                # taille de police que le corps mais sont mis en gras (voir
                # `_line_tier` plus bas) — sans jamais confondre avec une
                # phrase de prose normale contenant juste un mot en gras.
                real_spans = [s for s in spans if (s.get("text") or "").strip()]
                all_bold = bool(real_spans) and all(
                    (s.get("flags", 0) & 16) or "bold" in (s.get("font", "").lower())
                    for s in real_spans
                )
                # Ligne ENTIÈREMENT en italique (bit 2 du flag PyMuPDF) : sert
                # au garde-fou "chapô" de `_line_tier` (un paragraphe d'accroche
                # en italique pur, de taille intermédiaire, n'est pas un
                # sous-titre — voir sa docstring).
                all_italic = bool(real_spans) and all(
                    bool(s.get("flags", 0) & 2) or "italic" in (s.get("font", "").lower())
                    or "oblique" in (s.get("font", "").lower())
                    for s in real_spans
                )

                # Marqueur de liste : on capture désormais le GLYPHE RÉEL utilisé
                # dans le PDF (■ ▪ • – — ● …) au lieu de tout normaliser en un
                # simple tiret -> l'affichage peut reproduire fidèlement la puce
                # telle qu'elle apparaît, à chaque niveau d'imbrication.
                marker: str | None = None
                is_list = False
                first_text, first_bold = tokens[0]
                # Une vraie puce est un signe de puce usuel, ou un signe suivi
                # d'une espace ; « @GET », « // commentaire », « #include »
                # commencent un mot ou du code, ce ne sont pas des puces.
                lead = first_text[0] if first_text else ""
                usual_bullet = lead in "•▪■●◦‣⁃–—-*❖➢✓►▸○□◆♦➤"
                spaced = len(first_text) == 1 or first_text[1:2].isspace()
                if (first_text and self._is_bullet_glyph(lead) and lead not in "@#$€£%&/\\<>=~^_|"
                        and (usual_bullet or spaced)):
                    marker = first_text[0]
                    rest = first_text[1:].lstrip()
                    if rest:
                        tokens[0] = (rest, first_bold)
                    else:
                        tokens.pop(0)
                        while tokens and not tokens[0][0].strip():
                            tokens.pop(0)
                        if tokens:
                            t0, b0 = tokens[0]
                            tokens[0] = (t0.lstrip(), b0)
                    is_list = True
                    pending_marker = None
                elif pending_marker is not None:
                    # Glyphe vu seul sur la ligne précédente, rattaché ici à son
                    # texte réel -> reproduit tel quel (pas de tiret générique).
                    marker = pending_marker
                    is_list = True
                    pending_marker = None
                else:
                    # Numérotation explicite ("1) Texte", "2. Texte") : élément de
                    # liste à part entière, mais le numéro reste DANS le texte
                    # (jamais retiré ni déplacé vers `marker`).
                    if type(self)._NUMBERED_RE is None:
                        type(self)._NUMBERED_RE = _re.compile(r"^\d+[.)]\s+")
                    if type(self)._NUMBERED_RE.match(plain_probe):
                        is_list = True
                    pending_marker = None

                if not tokens:
                    continue
                text, bold_ranges = self._tokens_plain_and_bold_ranges(tokens)
                if not text:
                    continue
                raw.append((text, max_size, bold, bbox, marker, is_list, bold_ranges, all_bold, all_italic))
                raw_block_ids.append(block_index)
                local_sizes.append(round(max_size))

        if not raw:
            return []

        # Recomposition des lignes JUSTIFIÉES éclatées mot par mot. À faire
        # ICI, avant tout tri : `raw_block_ids` est indexé sur `raw` et le tri
        # par colonne qui suit désynchroniserait les deux listes.
        raw = self._merge_justified_word_fragments(raw, raw_block_ids)

        body = body_size or float(Counter(local_sizes).most_common(1)[0][0] or 1)
        if body <= 0:
            body = 1.0

        # Tri par colonne AVANT toute fusion/classification (titres multi-
        # lignes ET continuation de paragraphe, plus bas) : sur une page à
        # VRAIES colonnes, l'ordre BRUT renvoyé par PyMuPDF peut entrelacer
        # les deux colonnes ligne par ligne (deux blocs de texte à la même
        # hauteur, ex. notice bilingue EN/FR) -> sans ce tri précoce, la
        # fusion de lignes consécutives comparait à tort une ligne de la
        # colonne 1 à une ligne de la colonne 2, cassant la fusion des
        # paragraphes de CHAQUE colonne (chaque ligne visuelle restait un
        # fragment isolé au lieu d'être recombinée). Un texte en gras avec des
        # lignes courtes voyait alors CHAQUE fragment isolé promu à tort en
        # sous-titre (repli gras de `_line_tier`, voir correctif n° 28),
        # produisant une cascade de diapositives ne contenant qu'un titre et
        # aucun corps (bug observé sur la notice EU bilingue). Le tri final
        # par colonne (plus bas, une fois le niveau de titre connu) reste
        # nécessaire pour placer les VRAIS titres avant les deux colonnes,
        # mais ce tri précoce est indispensable pour que les fusions voient
        # des lignes réellement adjacentes dans leur propre colonne.
        if columns and len(columns) > 1:
            page_w = page.rect.width

            def _raw_col_key(entry):
                _text, _size, _bold, bbox, *_rest = entry
                if bbox is None:
                    return (0, 0.0)
                x0, y0, x1, _y1 = bbox[0], bbox[1], bbox[2], bbox[3]
                if (x1 - x0) > page_w * 0.55:
                    return (-1, y0)  # ligne pleine largeur (probable titre) -> avant les colonnes
                xc = (x0 + x1) / 2.0
                for i, (cx0, cx1) in enumerate(columns):
                    if cx0 - 5 <= xc <= cx1 + 5:
                        return (i, y0)
                return (0, y0)

            raw.sort(key=_raw_col_key)

        # Fusion GÉOMÉTRIQUE des lignes de continuation (écart vertical normal
        # + indentation non décroissante + ligne précédente qui ne se termine
        # PAS par une ponctuation de fin de phrase), AVANT toute décision de
        # niveau de titre. Indispensable pour que le repli "sous-titre en gras
        # à taille normale" de `_line_tier` (correctif n° 28) ne se déclenche
        # jamais sur un simple FRAGMENT de paragraphe coupé par le word-wrap :
        # une ligne de paragraphe isolée ("and permanent, of Amazon and its
        # affiliated") a EXACTEMENT la même forme qu'un intitulé court (peu de
        # mots, pas de ponctuation finale) tant qu'elle n'est pas recombinée
        # avec le reste de sa phrase. Fusionner d'abord PUREMENT sur la
        # géométrie (indépendamment de la taille/graisse) reconstitue chaque
        # paragraphe/point de liste en une seule entrée AVANT que le texte ne
        # soit évalué : une fois complet, un vrai paragraphe dépasse
        # naturellement la forme d'un intitulé (trop long / trop de mots) et
        # n'est plus jamais promu à tort. Repose sur la MÊME heuristique,
        # volontairement prudente, que la fusion de continuation appliquée
        # plus bas après le tri par colonne (`_ends_mid_sentence` + écart +
        # indentation) — celle-ci reste en place comme filet de sécurité pour
        # les fragments résiduels (ex. lignes traversant une région exclue).
        geo_merged: list[tuple[str, float, bool, object, str | None, bool, list, bool, bool]] = []
        for text, size, bold, bbox, marker, is_list, bold_ranges, all_bold, all_italic in raw:
            prev = geo_merged[-1] if geo_merged else None
            merge = False
            merge_no_space = False
            if prev is not None and not is_list and marker is None and bbox is not None:
                p_text, p_size, p_bold, p_bbox, p_marker, p_is_list, p_bold_ranges, p_all_bold, p_all_italic = prev
                # Cas particulier LETTRINE : une lettre SEULE en très grande
                # taille (ex. "B") suivie d'un texte qui commence par une
                # MINUSCULE ("âties sur les cendres...") ne forme PAS deux
                # lignes distinctes mais UN SEUL mot coupé en deux par
                # PyMuPDF ("B" + "âties" -> "Bâties"). Sans fusion, le
                # garde-fou lettrine de `_line_tier` empêche bien la fausse
                # promotion en titre (correctif n° 33) mais laisse "B" et la
                # suite comme deux paragraphes séparés dans le contenu, joints
                # par un retour à la ligne au lieu de reconstituer le mot
                # (bug observé : contenu commençant par "B\nâties sur les
                # cendres..." au lieu de "Bâties sur les cendres..."). Fusion
                # SANS espace (ce n'est pas un mot + un mot, mais une lettre +
                # le reste du MÊME mot), en conservant la taille et le gras du
                # texte qui suit (normal), pas ceux de la lettrine — sinon le
                # garde-fou de cohérence de taille plus bas continuerait de
                # bloquer, et le paragraphe reconstitué hériterait à tort de
                # la taille démesurée de la lettrine.
                p_stripped = p_text.strip()
                is_dropcap_prev = (
                    len(p_stripped) == 1 and p_stripped.isalpha()
                    and p_size >= body * 1.45
                )
                continues_word = bool(text[:1]) and text[:1].islower()
                if is_dropcap_prev and continues_word:
                    merge = True
                    merge_no_space = True
                # Les deux lignes doivent partager le MÊME statut de gras
                # complet : sans ce garde-fou, un intitulé de section
                # entièrement gras ("Les conséquences de la fragmentation"),
                # qui ne se termine jamais par une ponctuation de fin de
                # phrase, se faisait absorber comme simple continuation par
                # le PARAGRAPHE de corps (non gras) qui le suit -> l'intitulé
                # perdait toute chance d'être détecté comme sous-titre par le
                # repli gras de `_line_tier` (régression du correctif n° 30).
                # Les deux tailles de police doivent rester du même ORDRE DE
                # GRANDEUR (pas plus de 1,8× l'une de l'autre) : sans ce
                # garde-fou, une ligne de taille NORMALE (ex. la signature des
                # auteurs) pouvait fusionner avec une LETTRINE géante voisine
                # (l'initiale du premier paragraphe agrandie sur plusieurs
                # lignes, très courante en mise en page magazine/édito) dès
                # lors que l'écart vertical entre les deux restait petit —
                # la lettrine "prêtait" alors sa propre taille démesurée à
                # l'entrée fusionnée, qui devenait ensuite à tort un titre de
                # chapitre à elle seule (bug observé : la signature des
                # auteurs absorbée par la lettrine ressortait comme un
                # "chapitre" séparé, cassant l'attribution des sections
                # suivantes). Une vraie ligne de continuation (paragraphe ou
                # titre qui wrap) garde toujours une taille quasi identique
                # d'une ligne à l'autre.
                size_ratio_ok = max(size, p_size) <= min(size, p_size) * 1.8 + 0.01
                if self._titles_v2():
                    # Une vraie ligne de continuation garde quasiment la même
                    # taille : sans ce garde-fou, le « } » (10,6 pt) qui ferme
                    # un exemple de code se collait au titre suivant (18 pt) :
                    # « } @Consumes ».
                    size_ratio_ok = max(size, p_size) <= min(size, p_size) * 1.3 + 0.01
                # Un intitulé (italique seul, ou nettement plus grand) suivi de
                # son paragraphe n'est pas une ligne qui continue : on ne colle
                # pas « Auditor Focus Under Sarbanes-Oxley » (italique, 11 pt)
                # au paragraphe (10 pt) qui commence juste dessous.
                heading_then_body = self._titles_v2() and not p_is_list and self._looks_like_heading_text(p_text) and (
                    (p_all_italic and not all_italic) or p_size >= size * 1.08)
                if not merge and not heading_then_body and (
                    p_bbox is not None and p_all_bold == all_bold and size_ratio_ok
                    and (p_is_list or self._ends_mid_sentence(p_text))
                ):
                    gap = bbox[1] - p_bbox[3]
                    line_h = max(size, p_size, 8.0)
                    # Une VRAIE ligne de continuation reprend au même bord
                    # gauche que la précédente (au retrait de première ligne
                    # ou au retrait pendant d'une puce près). Il fallait donc
                    # borner l'écart des DEUX côtés : ne contrôler que la
                    # décroissance autorisait la fusion de deux libellés
                    # situés aux extrémités OPPOSÉES de la diapositive.
                    #
                    # Cas réel mesuré (`Résultat du build - Job Jenkins`,
                    # diapositive annotée de flèches) : le libellé « Lancer un
                    # build », collé au bord gauche, et « Job réussi », placé
                    # à l'extrême droite au bout de sa flèche, se suivent dans
                    # l'ordre de lecture avec un écart vertical normal ; le
                    # premier ne se terminant par aucune ponctuation, ils
                    # étaient recollés en une seule phrase absurde — « Lancer
                    # un build Job réussi » — et l'annotation de droite
                    # disparaissait du cours.
                    indent_shift = bbox[0] - p_bbox[0]
                    indent_ok = -8.0 <= indent_shift <= max(3.0 * line_h, 24.0)
                    # Tolérance au chevauchement vertical PROPORTIONNELLE à la
                    # taille de police (pas un seuil fixe) : un gros titre
                    # d'affiche (magazine/couverture) a souvent un interligne
                    # SERRÉ voire négatif de plusieurs points entre ses lignes
                    # (chevauchement des bbox dû aux ascendantes/descendantes
                    # d'une police à 30-40pt) -- bien plus qu'un simple corps
                    # de texte à 10-11pt. Un seuil fixe de -2pt, suffisant pour
                    # du texte normal, cassait la fusion d'un titre d'affiche
                    # multi-lignes en plein milieu (bug observé : "LE COMMERCE
                    # MONDIAL" / "PEUT ENCORE ÊTRE UN" / "FACTEUR DE
                    # PROSPÉRITÉ" restaient 3 fragments jamais recombinés).
                    min_gap = -max(2.0, line_h * 0.3)
                    if indent_ok and min_gap <= gap <= line_h * 0.65:
                        merge = True
            if merge and merge_no_space:
                # Fusion LETTRINE : pas d'espace inséré (c'est la MÊME
                # phrase, la MÊME cuvette de tokens), la lettrine est
                # gardée comme premier caractère du mot reconstitué, mais
                # la taille/gras/all_bold retenus sont ceux du texte qui
                # SUIT (normal), jamais ceux -- démesurés -- de la lettrine,
                # pour que l'entrée fusionnée soit bien traitée comme du
                # corps de texte par `_line_tier` en aval.
                p_text, p_size, p_bold, p_bbox, p_marker, p_is_list, p_bold_ranges, p_all_bold, p_all_italic = geo_merged[-1]
                base = p_text.rstrip()
                addition = text.lstrip()
                shift = len(base)
                shifted = [(a + shift, b + shift) for a, b in bold_ranges]
                new_bbox = (
                    min(p_bbox[0], bbox[0]), min(p_bbox[1], bbox[1]),
                    max(p_bbox[2], bbox[2]), max(p_bbox[3], bbox[3]),
                )
                geo_merged[-1] = (
                    base + addition, size, bold,
                    new_bbox, marker, is_list, list(p_bold_ranges) + shifted,
                    all_bold, all_italic,
                )
                continue
            if merge:
                p_text, p_size, p_bold, p_bbox, p_marker, p_is_list, p_bold_ranges, p_all_bold, p_all_italic = geo_merged[-1]
                base = p_text.rstrip()
                addition = text.lstrip()
                shift = len(base) + 1
                shifted = [(a + shift, b + shift) for a, b in bold_ranges]
                new_bbox = (
                    min(p_bbox[0], bbox[0]), min(p_bbox[1], bbox[1]),
                    max(p_bbox[2], bbox[2]), max(p_bbox[3], bbox[3]),
                )
                geo_merged[-1] = (
                    (base + " " + addition).strip(), max(size, p_size), p_bold or bold,
                    new_bbox, p_marker, p_is_list, list(p_bold_ranges) + shifted,
                    p_all_bold or all_bold, p_all_italic and all_italic,
                )
                continue
            geo_merged.append((text, size, bold, bbox, marker, is_list, bold_ranges, all_bold, all_italic))
        raw = geo_merged

        # Fusion des TITRES qui s'étalent sur plusieurs lignes (ex. une page de
        # garde avec un long titre de cours qui retourne à la ligne) : PyMuPDF
        # renvoie chaque ligne du titre séparément, et chacune est assez grande
        # pour être détectée comme titre À ELLE SEULE. Sans fusion, CHAQUE
        # fragment créait sa PROPRE slide/chapitre avec un titre tronqué et un
        # contenu vide — le bug observé sur la première page de tous les cours.
        # Un vrai document ne place quasiment jamais deux titres RÉELLEMENT
        # différents juste l'un au-dessus de l'autre sans aucun texte de corps
        # entre eux -> deux lignes consécutives, de taille comparable (même
        # palier titre/sous-titre) et verticalement proches (interligne normal,
        # pas un vrai saut de section), sont fusionnées en un seul titre complet.
        merged_raw: list[tuple[str, float, bool, object, str | None, bool, list, bool, bool]] = []
        for text, size, bold, bbox, marker, is_list, bold_ranges, all_bold, all_italic in raw:
            # Une ligne précédée d'un VRAI glyphe de puce (■ ▪ • – — ● …) n'est
            # jamais un titre, même dans une police plus grande que le corps
            # (fréquent : le premier niveau d'une liste est volontairement mis
            # en évidence par une taille plus grande QUE les sous-puces, sans
            # pour autant être un titre de section). Exclue donc de la fusion
            # de titres multi-lignes -> ne peut plus faire "avaler" le début
            # d'une sous-puce voisine dans un faux titre fusionné. La
            # numérotation ("1. Introduction") reste éligible : certains
            # documents l'utilisent réellement comme un vrai titre de section.
            # `_line_tier` couvre aussi le repli "sous-titre en gras à taille
            # normale" (articles/PDF 2 colonnes), pour que ce type de titre
            # wrappé sur 2 lignes fusionne correctement comme les autres.
            tier = self._line_tier(size, body, marker, all_bold, bold_reliable, text, all_italic)
            is_big = tier >= 1
            if merged_raw and is_big:
                p_text, p_size, p_bold, p_bbox, p_marker, p_is_list, p_bold_ranges, p_all_bold, p_all_italic = merged_raw[-1]
                p_tier = self._line_tier(p_size, body, p_marker, p_all_bold, bold_reliable, p_text, p_all_italic)
                same_tier = p_tier >= 1 and tier == p_tier
                # Titre droit suivi d'un sous-titre en ITALIQUE (« L'annotation
                # @PATH » / « URL Décomposée ») : deux titres, pas un titre
                # sur deux lignes. Mais une ligne qui commence par une
                # minuscule continue le titre (« Attention slices » en
                # italique / « for explainability »).
                if (same_tier and self._titles_v2() and p_all_italic != all_italic
                        and not text.lstrip()[:1].islower()):
                    same_tier = False
                # Même garde-fou que la fusion géométrique : deux lignes du
                # même palier de titre peuvent en théorie avoir des tailles
                # très différentes (ex. 15pt et 50pt dépassent toutes deux le
                # seuil ×1,45 du corps) sans être pour autant deux lignes
                # d'un même titre qui wrap -> on exige qu'elles restent du
                # même ordre de grandeur.
                size_ratio_ok = max(size, p_size) <= min(size, p_size) * 1.8 + 0.01
                gap_ok = False
                if same_tier and size_ratio_ok and bbox is not None and p_bbox is not None:
                    gap = bbox[1] - p_bbox[3]  # y0 courant - y1 précédent
                    line_h = max(size, p_size, 8.0)
                    # Tolérance au chevauchement PROPORTIONNELLE à la taille de
                    # police, pas un seuil fixe : un gros titre d'affiche
                    # (magazine/couverture) a souvent un interligne serré,
                    # voire négatif de plusieurs points, entre ses lignes
                    # (chevauchement des bbox dû aux ascendantes/descendantes
                    # d'une police à 30-40pt) -- un seuil fixe de -2pt,
                    # suffisant pour du texte normal (10-11pt), cassait la
                    # fusion d'un titre multi-lignes en plein milieu (bug
                    # observé : un titre de magazine en 3 lignes restait 3
                    # fragments jamais recombinés, chacun devenant à tort son
                    # propre "chapitre" vide).
                    gap_ok = -max(2.0, line_h * 0.3) <= gap <= line_h * 0.8
                    # Second filet, basé sur le PAS de ligne (haut-à-haut) plutôt
                    # que sur le chevauchement bas-vers-haut : certains titres
                    # (gabarits PowerPoint à interligne "simple" mais police à
                    # ascendantes/descendantes très généreuses, ex. Cairo-Light
                    # 42pt) ont un chevauchement de bbox qui dépasse le seuil
                    # ci-dessus (jusqu'à ~45 % de la taille de police) alors
                    # qu'il s'agit bel et bien de deux lignes consécutives du
                    # même titre wrappé (cas réel observé : "Chapitre 3 :" /
                    # "La livraison continue - Docker", même taille 42, même
                    # police, chevauchement de bbox ≈ -18,9pt -> rejeté par le
                    # seuil ci-dessus alors qu'un titre valide -> restait scindé
                    # en un "chapitre" tronqué + un sous-chapitre vide nommé
                    # "Chapitre 3 :"). Le pas de ligne (top courant - top
                    # précédent) est une mesure plus stable de l'interligne
                    # réel, indépendante des variations de bbox verticale
                    # d'une police à l'autre.
                    pitch = bbox[1] - p_bbox[1]
                    pitch_ok = 0.0 < pitch <= line_h * 1.6
                    gap_ok = gap_ok or pitch_ok
                if same_tier and gap_ok:
                    new_text = (p_text.rstrip() + " " + text.lstrip()).strip()
                    # Bbox de l'entrée fusionnée = UNION des deux bbox (pas
                    # seulement celle de la 1re ligne) : sans ça, l'écart
                    # vertical calculé pour une 3e ligne candidate se basait
                    # sur le bas de la TOUTE PREMIÈRE ligne du titre, pas sur
                    # le bas réel du bloc déjà fusionné -> l'écart calculé
                    # grossissait à chaque ligne supplémentaire jusqu'à
                    # dépasser le seuil, coupant la fusion en plein milieu
                    # d'un titre de plus de 2 lignes (chaque ligne restante
                    # retombait alors seule, assez courte pour être promue à
                    # tort en sous-titre par le repli gras — cause du bug des
                    # diapositives-titre vides en cascade sur la notice EU
                    # bilingue).
                    new_bbox = (
                        min(p_bbox[0], bbox[0]), min(p_bbox[1], bbox[1]),
                        max(p_bbox[2], bbox[2]), max(p_bbox[3], bbox[3]),
                    ) if p_bbox is not None and bbox is not None else (bbox or p_bbox)
                    # Un titre fusionné n'est plus un élément de liste : les
                    # marqueurs/intervalles de gras ne sont pertinents que pour
                    # le corps de texte, pas pour reconstituer un titre complet.
                    # `all_bold` est conservé (OU logique) : nécessaire pour que
                    # le repli "sous-titre en gras" reste valide après fusion.
                    merged_raw[-1] = (
                        new_text, max(size, p_size), p_bold or bold, new_bbox, None, False, [],
                        p_all_bold or all_bold, p_all_italic and all_italic,
                    )
                    continue
            merged_raw.append((text, size, bold, bbox, marker, is_list, bold_ranges, all_bold, all_italic))
        raw = merged_raw

        # Niveau de titre : voir `_line_tier` (taille de police en signal
        # principal ; gras COMPLET de la ligne + forme d'intitulé court en
        # repli, seulement sur les pages où le taux de gras reste raisonnable
        # -- corrige les articles/PDF à 2 colonnes dont les intitulés de
        # section ont la même taille que le corps, tout en évitant l'ancien
        # bug LaTeX/Beamer où le gras seul promouvait à tort du contenu
        # normal en sous-titre).
        result: list[dict] = []
        for text, size, bold, bbox, marker, is_list, bold_ranges, all_bold, all_italic in raw:
            y = bbox[1] if bbox else 0.0
            y1 = bbox[3] if bbox else y
            # Centre horizontal de la ligne (pas le bord gauche) : une légende
            # courte CENTRÉE au-dessus/en dessous d'un graphique (ex. "words in
            # the test set") ne démarre pas au même bord gauche que le reste du
            # paragraphe de sa colonne -> avec le bord gauche, elle pouvait
            # basculer à tort dans la colonne voisine. Le centre est un
            # indicateur beaucoup plus fiable de "à quelle colonne appartient
            # cet élément".
            x = (bbox[0] + bbox[2]) / 2.0 if bbox else 0.0
            # Bord gauche BRUT (pas le centre) : sert uniquement à mesurer
            # l'indentation réelle, pour reconstituer le niveau d'imbrication
            # des listes à puces (voir plus bas).
            indent = bbox[0] if bbox else 0.0
            # Largeur RÉELLE de la ligne (bbox[2]-bbox[0]) : sert au tri final
            # par colonne plus bas, pour distinguer un titre PLEINE LARGEUR
            # (toujours placé avant les deux colonnes) d'un sous-titre étroit,
            # confiné à UNE SEULE colonne (voir commentaire du tri final).
            width = (bbox[2] - bbox[0]) if bbox else 0.0
            if math_regions and bbox is not None and self._bbox_in_regions(bbox, math_regions):
                result.append({"kind": "math", "text": "[Formule]", "level": 0, "y": y, "x": x,
                               "indent": indent, "width": width, "bold": False, "marker": None,
                               "is_list": False, "bold_ranges": [], "size": size, "y1": y1})
                continue
            level = self._line_tier(size, body, marker, all_bold, bold_reliable, text, all_italic)
            # COHÉRENCE À L'ÉCHELLE DU DOCUMENT (voir `_global_heading_levels`) :
            # une fois qu'une ligne est reconnue comme titre, son NIVEAU ne
            # dépend plus du corps de texte de SA page mais du classement des
            # tailles de titre de TOUT le document. Sans cela, une même taille
            # de police (donc un même style visuel de titre) pouvait devenir
            # chapitre sur une page et sous-chapitre sur une autre, selon la
            # taille de corps locale — d'où une hiérarchie incohérente et des
            # sous-titres rattachés au mauvais titre. Les garde-fous de
            # `_line_tier` (puce, lettrine, signature, chapô italique…) restent
            # entièrement prioritaires : on ne REQUALIFIE ici que des lignes
            # DÉJÀ reconnues comme titres, jamais du corps de texte.
            if level >= 1 and heading_levels:
                level = heading_levels.get(round(size), level)
            # Un sous-titre ne commence pas par une minuscule : c'est la suite
            # d'une phrase coupée (« and sentiment analysis », « framework »).
            if level == 2 and text[:1].islower():
                level = 0
            result.append({"kind": "heading" if level else "text",
                           "text": text, "level": level, "y": y, "x": x,
                           "indent": indent, "width": width, "bold": bool(bold),
                           # Marqueur/gras inline/is_list n'ont de sens que pour
                           # le corps de texte (une ligne devenue titre/sous-titre
                           # n'est jamais un élément de liste).
                           "marker": marker if level == 0 else None,
                           "is_list": bool(is_list) if level == 0 else False,
                           "bold_ranges": bold_ranges if level == 0 else [],
                           "size": size, "y1": y1})

        # Filet de sécurité anti-explosion : une vraie slide ne contient
        # quasiment jamais plus de 2-3 titres/sous-titres. Si beaucoup plus de
        # lignes sont promues (signe d'une taille de "corps" mal calibrée pour
        # cette page, ex. dominée par des notes de bas de page ailleurs dans le
        # document), on ne garde QUE la ligne à la plus grande taille de police
        # comme titre, et on redescend tout le reste en corps de texte — plutôt
        # que de renvoyer une slide explosée en dizaines de faux sous-titres
        # vides (le bug observé à plusieurs reprises).
        heading_idxs = [i for i, ln in enumerate(result) if ln.get("level", 0) >= 1]
        limit = max(4, int(len(result) * 0.3))
        if len(result) >= 6 and len(heading_idxs) > limit:
            # Titres suivis chacun de leur texte (règlement, notice bilingue) :
            # c'est une vraie structure, pas une page explosée.
            stacked = sum(1 for i in heading_idxs if i + 1 in heading_idxs)
            if stacked < 0.5 * len(heading_idxs):
                heading_idxs = []
        if len(result) >= 6 and len(heading_idxs) > limit:
            # D'abord retirer les titres « en gras seulement » (même taille que
            # le texte) : s'il reste un nombre raisonnable de titres repérés par
            # la TAILLE, ce sont eux les vrais intertitres (« Les commandes SQL »).
            sized = [i for i in heading_idxs if result[i].get("size", 0.0) >= body * 1.15]
            if 0 < len(sized) <= limit:
                for i in heading_idxs:
                    if i not in sized:
                        result[i]["level"] = 0
                        result[i]["kind"] = "text"
                heading_idxs = []
        if len(result) >= 6 and len(heading_idxs) > limit:
            best_i = max(heading_idxs, key=lambda i: raw[i][1])
            for i in heading_idxs:
                if i == best_i:
                    # Le titre conservé prend son niveau du CLASSEMENT GLOBAL
                    # des tailles (voir `_global_heading_levels`), pas un 1
                    # forcé : sinon une même taille de titre (ex. 44pt)
                    # ressortait chapitre sur une slide « agenda » explosée
                    # (« Plan du cours ») et sous-chapitre partout ailleurs,
                    # produisant une hiérarchie incohérente (44pt -> [1,2]).
                    lvl = 1
                    if heading_levels:
                        lvl = heading_levels.get(round(result[i].get("size", 0.0)), 1)
                    result[i]["level"] = lvl
                    result[i]["kind"] = "heading"
                else:
                    result[i]["level"] = 0
                    result[i]["kind"] = "text"

        if getattr(page, "number", None) == 0 and result and not any(
            ln.get("level", 0) == 1 for ln in result
        ):
            texts = [ln for ln in result if ln.get("kind") != "math" and (ln.get("text") or "").strip()]
            if texts:
                top = max(ln.get("size", 0.0) for ln in texts)
                biggest = [ln for ln in texts if ln.get("size", 0.0) >= top - 0.5]
                others = sorted(ln.get("size", 0.0) for ln in texts if ln.get("size", 0.0) < top - 0.5)
                ref = others[len(others) // 2] if others else 0.0
                title_text = " ".join(ln["text"] for ln in biggest)
                if (
                    ref > 0 and top >= 1.4 * ref and len(biggest) <= 3
                    and len(title_text) <= 150 and not title_text.rstrip().endswith((".", ",", ";"))
                ):
                    for ln in biggest:
                        ln["level"], ln["kind"] = 1, "heading"
                        ln["marker"], ln["is_list"], ln["bold_ranges"] = None, False, []

        # Ordre de lecture réel : colonne par colonne (si multi-colonnes détecté),
        # sinon haut -> bas / gauche -> droite. Sans ce tri, l'ordre brut renvoyé
        # par PyMuPDF (ordre du flux de contenu du PDF) peut entrelacer deux
        # colonnes ligne par ligne, ou même être localement désordonné pour une
        # seule colonne -> texte garanti dans le bon ordre dans tous les cas.
        #
        # IMPORTANT : un TITRE PLEINE LARGEUR (au-dessus des colonnes) ne doit
        # JAMAIS être rangé "dans" une colonne au même titre que le corps du
        # texte. Sinon, selon que son centre tombe côté gauche ou droit de la
        # gouttière, il pouvait se retrouver trié APRÈS tout le contenu de
        # l'autre colonne -> le changement de chapitre (déclenché par la
        # rencontre du titre) arrivait alors trop tard, et le contenu de la
        # NOUVELLE page se retrouvait à tort attaché au chapitre de la page
        # PRÉCÉDENTE. Un titre pleine largeur est donc toujours placé en tête
        # (avant les deux colonnes), à sa position verticale réelle.
        #
        # ATTENTION : ce passage-devant ne doit concerner QUE les éléments
        # réellement PLEINE LARGEUR (signal : largeur, comme le tri précoce
        # `_raw_col_key` plus haut), PAS tout niveau >= 1 sans distinction --
        # et ce indépendamment du NIVEAU (titre/sous-titre/corps). Deux bugs
        # distincts, tous deux liés à cette même fonction, ont été observés
        # sur des donnés RÉELLES :
        # (1) Un SOUS-TITRE de section (niveau 2) est très souvent confiné à
        # UNE SEULE colonne, positionné au MILIEU d'une page (ex. un article
        # magazine à 2 colonnes où chaque sous-titre introduit sa propre
        # sous-section à mi-page) -- le forcer en tête de TOUTE la page,
        # devant même le contenu de la colonne 0 qui le précède géométriquement,
        # le faisait apparaître (et donc déclencher son sous-chapitre) BIEN
        # AVANT le contenu qui le précède réellement. Le sous-chapitre nouvellement
        # ouvert absorbait alors tout le contenu de la section EN COURS
        # (censé aller dans "Introduction" ou la section précédente), et le
        # sous-titre SUIVANT récupérait à son tour le contenu de CETTE section
        # -- un décalage d'un cran répercuté sur tout le document (bug observé :
        # chaque sous-chapitre affichait le TITRE de la section suivante avec
        # le CONTENU de la section courante).
        # (2) À L'INVERSE, un élément de CORPS (niveau 0) peut être
        # anormalement LARGE (ex. un chapô/texte d'accroche qui s'étend sur
        # toute la zone au-dessus des deux colonnes, avant même que celles-ci
        # ne commencent) : son CENTRE horizontal peut alors tomber du
        # mauvais côté d'un split de colonnes calculé (à raison) sur le bord
        # GAUCHE des lignes normales de chaque colonne -- ce split n'a en
        # effet aucune obligation de coïncider avec la gouttière visuelle
        # (voir `_detect_columns`), il n'est mathématiquement fiable que pour
        # des lignes qui NE DÉBORDENT PAS d'une colonne. Sans traitement à
        # part, cet élément large mais de niveau 0 se retrouvait classé dans
        # la colonne 1 (droite) au lieu d'être placé avant les deux colonnes,
        # et atterrissait donc trié APRÈS toute la colonne 0 -- bug observé
        # sur donnés réelles : un chapô de 2 lignes injecté en PLEIN MILIEU
        # d'un paragraphe sans rapport, exactement à la frontière colonne
        # 0 / colonne 1. Un élément PLEINE LARGEUR (ratio > 0,55 de la
        # largeur de page, même seuil que `_raw_col_key`) est donc TOUJOURS
        # placé en tête, quel que soit son niveau ; un élément étroit reste
        # rangé dans SA colonne, trié par sa position verticale réelle.
        if columns and len(columns) > 1:
            page_w_final = getattr(getattr(page, "rect", None), "width", 0.0) or 0.0

            def col_idx(ln: dict) -> int:
                lvl = ln.get("level", 0)
                is_full_width = page_w_final > 0 and ln.get("width", 0.0) > page_w_final * 0.55
                # Élément PLEINE LARGEUR (titre, sous-titre OU corps) :
                # toujours en tête, avant les deux colonnes -- voir (2)
                # ci-dessus.
                if is_full_width:
                    return -1
                # Titre de CHAPITRE (niveau 1) : toujours en tête même s'il
                # n'est pas détecté large (garantie établie du correctif
                # n° 22, non remise en cause ici -- un titre de chapitre
                # reste rare et marque toujours un véritable changement de
                # section).
                if lvl == 1:
                    return -1
                # Sous-titre étroit (niveau 2) ou corps de texte étroit :
                # reste dans SA colonne, trié par sa position verticale
                # réelle comme le reste du corps (voir (1) ci-dessus --
                # correctif n° 35).
                x = ln["x"]
                for i, (cx0, cx1) in enumerate(columns):
                    if cx0 - 5 <= x <= cx1 + 5:
                        return i
                return 0
            result.sort(key=lambda ln: (col_idx(ln), round(ln["y"], 1)))
        else:
            result.sort(key=lambda ln: (round(ln["y"], 1), ln["x"]))

        # Lignes de CONTINUATION (retour à la ligne dû au simple word-wrap
        # d'un item de liste trop long, PAS un nouveau point) : PyMuPDF renvoie
        # chaque ligne visuelle séparément, sans marqueur sur la suite. Sans ce
        # rattachement, la suite d'un point ("... start the conversation" /
        # "following an emotional prompt.") ressortait comme un paragraphe
        # orphelin à côté de la liste au lieu de rester à l'intérieur de SON
        # point d'origine. Heuristique volontairement prudente (ne fusionne
        # QUE si l'écart vertical correspond à un interligne normal ET que
        # l'indentation n'indique pas un dé-retrait vers un niveau parent) pour
        # ne jamais fusionner deux puces réellement distinctes.
        # Fusion GÉNÉRALE des paragraphes de corps de texte qui s'étalent sur
        # plusieurs lignes visuelles (au-delà du seul cas des listes
        # ci-dessus) : signalé sur un document en 2 colonnes bilingue (EN/FR)
        # où CHAQUE ligne visuelle d'un même paragraphe ressortait comme son
        # propre bloc séparé ("We know that you care how we use information"
        # / "about you, and we appreciate your trust in us to" / …), au lieu
        # d'un seul paragraphe fluide — violant la consigne de respecter les
        # VRAIS regroupements de phrases du PDF (un retour à la ligne dû à la
        # largeur de page n'est pas un nouveau paragraphe). Un second
        # garde-fou (`_ends_mid_sentence`) s'ajoute ici à l'écart vertical et
        # à l'indentation, car pour du texte SANS puce, la seule proximité ne
        # suffit pas à distinguer un simple retour à la ligne de deux courts
        # paragraphes consécutifs : si la ligne précédente se termine déjà par
        # une ponctuation de fin de phrase, on ne fusionne PAS (au pire, un
        # paragraphe à plusieurs phrases ressort en 2 blocs au lieu d'un
        # seul — jamais l'inverse, jamais un contenu supprimé ou déplacé).
        merged_result: list[dict] = []
        cont_tol = 8.0
        for ln in result:
            is_plain_text = ln.get("kind") == "text" and ln.get("level", 0) == 0
            prev = merged_result[-1] if merged_result else None
            prev_is_plain_text = bool(prev) and prev.get("kind") == "text" and prev.get("level", 0) == 0
            merge = False
            if is_plain_text and not ln.get("is_list", False) and prev_is_plain_text:
                if prev.get("is_list", False):
                    merge = True  # suite (sans puce) d'un point de liste précédent
                elif self._ends_mid_sentence(prev.get("text", "")):
                    merge = True  # paragraphe simple qui continue mi-phrase
                # sinon : la phrase précédente est déjà terminée (point/deux-
                # points/…) -> probable nouveau paragraphe, on ne fusionne pas.
            if merge:
                gap = ln.get("y", 0.0) - prev.get("y1", prev.get("y", 0.0))
                line_h = max(ln.get("size", 10.0), prev.get("size", 10.0), 8.0)
                # Écart d'indentation borné des DEUX côtés : voir le même
                # garde-fou dans la fusion géométrique plus haut (deux
                # libellés aux extrémités opposées d'une diapositive annotée
                # de flèches ne forment pas une phrase).
                indent_shift = ln.get("indent", 0.0) - prev.get("indent", 0.0)
                indent_ok = -cont_tol <= indent_shift <= max(3.0 * line_h, 24.0)
                if indent_ok and -2.0 <= gap <= line_h * 0.65:
                    base = prev["text"].rstrip()
                    addition = ln["text"].lstrip()
                    shift = len(base) + 1  # +1 pour l'espace inséré entre les deux
                    shifted_ranges = [(a + shift, b + shift) for a, b in ln.get("bold_ranges", [])]
                    prev["text"] = (base + " " + addition).strip()
                    prev["bold_ranges"] = list(prev.get("bold_ranges", [])) + shifted_ranges
                    prev["y1"] = ln.get("y1", prev.get("y1", prev["y"]))
                    continue
            merged_result.append(ln)
        result = merged_result

        # Niveau d'imbrication des listes à puces (■ niveau 1, • niveau 2,
        # — niveau 3…), déduit de l'indentation RÉELLE (bord gauche d'origine)
        # plutôt que tout aplatir au même niveau. Calculé APRÈS le tri (et la
        # fusion des continuations), dans le VRAI ordre de lecture (sinon le
        # contexte d'indentation n'aurait pas de sens). Fonctionne comme une
        # pile d'indentation classique : une ligne plus indentée que le sommet
        # de pile ouvre un niveau supplémentaire, une ligne moins indentée
        # dépile jusqu'au niveau correspondant. On se base sur le flag
        # `is_list` calculé explicitement à l'extraction (glyphe détecté ou
        # numérotation), jamais sur un préfixe de texte -> aucun marqueur n'est
        # jamais fabriqué ni raté. Un titre/sous-titre ou une ligne qui n'est
        # pas un élément de liste réinitialise le contexte.
        indent_stack: list[float] = []
        tol = 8.0
        for ln in result:
            is_list_item = ln.get("kind") == "text" and ln.get("level", 0) == 0 and ln.get("is_list", False)
            if not is_list_item:
                indent_stack = []
                ln["indent_level"] = 0
                continue
            ind = ln.get("indent", 0.0)
            while indent_stack and ind < indent_stack[-1] - tol:
                indent_stack.pop()
            if not indent_stack or ind > indent_stack[-1] + tol:
                indent_stack.append(ind)
            ln["indent_level"] = len(indent_stack)

        return result

    @staticmethod
    def _merge_justified_word_fragments(raw: list, block_ids: list) -> list:
        """Recompose une ligne JUSTIFIÉE que PyMuPDF a éclatée mot par mot.

        Dans un texte justifié, les espaces entre les mots sont étirés pour
        aligner les deux bords. Quand cet étirement devient important — cas
        courant d'une zone de texte étroite dans une diapositive PowerPoint —
        PyMuPDF ne reconnaît plus une seule ligne mais une SUITE DE LIGNES
        d'un mot chacune, toutes sur la même base. Mesuré sur
        `DevOps 3 - Livraison continue_Docker.pdf` (page 11) : la phrase
        « Recréent un serveur complet pour chaque application, y compris son
        propre système d'exploitation. » ressortait en onze fragments
        distincts — « Recréent », « un », « serveur », « complet »… — seule sa
        DERNIÈRE ligne, non justifiée par définition, restant d'un bloc.

        Conséquences observées : onze faux paragraphes au lieu d'un, chacun
        candidat au repli « sous-titre en gras » de `_line_tier`, et surtout —
        depuis que chaque bloc est rendu à sa position d'origine — un mot par
        ligne en cascade diagonale, laissant la diapositive quasiment vide.

        Deux fragments ne sont recollés que s'ils partagent :
          - le même BLOC PyMuPDF (en pratique la même zone de texte) — c'est
            ce garde-fou qui rend l'opération sûre : les colonnes voisines
            d'un article appartiennent toujours à des blocs distincts, donc
            leurs lignes de même hauteur ne peuvent jamais fusionner ;
          - la même LIGNE DE BASE (centres verticaux quasi confondus) ;
          - une taille de police du même ordre ;
          - un écart horizontal positif et plausible, même largement étiré.

        Un fragment porteur de son propre marqueur de liste n'est jamais
        absorbé : il ouvre une nouvelle puce, pas la suite d'une ligne.
        """
        if len(raw) < 2:
            return raw

        merged: list = []
        merged_blocks: list = []
        for entry, block_id in zip(raw, block_ids):
            text, size, bold, bbox, marker, is_list, bold_ranges, all_bold, all_italic = entry
            joined = False
            if merged and bbox is not None and marker is None and not is_list:
                (p_text, p_size, p_bold, p_bbox, p_marker, p_is_list,
                 p_bold_ranges, p_all_bold, p_all_italic) = merged[-1]
                if p_bbox is not None and merged_blocks[-1] == block_id:
                    ref = max(size, p_size, 1.0)
                    same_baseline = abs(
                        (bbox[1] + bbox[3]) / 2.0 - (p_bbox[1] + p_bbox[3]) / 2.0
                    ) <= ref * 0.35
                    size_ok = max(size, p_size) <= min(size, p_size) * 1.25 + 0.01
                    gap = bbox[0] - p_bbox[2]
                    # Borne haute généreuse : c'est tout l'objet de la
                    # justification que d'étirer les espaces. Le garde-fou
                    # réel est l'appartenance au même bloc, pas l'écart.
                    gap_ok = -ref * 0.3 <= gap <= ref * 8.0
                    # Les fragments d'une ligne justifiée sont des mots isolés ;
                    # deux morceaux de plusieurs mots séparés par un large
                    # espace sont deux colonnes (texte bilingue côte à côte).
                    if gap > ref * 2.5 and len(p_text.split()) >= 3 and len(text.split()) >= 3:
                        gap_ok = False
                    if same_baseline and size_ok and gap_ok:
                        # Deux glyphes réellement accolés (césure, mot coupé
                        # par un changement de police) ne prennent pas
                        # d'espace ; des mots séparés, si.
                        separator = "" if gap <= ref * 0.12 else " "
                        base = p_text.rstrip() if separator else p_text
                        addition = text.lstrip() if separator else text
                        shift = len(base) + len(separator)
                        merged[-1] = (
                            base + separator + addition,
                            max(size, p_size),
                            p_bold or bold,
                            (min(p_bbox[0], bbox[0]), min(p_bbox[1], bbox[1]),
                             max(p_bbox[2], bbox[2]), max(p_bbox[3], bbox[3])),
                            p_marker,
                            p_is_list,
                            list(p_bold_ranges)
                            + [(a + shift, b + shift) for a, b in (bold_ranges or [])],
                            p_all_bold and all_bold,
                            p_all_italic and all_italic,
                        )
                        joined = True
            if not joined:
                merged.append(entry)
                merged_blocks.append(block_id)
        return merged

    def _text_from_lines(self, lines: list[dict]) -> str:
        """Reconstruit le texte (avec # / ## / [Formule]) à partir des lignes."""
        out: list[str] = []
        for ln in lines:
            if ln["kind"] == "math":
                if not out or out[-1] != "[Formule]":
                    out.append("[Formule]")
            elif ln["level"] == 1:
                out.append(f"# {ln['text']}")
            elif ln["level"] == 2:
                out.append(f"## {ln['text']}")
            else:
                out.append(ln["text"])
        return "\n".join(out).strip()

    def _page_lines_with_bbox(self, page, body_size: float = 0.0) -> list:
        """Extrait les lignes de texte de la page avec leur bbox et si elles
        utilisent une police mathématique. Utilisé par plusieurs détecteurs
        (matrices, figures, dédoublonnage par contenu) pour éviter de relire
        `page.get_text("dict")` plusieurs fois avec des logiques différentes.
        """
        try:
            data = page.get_text("dict")
        except Exception:
            return []

        page_height = getattr(getattr(page, "rect", None), "height", 0.0) or 0.0
        ordered_lines: list[tuple[str, object, bool]] = []
        for block in data.get("blocks", []):
            for line in block.get("lines", []):
                spans = line.get("spans", [])
                text = "".join(s.get("text", "") for s in spans)
                if not text.strip():
                    continue
                # Taille dominante transmise au filtre de marge : un TITRE de
                # diapositive ne doit jamais être confondu avec un numéro de
                # page ou un running header (voir `_is_page_margin_line`).
                if self._is_page_margin_line(
                    line.get("bbox"), page_height, text,
                    self._dominant_span_size(spans), body_size,
                ):
                    continue
                has_math_font = any(
                    any(h in (s.get("font", "").lower()) for h in self.MATH_FONT_HINTS)
                    for s in spans
                )
                ordered_lines.append((text, line.get("bbox"), has_math_font))
        return ordered_lines
