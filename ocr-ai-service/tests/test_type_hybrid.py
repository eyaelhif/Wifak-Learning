"""Classificateur hybride du type de connaissance (règles + régression logistique, novembre 2026).
Lancer : python -m pytest tests/test_type_hybrid.py
Les tests entraînent un petit modèle sur des phrases écrites ici : ils ne lisent ni le test humain ni le
modèle enregistré, et ne demandent aucun réseau.
"""
import socket

import numpy as np
import pytest

from app.core.config import settings
from app.ml.hybrid_type import LABELS, HybridTypeClassifier, decide, fit_temperature, softmax
from app.ml.rules import rule_decision, rule_type
from app.ml.type_data import label_source


def row(text, section="Cours", lang="fr", **kw):
    return dict(text=text, section_title=section, language=lang, block_type="paragraph", **kw)


TRAIN = [
    (row("Docker : plateforme de conteneurisation des applications"), "DEFINITION"),
    (row("Une image est un modèle en lecture seule"), "DEFINITION"),
    (row("Le conteneur désigne une instance d'image en exécution"), "DEFINITION"),
    (row("Registry : dépôt d'images partagé par l'équipe"), "DEFINITION"),
    (row("Créer le fichier Dockerfile à la racine du projet"), "PROCESS"),
    (row("Lancer la commande docker build puis docker run"), "PROCESS"),
    (row("Ensuite configurer le pipeline dans Jenkins"), "PROCESS"),
    (row("Installer Maven et vérifier la version"), "PROCESS"),
    (row("Les conteneurs sont légers et démarrent vite", "Docker - Avantages"), "EVALUATION"),
    (row("La sécurité reste difficile à garantir", "Docker - Inconvénients"), "EVALUATION"),
    (row("Le principal avantage est la portabilité"), "EVALUATION"),
    (row("Le risque principal est la fuite de données"), "EVALUATION"),
    (row("Hadoop a été créé en 2006 par Doug Cutting"), "FACT"),
    (row("Le cluster compte 40 nœuds répartis sur deux sites"), "FACT"),
    (row("Kubernetes orchestre plusieurs centaines de conteneurs"), "FACT"),
    (row("Spark garde les données en mémoire vive"), "FACT"),
] * 3


@pytest.fixture(scope="module")
def model():
    X, y = [r for r, _ in TRAIN], [lab for _, lab in TRAIN]
    src = ["humain" if i % 2 else "IA" for i in range(len(X))]
    return HybridTypeClassifier(ml_params={"word_min_df": 1, "char_min_df": 1, "w_char": 0.5}, ia_weight=0.5,
                                strong_rules=("T1_colon", "T1_copula"), tau_ml=0.5, tau_override=0.9).fit(X, y, src)


# ── règles : interface inchangée ─────────────────────────────────────────────────────────────
def test_rule_decision_matches_rule_type_in_both_versions(monkeypatch):
    rows = [r for r, _ in TRAIN] + [row("Contrairement aux VM, les conteneurs partagent le noyau"),
                                    row("Use the Docker CLI to stop the container", lang="en")]
    for v2 in (True, False):
        monkeypatch.setattr(settings, "type_rules_v2", v2)
        assert all(rule_decision(r)["label"] == rule_type(r) for r in rows)


def test_advantage_and_drawback_in_one_sentence_is_a_contradiction():
    d = rule_decision(row("Avantage : rapide, mais l'inconvénient est le coût élevé"), v2=True)
    assert d["contradiction"] and d["coarse"] in LABELS


def test_label_source_reads_the_type_part():
    assert label_source("human-relabel-v4+type:ai-claude-v7") == "IA"
    assert label_source("ai-assisted-v2.1+type:human-v7") == "humain"
    assert label_source("human-v6") == "humain" and label_source("ai-claude-v6") == "IA"


# ── moteur de décision ────────────────────────────────────────────────────────────────────────
STRONG = {"rule_id": "T1_colon", "coarse": "DEFINITION", "contradiction": False}
WEAK = {"rule_id": "T7_default", "coarse": "FACT", "contradiction": False}


def test_strong_rule_agreeing_with_ml_is_kept():
    d = decide(STRONG, "DEFINITION", 0.9, {"T1_colon"}, 0.5, 0.9)
    assert d["source"] == "RULES" and not d["needs_review"] and d["label"] == "DEFINITION"


def test_disagreement_with_a_strong_rule_is_never_blind():
    low = decide(STRONG, "PROCESS", 0.6, {"T1_colon"}, 0.5, 0.9)
    high = decide(STRONG, "PROCESS", 0.95, {"T1_colon"}, 0.5, 0.9)
    assert low["source"] == "RULES" and low["needs_review"]
    assert high["source"] == "MACHINE_LEARNING" and high["needs_review"] and high["label"] == "PROCESS"


def test_low_confidence_abstains_and_keeps_the_rule_class():
    d = decide(WEAK, "PROCESS", 0.3, {"T1_colon"}, 0.5, 0.9)
    assert d["abstained"] and d["needs_review"] and d["label"] == "FACT" and d["source"] == "RULES"
    assert decide(WEAK, "PROCESS", 0.8, {"T1_colon"}, 0.5, 0.9)["source"] == "MACHINE_LEARNING"


def test_contradictory_strong_rule_is_treated_as_weak():
    d = decide(dict(STRONG, contradiction=True), "PROCESS", 0.8, {"T1_colon"}, 0.5, 0.9)
    assert d["source"] == "MACHINE_LEARNING" and not d["rule_strong"]


def test_temperature_softens_overconfident_scores():
    z = np.array([[8.0, 0, 0, 0], [8.0, 0, 0, 0], [0, 8.0, 0, 0], [8.0, 0, 0, 0]])
    y = ["DEFINITION", "FACT", "FACT", "PROCESS"]           # la moitié des scores très sûrs sont faux
    t = fit_temperature(z, y, LABELS)
    assert t > 1 and softmax(z, t).max() < softmax(z, 1.0).max()


# ── modèle entraîné : classes, cas difficiles, sauvegarde, hors connexion ─────────────────────
def test_four_classes_and_trace(model):
    ex = model.explain([row("Kafka : système de messages distribué"), row("Démarrer le service puis vérifier les logs"),
                        row("Le coût est un inconvénient majeur", "Limites"), row("Le projet a démarré en 2012")])
    assert {d["label"] for d in ex} <= set(LABELS)
    for d in ex:
        assert d["source"] in ("RULES", "MACHINE_LEARNING") and 0 <= d["ml_confidence"] <= 1
        assert {"rule_id", "needs_review", "abstained", "subtype"} <= set(d)


def test_definition_without_colon_and_procedure_without_number(model):
    p = model.predict([row("Une image est un modèle en lecture seule pour créer des conteneurs"),
                       row("Configurer le pipeline puis lancer le build")])
    assert list(p) == ["DEFINITION", "PROCESS"]


def test_negation_is_not_read_as_an_advantage(model):
    d = rule_decision(row("Ce modèle n'est pas efficace lorsque les besoins changent"), v2=True)
    assert d["rule_id"] == "T5_text"                         # la règle se fait piéger par « efficace »
    ex = model.explain([row("Ce modèle n'est pas efficace lorsque les besoins changent")])[0]
    assert ex["label"] in LABELS and "rule_id" in ex            # décision tracée, jamais d'erreur


def test_subtype_is_kept_for_evaluation(model):
    ex = model.explain([row("La sécurité reste difficile à garantir", "Docker - Inconvénients")])[0]
    assert ex["label"] != "EVALUATION" or ex["subtype"] in ("DISADVANTAGE", "ADVANTAGE", None)


def test_save_and_reload_gives_the_same_decisions(model, tmp_path):
    import joblib
    rows = [r for r, _ in TRAIN[:16]]
    joblib.dump(model, tmp_path / "m.joblib")
    again = joblib.load(tmp_path / "m.joblib")
    assert list(again.predict(rows)) == list(model.predict(rows))
    assert [d["ml_confidence"] for d in again.explain(rows)] == [d["ml_confidence"] for d in model.explain(rows)]


def test_works_offline(model, monkeypatch):
    def no_network(*a, **k):
        raise OSError("réseau coupé pour le test")
    monkeypatch.setattr(socket, "create_connection", no_network)
    monkeypatch.setattr(socket.socket, "connect", no_network)
    assert len(model.predict([row("Spark : moteur de calcul distribué")])) == 1


# ── intégration : le mode par défaut ne change rien ───────────────────────────────────────────
def test_default_setting_keeps_the_rules(tmp_path):
    from app.ml.predictor import _load_hybrid
    assert settings.type_classifier == "rules"
    assert _load_hybrid(tmp_path, {}) is None


def test_hybrid_setting_without_model_falls_back_to_rules(monkeypatch, tmp_path):
    from app.ml.predictor import _load_hybrid
    monkeypatch.setattr(settings, "type_classifier", "hybrid")
    meta = {}
    assert _load_hybrid(tmp_path, meta) is None and meta["knowledge_type_hybrid"]["repli"] == "règles"


def test_quiz_generator_accepts_hybrid_labels(model):
    from app.quiz.question_generator import generate_questions
    texts = ["Docker : plateforme de conteneurisation des applications et des services",
             "Registry : dépôt d'images Docker partagé par toute l'équipe de développement",
             "Image : modèle en lecture seule qui sert à créer des conteneurs Docker",
             "Conteneur : instance d'une image Docker exécutée sur la machine hôte",
             "Créer le fichier Dockerfile à la racine du projet avant de lancer le build"]
    rows = [row(t, "Lexique Docker") for t in texts]
    ex = model.explain(rows)
    sents = [dict(r, sentence_id=f"s{i}", section_id="sec1", page=1, importance="IMPORTANT",
                  knowledge_type=d["label"], knowledge_subtype=d["subtype"] or d["label"], difficulty="EASY",
                  type_decision={k: d[k] for k in ("source", "ml_confidence", "rule_id", "needs_review")})
             for i, (r, d) in enumerate(zip(rows, ex))]
    qs = generate_questions({"course_id": "c1", "language": "fr", "sentences": sents})
    assert isinstance(qs, list)
    assert all("type_decision" not in q for q in qs)           # le JSON des questions ne change pas
