



class TypographyMixin:
    @classmethod
    def _is_bullet_glyph(cls, ch: str) -> bool:
        """Vrai si `ch` peut être le symbole de puce/repère de liste en tête
        d'une ligne.

        Généralisé au maximum plutôt qu'énuméré au cas par cas (leçon des
        correctifs précédents : une liste blanche figée, puis la seule
        catégorie Unicode "Pd", ratent encore des cas réels — ex. un glyphe de
        puce substitué par une police personnalisée type Wingdings/Symbol dans
        certains exports PowerPoint, en zone d'usage privé Unicode, que "Pd" ne
        couvre pas). Symptôme observé sans ce correctif : un point de liste
        entier ("– Some workers…") se retrouvait fusionné dans le paragraphe
        du point PRÉCÉDENT au lieu de rester sur sa propre ligne, parce que son
        glyphe de tête n'était pas reconnu comme une puce.
        On considère donc comme puce potentielle TOUT caractère qui n'est ni
        alphanumérique, ni un espace, ni une flèche, ni une ponctuation
        d'ouverture de phrase usuelle — ce qui couvre par construction tirets,
        puces dingbat et glyphes de police substituée, sans avoir à les
        énumérer un par un.
        """
        if not ch or ch.isspace():
            return False
        if ch.isalnum():
            return False
        if ch in cls._ARROW_CHARS or ch in cls._SENTENCE_OPENERS:
            return False
        # Ponctuation de FIN (« } » qui ferme un bloc de code, « ) », « ; »…) :
        # jamais une puce. Sans cela, le « } » seul d'un exemple de code était
        # retiré du texte et collé comme puce au titre suivant (« @GET… »).
        if ch in cls._CLOSING_CHARS and cls._titles_v2():
            return False
        return True

    _CLOSING_CHARS = set("})];:,.!?")

    @staticmethod
    def _titles_v2() -> bool:
        from app.core.config import settings
        return bool(getattr(settings, "title_fixes_v2", True))

    @staticmethod
    def _dominant_span_size(spans: list) -> float:
        """Taille de police "dominante" d'une ligne : celle du span contenant
        le PLUS de caractères (plutôt que le simple maximum sur tous les
        spans). Une puce/symbole isolé d'un seul caractère (ex. "❖") est
        parfois dessiné dans une taille différente de celle du texte réel de
        la ligne ; s'y fier via max() ferait alors classer toute la ligne à
        tort comme titre/sous-titre à cause du seul symbole.
        """
        best_size = 0.0
        best_len = -1
        for s in spans:
            txt = (s.get("text") or "").strip()
            n = len(txt)
            if n > best_len:
                best_len = n
                best_size = s.get("size", 0.0)
        return best_size

    @staticmethod
    def _trim_token_edges(tokens: list[tuple[str, bool]]) -> list[tuple[str, bool]]:
        """Retire les fragments (span) purement blancs en début/fin de ligne et
        les espaces de bord des fragments restants — l'équivalent de
        `str.strip()`, mais fragment par fragment, pour ne jamais couper un
        marqueur de gras au milieu d'un mot lors des découpes qui suivent.
        """
        tokens = list(tokens)
        while tokens and not tokens[0][0].strip():
            tokens.pop(0)
        while tokens and not tokens[-1][0].strip():
            tokens.pop()
        if tokens:
            t0, b0 = tokens[0]
            tokens[0] = (t0.lstrip(), b0)
        if tokens:
            t1, b1 = tokens[-1]
            tokens[-1] = (t1.rstrip(), b1)
        return tokens

    @staticmethod
    def _ends_mid_sentence(text: str) -> bool:
        """Vrai si `text` NE se termine PAS par une ponctuation de fin de
        phrase — signe qu'une ligne suivante proche est très probablement la
        SUITE de la même phrase (simple retour à la ligne dû à la largeur de
        page), pas un nouveau paragraphe. Sert de garde-fou supplémentaire
        pour la fusion des paragraphes de corps de texte (voir plus bas) :
        la seule proximité verticale ne suffit pas à distinguer deux courts
        paragraphes consécutifs d'un même paragraphe qui wrap.
        """
        s = text.rstrip()
        if not s:
            return False
        return s[-1] not in ".!?:;)»”\"’'"

    @staticmethod
    def _looks_like_heading_text(text: str) -> bool:
        """Vrai si `text` a la FORME d'un intitulé de section (court, sans
        ponctuation de fin de phrase) plutôt que d'une phrase de prose.
        Utilisé uniquement comme condition supplémentaire pour le repli
        "sous-titre en gras à taille normale" (voir `_line_tier`) — jamais
        seul, toujours combiné à `bold_reliable` et à un gras COMPLET de la
        ligne, pour éviter de reproduire l'ancien bug (contenu normal promu à
        tort en sous-titre à cause du seul gras).
        """
        s = text.strip()
        if not s or len(s) > 90:
            return False
        if s.endswith((".", ",", ";")):
            return False
        words = s.split()
        return 1 <= len(words) <= 14

    @classmethod
    def _looks_like_byline(cls, text: str) -> bool:
        """Vrai si `text` a la FORME d'une signature d'auteurs ("Prénom Nom
        et Prénom Nom") plutôt que d'un véritable intitulé de section.

        Signal : une séquence de mots en Casse de Titre (chaque mot commence
        par une majuscule, jamais TOUT EN MAJUSCULES ni en casse de phrase
        normale) reliés par une conjonction ("et"/"and"/"&") — la forme
        caractéristique d'une liste d'auteurs sous un titre d'article, très
        courante en mise en page magazine/édito. Une ligne SANS conjonction
        (ex. "Related Work", "Introduction") ou dont au moins un mot n'est
        PAS en Casse de Titre (ex. "Les conséquences de la fragmentation",
        où "conséquences"/"de"/"la"/"fragmentation" commencent par une
        minuscule) ne correspond jamais à ce motif.

        Corrige un bug observé sur données réelles (georgieva.pdf) : la
        signature "Kristalina Georgieva et Ngozi Okonjo-Iweala", courte,
        entièrement en gras et sans ponctuation finale, avait EXACTEMENT la
        forme attendue par le repli "sous-titre en gras à taille normale"
        (correctif n° 20) et était donc promue à tort en sous-titre —
        devenant `subchapters[0].title` à la place de "Introduction", avec un
        contenu vide (le VRAI sous-titre suivant la supplantait aussitôt).
        """
        s = text.strip()
        if not s:
            return False
        if cls._BYLINE_CONNECTOR_RE is None:
            import re as _re_mod
            cls._BYLINE_CONNECTOR_RE = _re_mod.compile(r"\s+(?:et|and|&)\s+")
            cls._NAME_TOKEN_RE = _re_mod.compile(
                r"^[A-ZÀ-ÞŒ][a-zà-ÿœ'’]*(?:-[A-ZÀ-ÞŒ][a-zà-ÿœ'’]*)*$"
            )
        parts = cls._BYLINE_CONNECTOR_RE.split(s)
        if len(parts) < 2:
            return False
        for part in parts:
            words = part.split()
            if not words:
                return False
            for w in words:
                if not cls._NAME_TOKEN_RE.match(w):
                    return False
        return True

    def _line_tier(
        self, size: float, body: float, marker: str | None, all_bold: bool,
        bold_reliable: bool, text: str, all_italic: bool = False,
    ) -> int:
        """Niveau d'une ligne : 0 = corps, 1 = titre, 2 = sous-titre.

        Signal PRINCIPAL : la taille de police (fiable, lu directement dans
        le flux du PDF). Signal de REPLI, seulement pour les lignes de taille
        NORMALE : le gras, mais UNIQUEMENT si (a) la ligne est ENTIÈREMENT
        grasse -- pas juste un mot en emphase inline --, (b) le taux de gras
        de la page reste raisonnable (`bold_reliable`, écarte l'artefact de
        police LaTeX/Beamer qui grasse tout le texte), (c) le texte a la
        forme d'un intitulé court sans ponctuation de fin de phrase, et (d)
        aucun glyphe de puce n'a été détecté (une puce n'est jamais un titre,
        quelle que soit sa mise en forme). Corrige les articles/PDF à 2
        colonnes où les intitulés de section ("2.1 Related Work") ont la
        MÊME taille que le corps mais sont mis en gras -- auparavant jamais
        promus, donc jamais séparés en leur propre diapositive.

        Garde-fou LETTRINE : une ligne d'un seul caractère (lettre/chiffre)
        n'est JAMAIS un titre, quelle que soit sa taille. Les mises en page
        de type magazine/édito ouvrent souvent un article par une lettrine
        (l'initiale du premier mot dessinée dans une police ÉNORME, parfois
        plus grande que le titre même de l'article) à côté du reste du mot
        ("B" + "âties" -> "Bâties sur les cendres..."). PyMuPDF renvoie cette
        lettrine comme sa PROPRE ligne, avec sa propre taille de police
        démesurée -> sans ce garde-fou, elle était classée titre de chapitre
        à elle seule, réinitialisant à tort le sous-chapitre en cours en
        plein milieu du texte (bug observé : le contenu qui suit se
        retrouvait attribué au titre de la section SUIVANTE plutôt qu'à
        "Introduction").

        Garde-fou CHAPÔ ITALIQUE : un paragraphe d'ITALIQUE PUR (aucun mot en
        gras), de taille intermédiaire entre le corps et le titre (ex. 1,23×
        le corps), n'est JAMAIS un sous-titre, même s'il dépasse le seuil de
        taille. Convention typographique magazine/édito très répandue : le
        "chapô" (résumé d'accroche en italique, juste sous le titre, avant
        même la signature des auteurs) partage la taille d'un sous-titre mais
        n'en est pas un -- le VRAI sous-titre de ce même document ("Les
        conséquences de la fragmentation") est lui en gras, jamais en
        italique (vérifié dans le flux du PDF réel : chapô = police
        HKUBWT+VectoraLTStd normale en italique ; sous-titre réel = police
        GHKVIV+VectoraLTStd-Black en gras). Sans ce garde-fou, le chapô était
        promu à tort en sous-titre, devenait le titre de la toute première
        sous-section, et absorbait sous SON intitulé (au lieu de sous
        "Introduction") tout le paragraphe d'ouverture de l'article -- bug
        observé : `subchapters[0].title` = le chapô au lieu de "Introduction".

        Garde-fou SIGNATURE D'AUTEURS : une ligne de la forme "Prénom Nom et
        Prénom Nom" (voir `_looks_like_byline`) n'est JAMAIS un sous-titre,
        quel que soit le chemin qui l'aurait promue (taille intermédiaire OU
        repli gras) -- une signature d'auteurs sous le titre d'un article a
        EXACTEMENT la forme attendue par ces deux règles (courte, sans
        ponctuation finale, éventuellement en gras) sans en être une. Bug
        observé sur données réelles : "Kristalina Georgieva et Ngozi
        Okonjo-Iweala" devenait `subchapters[0].title` (contenu vide, aussitôt
        supplanté par le vrai sous-titre suivant) à la place de "Introduction".
        """
        if marker is not None:
            return 0
        if len(text.strip()) <= 1:
            return 0
        v2 = self._titles_v2()
        if v2:
            # « [MASK] [MASK] » (exemple de texte masqué) : sans vrai mot, une
            # ligne n'est jamais un titre, quelle que soit sa taille.
            import re as _re_mod
            if sum(ch.isalnum() for ch in _re_mod.sub(r"\[[^\]]*\]", " ", text)) < 2:
                return 0
        if size >= body * 1.45:
            return 1
        is_byline = self._looks_like_byline(text)
        if size >= body * 1.15:
            if all_italic and not all_bold:
                # Chapô en italique (long) : jamais un sous-titre. Un intitulé
                # COURT en italique (« @GET », « Auditor Focus Under
                # Sarbanes-Oxley ») en est un.
                if not (v2 and self._looks_like_heading_text(text)):
                    return 0
            if is_byline:
                return 0
            return 2
        if bold_reliable and all_bold and self._looks_like_heading_text(text) and not is_byline:
            return 2
        # Intitulé en italique à peine plus grand que le texte (rapport SOX :
        # 11 pt pour un corps de 10 pt) : sous-titre s'il a la forme d'un titre.
        if (v2 and all_italic and not all_bold and size >= body * 1.05
                and self._looks_like_heading_text(text) and not is_byline):
            return 2
        return 0

    @staticmethod
    def _tokens_plain_and_bold_ranges(
        tokens: list[tuple[str, bool]]
    ) -> tuple[str, list[tuple[int, int]]]:
        """Reconstruit le texte brut d'une ligne à partir de ses fragments
        (span, gras) ET calcule, dans la MÊME passe, les intervalles [début,
        fin) en gras — pour reproduire fidèlement un MOT ou une EXPRESSION en
        gras À L'INTÉRIEUR d'une phrase, sans jamais toucher au texte lui-même
        (le contenu retourné reste du texte pur, sans aucun marqueur inséré :
        `page.text`, les résumés et les quiz ne doivent jamais voir de
        balisage, seul l'affichage Slide Studio exploite `bold_ranges`).
        """
        parts: list[str] = []
        ranges: list[tuple[int, int]] = []
        pos = 0
        run_start: int | None = None
        for t, is_bold in tokens:
            if is_bold and t.strip():
                if run_start is None:
                    run_start = pos
            elif run_start is not None:
                ranges.append((run_start, pos))
                run_start = None
            parts.append(t)
            pos += len(t)
        if run_start is not None:
            ranges.append((run_start, pos))
        return "".join(parts), ranges

    @staticmethod
    def _is_page_margin_line(bbox, page_height: float, text: str,
                             size: float = 0.0, body_size: float = 0.0) -> bool:
        """Vrai si la ligne est probablement un élément de MARGE de page
        (numéro de page, nom de revue/module, date, "running header" style
        magazine répétant le nom court de l'article en haut des pages
        suivantes…) plutôt que du vrai contenu.

        Signal : la ligne est courte ET se situe ENTIÈREMENT dans la marge
        extrême — haute OU basse — de la page (5 % de sa hauteur). Les
        documents mis en page professionnellement réservent TOUJOURS une
        marge à cet usage ; le corps du texte n'atteint quasiment jamais le
        tout bord de la page (vérifié sur le PDF réel ayant motivé ce
        correctif : la dernière ligne d'un paragraphe s'arrête à 94,3 % de la
        hauteur de page, largement sous ce seuil de 95 %, tandis qu'un pied
        de page mesuré se situe à 95,9 %).

        Généralise `_strip_repeated_headers_footers` (qui exige au moins 3
        pages pour détecter une répétition, donc ne s'applique JAMAIS à un
        document COURT de 1 ou 2 pages, ex. un simple article de magazine) :
        ici, une SEULE occurrence suffit, la position dans la marge étant en
        elle-même le signal, indépendamment de toute répétition inter-pages.
        Sans ce filtre, un pied de page court et en gras (fréquent dans les
        mises en page magazine) pouvait être classé à tort comme titre de
        section par le repli gras de `_line_tier`, interrompant en plein
        milieu le sous-chapitre en cours (bug observé : le contenu qui suit
        se retrouvait attribué à un faux "sous-titre" fait du seul texte du
        pied de page).
        """
        if bbox is None or page_height <= 0:
            return False
        if len(text.strip()) > 90:
            return False
        # GARDE-FOU DE TAILLE — indispensable sur les cours au format
        # DIAPOSITIVE (paysage 960x540 pt et assimilés). Le seuil de 5 % de la
        # hauteur de page a été calibré sur une mise en page MAGAZINE PORTRAIT
        # (774 pt de haut : 5 % = 38,7 pt, alors que le corps du texte y
        # commence vers 46 pt, donc jamais dans la bande). Sur une diapositive
        # paysage, 5 % ne représentent plus que 27 pt : le TITRE de la
        # diapositive, placé tout en haut du gabarit, commence typiquement
        # vers 16 pt — il tombait donc DANS la bande et se faisait retirer du
        # flux comme s'il s'agissait d'un numéro de page (cause réelle,
        # mesurée sur `DevOps 3 - Livraison continue_Docker.pdf` : titres
        # "La virtualisation" / "La Virtualisation lourde", 72 pt, y0 = 16 pt
        # sur une page de 540 pt ; le titre "DevOps" de la page de garde, lui
        # placé au MILIEU de la page à y0 = 236 pt, échappait au filtre — ce
        # qui explique pourquoi seuls CERTAINS grands titres disparaissaient).
        #
        # Or un élément de MOBILIER de page — numéro de page, nom de module,
        # mention de copyright, running header — n'est JAMAIS composé dans une
        # police plus grande que le corps du texte : c'est précisément ce qui
        # le distingue d'un titre, indépendamment de l'orientation ou du
        # gabarit. On refuse donc de classer comme marge toute ligne dont la
        # police dépasse celle du corps (même seuil que le palier 2 de
        # `_line_tier`, 1,15x, pour rester cohérent avec le reste du pipeline).
        if size > 0 and body_size > 0 and size >= body_size * 1.15:
            return False
        margin = page_height * 0.05
        y0, y1 = bbox[1], bbox[3]
        return y1 >= page_height - margin or y0 <= margin
