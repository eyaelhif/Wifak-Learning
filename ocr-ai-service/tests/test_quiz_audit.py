"""Audit du module de quiz (novembre 2026) : fausseté démontrée, validation, mauvaises réponses,
règles du type, choix du quiz, concurrence, cas limites, format servi au backend.

Cours fabriqués à la main (pas de modèle entraîné, pas d'Ollama).
Lancer : python -m pytest tests/test_quiz_audit.py
"""
import threading

from app.core.config import settings
from app.ml.rules import rule_type, starts_with_action
from app.quiz import question_generator as qg
from app.quiz.distractor_generator import CourseVocabulary
from app.quiz.validator import check_question, validate_quiz
from app.services.quiz_service import QuizGenerator, _same_knowledge

GLOSSARY = [
    ("Image : Modèle en lecture seule servant à créer des conteneurs", "Docker - Lexique"),
    ("Registry : Dépôt privé d'images Docker pour une entreprise", "Docker - Lexique"),
    ("Dockerfile : Fichier texte qui décrit la construction d'une image", "Docker - Lexique"),
    ("Docker Machine : Outil qui installe le moteur Docker sur des hôtes", "Docker - Lexique"),
    ("Volume : Espace de stockage persistant monté dans un conteneur", "Docker - Lexique"),
]


def sentence(i, text, section="Docker - Lexique", kt="DEFINITION", page=None, importance="IMPORTANT"):
    return {"sentence_id": f"c::{i:04d}", "course_id": "c", "text": text, "section_id": f"s-{section}",
            "section_title": section, "page": page if page is not None else 1 + i // 3, "language": "fr",
            "importance": importance, "knowledge_type": kt, "knowledge_subtype": kt, "difficulty": "EASY",
            "concept": None, "quiz_candidate": True, "block_type": "list"}


def course(extra=()):
    sents = [sentence(i, t, sec) for i, (t, sec) in enumerate(GLOSSARY)]
    sents += [sentence(len(sents) + k, t, sec, kt) for k, (t, sec, kt) in enumerate(extra)]
    return {"course_id": "c", "language": "fr", "sentences": sents}


def vocab_of(classified):
    v = CourseVocabulary(classified["sentences"])
    v.course_words, v.n_sentences = None, len(classified["sentences"])
    return v


# ── 1. Affirmations fausses : démontrées par le cours, sinon pas de question ─────────────────────
def test_false_definition_is_contradicted_by_a_sibling_definition():
    c = course()
    v = vocab_of(c)
    found = qg._falsifications(c["sentences"][1], v, 3)            # « Registry : Dépôt privé… »
    assert found is not None
    text, term, variants = found
    assert term == "Registry" and len(variants) >= 1
    for false, proof in variants:
        assert not false.startswith("Registry") and proof["kind"] == "definition"
        assert proof["contradicted_by"] in [t for t, _s in GLOSSARY]  # la preuve est une phrase du cours


def test_fact_without_proof_gives_no_false_statement():
    c = course([("Docker utilise le noyau du système hôte pour isoler les applications", "Conteneurs", "FACT")])
    v = vocab_of(c)
    assert qg._falsifications(c["sentences"][-1], v, 1) is None
    assert qg.q_statement(c["sentences"][-1], v) is None and qg.q_true_false(c["sentences"][-1], v) is None


def test_numbers_only_when_the_course_gives_an_exact_value():
    v = vocab_of(course())
    exact = sentence(90, "Un build est programmé par Jenkins toutes les 5 minutes", "Jenkins", "FACT")
    approx = sentence(91, "Un build est programmé par Jenkins environ toutes les 5 minutes", "Jenkins", "FACT")
    found = qg._falsifications(exact, v, 3)
    assert found and all("5 minutes" not in f for f, _p in found[2])
    assert qg._falsifications(approx, v, 3) is None


def test_true_false_false_version_carries_its_proof():
    c = course()
    v = vocab_of(c)
    answers = set()
    for i in range(len(GLOSSARY)):
        s = dict(c["sentences"][i], sentence_id=f"c::tf{i}")
        q = qg.q_true_false(s, v)
        if q:
            answers.add(q["answer"])
            if q["answer"] == "Faux":
                assert q["falsity_evidence"] and "le cours dit aussi" in q["explanation"]
                assert check_question(q)[0] == []
    assert answers                                                  # au moins une question produite


# ── 2. Validateur ───────────────────────────────────────────────────────────────────────────────
BASE = {"course_id": "c", "sentence_id": "s", "page": 1}


def test_statement_without_proof_is_rejected():
    q = dict(BASE, template="statement_true", question="Laquelle de ces affirmations est exacte ?",
             options=["Registry : dépôt privé", "Image : dépôt privé", "Volume : dépôt privé", "Docker Machine : dépôt privé"],
             answer="Registry : dépôt privé", answer_index=0, source_text="Registry : dépôt privé")
    assert "E18" in check_question(q)[0]


def test_equivalent_options_and_missing_answer_and_grammar_are_rejected():
    q = dict(BASE, template="definition_term", question="Quel terme correspond à : « … » ?",
             options=["VM", "Virtual Machine", "Docker", "Kubernetes"], answer="VM", answer_index=0,
             source_text="VM : une machine émulée")
    assert "E19" in check_question(q)[0]
    q2 = dict(q, options=["Registry", "Image", "Volume", "Dockerfile"], answer="Registry",
              source_text="Une image est un modèle")
    assert "E20" in check_question(q2)[0]
    q3 = dict(BASE, template="cloze_term", question="Complétez : « On démarre l'_____ avec docker run »",
              options=["image", "conteneur", "volume", "registry"], answer="image", answer_index=0,
              source_text="On démarre l'image avec docker run")
    assert "E21" in check_question(q3)[0]


# ── 3. Mauvaises réponses ───────────────────────────────────────────────────────────────────────
def test_fake_acronyms_are_not_distractors():
    footer = [sentence(50 + k, "ESPRIT Se former autrement", "Pied", "FACT", page=k) for k in range(6)]
    c = course()
    c["sentences"] += footer + [sentence(70, "Le chapitre II présente le moteur Docker et HDFS", "Intro", "FACT"),
                                sentence(71, "HDFS stocke les blocs sur plusieurs nœuds", "Intro", "FACT")]
    v = vocab_of(c)
    assert "esprit" not in v.terms and "ii" not in v.terms and "hdf" in v.terms


def test_article_must_fit_the_blank():
    v = vocab_of(course())
    assert qg._fits_article("On démarre l'", "image", v) and not qg._fits_article("On démarre l'", "conteneur", v)
    assert not qg._fits_article("On démarre le ", "image", v)
    assert qg._fits_article("He uses an ", "image", v, "en") and not qg._fits_article("He uses an ", "volume", v, "en")


# ── 4. Règles du type de connaissance ───────────────────────────────────────────────────────────
def test_rules_v2_recognise_steps_and_labelled_qualities(monkeypatch):
    monkeypatch.setattr(settings, "type_rules_v2", True)
    assert rule_type({"text": "Créer un job freestyle dans Jenkins.", "section_title": "Configuration"}) == "PROCESS"
    assert rule_type({"text": "3/Assign a category to the appraisal", "section_title": "Patterns"}) == "PROCESS"
    assert rule_type({"text": "Léger : les conteneurs partagent l'OS hôte", "section_title": "Docker - Avantages"}) == "ADVANTAGE"
    assert rule_type({"text": "Registry : dépôt privé d'images Docker", "section_title": "Lexique"}) == "DEFINITION"
    assert not starts_with_action("Docker est un logiciel libre")
    monkeypatch.setattr(settings, "type_rules_v2", False)              # ancienne version, pour comparer
    assert rule_type({"text": "Léger : les conteneurs partagent l'OS hôte", "section_title": "Docker - Avantages"}) == "DEFINITION"


# ── 5. Choix du quiz ────────────────────────────────────────────────────────────────────────────
def test_a_question_that_reveals_another_answer_is_not_chosen_with_it():
    a = {"template": "definition_term", "question": "Que fait Registry dans Docker ?", "answer": "un dépôt", "sentence_id": "1"}
    b = {"template": "cloze_term", "question": "Complétez : « Le _____ stocke les images »", "answer": "Registry", "sentence_id": "2"}
    assert _same_knowledge(a, b)


# ── 6. Concurrence et cas limites ───────────────────────────────────────────────────────────────
def test_parallel_generations_do_not_mix():
    c1 = course()
    c2 = course([("Un build est programmé toutes les 5 minutes", "Jenkins", "FACT")])

    def sig(c):
        return [(q["question_id"], tuple(q["options"])) for q in qg.generate_questions(c, None)]

    expected = {1: sig(c1), 2: sig(c2)}
    got = {}
    threads = [threading.Thread(target=lambda k=k, c=c: got.__setitem__(k, sig(c))) for k, c in ((1, c1), (2, c2))] * 1
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert got == expected


def test_empty_or_broken_courses_do_not_crash():
    for cl in ({"sentences": []},
               {"sentences": [{"sentence_id": "c::1", "course_id": "c", "text": "", "importance": "IMPORTANT",
                               "knowledge_type": "FACT"}]}):
        valid, _report = validate_quiz(qg.generate_questions(cl, [{"type": None, "content": None}]))
        assert QuizGenerator._pick_spread(valid, 8) == []


# ── 7. Format servi au backend, reformulation revalidée, Ollama absent ──────────────────────────
class _Predictor:
    def __init__(self, classified):
        self.classified = classified

    def classify(self, analysis):
        return self.classified


def test_served_json_format_and_rewrite_revalidation(monkeypatch, tmp_path):
    import app.ml.predictor as pred
    import app.services.quiz_service as qs
    from app.quiz import quality as qa
    c = course([("Un build est programmé toutes les 5 minutes", "Jenkins", "FACT")])
    monkeypatch.setattr(pred.CoursePredictor, "load", classmethod(lambda cls, *a, **k: _Predictor(c)))
    monkeypatch.setattr(qs, "_DS_OUT", tmp_path)

    def bad_rewrite(self, q):                   # reformulation qui donne la réponse : doit être refusée
        return dict(q, question=f"{q['question']} (réponse : {q['answer']}) ?", question_template=q["question"],
                    rewritten=True)
    monkeypatch.setattr(qa.StemRewriter, "rewrite", bad_rewrite)
    out = QuizGenerator()._generate_via_ds([], "fr", "c", "cours.pdf", 8)
    assert out, "le cours fabriqué doit donner au moins une question"
    for q in out:
        d = q.model_dump()
        assert set(d) == {"question", "options", "correct_answer", "explanation", "difficulty", "concept", "page"}
        assert d["correct_answer"] in d["options"] and "(réponse :" not in d["question"]
    assert (tmp_path / "c_quiz_served.json").exists() and (tmp_path / "c_quiz.json").exists()


def test_ollama_down_keeps_template_stems(monkeypatch):
    from app.quiz import quality as qa
    monkeypatch.setattr(settings, "ollama_base_url", "http://127.0.0.1:9")
    r = qa.StemRewriter(settings)
    q = {"template": "statement_true", "question": "Laquelle de ces affirmations est exacte ?", "answer": "x"}
    assert r.rewrite(dict(q))["question"] == q["question"]
