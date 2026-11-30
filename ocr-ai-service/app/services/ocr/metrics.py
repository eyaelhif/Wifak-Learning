from collections import Counter




class MetricsMixin:
    def _global_body_size(self, doc) -> float:
        """Taille de police du corps sur l'ensemble du document (la plus fréquente)."""
        counter: Counter[int] = Counter()
        for page in doc:
            try:
                data = page.get_text("dict")
            except Exception:
                continue
            for block in data.get("blocks", []):
                for line in block.get("lines", []):
                    for span in line.get("spans", []):
                        txt = (span.get("text") or "").strip()
                        if txt:
                            counter[round(span.get("size", 0.0))] += len(txt)
        if not counter:
            return 0.0
        return float(counter.most_common(1)[0][0] or 0.0)

    def _global_heading_levels(self, doc, body_size: float) -> dict[int, int]:
        """Classement des tailles de TITRE à l'échelle du document entier.

        Retourne `{taille arrondie: niveau}` où le niveau vaut 1 (chapitre)
        pour la PLUS GRANDE taille de titre du document et 2 (sous-chapitre)
        pour toutes les autres.

        Pourquoi c'est nécessaire : `_line_tier` décide du niveau d'une ligne
        en comparant sa taille au corps de texte, avec des seuils fixes
        (1,45x pour un chapitre, 1,15x pour un sous-chapitre). Or le corps de
        référence peut varier d'une page à l'autre (recalage par page quand un
        gabarit diffère fortement du reste du document). Conséquence observée :
        une MÊME taille de police — donc un même style visuel de titre, joué
        par le même gabarit — pouvait ressortir en chapitre sur une page et en
        sous-chapitre sur une autre, produisant une hiérarchie incohérente où
        les sous-titres se retrouvaient rattachés au mauvais titre parent.

        En classant les tailles UNE SEULE FOIS pour tout le document, un même
        style visuel donne toujours le même niveau, et un titre visuellement
        plus grand ne peut jamais se retrouver à un niveau plus profond qu'un
        titre plus petit (hiérarchie monotone par construction).

        Ce classement ne PROMEUT jamais du corps de texte en titre : il est
        appliqué uniquement aux lignes que `_line_tier` a déjà reconnues comme
        titres, donc tous ses garde-fous (puce agrandie, lettrine, signature
        d'auteurs, chapô en italique…) restent prioritaires.
        """
        if body_size <= 0:
            return {}
        counter: Counter[int] = Counter()
        for page in doc:
            try:
                data = page.get_text("dict")
            except Exception:
                continue
            for block in data.get("blocks", []):
                for line in block.get("lines", []):
                    spans = line.get("spans", [])
                    probe = "".join(s.get("text", "") for s in spans).strip()
                    if not probe:
                        continue
                    # Même garde-fou du caractère isolé que `_line_tier` : une
                    # LETTRINE (capitale ornée de début d'article, mesurée à
                    # 65pt sur georgieva.pdf) est le plus gros caractère de la
                    # page sans être un titre. Sans cette exclusion, elle
                    # créerait la plus grande classe de taille du document et
                    # ferait rétrograder le VRAI titre de couverture (36pt) au
                    # niveau 2. Idem pour un glyphe de puce agrandi.
                    if len(probe) <= 1:
                        continue
                    size = self._dominant_span_size(spans)
                    # Même seuil d'entrée que le palier 2 de `_line_tier` :
                    # en dessous, une ligne n'est de toute façon jamais un
                    # titre par la taille (elle peut l'être par le repli
                    # "gras à taille normale", qui conserve alors son niveau
                    # d'origine puisque sa taille n'est pas dans ce tableau).
                    if size >= body_size * 1.15:
                        counter[round(size)] += 1
        if not counter:
            return {}
        sizes_desc = sorted(counter, reverse=True)
        top = sizes_desc[0]
        return {s: (1 if s == top else 2) for s in sizes_desc}

    def _page_body_size(self, page) -> float:
        """Taille de police du corps calculée sur UNE SEULE page.

        Sert de repère de secours quand une page utilise un gabarit très
        différent du reste du document (mise en page mixte, cours composé de
        plusieurs sources) : dans ce cas, la taille de police "globale" du
        document produirait une détection de titres/sous-titres incohérente
        sur cette page précise.
        """
        counter: Counter[int] = Counter()
        try:
            data = page.get_text("dict")
        except Exception:
            return 0.0
        for block in data.get("blocks", []):
            for line in block.get("lines", []):
                for span in line.get("spans", []):
                    txt = (span.get("text") or "").strip()
                    if txt:
                        counter[round(span.get("size", 0.0))] += len(txt)
        if not counter:
            return 0.0
        return float(counter.most_common(1)[0][0] or 0.0)

    def _page_bold_ratio(self, page) -> float:
        """Proportion des lignes de texte de la page détectées comme "grasses".

        Sert à distinguer un VRAI gras (mise en forme volontaire, ex. un
        sous-titre ponctuel) d'un artefact de police : de nombreuses polices
        LaTeX (Computer Modern, très courantes dans les cours académiques
        Beamer/article) déclarent un indicateur "ForceBold" dans leur
        descripteur, ce qui fait que PyMuPDF signale ALORS TOUT le texte comme
        gras, même visuellement fin. Un taux anormalement élevé (> 40 % des
        lignes de la page) trahit cet artefact plutôt qu'une vraie mise en
        forme : le gras ne doit alors PAS servir de signal de sous-titre,
        sinon quasiment chaque ligne de corps de texte devient à tort un
        sous-titre (une slide entière explosée en dizaines de sous-chapitres
        vides d'une seule ligne).
        """
        try:
            data = page.get_text("dict")
        except Exception:
            return 0.0
        total = 0
        bold_count = 0
        for block in data.get("blocks", []):
            for line in block.get("lines", []):
                spans = line.get("spans", [])
                text = "".join(s.get("text", "") for s in spans).strip()
                if not text:
                    continue
                total += 1
                if any(
                    (s.get("flags", 0) & 16) or "bold" in (s.get("font", "").lower())
                    for s in spans
                ):
                    bold_count += 1
        if total == 0:
            return 0.0
        if total < 8 and bold_count < total:
            return 0.0
        return bold_count / total
