"""Couche de connaissances structurées (étape C) : catégories, UNKNOWN, traçabilité, listes, relations,
choix de la source (Docling / contenu structuré), cas limites, et non-régression du quiz.

Cours fabriqués à la main. Lancer : python -m pytest tests/test_knowledge.py
"""
import json

from app.quiz import knowledge as K
from app.quiz.question_generator import generate_questions


def block(t, content, page=1, marker=None):
    b = {"type": t, "content": content, "page": page}
    if marker is not None:
        b["marker"] = marker
    return b


COURSE = {
    "course_id": "c1", "language": "fr", "metadata": {"filename": "cours.pdf"},
    "structured_content": [
        block("chapter_title", "Chapitre 2 : Intégration continue"),
        block("subchapter_title", "Docker - Lexique"),
        block("list", "Image : Modèle en lecture seule servant à créer des conteneurs", marker="•"),
        block("list", "Registry : Dépôt privé d'images Docker pour une entreprise", marker="•"),
        block("subchapter_title", "Configuration d'un job", page=2),
        block("list", "1. Récupérer le projet depuis Git.", page=2, marker="1."),
        block("list", "2. Compiler le projet.", page=2, marker="2."),
        block("list", "3. Lancer les tests unitaires.", page=2, marker="3."),
        block("image", "", page=2),
        block("subchapter_title", "Docker - Avantages", page=3),
        block("list", "Léger : les conteneurs partagent le noyau de l'hôte", page=3, marker="•"),
        block("subchapter_title", "Planification", page=4),
        block("paragraph", "Un build est programmé par Jenkins toutes les 5 minutes. Jenkins compile le code.", page=4),
        block("paragraph", "Un avantage de Docker est la portabilité, mais son inconvénient est la sécurité.", page=4),
        block("example", "Exemple : docker run -d -p 9000:9000 sonarqube", page=4),
        block("table", "SELECT [DISTINCT] {* | expr} FROM table", page=5),
        block("paragraph", "Compilation", page=5),
    ],
}


def units(kb, kind=None):
    return [u for u in kb.units if kind is None or u.kind == kind]


def by_text(kb, start):
    return next(u for u in kb.units if u.text.startswith(start))


def test_categories_from_explicit_signals_only():
    kb = K.build_knowledge(COURSE)
    assert by_text(kb, "Image :").kind == "DEFINITION" and by_text(kb, "Image :").subject == "Image"
    assert by_text(kb, "1. Récupérer").kind == "PROCEDURE"
    leger = by_text(kb, "Léger")
    assert leger.kind == "PROPERTY" and leger.polarity == "ADVANTAGE"
    build = by_text(kb, "Un build")
    assert build.kind == "NUMERIC" and build.value == "5" and build.unit == "minutes" and not build.approx
    assert by_text(kb, "Jenkins compile").kind == "FACT"
    assert by_text(kb, "Exemple :").kind == "EXAMPLE"


def test_ambiguous_or_unusable_text_is_unknown_never_forced():
    kb = K.build_knowledge(COURSE)
    both = by_text(kb, "Un avantage de Docker")
    assert both.kind == "UNKNOWN" and "contradictoires" in both.signal
    assert by_text(kb, "SELECT").kind == "UNKNOWN"                # tableau
    assert by_text(kb, "Compilation").kind == "UNKNOWN"           # mot isolé hors liste


def test_traceability_page_section_and_exact_text():
    kb = K.build_knowledge(COURSE)
    for u in units(kb):
        assert u.source.page is not None and u.source.section_path
        assert u.source.text == u.text
    step = by_text(kb, "2. Compiler")
    assert step.source.page == 2 and step.source.section_path == ["Chapitre 2 : Intégration continue",
                                                                  "Configuration d'un job"]
    assert kb.stats["trace_texte_exact"] == 1.0


def test_hierarchy_lists_and_relations_written_in_the_course():
    kb = K.build_knowledge(COURSE)
    titles = [(s.title, s.level) for s in kb.sections[1:]]
    assert titles[0] == ("Chapitre 2 : Intégration continue", 1) and titles[1] == ("Docker - Lexique", 2)
    steps = next(lg for lg in kb.lists if lg.ordered)
    assert [by_id(kb, i).position for i in steps.items] == [1, 2, 3]
    kinds = {r.kind for r in kb.relations}
    assert {"defines", "sibling", "step_order"} <= kinds
    order = [(r.a, r.b) for r in kb.relations if r.kind == "step_order"]
    assert len(order) == 2                                       # 1 -> 2 -> 3, rien de déduit


def by_id(kb, uid):
    return next(u for u in kb.units if u.id == uid)


def test_short_list_items_are_kept():
    kb = K.build_knowledge(COURSE)
    assert by_text(kb, "2. Compiler").kind == "PROCEDURE"         # 4 mots : supprimé par le prédicteur


def test_link_to_classified_sentence_and_predictor_type_copied():
    classified = {"sentences": [{"sentence_id": "c1::0007", "text": "Jenkins compile le code.", "page": 4,
                                 "knowledge_type": "FACT", "importance": "IMPORTANT"}]}
    kb = K.build_knowledge(COURSE, classified)
    u = by_text(kb, "Jenkins compile")
    assert u.source.sentence_id == "c1::0007" and u.predictor_type == "FACT" and u.predictor_importance == "IMPORTANT"


def test_docling_used_when_exploitable_and_fallback_otherwise():
    doc = {"blocks": [
        {"type": "heading", "level": 1, "text": "Chapitre 2 : Intégration continue", "page": 1},
        {"type": "heading", "level": 2, "text": "Docker - Lexique", "page": 1},
        {"type": "list", "ordered": False, "page": 1, "items": [
            {"text": "Image : Modèle en lecture seule servant à créer des conteneurs", "marker": "•"},
            {"text": "Registry : Dépôt privé d'images Docker pour une entreprise", "marker": "•"}]},
        {"type": "heading", "level": 2, "text": "Configuration d'un job", "page": 2},
        {"type": "list", "ordered": True, "page": 2, "items": [
            {"text": "Récupérer le projet depuis Git."}, {"text": "Compiler le projet."},
            {"text": "Lancer les tests unitaires."}]},
        {"type": "paragraph", "text": "Un build est programmé par Jenkins toutes les 5 minutes. Jenkins compile le code. "
                                      "Léger : les conteneurs partagent le noyau. Un avantage de Docker est la "
                                      "portabilité. SELECT FROM table. Exemple : docker run.", "page": 4}]}
    kb = K.build_knowledge(dict(COURSE, document=doc))
    assert kb.engine == "docling" and "exploitable" in kb.engine_reason
    assert len({u.text for u in kb.units}) == len(kb.units)       # pas de doublon : une seule source
    assert by_text(kb, "Compiler").kind == "PROCEDURE" and by_text(kb, "Compiler").position == 2
    small = K.build_knowledge(dict(COURSE, document={"blocks": [{"type": "paragraph", "text": "x", "page": 1}]}))
    assert small.engine == "structured_content" and "incomplet" in small.engine_reason
    assert K.build_knowledge(COURSE).engine == "structured_content"


def test_empty_and_broken_inputs():
    for analysis in ({}, {"structured_content": []}, {"structured_content": [{"type": None, "content": None}]},
                     {"structured_content": [block("paragraph", "   ")]}, {"document": {"blocks": []}}):
        kb = K.build_knowledge(analysis)
        assert kb.units == [] and json.loads(json.dumps(kb.to_dict()))["units"] == []


def test_review_json_contains_everything():
    d = K.build_knowledge(COURSE).to_dict()
    json.dumps(d)                                                # sérialisable
    unk = [u for u in d["units"] if u["kind"] == "UNKNOWN"]
    assert unk and all(u["text"] and u["source"]["section_path"] is not None for u in unk)
    assert {"sections", "lists", "units", "relations", "stats", "engine", "engine_reason"} <= set(d)


def test_quiz_generation_is_unchanged_by_the_new_layer():
    """Non-régression : construire la base ne change ni les entrées ni les questions du quiz."""
    classified = {"course_id": "c1", "language": "fr", "sentences": [
        {"sentence_id": f"c1::{i}", "course_id": "c1", "text": b["content"], "page": b["page"],
         "section_id": "s", "section_title": "Docker - Lexique", "language": "fr", "importance": "IMPORTANT",
         "knowledge_type": "DEFINITION", "knowledge_subtype": "DEFINITION", "difficulty": "EASY",
         "quiz_candidate": True} for i, b in enumerate(COURSE["structured_content"]) if b["type"] == "list"]}
    before = json.dumps(generate_questions(json.loads(json.dumps(classified)), COURSE["structured_content"]),
                        sort_keys=True, default=str)
    snapshot = json.dumps([COURSE, classified], sort_keys=True)
    K.build_knowledge(COURSE, classified)
    assert json.dumps([COURSE, classified], sort_keys=True) == snapshot          # entrées intactes
    after = json.dumps(generate_questions(json.loads(json.dumps(classified)), COURSE["structured_content"]),
                       sort_keys=True, default=str)
    assert after == before
