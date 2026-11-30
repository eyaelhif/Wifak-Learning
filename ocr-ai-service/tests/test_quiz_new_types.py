"""Quiz 1 : nouveaux types « Vrai ou faux » et « Remettre dans l'ordre » (en QCM).

Sans modèle : lignes de cours écrites à la main (cas réel : cours Jenkins, p. 13).
Lancer : python -m pytest tests/test_quiz_new_types.py
"""
from collections import Counter
from types import SimpleNamespace

from app.quiz import question_generator as qg
from app.quiz.validator import check_question
from app.services.quiz_service import _norm_answer


def line(i, text, section="Configuration d'un projet - Job Jenkins", btype="list", page=13):
    return {"sentence_id": f"c::blk{i:04d}", "course_id": "c", "text": text, "section_id": "blk1",
            "section_title": section, "page": page, "block_type": btype, "language": "fr"}


JENKINS = ["1. Récupération du projet.", "2. Compilation.", "3. Exécution des tests unitaires automatiques (JUnit).",
           "4. Exécution des tests de qualité (Sonar).", "5. Préparation de la version à distribuer."]


def vocab_for(lines):
    from app.quiz import quality as qa
    return SimpleNamespace(course_words=qa.course_word_counts([x["text"] for x in lines]), defined=set(), terms={},
                           n_sentences=len(lines))


def test_numbered_steps_give_one_valid_order_question():
    lines = [line(0, "Les étapes du build", btype="subchapter_title")] + [line(i + 1, t) for i, t in enumerate(JENKINS)]
    qs = qg.order_questions(lines, vocab_for(lines))
    assert len(qs) == 1
    q = qs[0]
    assert q["template"] == "order_steps" and len(q["options"]) == 4
    assert len(set(q["options"])) == 4 and q["options"][q["answer_index"]] == q["answer"]
    # la bonne réponse remet bien les étapes dans l'ordre du cours
    labels = dict(part.split(") ", 1) for part in q["question"].split(" : ", 1)[1].replace("(", "").split(" ; "))
    steps = [labels[letter] for letter in q["answer"].split(" → ")]
    assert steps[0] == "Récupération du projet" and steps[1] == "Compilation"
    assert check_question(q)[0] == []


def test_numbered_definitions_are_not_steps():
    items = ["1. URI : L'URI identifie la ressource", "2. Ressource : la ressource représentée",
             "3. Représentation : la forme envoyée au client"]
    lines = [line(i, t, section="Notions clés") for i, t in enumerate(items)]
    assert qg.order_questions(lines, vocab_for(lines)) == []


def test_actions_are_recognised():
    assert qg._is_action("Compilation") and qg._is_action("Créer un pipeline") and qg._is_action("define the loss")
    assert not qg._is_action("Docker Hub") and not qg._is_action("Priorité à la satisfaction du client")


def test_true_false_shows_a_false_statement_with_a_defined_term(monkeypatch):
    # depuis l'audit : la version fausse vient de `_falsifications`, qui fournit la PREUVE du cours
    text = "Registry : Dépôt privé d'images Docker"
    proof = {"kind": "definition", "swapped": ["Registry", "Volume"],
             "contradicted_by": "Volume : Espace de stockage persistant"}
    monkeypatch.setattr(qg, "_falsifications",
                        lambda s, v, k: (text, "Registry", [("Volume : Dépôt privé d'images Docker", proof)]))
    vocab = SimpleNamespace(defined={}, course_words=Counter(), n_sentences=10)
    seen = set()
    for k in range(12):                          # une phrase sur deux environ est montrée fausse
        q = qg.q_true_false({"sentence_id": f"c::s{k}", "text": text, "section_title": "", "language": "fr"}, vocab)
        assert q["template"] == "true_false" and q["options"] == ["Vrai", "Faux"]
        if q["answer"] == "Faux":
            assert "Volume : Dépôt privé" in q["question"] and q["falsity_evidence"] == [proof]
            assert "Espace de stockage persistant" in q["explanation"]
        else:
            assert text in q["question"]
        seen.add(q["answer"])
    assert seen == {"Vrai", "Faux"}
    # sans contradiction démontrée, pas de vrai / faux
    monkeypatch.setattr(qg, "_falsifications", lambda s, v, k: None)
    assert qg.q_true_false({"sentence_id": "c::z", "text": text, "section_title": ""}, vocab) is None
    # phrase qui parle du document, pas de la matière
    meta = {"sentence_id": "c::m", "text": "Figure 10 illustrates the IT processes of COBIT and COSO", "language": "en"}
    assert qg._statement_text(meta, SimpleNamespace(course_words=None)) is None


def test_validator_accepts_two_options_only_for_true_false():
    q = {"template": "true_false", "question": "Vrai ou faux ? « Jenkins compile le projet à chaque build »",
         "options": ["Vrai", "Faux"], "answer": "Vrai", "course_id": "c", "sentence_id": "s", "source_text": "t",
         "page": 1}
    assert check_question(q)[0] == []
    assert "E2" in check_question(dict(q, template="statement_true"))[0]


def test_two_true_false_questions_can_both_be_true():
    a = {"template": "true_false", "answer": "Vrai", "question_id": "1"}
    b = {"template": "true_false", "answer": "Vrai", "question_id": "2"}
    assert _norm_answer(a) != _norm_answer(b)


def test_near_identical_stems_are_not_both_chosen():
    from app.services.quiz_service import _same_stem
    a = {"template": "cloze_number", "question": "Fill in the blank: “Ann1 uses positive label _____ of the time”"}
    b = {"template": "cloze_number", "question": "Fill in the blank: “Ann2 uses positive label _____ of the time”"}
    c = {"template": "definition_meaning", "question": "À quoi sert « Actions pré-build » ?"}
    d = {"template": "definition_meaning", "question": "À quoi sert « Actions post-build » ?"}
    assert _same_stem(a, b) and not _same_stem(c, d)
