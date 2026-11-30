"""Document hiérarchique du lecteur : hiérarchie, refus des faux titres, fidélité.

Les blocs bruts sont construits à la main (comme les produit Docling + PyMuPDF) :
ces tests ne dépendent ni de Docling ni d'un PDF. Lancer :
python -m pytest tests/test_course_document.py
"""

from app.services.course_document import assemble, heading_shape_ok, parse_numbering


class Facts:
    body_size = 12.0
    pages = [{"number": 1, "width": 595, "height": 842, "orientation": "portrait", "has_text_layer": True}]
    metadata = {}


def H(text, size=14, bold=True, source="section_header", page=1):
    return {"type": "heading_candidate", "text": text, "source": source, "size": size, "bold": bold, "page": page}


def T(text, size=12, bold=False, page=1):
    return {"type": "text", "text": text, "size": size, "bold": bold, "page": page}


def outline_levels(doc):
    out = []

    def walk(nodes):
        for n in nodes:
            out.append((n["level"], n["title"]))
            walk(n["children"])
    walk(doc["outline"])
    return out


def test_numbering_parsing():
    assert parse_numbering("2.1.3 Exemple")["depth"] == 3
    assert parse_numbering("Chapitre 2 : Concepts avancés")["kind"] == "chapter"
    assert parse_numbering("II. Méthodes")["kind"] == "roman"
    assert parse_numbering("Références bibliographiques")["kind"] == "references"
    assert parse_numbering("15 minutes")["kind"] is None
    assert parse_numbering("2024 Rapport annuel")["kind"] is None


def test_real_hierarchy_from_numbering_and_style():
    raw = [
        H("Gestion des risques bancaires", size=24, source="title"),
        H("Chapitre 1 : Introduction", size=18),
        T("Ce cours présente"), T("les notions de base."),
        H("1.1 Définition"), H("1.2 Objectifs"),
        T("1.2.1 Exemple chiffré", size=12.5, bold=True),
        H("Chapitre 2 : Concepts avancés", size=18),
        H("Notion de marché"),
        H("Conclusion", size=18), H("Références bibliographiques", size=18),
    ]
    doc = assemble(raw, Facts(), engine="test")
    assert doc["title"] == "Gestion des risques bancaires"
    assert outline_levels(doc) == [
        (1, "Chapitre 1 : Introduction"), (2, "1.1 Définition"), (2, "1.2 Objectifs"),
        (3, "1.2.1 Exemple chiffré"), (1, "Chapitre 2 : Concepts avancés"), (2, "Notion de marché"),
        (1, "Conclusion"), (1, "Références bibliographiques"),
    ]
    # Paragraphe coupé sur deux lignes : recollé, texte inchangé.
    paras = [b["text"] for b in doc["blocks"] if b["type"] == "paragraph"]
    assert "Ce cours présente les notions de base." in paras


def test_sentence_or_body_style_is_not_a_title():
    raw = [
        H("Introduction", size=18),
        H("Points importants à noter dans ce paragraphe qui est en réalité une phrase complète du texte.", size=12, bold=False),
        H("Résumé court", size=12, bold=False),
        T("Texte en gras mais court", bold=True),
    ]
    doc = assemble(raw, Facts(), engine="test")
    assert outline_levels(doc) == [(1, "Introduction")]
    kinds = [b["type"] for b in doc["blocks"]]
    assert kinds.count("paragraph") == 3


def test_no_invented_levels_without_evidence():
    # Diapositives : tous les titres ont le même style, sans numéro -> un seul niveau.
    raw = [H("Hadoop", size=28, page=p) for p in (1,)] + [
        T("Texte"), H("Histoire de Hadoop", size=28, page=2), T("Texte"),
        H("Ecosystème Hadoop", size=28, page=3), T("Texte"),
        H("Ecosystème Hadoop", size=28, page=4), T("Suite"),
    ]
    doc = assemble(raw, Facts(), engine="test")
    levels = {lvl for lvl, _ in outline_levels(doc)}
    assert levels == {1}
    # Diapositive « suite » au même titre : une seule section.
    titles = [t for _, t in outline_levels(doc)]
    assert titles.count("Ecosystème Hadoop") == 1


def test_no_level_jump():
    raw = [H("Chapitre 1 : Bases", size=18), H("1.1.1 Détail"), H("Chapitre 2 : Suite", size=18, page=2)]
    doc = assemble(raw, Facts(), engine="test")
    assert outline_levels(doc) == [(1, "Chapitre 1 : Bases"), (2, "1.1.1 Détail"), (1, "Chapitre 2 : Suite")]


def test_single_chapter_pdf_takes_chapter_as_title_and_inline_labels_go_below():
    # Support d'UN chapitre : « Chapitre 3 : … » est le titre du cours ;
    # « Avantages : » (libellé) se range sous la section qui le précède.
    raw = [H("Chapitre 3 : les services Web REST", size=20), H("Principes de REST", size=16),
           T("Texte."), H("Avantages :", size=12, bold=True), T("Texte."),
           H("Mise en place du projet", size=16, page=2)]
    doc = assemble(raw, Facts(), engine="test")
    assert doc["title"] == "Chapitre 3 : les services Web REST"
    assert outline_levels(doc) == [(1, "Principes de REST"), (2, "Avantages :"), (1, "Mise en place du projet")]


def test_content_is_kept_lists_tables_figures_captions():
    raw = [
        H("Gestion du risque", size=24, source="title"),
        H("Chapitre 1 : Crédit", size=18),
        {"type": "list_item", "text": "Risque de crédit", "level": 0, "ordered": False, "marker": "•", "page": 1},
        {"type": "list_item", "text": "Défaut", "level": 1, "ordered": False, "marker": "–", "page": 1},
        {"type": "figure", "image": "storage/x.png", "caption": "", "page": 1},
        {"type": "caption", "text": "Figure 1 – Exposition", "page": 1},
        {"type": "table", "rows": [["A", "B"], ["1", "2"]], "image": None, "caption": "Tableau 1", "page": 1},
        T("Définition : le risque est un événement incertain."),
        {"type": "furniture", "text": "Wifak Bank - 2024", "page": 1},
    ]
    doc = assemble(raw, Facts(), engine="test")
    types = [b["type"] for b in doc["blocks"] if b["type"] != "title"]
    assert types == ["heading", "list", "figure", "table", "callout"]
    lst = next(b for b in doc["blocks"] if b["type"] == "list")
    assert [(i["text"], i["level"]) for i in lst["items"]] == [("Risque de crédit", 0), ("Défaut", 1)]
    fig = next(b for b in doc["blocks"] if b["type"] == "figure")
    assert fig["caption"] == "Figure 1 – Exposition"
    callout = next(b for b in doc["blocks"] if b["type"] == "callout")
    assert callout["role"] == "definition" and callout["text"] == "le risque est un événement incertain."
    assert doc["stats"]["furniture_removed"] == 1


def test_heading_shape():
    assert heading_shape_ok("2.1 Première notion", numbered=True)
    assert not heading_shape_ok("int x = 3;")
    assert not heading_shape_ok("et la suite de la phrase")
    assert not heading_shape_ok("Une phrase, qui continue,")


class SlideFacts(Facts):
    pages = [{"number": n, "width": 842, "height": 595, "orientation": "landscape", "has_text_layer": True}
             for n in (1, 2, 3)]


def test_articles_and_subsections():
    raw = [
        H("Convention de Stage", size=20, source="title"),
        H("ARTICLE 1 : Objet de la Convention"), T("Texte de l'article."),
        H("ARTICLE 5 : Résiliation"), H("5.1 Rupture à l'initiative du Stagiaire"), T("Texte."),
        H("Entre :"),
    ]
    doc = assemble(raw, Facts(), engine="test")
    assert doc["title"] == "Convention de Stage"
    assert outline_levels(doc) == [
        (1, "ARTICLE 1 : Objet de la Convention"), (1, "ARTICLE 5 : Résiliation"),
        (2, "5.1 Rupture à l'initiative du Stagiaire"),
    ]
    # « Entre : » reste dans le texte, comme paragraphe.
    assert any(b["type"] == "paragraph" and b["text"] == "Entre :" for b in doc["blocks"])


def test_known_title_not_repeated_and_levels_start_at_1():
    raw = [
        H("Le commerce mondial", size=16, source="section_header"),
        T("Introduction de l'article."),
        H("Les conséquences", size=14), T("Texte."),
        H("Les possibilités", size=12.5, bold=True), T("Texte."),
    ]
    doc = assemble(raw, Facts(), engine="test", course_title="Le commerce mondial")
    assert doc["title"] == "Le commerce mondial"
    assert [b["type"] for b in doc["blocks"]].count("title") == 1
    levels = outline_levels(doc)
    assert levels[0][0] == 1 and "Le commerce mondial" not in [t for _, t in levels]


def test_slide_diagram_labels_are_not_titles():
    raw = [
        H("Chapitre 2 : Ingénierie des exigences", size=28, page=1), H("UP GL-BD", size=20, page=1),
        H("Processus (1/2)", size=28, page=2), H("Cahier de charges Client", size=20, page=2),
        H("Besoins", size=20, page=2), T("Texte", page=2),
        H("Processus (2/2)", size=28, page=3), H("3. Spécification", size=20, page=3),
    ]
    doc = assemble(raw, SlideFacts(), engine="test")
    titles = [t for _, t in outline_levels(doc)]
    assert "UP GL-BD" not in titles and "Cahier de charges Client" not in titles and "Besoins" not in titles
    assert "3. Spécification" in titles
    # Les étiquettes restent dans le contenu.
    paras = [b["text"] for b in doc["blocks"] if b["type"] == "paragraph"]
    assert "Cahier de charges Client" in paras and "UP GL-BD" in paras


def test_metadata_title_is_checked():
    from app.services.course_document import _meta_title
    raw = [T("Amazon EU Employee Privacy Notice"), T("Texte")]
    assert _meta_title("Microsoft Word - EU Employee Privacy Notice_France", raw) == ""
    assert _meta_title("[Business Communication]", raw) == ""
    assert _meta_title("Amazon EU Employee Privacy Notice", raw) == "Amazon EU Employee Privacy Notice"
    assert _meta_title("Rapport annuel 2023", raw) == ""


def test_bullet_heading_is_list_and_nesting_from_indent():
    raw = [
        H("Ecosystème Hadoop", size=28),
        dict(H("· Hue :", size=14), bbox=(57, 147, 135, 175)),
        {"type": "list_item", "text": "Front-end graphique", "level": 0, "page": 1, "bbox": (93, 179, 457, 203)},
        {"type": "list_item", "text": "Fournit", "level": 0, "page": 1, "bbox": (93, 207, 181, 231)},
        {"type": "list_item", "text": "Un navigateur HDFS", "level": 0, "page": 1, "bbox": (129, 235, 428, 255)},
    ]
    doc = assemble(raw, Facts(), engine="test")
    assert outline_levels(doc) == [(1, "Ecosystème Hadoop")]
    lst = next(b for b in doc["blocks"] if b["type"] == "list")
    assert [(i["text"], i["level"]) for i in lst["items"]] == [
        ("Hue :", 0), ("Front-end graphique", 1), ("Fournit", 1), ("Un navigateur HDFS", 2)]


def test_repeated_logo_is_page_furniture():
    raw = []
    for p in (1, 2, 3):
        raw += [H(f"Titre {p}", size=28, page=p),
                {"type": "figure", "image": f"logo_{p}.png", "page": p, "bbox": (579, 6, 720, 97)}]
    raw.append({"type": "figure", "image": "schema.png", "page": 3, "bbox": (100, 150, 600, 450)})
    doc = assemble(raw, Facts(), engine="test")
    assert [b["image"] for b in doc["blocks"] if b["type"] == "figure"] == ["schema.png"]
    assert doc["stats"]["furniture_removed"] == 3


def test_missing_native_text_is_recovered_but_not_furniture_or_diagram_labels():
    from app.services.course_document import DoclingSource

    class LineFacts(Facts):
        pages = [{"number": n, "width": 720, "height": 540, "orientation": "landscape", "has_text_layer": True}
                 for n in (1, 2, 3)]
        _lines = {
            p: [{"text": "Plan" if p == 1 else f"Titre {p}", "size": 40, "bold": False, "bbox": (70, 60, 200, 100)},
                {"text": "Contenu du point", "size": 20, "bold": False, "bbox": (60, 150, 400, 175)},
                {"text": "HDFS", "size": 14, "bold": False, "bbox": (300, 300, 340, 315)},
                {"text": f"23/09/2020 Ecosysteme {p}", "size": 10, "bold": False, "bbox": (40, 510, 400, 525)}]
            for p in (1, 2, 3)}

    raw = []
    for p in (1, 2, 3):
        if p > 1:
            raw.append(dict(H(f"Titre {p}", size=40, page=p), bbox=(70, 60, 200, 100)))
        raw.append({"type": "list_item", "text": "Contenu du point", "level": 0, "page": p, "bbox": (60, 150, 400, 175)})
        raw.append({"type": "figure", "image": f"schema{p}.png", "page": p, "bbox": (200, 250, 600, 450)})
    out = DoclingSource._recover_missing_text(raw, LineFacts())
    rec = [(b["page"], b["text"]) for b in out if b.get("recovered")]
    # Le titre « avalé » revient, à sa place (avant le contenu) ; ni le pied de
    # page répété, ni l'étiquette « HDFS » du schéma ne sont rajoutés.
    assert rec == [(1, "Plan")]
    assert out[0]["text"] == "Plan"


def test_mixed_pdf_scanned_pages_come_from_ocr():
    from app.services.course_document import _merge_by_page
    docling = [{"type": "text", "text": "natif 1", "page": 1}, {"type": "figure", "image": "scan.png", "page": 2},
               {"type": "text", "text": "natif 3", "page": 3}]
    ocr = [{"type": "text", "text": "lu par OCR", "page": 2}]
    merged = _merge_by_page(docling, ocr, native={1, 3})
    assert [b.get("text") or b.get("image") for b in merged] == ["natif 1", "lu par OCR", "natif 3"]


def test_pdf_facts_same_whether_collected_during_extraction_or_opened_alone(tmp_path):
    """Le PDF n'est lu qu'une fois à l'import : les faits relevés pendant
    l'extraction doivent être IDENTIQUES à ceux d'une ouverture séparée."""
    import pytest
    fitz = pytest.importorskip("fitz")
    from app.services.course_document import PdfFacts

    pdf = fitz.open()
    p1 = pdf.new_page(width=595, height=842)
    p1.insert_text((72, 80), "Chapitre 1 : Bases", fontsize=20, fontname="helv")
    p1.insert_text((72, 120), "Un paragraphe de texte courant pour le corps du document.", fontsize=11)
    p2 = pdf.new_page(width=842, height=595)
    p2.insert_text((72, 80), "1.1 Définitions", fontsize=14, fontname="hebo")
    p2.insert_text((72, 120), "Encore du texte courant sur une page en paysage.", fontsize=11)
    pdf.set_metadata({"title": "Cours test", "author": "Wifak"})
    path = tmp_path / "cours.pdf"
    pdf.save(path)
    pdf.close()

    alone = PdfFacts(path)
    doc = fitz.open(stream=path.read_bytes(), filetype="pdf")
    during = PdfFacts.collecting(doc, path)
    for i in range(len(doc)):
        during.add_page(i, doc[i])
    during.finish()
    try:
        assert during.pages == alone.pages
        assert during._lines == alone._lines
        assert during.body_size == alone.body_size == 11.0
        assert during.metadata == alone.metadata
        assert during.style_at(1, None, "Chapitre 1 : Bases") == alone.style_at(1, None, "Chapitre 1 : Bases")
    finally:
        alone.close()
        during.close()
