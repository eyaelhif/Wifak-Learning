from collections import Counter


from app.models.domain import OcrPage


class HeaderFooterMixin:
    def _strip_repeated_headers_footers(self, pages: list[OcrPage]) -> None:
        """Retire les lignes d'en-tête/pied de page répétées sur la majorité des pages.

        Élimine des sources majeures de répétition : logos texte, mentions de
        copyright, noms de module, numéros de page, etc., répétés à chaque page.
        """
        if len(pages) < 3:
            return

        # On n'examine que les 3 premières et 3 dernières lignes de chaque page.
        edge_counter: Counter[str] = Counter()
        per_page_edges: list[set[str]] = []
        for page in pages:
            lines = [ln.strip() for ln in page.text.splitlines() if ln.strip()]
            edges = set(lines[:3] + lines[-3:])
            per_page_edges.append(edges)
            for line in edges:
                if len(line) <= 90:
                    edge_counter[line] += 1

        # Textes RECONNUS COMME TITRES par l'analyse de mise en page : ils ne
        # doivent JAMAIS être supprimés comme mobilier de page, même répétés.
        # Un intitulé de section revient légitimement en tête de plusieurs
        # diapositives consécutives (« La Virtualisation lourde » sur 3 pages
        # d'affilée, cas réel) : sur un cours court, ce nombre d'occurrences
        # atteint le seuil de répétition et le VRAI titre disparaissait, ce qui
        # fusionnait silencieusement plusieurs sections en une seule. La
        # position et la répétition ne suffisent donc pas à conclure : le
        # niveau typographique tranche.
        # `page.text` porte les titres PRÉFIXÉS ("# " / "## ", voir
        # `_text_from_lines`) : on compare donc sur les deux formes, sans quoi
        # le garde-fou ne reconnaîtrait jamais une ligne de titre.
        heading_texts: set[str] = set()
        for page in pages:
            for el in page.elements:
                if el.get("kind") != "heading":
                    continue
                txt = (el.get("text") or "").strip()
                if not txt:
                    continue
                heading_texts.update({txt, f"# {txt}", f"## {txt}"})
        threshold = max(3, int(len(pages) * 0.4))
        boilerplate = {
            line
            for line, count in edge_counter.items()
            if count >= threshold
            and line not in heading_texts
            and not self._looks_like_content(line)
        }
        if not boilerplate:
            return

        for page in pages:
            kept = [
                ln
                for ln in page.text.splitlines()
                if ln.strip() not in boilerplate
            ]
            page.text = "\n".join(kept).strip()

    @staticmethod
    def _looks_like_content(line: str) -> bool:
        """Vrai si la ligne ressemble à du vrai contenu (à ne pas supprimer)."""
        stripped = line.strip()
        # Une phrase (se termine par une ponctuation) est probablement du contenu.
        if stripped.endswith((".", "!", "?", ":")) and len(stripped.split()) > 6:
            return True
        return False
