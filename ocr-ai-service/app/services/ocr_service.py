from pathlib import Path

import pytesseract
from PIL import Image

from app.core.config import settings
from app.core.exceptions import OcrProcessingError
from app.core.logging import logger
from app.models.domain import ExtractedDocument, OcrPage
from app.services.language_service import LanguageService
from app.services.text_cleaner import TextCleaner
from app.services import progress_tracker
from app.services.ocr.metrics import MetricsMixin
from app.services.ocr.typography import TypographyMixin
from app.services.ocr.region_geometry import RegionGeometryMixin
from app.services.ocr.formulas import FormulaMixin
from app.services.ocr.visual_regions import VisualRegionMixin
from app.services.ocr.images import ImageMixin
from app.services.ocr.layout import LayoutMixin
from app.services.ocr.lines import LineAnalysisMixin
from app.services.ocr.ocr_fallback import OcrFallbackMixin
from app.services.ocr.headers import HeaderFooterMixin
from app.services.ocr.template_mask import TemplateMaskMixin


class OCRService(MetricsMixin, TypographyMixin, RegionGeometryMixin, FormulaMixin, VisualRegionMixin, ImageMixin, LayoutMixin, LineAnalysisMixin, OcrFallbackMixin, HeaderFooterMixin,
                 TemplateMaskMixin):
    """Extraction du texte et des images d'un document.

    Stratégie (par ordre de priorité) :
      1. PDF numérique  -> lecture directe de la couche texte native (exacte,
         aucune erreur de reconnaissance). C'est le cas des diapositives de cours.
      2. PDF scanné / image -> OCR Tesseract avec un prétraitement léger.
    Les en-têtes et pieds de page répétés sur toutes les pages sont retirés
    pour éviter les répétitions dans le texte final.
    """

    # Largeur minimale (en part de la largeur de page) accordée à un bloc de
    # TEXTE dont on reprend la position d'origine. La police de la diapositive
    # étant plus grande que celle du PDF, reprendre la largeur mesurée à
    # l'identique enfermerait parfois un paragraphe dans une colonne beaucoup
    # trop étroite : une ligne courte mesure peu de points dans le PDF alors
    # que le même texte, rendu plus grand, a besoin de place pour respirer.
    MIN_TEXT_WIDTH_RATIO = 0.30

    def __init__(self) -> None:
        if settings.tesseract_cmd:
            pytesseract.pytesseract.tesseract_cmd = settings.tesseract_cmd
        self.cleaner = TextCleaner()
        self.language_service = LanguageService()

    # ── API publique ──────────────────────────────────────────────────
    def extract_document(self, file_path: Path, mime_type: str = "",
                         keep_pdf_facts: bool = False) -> ExtractedDocument:
        """`keep_pdf_facts=True` : relève aussi, PENDANT la même lecture du PDF,
        les faits PyMuPDF utilisés par le document du lecteur (polices,
        positions, images d'origine). Ils sont rendus dans `pdf_facts` et le
        PDF n'a pas à être rouvert ; l'appelant les libère (`close()`)."""
        facts_out: list | None = [] if keep_pdf_facts else None
        try:
            course_id = file_path.parent.name
            if file_path.suffix.lower() == ".pdf":
                pages = self._process_pdf(file_path, course_id, facts_out)
            else:
                pages = self._process_image(file_path, course_id)

            # Retrait des en-têtes / pieds de page répétés (source de répétitions)
            self._strip_repeated_headers_footers(pages)

            # Contrôle qualité automatique avant de renvoyer le résultat (règle
            # 10) : journalise les anomalies (page anormalement courte, taux de
            # repli OCR élevé) pour diagnostiquer rapidement un résultat dégradé
            # sur un nouveau type de cours, sans bloquer le traitement.
            self._audit_pages(pages)

            raw_text = "\n\n".join(page.text for page in pages)
            cleaned_text = self.cleaner.clean(raw_text)
            language = self.language_service.detect_language(cleaned_text)
            return ExtractedDocument(
                filename=file_path.name,
                mime_type=mime_type,
                pages=pages,
                raw_text=raw_text,
                cleaned_text=cleaned_text,
                language=language,
                pdf_facts=facts_out[0] if facts_out else None,
            )
        except Exception as exc:
            for facts in facts_out or []:
                facts.close()
            raise OcrProcessingError(str(exc)) from exc

    # ── Traitement PDF ────────────────────────────────────────────────
    def _process_pdf(self, file_path: Path, course_id: str, facts_out: list | None = None) -> list[OcrPage]:
        import fitz  # PyMuPDF

        pages: list[OcrPage] = []
        facts = None
        if facts_out is not None:
            # Le PDF est lu en mémoire : le document peut rester ouvert pour le
            # document du lecteur sans verrouiller le fichier sur le disque.
            from app.services.course_document import PdfFacts

            doc = fitz.open(stream=Path(file_path).read_bytes(), filetype="pdf")
            facts = PdfFacts.collecting(doc, file_path)
        else:
            doc = fitz.open(file_path)
        img_dir = settings.results_dir / "images" / course_id
        img_dir.mkdir(parents=True, exist_ok=True)

        # Images de gabarit (logo, décor) : même xref répété sur beaucoup de pages
        # -> à IGNORER (ce sont ces logos qui polluaient l'extraction).
        template_xrefs = self._compute_template_xrefs(doc)
        # Taille de police du corps calculée sur TOUT le document : rend la
        # détection des titres/sous-titres cohérente d'un slide à l'autre. Sert
        # de référence par défaut, mais chaque page peut s'en écarter si son
        # gabarit diffère fortement (voir `_page_body_size` plus bas).
        body_size = self._global_body_size(doc)
        # Classement des tailles de titre sur TOUT le document : garantit
        # qu'un même style visuel de titre donne toujours le même niveau,
        # quelle que soit la page (voir `_global_heading_levels`).
        heading_levels = self._global_heading_levels(doc, body_size)
        # Empreintes des images déjà extraites (tout le document) : une image
        # identique n'est enregistrée/affichée QU'UNE SEULE fois -> plus de doublons.
        seen_hashes: dict[str, str] = {}
        # Pages lues par OCR : leurs titres sont classés après la boucle,
        # en comparant les tailles sur TOUTES les pages (voir
        # `_finish_ocr_pages`), comme la couche native le fait déjà.
        pending_ocr: list = []
        # Pages scannées (sans couche texte) : gabarit répété (logo, décors, pied de page)
        # repéré une fois pour tout le document et effacé avant l'OCR (template_mask.py).
        template = self._compute_template_mask(
            doc, [i for i in range(len(doc)) if len((doc[i].get_text() or "").strip()) < 10])

        handed_over = False
        try:
            for page_index in range(len(doc)):
                page = doc[page_index]
                page_num = page_index + 1
                if facts is not None:
                    # Faits du document du lecteur, relevés pendant CETTE lecture.
                    facts.add_page(page_index, page)
                # Progression affichée dans le backoffice (« page X sur N »).
                progress_tracker.report_page(page_num, len(doc))
                page_rect = page.rect
                page_width = page_rect.width or 1.0

                # On rend l'image de la page une seule fois (réutilisée pour les
                # crops d'images/formules et l'OCR de secours). PyMuPDF applique
                # déjà la rotation de la page -> fonctionne pour portrait/paysage
                # sans traitement particulier (règle : jamais de structure figée).
                page_pil = self._render_page(page, settings.pdf_dpi)

                # Zones à recadrer ENTIÈREMENT en une seule image (et dont le texte
                # interne est retiré du flux) : encadrés colorés OU à bordure
                # seule, tableaux à grille réelle, blocs "figure" (exemples/
                # schémas mêlant accolades, math et texte) et matrices/vecteurs.
                # TOUTES les zones détectées par les différents mécanismes sont
                # fusionnées ENSEMBLE (pas par mécanisme séparément) : si elles se
                # recoupent, ça ne doit JAMAIS produire plusieurs fragments d'un
                # même contenu, mais une seule image.
                whole_regions: list = []
                whole_roles: list[str | None] = []
                whole_items: list[tuple[str, float, float, str | None]] = []
                table_regions_final: list = []
                table_items: list[tuple[str, float, float, str | None]] = []
                math_regions: list = []
                math_items: list[tuple[str, float, float, str | None]] = []
                columns: list[tuple[float, float]] = [(0.0, page_width)]
                # Dimensions RÉELLEMENT AFFICHÉES de chaque visuel de la page
                # (chemin -> largeur/hauteur en points). Permet de reconstituer
                # la disposition d'origine quand texte et image sont côte à
                # côte (voir `_group_side_by_side`).
                render_sizes: dict[str, tuple[float, float]] = {}

                if settings.prefer_pdf_text_layer:
                    page_lines_for_regions = self._page_lines_with_bbox(page, body_size)

                    # Gabarit adaptatif : si la page utilise des tailles de police
                    # très différentes du reste du document (autre section/
                    # template), on se recale sur SA propre taille de corps
                    # plutôt que de rater ses titres/sous-titres.
                    #
                    # GARDE-FOU INDISPENSABLE : une page "pauvre" en texte (ex. un
                    # slide de titre de chapitre ne contenant QUE ce titre, très
                    # courant dans les cours académiques) verrait son propre corps
                    # de page calculé comme... la taille du titre lui-même (seul
                    # texte présent). Sans garde-fou, cette taille devenait alors la
                    # référence "corps" de la page -> le titre ne dépassait plus
                    # jamais le seuil (ratio = 1.0) et n'était donc plus JAMAIS
                    # détecté comme titre. On n'autorise le recalage par page que si
                    # elle contient un volume de texte suffisant pour que sa taille
                    # de corps soit statistiquement fiable (sinon on garde la
                    # référence globale du document, plus fiable).
                    page_char_count = sum(len(t) for t, _bbox, _hf in page_lines_for_regions)
                    page_body = self._page_body_size(page)
                    if (
                        page_body > 0 and body_size > 0 and page_char_count >= 200
                        and abs(page_body - body_size) / body_size > 0.4
                    ):
                        effective_body = page_body
                    else:
                        effective_body = body_size or page_body

                    # Fiabilité du signal "gras" sur cette page : de nombreux cours
                    # académiques générés par LaTeX (Beamer/Computer Modern)
                    # déclarent un indicateur "ForceBold" dans le descripteur de
                    # police pour améliorer le rendu à petite taille -> PyMuPDF
                    # signale ALORS TOUT le texte comme gras, même visuellement
                    # fin. Sans ce garde-fou, chaque puce de texte normal était
                    # promue à tort en sous-titre (une slide entière explosée en
                    # dizaines de "sous-chapitres" vides d'une seule ligne).
                    bold_reliable = self._page_bold_ratio(page) < 0.4

                    # Colonnes de lecture (1 ou plusieurs) détectées via le vide
                    # vertical (gouttière) entre blocs de texte -> l'ordre final
                    # suit alors "colonne par colonne", pas "ligne par ligne" (ce
                    # qui entrelace le texte de deux colonnes à tort).
                    columns = self._detect_columns(page_lines_for_regions, page_width)

                    # Les lignes de la page sont transmises : une zone colorée
                    # SANS texte à l'intérieur (flèche d'annotation, trait,
                    # cadre vide) n'est pas un encadré de cours.
                    box_regions = self._detect_box_regions(page, page_lines_for_regions)
                    bordered_box_regions = (
                        self._detect_bordered_box_regions(page, page_lines_for_regions)
                        if settings.detect_bordered_boxes else []
                    )
                    figure_regions = (
                        self._detect_figure_regions(page, effective_body, bold_reliable)
                        if settings.extract_math_as_image else []
                    )
                    raw_math_regions = (
                        self._detect_math_regions(page, page_lines_for_regions)
                        if settings.extract_math_as_image else []
                    )
                    table_regions_raw = (
                        self._detect_table_regions(page) if settings.extract_grid_tables else []
                    )
                    # Planche annotée de flèches : illustration + flèches +
                    # libellés forment UN tout indissociable (voir la méthode).
                    arrow_regions = self._detect_arrow_annotated_regions(
                        page, page_lines_for_regions
                    )

                    box_like = box_regions + bordered_box_regions
                    # La planche annotée rejoint les régions « figure » : elle
                    # est ainsi recadrée en une seule image ET son texte est
                    # retiré du flux, sans autre intervention. Les encadrés
                    # plus petits qu'elle contient sont écartés juste après
                    # par `_drop_contained_regions`, évitant tout doublon.
                    figure_like = box_like + figure_regions + arrow_regions

                    merged_all = self._cluster_rects(
                        figure_like + raw_math_regions + table_regions_raw, margin=12.0
                    )
                    merged_all = self._drop_contained_regions(merged_all)
                    # Filet de sécurité par CONTENU : si une région (ex. une
                    # deuxième paire de crochets fantôme) contient uniquement du
                    # texte déjà présent dans une région plus grande, elle est
                    # redondante même si les deux rectangles ne se chevauchent
                    # pas géométriquement -> on la supprime.
                    merged_all = self._drop_content_duplicate_regions(merged_all, page_lines_for_regions)

                    # Priorité de classification : TABLEAU > ENCADRÉ/FIGURE > FORMULE.
                    # Un tableau ou un encadré/figure assez grand (plusieurs
                    # rangées) s'affiche en PLEINE TAILLE. Une simple formule
                    # isolée courte (une ligne, ex: "E = mc²") reste en petit
                    # encart ("math") — sans cette distinction, un TABLEAU entier
                    # hérite à tort du style compact d'une formule et ressort
                    # minuscule.
                    for region in merged_all:
                        came_from_table = any(
                            self._overlap_ratio(region, r) > 0.3 for r in table_regions_raw
                        )
                        came_from_box = any(
                            self._overlap_ratio(region, r) > 0.3 for r in box_like
                        )
                        came_from_figure = any(
                            self._overlap_ratio(region, r) > 0.3 for r in figure_like
                        )
                        is_multirow = region.height > 45.0 and region.width > 40.0
                        if came_from_table:
                            table_regions_final.append(region)
                        elif came_from_figure or is_multirow:
                            whole_regions.append(region)
                            role = self._infer_box_role(region, page_lines_for_regions) if came_from_box else None
                            whole_roles.append(role)
                        else:
                            math_regions.append(region)

                    whole_items = self._crop_regions(
                        page, page_pil, whole_regions, img_dir, course_id, page_num, "figure",
                        seen_hashes, roles=whole_roles, render_sizes=render_sizes,
                    )
                    table_items = self._crop_regions(
                        page, page_pil, table_regions_final, img_dir, course_id, page_num, "table",
                        seen_hashes, render_sizes=render_sizes,
                    )
                    math_items = self._crop_regions(
                        page, page_pil, math_regions, img_dir, course_id, page_num, "math",
                        seen_hashes, render_sizes=render_sizes,
                    )
                else:
                    effective_body = body_size
                    bold_reliable = True

                # Lignes de texte (titre/sous-titre/corps) avec position, dans
                # l'ORDRE DE LECTURE réel (colonne par colonne, puis haut->bas).
                # Le texte situé DANS un bloc/encadré/tableau est retiré du flux
                # (il est déjà présent dans l'image correspondante).
                lines: list[dict] = []
                if settings.prefer_pdf_text_layer:
                    text_exclusion_regions = whole_regions + table_regions_final
                    lines = self._parse_lines(
                        page, effective_body, math_regions, text_exclusion_regions, columns,
                        bold_reliable, heading_levels, global_body_size=body_size,
                    )
                    native_text = self._text_from_lines(lines)
                else:
                    native_text = ""

                # Images raster embarquées de la page (avec position x/y).
                raster_items = self._extract_page_images(
                    doc, page, page_num, page_pil, img_dir, course_id, template_xrefs,
                    seen_hashes, render_sizes,
                    skip_regions=whole_regions + table_regions_final,
                )

                # La couche texte native est-elle exploitable ?
                #
                # Une couche texte native, MÊME COURTE, est EXACTE : elle prime
                # dès que la page en possède une vraie. L'OCR (`_ocr_image`) ne
                # sert que de repli pour une page SANS couche texte exploitable
                # (réellement SCANNÉE : `page.get_text()` ~ vide).
                #
                # Comparer la LONGUEUR du texte natif à un seuil fixe (60)
                # envoyait à tort les slides pauvres en texte vers l'OCR : une
                # slide de transition (« La suite » / « Jobs/builds distribués ! »,
                # ~35-47 car.) passait sous le seuil, sa couche native exacte
                # était jetée, et l'OCR — qui lit le gros titre central mais rate
                # le petit titre du haut — perdait « La suite ». On teste donc la
                # PRÉSENCE d'une couche texte (page non scannée), pas un volume
                # arbitraire : `min_chars_for_text_layer` ne sert plus que de
                # plafond au petit plancher « la page a une couche texte ».
                raw_text_layer_len = len((page.get_text() or "").strip())
                has_text_layer = bool(native_text.strip()) and (
                    raw_text_layer_len >= min(10, settings.min_chars_for_text_layer)
                )
                if has_text_layer:
                    text = native_text
                    confidence = 99.0  # texte natif = exact
                    elements = self._assemble_elements(
                        lines, raster_items, whole_items, table_items, math_items, columns,
                        page_width, render_sizes,
                    )
                else:
                    # Page sans couche texte (scannée) : lecture OCR ligne par
                    # ligne, avec la taille et la graisse de chaque ligne. Le
                    # texte et les titres sont posés après la boucle.
                    ocr_result = self._ocr_page_lines(self._apply_template_mask(page_pil, template, page_index))
                    ocr_result["unit"] = page_width / max(ocr_result["size"][0], 1.0)
                    ocr_result["page_area"] = page_width * float(page_rect.height or 1.0)
                    # Pour enregistrer les vraies images de la page (schémas,
                    # photos) découpées dans la page lue ; les logos sont écartés.
                    ocr_result.update({"img_dir": img_dir, "course_id": course_id,
                                       "page_number": page_num, "seen_hashes": seen_hashes})
                    text, confidence = "", ocr_result["confidence"]
                    pending_ocr.append((len(pages), ocr_result, render_sizes))
                    # Chaque visuel garde son VRAI type (image / encadré /
                    # tableau / formule) et sa position : il sera replacé entre
                    # les lignes lues.
                    elements = []
                    for p, y, x, _role in raster_items:
                        elements.append({"kind": "image", "image": p, "y": y, "x": x})
                    for p, y, x, role in whole_items:
                        elements.append({"kind": "box" if role else "image", "image": p,
                                         "y": y, "x": x, "role": role})
                    for p, y, x, _role in table_items:
                        elements.append({"kind": "table", "image": p, "y": y, "x": x})
                    for p, y, x, _role in math_items:
                        elements.append({"kind": "formula", "image": p, "y": y, "x": x})

                all_images = (
                    [p for p, *_ in raster_items] + [p for p, *_ in whole_items]
                    + [p for p, *_ in table_items] + [p for p, *_ in math_items]
                )

                pages.append(
                    OcrPage(
                        page_number=page_num,
                        text=text,
                        confidence=round(confidence, 2),
                        images=all_images,
                        elements=elements,
                    )
                )
            if facts is not None:
                facts_out.append(facts.finish())
                handed_over = True  # le document reste ouvert pour l'étape 8
        finally:
            if not handed_over:
                doc.close()

        self._finish_ocr_pages(pages, pending_ocr)
        return pages








    def _process_image(self, file_path: Path, course_id: str = "") -> list[OcrPage]:
        image = Image.open(file_path).convert("RGB")
        # Les titres sont retrouvés sur l'image (taille, gras, « ARTICLE 1 »,
        # « 5.1 »…) et transmis comme éléments, comme pour un PDF.
        course_id = course_id or file_path.parent.name
        img_dir = settings.results_dir / "images" / course_id
        text, confidence, elements, images = self._ocr_single_image(image, img_dir, course_id)
        return [OcrPage(page_number=1, text=text, confidence=round(confidence, 2),
                        images=images, elements=elements)]

    def _render_page(self, page, dpi: int) -> Image.Image:
        """Rend une page PDF en image PIL via PyMuPDF (pas de dépendance poppler)."""
        import fitz

        zoom = dpi / 72.0
        matrix = fitz.Matrix(zoom, zoom)
        pixmap = page.get_pixmap(matrix=matrix, alpha=False)
        return Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)

    # Ponctuation d'OUVERTURE DE PHRASE usuelle : un premier caractère non
    # alphanumérique de ce type ne doit JAMAIS être traité comme une puce
    # (une phrase normale peut légitimement commencer par une citation, une
    # parenthèse, un guillemet…).
    _SENTENCE_OPENERS = set("\"'([{«“‘¿¡")
    # Flèches : volontairement exclues de la détection de puce -> elles portent
    # souvent un vrai sens directionnel/mathématique en prose (cf. détection
    # des formules, ex. "counts → predict"), pas un simple repère de liste.
    _ARROW_CHARS = set("→←↔⇒⇔↑↓↕⟶⟵⟹⟸")
    # Numérotation explicite ("1) ", "2. "…) : compté aussi comme un élément de
    # LISTE (indentation/aplatissement gérés comme les autres puces), mais le
    # numéro n'est JAMAIS retiré ni déplacé : il reste visible dans le texte
    # (règle utilisateur : la numérotation d'origine doit être conservée telle
    # quelle, contrairement aux puces symboliques qui ont leur propre repère).
    _NUMBERED_RE = None







    _BYLINE_CONNECTOR_RE = None
    _NAME_TOKEN_RE = None




    # ── Analyse des lignes (texte + niveau de titre + position) ───────





    # ── Détection des formules mathématiques ──────────────────────────
    MATH_FONT_HINTS = (
        "math", "cmmi", "cmsy", "cmex", "msam", "msbm", "symbol", "stix",
        "xits", "asana", "euclid", "lmmath", "latinmodern", "mathjax", "wolfram",
    )
    # Symboles "forts" : leur seule présence indique des mathématiques.
    # NB : les flèches (→ ← ↔ ⇒ ⇔) sont VOLONTAIREMENT exclues : dans les slides
    # elles servent souvent de « donne / mène à » en pleine prose (ex :
    # "counts → predict") et ne doivent pas déclencher un recadrage en image.
    MATH_STRONG = set(
        "∑∫∮∏√∛∜≤≥≠≈≡≅∝±∓×÷·⋅∞∂∇∈∉∋⊂⊃⊆⊇∪∩∀∃∄∅∘⊕⊗∠⊥∥ℝℕℤℚℂ"
    )
    # Symboles "faibles" : lettres grecques, indices/exposants (peuvent apparaître
    # dans de la prose) -> exigent en plus un signe = ou un opérateur.
    MATH_GREEK = set("αβγδεζηθικλμνξοπρςστυφχψωΓΔΘΛΞΠΣΦΨΩ")
    MATH_SUPERSUB = set("⁰¹²³⁴⁵⁶⁷⁸⁹₀₁₂₃₄₅₆₇₈₉½¼¾⅓⅔")
    _EQUATION_RE = None  # compilé paresseusement




    # Une ligne "ligne de matrice" : suite de jetons dont une bonne proportion
    # est numérique (ex: "1 0 -2", mais aussi "like 2 0 0 1 0 1 0 0" — une
    # vraie matrice/table de cooccurrence a souvent un LIBELLÉ de ligne suivi
    # de plusieurs nombres). On accepte ce mélange tant que les nombres restent
    # majoritaires, pour ne pas couper la matrice à la première ligne étiquetée.
    _MATRIX_TOKEN_RE = None


    # Une seule valeur numérique par ligne (vecteur colonne, ex: "0.286", "-0.177").
    _VECTOR_ENTRY_RE = None









    # ── Extraction des images ─────────────────────────────────────────



    # ── Détection des encadrés / callouts colorés ─────────────────────














    # ── OCR ───────────────────────────────────────────────────────────


    # ── Nettoyage des répétitions ─────────────────────────────────────


    # ── Contrôle qualité automatique (règle 10) ───────────────────────
    def _audit_pages(self, pages: list[OcrPage]) -> None:
        """Vérifications de bon sens avant de renvoyer le document extrait :

        - page(s) anormalement courte(s) par rapport à la médiane du document
          (signe probable d'un échec d'extraction/OCR sur cette page précise) ;
        - proportion élevée de pages retombées en OCR de secours (au lieu de la
          couche texte native), signe possible d'un problème de rendu/police.

        Ne modifie jamais le contenu : uniquement des journaux d'alerte pour
        permettre un diagnostic rapide sur un nouveau type de cours, conforme
        à l'exigence de vérification finale avant de retourner le résultat.
        """
        if not pages:
            logger.warning("audit_no_pages_extracted")
            return

        lengths = [len(p.text.strip()) for p in pages]
        non_empty = [n for n in lengths if n > 0]
        median_len = sorted(non_empty)[len(non_empty) // 2] if non_empty else 0

        for page, length in zip(pages, lengths):
            if length == 0:
                logger.warning("audit_page_empty", page=page.page_number)
            elif median_len > 40 and length < max(15, median_len * 0.15):
                logger.warning(
                    "audit_page_possibly_incomplete",
                    page=page.page_number, chars=length, median_chars=median_len,
                )

        ocr_fallback_count = sum(1 for p in pages if p.confidence < 90.0)
        if pages and ocr_fallback_count / len(pages) > 0.3:
            logger.warning(
                "audit_high_ocr_fallback_ratio",
                ratio=round(ocr_fallback_count / len(pages), 2),
                pages_total=len(pages),
            )
