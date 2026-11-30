"""Qualité des mauvaises réponses (amélioration ciblée des distracteurs, novembre 2026).
Chaque test reprend un défaut relevé dans l'audit des distracteurs pré-annotés (eval_r3).
Lancer : python -m pytest tests/test_distractors_quality.py
"""
from app.core.config import settings
from app.quiz import question_generator as qg
from app.quiz.distractor_generator import (_NUM_UNIT, CourseVocabulary, norm, numeric_distractors,
                                           reliable_definition, split_definition)


def sent(text, sid, section="s1", title="Cours", important=True, **kw):
    return dict(text=text, sentence_id=sid, section_id=section, section_title=title, page=1, language="en",
                importance="IMPORTANT" if important else "NORMAL", **kw)


# ── Jour 1 : vocabulaire ─────────────────────────────────────────────────────────────────────────
def test_false_verb_definitions_are_not_vocabulary():
    for text in ("What follows are two examples of controls.", "Ensuring that IT controls are designed well.",
                 "Labelled data are not available for every task."):
        d = split_definition(text)
        assert d is None or not reliable_definition(text, d), text


def test_real_definitions_stay():
    for text in ("Clustering is a form of unsupervised learning", "HDFS : système de fichiers distribué de Hadoop"):
        d = split_definition(text)
        assert d and reliable_definition(text, d), text


def test_bibliography_is_not_a_definition():
    text = '"Aspect-Based Sentiment Analysis: A Survey of Deep Learning Methods." IEEE Transactions 7.6 (2020)'
    d = split_definition(text)
    assert d is None or not reliable_definition(text, d)


def test_structure_titles_and_cut_phrases_are_not_concepts():
    sents = [sent("Objectifs du Chapitre : présenter les méthodes.", "a", concept="Objectifs du Chapitre"),
             sent("Objectifs du Chapitre", "b", concept="Objectifs du Chapitre"),
             sent("Modèle en 3 couches et Modèle en 3 niveaux.", "c", concept="Modèle en 3")]
    v = CourseVocabulary(sents)
    assert norm("Objectifs du Chapitre") not in v.terms and norm("Modèle en 3") not in v.terms


def test_short_words_in_capitals_are_not_acronyms_but_real_ones_are():
    sents = [sent("SELECT name AS alias FROM t ORDER BY name", "a"), sent("GROUP BY and AS are keywords here", "b"),
             sent("The RM allocates resources to each job", "c"), sent("The RM restarts failed containers", "d"),
             sent("NB the ORDER clause comes last", "e")]
    v = CourseVocabulary(sents)
    assert "as" not in v.terms and "by" not in v.terms and "nb" not in v.terms
    assert "rm" in v.terms


# ── Jour 2 : choix parmi les candidats ──────────────────────────────────────────────────────────
def _docker_vocab():
    sents = [sent("Image : modèle en lecture seule servant à créer des conteneurs", "a", "lex", "Lexique Docker"),
             sent("Conteneur : instance d'une image exécutée", "b", "lex", "Lexique Docker"),
             sent("Registry : dépôt d'images Docker partagé", "c", "lex", "Lexique Docker"),
             sent("Dockerfile : fichier de construction d'une image", "d", "lex", "Lexique Docker"),
             sent("Léger : les conteneurs partagent le noyau de l'hôte", "e", "adv", "Docker - Avantages"),
             sent("Portable : une image tourne sur toute machine", "f", "adv", "Docker - Avantages"),
             sent("Flexible : même les applications complexes passent", "g", "adv", "Docker - Avantages")]
    return CourseVocabulary([dict(s, language="fr") for s in sents]), sents


def test_qualities_never_answer_for_a_noun_even_without_same_kind(monkeypatch):
    monkeypatch.setattr(settings, "quiz_distractors_semantic", "off")
    v, sents = _docker_vocab()
    out = v.similar_terms("Conteneur", sents[1]["text"], k=10, same_kind=False)
    assert out and not {"Léger", "Portable", "Flexible"} & set(out)


def test_examples_are_not_distractors_for_a_notion(monkeypatch):
    monkeypatch.setattr(settings, "quiz_distractors_semantic", "off")
    sents = [sent("Hive : entrepôt de données avec interface SQL", "a", "eco", "Ecosystème Hadoop"),
             sent("Pig : langage de flux de données sur Hadoop", "b", "eco", "Ecosystème Hadoop"),
             sent("HBase : base de données orientée colonnes", "c", "eco", "Ecosystème Hadoop"),
             sent("Institut national de santé : suivre les épidémies", "d", "ex", "Autres exemples :")]
    v = CourseVocabulary([dict(s, language="fr") for s in sents])
    assert norm("Institut national de santé") in v.examples
    assert "Institut national de santé" not in v.similar_terms("Hive", sents[0]["text"], k=10, same_kind=False)


def test_siblings_of_the_same_section_come_first(monkeypatch):
    monkeypatch.setattr(settings, "quiz_distractors_semantic", "off")
    v, sents = _docker_vocab()
    out = v.similar_terms("Conteneur", sents[1]["text"], k=3, same_kind=False)
    assert set(out) <= {"Image", "Registry", "Dockerfile"}


# ── Jour 3 : forme et nombres ───────────────────────────────────────────────────────────────────
def test_lowercase_to_is_not_a_storage_unit():
    assert _NUM_UNIT.fullmatch("2008 to") is None and _NUM_UNIT.fullmatch("15 to") is None
    assert _NUM_UNIT.fullmatch("3 To") and _NUM_UNIT.fullmatch("16 Go") and _NUM_UNIT.fullmatch("8 GB")


def test_round_numbers_do_not_get_plus_one():
    out = numeric_distractors("100 années")
    assert len(out) == 3 and "101 années" not in out and "99 années" not in out
    assert "13 jours" in numeric_distractors("12 jours")          # nombre non rond : ± 1 reste possible


def test_thousands_separator_is_not_a_decimal_comma():
    out = numeric_distractors("10,250 hours")
    assert len(out) == 3 and all(o.endswith(" hours") and "," in o and len(o.split(",")[1].split()[0]) == 3 for o in out)


class _V:
    texts = ["le conteneur démarre", "la couche métier", "du Hadoop"]


def test_article_contractions_and_acronym_elision():
    fits = qg._fits_article
    assert not fits("les données du ", "entrepôt", _V(), "fr")
    assert fits("connexion du ", "Hadoop", _V(), "fr") and fits("connexion du ", "conteneur", _V(), "fr")
    assert not fits("connexion du ", "couche", _V(), "fr")          # « la couche » dans le cours : féminin
    assert not fits("on utilise l'", "BPMN", _V(), "fr") and fits("on utilise l'", "SQL", _V(), "fr")
    assert not fits("on utilise le ", "UML", _V(), "fr") and fits("on utilise le ", "RUP", _V(), "fr")


def test_plural_group_is_not_a_distractor_for_a_singular_definition():
    assert qg._plural_fr("Méthodes agiles") and qg._plural_fr("Tests unitaires")
    assert not qg._plural_fr("Jenkins") and not qg._plural_fr("Processus unifié") and not qg._plural_fr("RUP")


def test_problem_statement_is_not_a_list_of_drawbacks():
    lines = [sent("Problème :", "h", "mvc", "Patron MVC"),
             sent("Un modèle peut être visualisé à l'aide de différentes vues.", "a", "mvc", "Patron MVC"),
             sent("Le modèle peut être modifié à partir de ces vues.", "b", "mvc", "Patron MVC")]
    assert qg.inline_polarity_items([dict(x, language="fr") for x in lines]) == []


def test_answer_listed_with_the_opposite_polarity_is_refused():
    s = dict(sent("N'est pas efficace lorsque les besoins ne sont pas stables.", "x", "v", "Modèle en V"),
             language="fr", knowledge_subtype="ADVANTAGE")
    listed = [(dict(s, sentence_id="y"), "DISADVANTAGE", "")]
    pool = qg.evaluation_pool([s], listed)
    assert not any(norm(x["text"]) == norm(qg._eval_text(s)) for x in pool["ADVANTAGE"])
    assert qg.q_evaluation(s, pool, "ADVANTAGE") is None
