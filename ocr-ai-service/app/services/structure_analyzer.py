import re
import json
from collections import Counter
import httpx
import structlog

from app.core.config import settings
from app.schemas.course import Chapter, TextBlock
from app.services.text_cleaner import TextCleaner

logger = structlog.get_logger()

SYSTEM_PROMPT = """\
Tu es un assistant spécialisé dans l'analyse de cours. Ta tâche est d'analyser le texte d'une page de cours et de retourner sa structure sous forme de tableau JSON d'objets contenant les champs suivants :
- "type" : type d'élément ("chapter_title", "subchapter_title", "paragraph", "list", "table", "definition", "example")
- "title" : le titre associé si applicable (ex: pour une définition ou un titre) ou null
- "content" : le contenu textuel complet associé (conserve l'intégralité du texte sans résumer ni omettre de détails).

Exemple de sortie attendue :
[
  {
    "type": "chapter_title",
    "title": "Chapitre 3 : La livraison continue - Docker",
    "content": "Chapitre 3 : La livraison continue - Docker"
  },
  {
    "type": "paragraph",
    "title": null,
    "content": "L'évolution de la machine de production est une étape clé..."
  }
]

Retourne uniquement le tableau JSON valide, sans aucune explication.\
"""



# ── Titre du cours ─────────────────────────────────────────────────────────────
# Le titre détecté dans le document n'est qu'un REPLI : quand l'analyse est lancée
# depuis le backoffice, le titre saisi par le créateur du cours est prioritaire
# (voir choose_course_title). Ces règles écartent les « titres » qui n'en sont pas :
# intitulés fabriqués par le pipeline, mots génériques (« Outline », « Sommaire »),
# lignes numérotées d'un document administratif (« 41. L'ÉCOLE… »), code, phrases
# qui annoncent une suite (« Explication des éléments : ») et texte bruité par l'OCR.
FABRICATED_TITLES = {"introduction", "contenu principal", "section", "cours", "cours analysé par ia",
                     "cours analyse par ia"}
GENERIC_TITLES = {"outline", "plan", "plan du cours", "sommaire", "table of contents", "table des matières",
                  "agenda", "contents", "disclaimer", "acknowledgments", "acknowledgements", "remerciements",
                  "objectifs", "objectives", "references", "références", "bibliographie"}
_CODE_CHARS = re.compile(r"[;{}<>|=\\]|//|\(\)")


def clean_title(title: str | None) -> str:
    t = re.sub(r"\s+", " ", (title or "")).strip()
    t = re.sub(r"^[#°*•▪►\-–\s]+", "", t)
    return t.strip()


def plausible_title(title: str | None) -> bool:
    """Vrai si la ligne peut servir de titre de cours."""
    t = clean_title(title)
    if not (3 <= len(t) <= 90):
        return False
    low = re.sub(r"[\s\-–:]*\d+$", "", t).strip().lower()
    if low in FABRICATED_TITLES or low in GENERIC_TITLES:
        return False
    if t.endswith(":") or _CODE_CHARS.search(t) or re.search(r"[“”\"«»]", t):
        return False
    if re.match(r"^\d+\s*[.)\-]", t):              # élément numéroté : « 41. … », « 3) … »
        return False
    chars = [c for c in t if not c.isspace()]
    if sum(c.isalpha() for c in chars) < 0.6 * len(chars):
        return False
    tokens = t.split()
    if sum(1 for w in tokens if len(w) == 1 and w.isalpha()) >= 2:   # lettres isolées : bruit d'OCR
        return False
    return True


def title_from_filename(filename: str | None) -> str | None:
    """« AI_Regulation_Standards_…_20260312205325.pdf » -> « AI Regulation Standards … »."""
    if not filename:
        return None
    stem = re.sub(r"\.[A-Za-z0-9]{2,5}$", "", filename.replace("\\", "/").split("/")[-1])
    low = stem.lower()
    if low.startswith(("capture d", "screenshot", "img_", "image", "scan", "data_scann", "photo")):
        return None
    stem = re.sub(r"[_]+", " ", stem)
    # « BackToDeepLearning » -> « Back To Deep Learning » (au moins deux majuscules internes : « SonarQube » reste)
    stem = " ".join(re.sub(r"(?<=[a-z])(?=[A-Z])", " ", w) if len(re.findall(r"[a-z][A-Z]", w)) >= 2 else w
                    for w in stem.split(" "))
    stem = re.sub(r"(?<=[A-Za-zÀ-ÿ])(?=\d)", " ", stem)          # « Chapitre4 » -> « Chapitre 4 »
    stem = re.sub(r"\s*\(\d+\)$", "", stem)                 # « (1) » ajouté par le navigateur
    stem = re.sub(r"\s*\d{8,}\s*$", "", stem)                 # horodatage final
    stem = re.sub(r"\s+", " ", stem).strip(" -–")
    if len(stem) > 90:
        stem = stem[:90].rsplit(" ", 1)[0]
    if not plausible_title(stem):
        return None
    return stem[:1].upper() + stem[1:]


def choose_course_title(course_title: str | None, detected: str | None, filename: str | None) -> str:
    """Titre retenu : celui du créateur du cours, sinon le titre détecté s'il est plausible,
    sinon un titre tiré du nom du fichier, sinon « Cours importé » (jamais une ligne bruitée)."""
    given = clean_title(course_title)
    if given:
        return given[:200]
    if plausible_title(detected):
        return clean_title(detected)
    return title_from_filename(filename) or "Cours importé"


class CourseStructureAnalyzer:
    HEADING_PATTERNS = [
        re.compile(r"^(chapter|chapitre)\s+\d+[\s:.-]+(.+)$", re.IGNORECASE),
        re.compile(r"^\d+[\)\.]\s+(.{4,90})$"),
        re.compile(r"^\d+\.\d+[\).]?\s+(.{4,90})$"),
    ]
    DEFINITION_PATTERN = re.compile(
        r"\b(is defined as|refers to|means|est defini comme|designe|signifie|definition)\b",
        re.IGNORECASE,
    )
    EXAMPLE_PATTERN = re.compile(r"\b(example|for example|exemple|par exemple)\b", re.IGNORECASE)
    TABLE_PATTERN = re.compile(r"(\|.+\|)|(\btableau\b|\btable\b)", re.IGNORECASE)
    LIST_PATTERN = re.compile(r"^\s*(-|•|\d+[\).])\s+")
    # Marqueur de puce SYMBOLIQUE uniquement (tiret/point) -> à retirer du
    # contenu affiché (le frontend ajoute déjà son propre repère visuel).
    # Ne matche PAS un marqueur numéroté ("1) ", "2. ") : la numérotation
    # d'origine doit être CONSERVÉE dans le texte, jamais remplacée par une
    # puce générique.
    _BULLET_MARKER_RE = re.compile(r"^\s*[-•]\s+")

    def __init__(self) -> None:
        self.cleaner = TextCleaner()

    async def analyze(self, text: str, pages: list = None) -> dict[str, object]:
        """Reconstruit la structure du cours : titres / sous-titres / contenu, slide
        par slide, avec les images de chaque slide rattachées à sa section.

        Par défaut, on utilise une reconstruction DÉTERMINISTE (fidèle et
        complète, sans risque de sur-synthèse ni d'hallucination du modèle),
        basée sur les titres détectés par la taille de police et sur les images
        de chaque page. L'analyse par LLM reste disponible en option.
        """
        if pages:
            if settings.use_llm_structure and settings.enable_ocr_improvement:
                try:
                    return await self._analyze_via_ollama(pages)
                except Exception as e:
                    logger.warning("ollama_structure_analysis_failed_falling_back", error=str(e))
            return self._build_structure_from_pages(pages)

        return self._analyze_regex(text, pages)

    # ── Reconstruction déterministe (chemin par défaut) ───────────────
    def _build_structure_from_pages(self, pages: list) -> dict[str, object]:
        chapters: list[Chapter] = []
        definitions: list[TextBlock] = []
        lists: list[TextBlock] = []
        tables: list[TextBlock] = []
        examples: list[TextBlock] = []
        structured_content: list[TextBlock] = []

        current_ch: Chapter | None = None
        current_sub: Chapter | None = None

        def ensure_chapter(title: str, page_images: list) -> Chapter:
            nonlocal current_ch, current_sub
            # Fusionne les slides successifs partageant le même titre (ex: "… (suite)")
            base = title.rstrip(" .").lower().removesuffix("(suite)").strip()
            if chapters and base and chapters[-1].title.rstrip(" .").lower().startswith(base[:40]):
                current_ch = chapters[-1]
            else:
                current_ch = Chapter(
                    title=title or "Section",
                    order=len(chapters) + 1,
                    content="",
                    summary="",
                    important_points=[],
                    subchapters=[],
                    images=[],
                )
                chapters.append(current_ch)
            current_sub = None
            return current_ch

        # Sous-chapitres "Introduction" créés automatiquement : (parent, sous-
        # chapitre, bloc de titre). Permet de les défaire proprement à la fin
        # quand ils se révèlent inutiles (voir `_merge_lone_intro_subchapters`).
        auto_intros: list[tuple[Chapter, Chapter, TextBlock]] = []
        # Visuels rencontrés AVANT le moindre titre (page de garde) : mis de
        # côté puis rattachés au premier vrai chapitre, juste après son titre.
        pending_images: list[TextBlock] = []

        def flush_pending_images(target: Chapter) -> None:
            """Verse dans `target` les visuels mis de côté avant tout titre."""
            if not pending_images:
                return
            for block in pending_images:
                structured_content.append(block)
                for img in block.images:
                    if img not in target.images:
                        target.images.append(img)
            pending_images.clear()

        def layout_of(el: dict) -> dict:
            """Champs de disposition à recopier sur le bloc.

            Deux informations distinctes, à ne pas confondre :

            - `layout_row` / `layout_col` : l'élément fait partie d'une rangée
              « côte à côte » reconstituée depuis la géométrie de la page
              (voir `_group_side_by_side`). Absents pour un élément en flux
              vertical normal.
            - `layout_width` / `layout_left` : taille et alignement d'origine
              d'un VISUEL, en fractions de la largeur de page. Présents pour
              tout visuel, rangée ou pas — c'est ce qui permet de le rendre à
              la taille et à l'emplacement qu'il avait dans le PDF.
            """
            fields: dict = {}
            for name in ("layout_row", "layout_col", "layout_width", "layout_left"):
                value = el.get(name)
                if value is not None:
                    fields[name] = value
            return fields

        def ensure_orphan_subchapter(page_images: list, page_num: int) -> Chapter:
            """Un contenu (paragraphe, image, tableau…) qui arrive alors
            qu'AUCUN sous-titre n'a encore été rencontré dans le chapitre
            courant — le tout premier contenu d'un chapitre, ou un contenu
            orphelin avant la toute première vraie sous-section — ouvre
            désormais un sous-chapitre "Introduction" explicite au lieu de
            rester rattaché en vrac au chapitre parent sans aucun titre de
            sous-section propre. Une fois ce sous-chapitre ouvert, tout
            contenu suivant qui n'a toujours pas sa PROPRE sous-section
            continue normalement de s'y ajouter (`current_sub` reste le
            même) — jusqu'à la prochaine VRAIE ligne de niveau 2, qui ouvre
            alors une nouvelle sous-section comme d'habitude. S'applique
            aussi bien à un cours à plusieurs chapitres (chaque chapitre a sa
            propre "Introduction" si besoin) qu'à un simple article dont le
            "chapitre" détecté n'est en réalité que le titre du document.
            """
            nonlocal current_ch, current_sub
            if current_ch is None:
                current_ch = ensure_chapter("Introduction", page_images)
            # Le contenu d'OUVERTURE d'un chapitre (avant son premier vrai
            # sous-titre) reste rattaché au CHAPITRE lui-même, et n'ouvre PLUS
            # un sous-chapitre fabriqué « Introduction ». Ce dernier séparait le
            # titre de son propre contenu : le titre restait seul sur une
            # diapositive, tandis que le contenu attendu partait sur la
            # diapositive SUIVANTE, intitulée « Introduction » (bug récurrent,
            # observé 16 fois sur un cours réel). Le garde-fou
            # `_merge_lone_intro_subchapters` ne suffisait pas : il échouait dès
            # qu'un titre se répétait (plusieurs « Introduction ») ou qu'un vrai
            # sous-titre suivait. Dès qu'un VRAI sous-titre (niveau 2) a ouvert
            # `current_sub`, le contenu suivant continue de s'y ranger.
            flush_pending_images(current_ch)
            return current_sub if current_sub is not None else current_ch

        for page in pages:
            page_images = list(page.images)
            stream = self._element_stream(page)

            for el in stream:
                kind = el.get("kind")

                if kind == "image":
                    img = el.get("image")
                    if not img:
                        continue
                    # Images de la page de garde arrivant AVANT tout titre
                    # (logos, bandeau, illustration de couverture) : elles ne
                    # doivent pas inventer un chapitre. Sur une page de garde,
                    # les visuels précèdent presque toujours le titre dans
                    # l'ordre de lecture ; le chapitre « Introduction » ainsi
                    # créé devenait le PREMIER chapitre du cours, donc son
                    # titre — d'où un cours entier intitulé « Introduction »
                    # alors que son vrai titre figurait juste en dessous.
                    # Ces images sont mises de côté et rattachées au premier
                    # vrai chapitre, juste après son titre.
                    if current_ch is None:
                        pending_images.append(
                            TextBlock(type="image", title=None, content="",
                                      page=page.page_number, images=[img],
                                      **layout_of(el))
                        )
                        continue
                    target = ensure_orphan_subchapter(page_images, page.page_number)
                    # Déjà présente dans cette section -> on ne la répète pas.
                    if img in target.images:
                        continue
                    # Image placée à sa position réelle dans le slide.
                    structured_content.append(
                        TextBlock(type="image", title=None, content="", page=page.page_number,
                                  images=[img], **layout_of(el))
                    )
                    target.images.append(img)
                    continue

                if kind == "formula":
                    img = el.get("image")
                    target = ensure_orphan_subchapter(page_images, page.page_number)
                    if img and img in target.images:
                        continue
                    structured_content.append(
                        TextBlock(type="formula", title="Formule", content="[Formule]",
                                  page=page.page_number, images=[img] if img else [],
                                  **layout_of(el))
                    )
                    if img:
                        target.images.append(img)
                    continue

                if kind == "table":
                    # Tableau détecté par grille de lignes réelle (pas un simple
                    # indice textuel) : recadré tel quel en image pour ne perdre
                    # aucune cellule ni alignement (règle : ne jamais reconstruire
                    # approximativement un tableau complexe).
                    img = el.get("image")
                    target = ensure_orphan_subchapter(page_images, page.page_number)
                    if img and img in target.images:
                        continue
                    structured_content.append(
                        TextBlock(type="table", title="Tableau", content="[Tableau]",
                                  page=page.page_number, images=[img] if img else [],
                                  **layout_of(el))
                    )
                    if img:
                        target.images.append(img)
                    continue

                if kind == "box":
                    # Encadré (défini/exemple/remarque/attention, à fond coloré
                    # OU à bordure seule) recadré en image : on préserve son RÔLE
                    # sémantique dans le type/titre du bloc plutôt que de le
                    # traiter comme une simple image générique.
                    img = el.get("image")
                    role = el.get("role") or "box"
                    role_labels = {
                        "definition": "Définition", "example": "Exemple",
                        "remark": "Remarque", "warning": "Attention", "box": "Encadré",
                    }
                    b_type = role if role in ("definition", "example") else "box"
                    title = role_labels.get(role, "Encadré")
                    target = ensure_orphan_subchapter(page_images, page.page_number)
                    if img and img in target.images:
                        continue
                    structured_content.append(
                        TextBlock(type=b_type, title=title, content=f"[{title}]",
                                  page=page.page_number, images=[img] if img else [],
                                  **layout_of(el))
                    )
                    if img:
                        target.images.append(img)
                    continue

                # Élément textuel
                clean = (el.get("text") or "").strip()
                level = el.get("level", 0)
                if not clean:
                    continue

                if level == 1:
                    ensure_chapter(clean, page_images)
                    structured_content.append(
                        TextBlock(type="chapter_title", title=clean, content=clean,
                                  page=page.page_number, images=[])
                    )
                    # Les visuels de la page de garde retrouvent ici leur
                    # place : juste APRÈS le titre qu'ils accompagnent.
                    flush_pending_images(current_ch)

                elif level == 2:
                    if current_ch is None:
                        ensure_chapter("Introduction", page_images)
                    flush_pending_images(current_ch)
                    current_sub = Chapter(
                        title=clean,
                        order=len(current_ch.subchapters) + 1,
                        content="",
                        summary="",
                        important_points=[],
                        subchapters=[],
                        images=[],
                    )
                    current_ch.subchapters.append(current_sub)
                    structured_content.append(
                        TextBlock(type="subchapter_title", title=clean, content=clean,
                                  page=page.page_number, images=[])
                    )

                else:
                    target = ensure_orphan_subchapter(page_images, page.page_number)
                    target.content = (target.content + "\n" + clean).strip() if target.content else clean

                    b_type, block = self._classify_line(
                        clean, page.page_number, [],
                        indent_level=el.get("indent_level", 0), is_bold=bool(el.get("bold", False)),
                        is_list=el.get("is_list"), marker=el.get("marker"),
                        bold_ranges=el.get("bold_ranges"),
                    )
                    for field, value in layout_of(el).items():
                        setattr(block, field, value)
                    structured_content.append(block)
                    if b_type == "definition":
                        definitions.append(block)
                    elif b_type == "list":
                        lists.append(block)
                    elif b_type == "table":
                        tables.append(block)
                    elif b_type == "example":
                        examples.append(block)
                    if b_type != "formula":
                        target.important_points.append(clean)

            # Filet de sécurité : rattache les images du slide non déjà placées.
            for section in (current_ch, current_sub):
                if section is None:
                    continue
                for img in page_images:
                    if img not in section.images:
                        section.images.append(img)

        if not chapters:
            full_text = "\n\n".join(p.text for p in pages)
            chapters = [Chapter(title="Contenu principal", order=1, content=full_text[:6000],
                                summary="", important_points=[], subchapters=[],
                                images=list(pages[0].images) if pages else [])]
        # Filet de sécurité : un document sans le moindre titre ni texte (que
        # des visuels) laisserait sinon ces visuels en attente, donc perdus.
        flush_pending_images(chapters[0])

        # Un titre de diapositive ne doit jamais rester seul sur une diapositive
        # vide pendant que son contenu part sous un "Introduction" suivant.
        structured_content = self._merge_lone_intro_subchapters(
            auto_intros, structured_content
        )

        # Résumé de section = début du contenu (le contenu complet reste dans .content)
        for ch in chapters:
            ch.summary = (ch.content[:300] + "…") if len(ch.content) > 300 else (ch.content or ch.title)
            for sub in ch.subchapters:
                sub.summary = (sub.content[:200] + "…") if len(sub.content) > 200 else (sub.content or sub.title)

        # Contrôle qualité final (règle 10) : filet de sécurité global anti-
        # répétition, au cas où un paragraphe identique aurait échappé au
        # retrait des en-têtes/pieds de page (ex. répété au sein d'une même
        # page par une erreur de mise en page). N'affecte jamais les images,
        # formules, tableaux ou titres, qui peuvent légitimement se répéter.
        structured_content = self._dedupe_structured_content(structured_content)

        all_text = "\n\n".join(p.text for p in pages)
        return {
            "title": self._cover_title(pages) or self._pick_course_title(chapters),
            "chapters": chapters,
            "definitions": definitions[:100],
            "lists": lists[:200],
            "tables": tables[:60],
            "examples": examples[:100],
            "structured_content": structured_content[:1000],
            "important_concepts": self._important_concepts(all_text),
        }

    @staticmethod
    def _cover_title(pages) -> str:
        """Titre du cours lu sur sa PREMIÈRE page : le titre de plus haut niveau,
        et à niveau égal le plus haut placé.

        Le premier chapitre ne suffit pas : sur une couverture, le titre du
        document est souvent repéré comme simple sous-titre (même police que
        les titres de diapositives), et le cours prenait alors le titre de la
        diapositive suivante (« Performance and evaluation » au lieu de
        « Evaluation of opinion detection systems »). Mesuré sur 24 cours.
        """
        if not pages:
            return ""
        fabriques = {"introduction", "contenu principal", "section", "plan", "sommaire"}
        heads = [
            el for el in (getattr(pages[0], "elements", None) or [])
            if el.get("kind") == "heading" and el.get("level") in (1, 2)
            and sum(ch.isalpha() for ch in (el.get("text") or "")) >= 3
            and (el.get("text") or "").strip().lower() not in fabriques
        ]
        if not heads:
            return ""
        best = min(heads, key=lambda el: (el.get("level", 2), float(el.get("y", 0.0))))
        return (best.get("text") or "").strip()

    @staticmethod
    def _pick_course_title(chapters: list) -> str:
        """Titre du cours : le premier titre de chapitre RÉEL du document.

        Les titres fabriqués par le pipeline lui-même — « Introduction »,
        créé pour nommer une section d'ouverture sans intitulé propre, et
        « Contenu principal », créé en dernier recours — ne sont pas des
        titres du document : les retenir donnait un cours entier intitulé
        « Introduction » alors que son vrai titre figurait juste en dessous,
        relégué au rang de simple contenu de la première diapositive.

        On ne les écarte que s'il existe un titre réel ailleurs : un document
        qui n'en contient véritablement aucun conserve le repli habituel,
        plutôt que de se retrouver sans titre du tout.
        """
        fabriques = {"introduction", "contenu principal", "section"}
        for chapter in chapters:
            titre = (chapter.title or "").strip()
            if titre and titre.lower() not in fabriques:
                return titre
        return (chapters[0].title if chapters else "Cours") or "Cours"

    @staticmethod
    def _merge_lone_intro_subchapters(
        auto_intros: list[tuple[Chapter, Chapter, TextBlock]],
        blocks: list[TextBlock],
    ) -> list[TextBlock]:
        """Remonte dans son chapitre le sous-chapitre "Introduction" créé
        automatiquement lorsqu'il en est le SEUL sous-chapitre.

        Le sous-chapitre "Introduction" automatique sert à nommer la section
        d'ouverture d'un chapitre qui commence par du contenu AVANT son premier
        vrai sous-titre (cas d'un article : titre de couverture, puis quelques
        paragraphes d'accroche, puis le premier intertitre). Il n'a de sens que
        s'il COEXISTE avec de vraies sous-sections, qu'il permet alors de
        distinguer.

        Sur un cours en diapositives, chaque titre de diapositive devient un
        chapitre dont le contenu suit immédiatement, sans aucun autre
        sous-titre : l'"Introduction" automatique séparait alors le titre de
        son propre contenu, produisant une diapositive ne contenant QUE le
        titre, suivie d'une seconde diapositive intitulée "Introduction"
        portant le contenu réellement attendu sous le titre d'origine.

        On ne défait donc ce sous-chapitre que dans ce cas précis — il est le
        seul du chapitre, donc il ne distingue rien de rien : son contenu, ses
        points clés et ses images remontent dans le chapitre, et son bloc de
        titre est retiré du flux. Un chapitre possédant de VRAIES sous-sections
        conserve son "Introduction" à l'identique.
        """
        removed: set[int] = set()
        for chapter, sub, block in auto_intros:
            if len(chapter.subchapters) != 1 or chapter.subchapters[0] is not sub:
                continue
            if chapter.content:
                chapter.content = (chapter.content + "\n" + sub.content).strip()
            else:
                chapter.content = sub.content
            for point in sub.important_points:
                if point not in chapter.important_points:
                    chapter.important_points.append(point)
            for img in sub.images:
                if img not in chapter.images:
                    chapter.images.append(img)
            chapter.subchapters = []
            removed.add(id(block))
        if not removed:
            return blocks
        return [b for b in blocks if id(b) not in removed]

    @staticmethod
    def _dedupe_structured_content(blocks: list[TextBlock]) -> list[TextBlock]:
        """Supprime les blocs de texte STRICTEMENT dupliqués (même contenu
        normalisé) qui auraient échappé au retrait des en-têtes/pieds de page,
        sans jamais toucher aux images/formules/tableaux/encadrés (qui peuvent
        légitimement réapparaître visuellement) ni aux titres de chapitre/
        sous-chapitre (déjà fusionnés séparément par `ensure_chapter`).
        """
        seen: set[str] = set()
        result: list[TextBlock] = []
        skip_types = {"image", "formula", "table", "box", "chapter_title", "subchapter_title"}
        for b in blocks:
            if b.type in skip_types:
                result.append(b)
                continue
            norm = " ".join((b.content or "").split()).strip().lower()
            # Seuil de longueur : ne jamais supprimer un court élément de liste
            # légitimement répété (ex. "Oui" / "-" dans plusieurs listes).
            if norm and len(norm) > 15:
                if norm in seen:
                    continue
                seen.add(norm)
            result.append(b)
        return result

    def _element_stream(self, page) -> list[dict]:
        """Flux d'éléments d'une page (texte/images/formules) dans l'ordre visuel.

        Utilise page.elements (positions réelles) si disponible ; sinon reconstruit
        depuis le texte (compatibilité images/PDF sans positions).
        """
        elements = getattr(page, "elements", None)
        if elements:
            return elements
        stream: list[dict] = []
        for raw in [ln for ln in page.text.splitlines() if ln.strip()]:
            if raw.strip() == "[Formule]":
                stream.append({"kind": "formula", "image": None})
                continue
            level, clean = self._line_level(raw)
            stream.append({"kind": "heading" if level else "text", "text": clean, "level": level})
        # Images de la page en fin (pas de position disponible).
        for img in getattr(page, "images", []) or []:
            stream.append({"kind": "image", "image": img})
        return stream

    def _line_level(self, line: str) -> tuple[int, str]:
        """Retourne (niveau, texte_nettoyé). Niveau 1 = titre, 2 = sous-titre, 0 = corps."""
        s = line.strip()
        if s.startswith("## "):
            return 2, s[3:].strip()
        if s.startswith("# "):
            return 1, s[2:].strip()
        # Fallback pour le texte OCR sans balise de taille de police
        if re.match(r"^(chapter|chapitre)\s+\d+", s, re.IGNORECASE):
            return 1, s.lstrip("# ").strip()
        if re.match(r"^\d+\.\d+[\).]?\s+\S", s):
            return 2, s.strip()
        if re.match(r"^\d+[\).]\s+\S", s) and len(s) <= 90:
            return 1, s.strip()
        return 0, s

    def _classify_line(
        self, line: str, page_num: int, page_images: list,
        indent_level: int = 0, is_bold: bool = False,
        is_list: bool | None = None, marker: str | None = None,
        bold_ranges: list | None = None,
    ) -> tuple[str, TextBlock]:
        ranges = bold_ranges or []
        if line.strip() == "[Formule]":
            return "formula", TextBlock(type="formula", title="Formule", content="[Formule]",
                                        page=page_num, images=list(page_images))
        if self.DEFINITION_PATTERN.search(line):
            return "definition", TextBlock(type="definition", title="Définition", content=line,
                                           page=page_num, images=list(page_images), is_bold=is_bold,
                                           bold_ranges=ranges)
        # `is_list` vient du pipeline d'extraction (glyphe détecté ou
        # numérotation repérée à la source) : un signal explicite, plus fiable
        # qu'une simple relecture du texte, qui ne fabrique ni ne rate jamais
        # un marqueur. Repli sur `LIST_PATTERN` (ancien comportement) UNIQUEMENT
        # quand ce signal n'est pas disponible (ex. chemin OCR/texte brut).
        list_detected = is_list if is_list is not None else bool(self.LIST_PATTERN.match(line))
        if list_detected:
            if is_list is not None:
                # Déjà nettoyé à la source : `line` ne contient plus le
                # glyphe (conservé séparément dans `marker`) ni de préfixe
                # générique -> rien à retirer ici.
                cleaned = line
            else:
                # Retire le marqueur de puce SYMBOLIQUE ("- ", "• ") du contenu
                # affiché : le frontend ajoute déjà son propre repère visuel de
                # puce (indenté selon `indent_level`) -> le garder dans le texte
                # produisait un double marqueur ("• - Texte"). Un marqueur
                # NUMÉROTÉ ("1) ", "2. ") n'est volontairement PAS retiré : la
                # numérotation d'origine du cours doit rester visible telle quelle.
                cleaned = self._BULLET_MARKER_RE.sub("", line, count=1).strip()
            return "list", TextBlock(type="list", content=cleaned or line, page=page_num,
                                     images=list(page_images), indent_level=indent_level, is_bold=is_bold,
                                     marker=marker, bold_ranges=ranges)
        if self.TABLE_PATTERN.search(line):
            return "table", TextBlock(type="table", content=line, page=page_num, images=list(page_images))
        if self.EXAMPLE_PATTERN.search(line):
            return "example", TextBlock(type="example", title="Exemple", content=line,
                                        page=page_num, images=list(page_images), is_bold=is_bold,
                                        bold_ranges=ranges)
        return "paragraph", TextBlock(type="paragraph", content=line, page=page_num,
                                      images=list(page_images), is_bold=is_bold, bold_ranges=ranges)

    async def _analyze_via_ollama(self, pages: list) -> dict[str, object]:
        chapters: list[Chapter] = []
        definitions: list[TextBlock] = []
        lists: list[TextBlock] = []
        tables: list[TextBlock] = []
        examples: list[TextBlock] = []
        structured_content: list[TextBlock] = []
        
        current_chapter: Chapter | None = None
        current_subchapter: Chapter | None = None
        
        page_images_map = {page.page_number: page.images for page in pages}
        
        for page in pages:
            page_text = page.text.strip()
            if not page_text:
                continue
            
            blocks = await self._get_blocks_from_ollama(page_text)
            page_images = page_images_map.get(page.page_number, [])
            
            for block_data in blocks:
                b_type = block_data.get("type", "paragraph")
                b_title = block_data.get("title", "")
                b_content = block_data.get("content", "").strip()
                if not b_content:
                    continue
                
                block = TextBlock(
                    type=b_type,
                    title=b_title,
                    content=b_content,
                    page=page.page_number,
                    confidence=page.confidence,
                    # Chaque bloc porte les images de SA page => association correcte
                    # de chaque schéma/graphique à la bonne section.
                    images=list(page_images),
                )
                structured_content.append(block)
                
                if b_type == "definition":
                    definitions.append(block)
                elif b_type == "list":
                    lists.append(block)
                elif b_type == "table":
                    tables.append(block)
                elif b_type == "example":
                    examples.append(block)
                
                if b_type == "chapter_title":
                    current_chapter = Chapter(
                        title=b_content.lstrip("# ").strip(),
                        order=len(chapters) + 1,
                        content=b_content,
                        summary="",
                        important_points=[],
                        subchapters=[],
                        images=list(page_images)
                    )
                    chapters.append(current_chapter)
                    current_subchapter = None
                    
                elif b_type == "subchapter_title":
                    sub_ch = Chapter(
                        title=b_content.lstrip("# ").strip(),
                        order=len(current_chapter.subchapters) + 1 if current_chapter else 1,
                        content=b_content,
                        summary="",
                        important_points=[],
                        subchapters=[],
                        images=list(page_images)
                    )
                    if current_chapter:
                        current_chapter.subchapters.append(sub_ch)
                        current_subchapter = sub_ch
                    else:
                        current_chapter = Chapter(
                            title="Introduction",
                            order=1,
                            content="",
                            summary="",
                            important_points=[],
                            subchapters=[sub_ch],
                            images=list(page_images)
                        )
                        chapters.append(current_chapter)
                        current_subchapter = sub_ch
                else:
                    target = current_subchapter if current_subchapter else current_chapter
                    if target:
                        if target.content:
                            target.content += "\n\n" + b_content
                        else:
                            target.content = b_content
                        
                        # On conserve les points clés SANS filtrer les éléments
                        # courts (les listes à puces sont souvent < 80 caractères
                        # et étaient auparavant perdues => cours "résumé" à ~10 pts).
                        if b_type in ["definition", "example", "list", "table"] or len(b_content) > 40:
                            target.important_points.append(b_content)
                        
                        for img in page_images:
                            if img not in target.images:
                                target.images.append(img)
        
        if not chapters:
            full_text = "\n\n".join(page.text for page in pages)
            chapters = [Chapter(
                title="Contenu principal",
                order=1,
                content=full_text[:6000],
                summary="Introduction du cours",
                important_points=[],
                subchapters=[],
                images=page_images_map.get(1, [])
            )]
            
        for ch in chapters:
            ch.summary = ch.content[:400] + "..." if ch.content else ch.title
            for sub in ch.subchapters:
                sub.summary = sub.content[:300] + "..." if sub.content else sub.title
                
        all_text = "\n\n".join(page.text for page in pages)
        important_concepts = self._important_concepts(all_text)
        title = chapters[0].title if chapters else "Cours analysé par IA"
        
        return {
            "title": title,
            "chapters": chapters,
            "definitions": definitions[:50],
            "lists": lists[:80],
            "tables": tables[:30],
            "examples": examples[:50],
            "structured_content": structured_content[:500],
            "important_concepts": important_concepts,
        }

    async def _get_blocks_from_ollama(self, text: str) -> list[dict]:
        url = f"{settings.ollama_base_url.rstrip('/')}/api/generate"
        payload = {
            "model": settings.ollama_model,
            "system": SYSTEM_PROMPT,
            "prompt": f"Structure cette page de cours :\n\"\"\"\n{text}\n\"\"\"",
            "stream": False,
            "format": "json",
            "options": {
                "temperature": 0.1,
                # num_ctx : la page entière doit tenir dans le contexte, sinon la
                # fin de page est ignorée (perte de paragraphes).
                "num_ctx": settings.ollama_num_ctx,
                # num_predict : sans ça, le JSON est coupé à 128 tokens => parsing
                # en échec => toute la page retombe en un seul paragraphe et la
                # structure (titres, listes, tableaux) est perdue.
                "num_predict": settings.ollama_num_predict,
            }
        }
        try:
            async with httpx.AsyncClient(timeout=float(settings.ollama_timeout)) as client:
                res = await client.post(url, json=payload)
                res.raise_for_status()
                data = res.json()
                blocks_text = data.get("response", "").strip()
                blocks = self._parse_blocks_json(blocks_text)
                if blocks:
                    return blocks
                logger.warning("empty_or_invalid_blocks_json", preview=blocks_text[:120])
                return [{"type": "paragraph", "title": None, "content": text}]
        except Exception as e:
            logger.warning("failed_to_get_blocks_from_ollama", error=str(e))
            return [{"type": "paragraph", "title": None, "content": text}]

    @staticmethod
    def _parse_blocks_json(raw: str) -> list[dict]:
        """Extrait une liste de blocs depuis la réponse du modèle de façon robuste.

        Gère les cas où le modèle renvoie un objet {"blocks": [...]} ou {"...": [...]}
        au lieu d'un tableau JSON pur, ou entoure le JSON de texte.
        """
        if not raw:
            return []
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            # Récupère le premier tableau JSON présent dans la chaîne.
            start = raw.find("[")
            end = raw.rfind("]")
            if start != -1 and end > start:
                try:
                    parsed = json.loads(raw[start : end + 1])
                except json.JSONDecodeError:
                    return []
            else:
                return []

        if isinstance(parsed, list):
            return [b for b in parsed if isinstance(b, dict)]
        if isinstance(parsed, dict):
            # format:json renvoie parfois un objet enveloppant le tableau.
            for value in parsed.values():
                if isinstance(value, list) and value and isinstance(value[0], dict):
                    return value
            # Sinon, l'objet est peut-être lui-même un bloc unique.
            if "content" in parsed or "type" in parsed:
                return [parsed]
        return []

    def _analyze_regex(self, text: str, pages: list = None) -> dict[str, object]:
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        title = self._detect_title(lines)
        chapters = self._build_chapters(lines, text, pages)
        blocks = self._extract_blocks(lines, pages)
        important_concepts = self._important_concepts(text)
        return {
            "title": title,
            "chapters": chapters,
            "definitions": blocks["definitions"],
            "lists": blocks["lists"],
            "tables": blocks["tables"],
            "examples": blocks["examples"],
            "structured_content": blocks["structured_content"],
            "important_concepts": important_concepts,
        }

    def _detect_title(self, lines: list[str]) -> str:
        candidates = [line for line in lines[:20] if 8 <= len(line) <= 120]
        if not candidates:
            return "Cours analyse par IA"
        return max(candidates[:8], key=lambda item: (sum(ch.isupper() for ch in item), -len(item)))

    def _is_heading(self, line: str) -> bool:
        if line.startswith("# ") or line.startswith("## ") or line.startswith("### "):
            return True
        if any(pattern.match(line) for pattern in self.HEADING_PATTERNS):
            return True
        words = line.split()
        return 2 <= len(words) <= 10 and len(line) <= 90 and line[:1].isupper() and not line.endswith(".")

    def _build_chapters(self, lines: list[str], full_text: str, pages: list = None) -> list[Chapter]:
        # On travaille page par page pour associer à chaque chapitre les images
        # de la/les page(s) dont son contenu provient (au lieu des images de la
        # seule page 1 qui étaient auparavant collées à tous les chapitres).
        page_line_map = self._lines_with_page(lines, pages)

        chapters: list[Chapter] = []
        current: Chapter | None = None

        def flush() -> None:
            if current and (current.content.strip() or current.important_points):
                chapters.append(current)

        for line, page_images in page_line_map:
            if self._is_heading(line):
                flush()
                current = Chapter(
                    title=line.lstrip("# ").strip(),
                    order=len(chapters) + 1,
                    content="",
                    summary=line.lstrip("# ").strip(),
                    important_points=[],
                    subchapters=[],
                    images=list(page_images),
                )
            elif current is not None:
                current.content = (current.content + " " + line).strip()
                for img in page_images:
                    if img not in current.images:
                        current.images.append(img)
        flush()

        if not chapters:
            first_images = pages[0].images if pages else []
            chapters = [Chapter(
                title="Contenu principal",
                order=1,
                content=full_text[:6000],
                summary="Introduction",
                important_points=[],
                subchapters=[],
                images=list(first_images),
            )]

        return chapters[:20]

    @staticmethod
    def _lines_with_page(lines: list[str], pages: list = None) -> list[tuple[str, list[str]]]:
        """Associe chaque ligne aux images de sa page d'origine."""
        if not pages:
            return [(line, []) for line in lines]
        pairs: list[tuple[str, list[str]]] = []
        for page in pages:
            page_lines = [ln.strip() for ln in page.text.splitlines() if ln.strip()]
            for ln in page_lines:
                pairs.append((ln, page.images))
        return pairs or [(line, []) for line in lines]

    def _extract_blocks(self, lines: list[str], pages: list = None) -> dict[str, list[TextBlock]]:
        definitions: list[TextBlock] = []
        lists: list[TextBlock] = []
        tables: list[TextBlock] = []
        examples: list[TextBlock] = []
        structured_content: list[TextBlock] = []

        for line, page_images in self._lines_with_page(lines, pages):
            block = TextBlock(type="paragraph", content=line, images=list(page_images))
            if self.DEFINITION_PATTERN.search(line):
                block = TextBlock(type="definition", title="Definition", content=line, images=list(page_images))
                definitions.append(block)
            elif self.LIST_PATTERN.match(line):
                block = TextBlock(type="list", content=line, images=list(page_images))
                lists.append(block)
            elif self.TABLE_PATTERN.search(line):
                block = TextBlock(type="table", content=line, images=list(page_images))
                tables.append(block)
            elif self.EXAMPLE_PATTERN.search(line):
                block = TextBlock(type="example", title="Example", content=line, images=list(page_images))
                examples.append(block)
            structured_content.append(block)

        return {
            "definitions": definitions[:30],
            "lists": lists[:50],
            "tables": tables[:20],
            "examples": examples[:30],
            "structured_content": structured_content[:300],
        }

    def _important_concepts(self, text: str) -> list[str]:
        words = re.findall(r"\b[A-Za-zÀ-ÿ][A-Za-zÀ-ÿ\-]{4,}\b", text.lower())
        stopwords = {
            "cours", "avec", "dans", "pour", "plus", "cette", "sont", "that", "this", "with",
            "from", "have", "will", "your", "their", "about", "which", "these", "those",
        }
        counter = Counter(word for word in words if word not in stopwords)
        return [word for word, _ in counter.most_common(25)]
