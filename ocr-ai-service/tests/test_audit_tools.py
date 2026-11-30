"""Outils de mesure de l'étape 0 (aucun ne modifie le module de quiz) :
audit_quiz (rejetées, moteur de sens, conditions), compare_audit (contenu seul, conditions signalées),
eval_rewrite (statuts de la reformulation), eval_importance_ranking (métriques de classement).

Lancer : python -m pytest tests/test_audit_tools.py
"""
import copy

from scripts import audit_quiz as AQ
from scripts import compare_audit as CA
from scripts import eval_importance_ranking as IR
from scripts import eval_rewrite as RW


def _course():
    sents = [{"sentence_id": f"c1::{i}", "course_id": "c1", "text": t, "page": 1, "section_id": "s1",
              "section_title": "Docker - Lexique", "language": "fr", "importance": "IMPORTANT",
              "knowledge_type": "DEFINITION", "knowledge_subtype": "DEFINITION", "quiz_candidate": True}
             for i, t in enumerate(["Image : Modèle en lecture seule servant à créer des conteneurs",
                                    "Registry : Dépôt privé d'images Docker pour une entreprise",
                                    "Conteneur : Instance exécutée d'une image Docker sur un hôte",
                                    "Dockerfile : Fichier texte qui décrit la construction d'une image"])]
    return {"name": "c1.pdf", "classified": {"course_id": "c1", "language": "fr", "sentences": sents},
            "structured_content": [{"type": "list", "content": s["text"], "page": 1} for s in sents]}


def test_audit_records_rejected_engine_and_conditions(monkeypatch):
    from app.core.config import settings
    monkeypatch.setattr(settings, "quiz_distractors_semantic", "off")
    c = AQ.run_course(_course())
    assert {"rejected_items", "conditions", "language"} <= set(c)
    assert c["conditions"]["semantic_engine"] == "off" and c["conditions"]["semantic_fallback"] is False
    assert c["generated"] == c["valid"] + len(c["rejected_items"])
    for r in c["rejected_items"]:
        assert r["errors"] and r["question"] and r["options"]
    s = AQ.summarize([c])
    assert s["rejetees_enregistrees"] == len(c["rejected_items"]) and s["moteurs_semantiques"] == {"off": 1}


def test_manifest_has_only_listed_settings():
    m = AQ.manifest("config")
    assert set(m["reglages"]) <= set(AQ.SETTINGS_KEYS)
    assert m["empreinte_module"] and all(f in m["fichiers"] for f in AQ.MODULE_FILES)


def test_ollama_absent_is_reported_not_raised():
    r = AQ.ollama_models("http://127.0.0.1:9")
    assert r["disponible"] is False and r["raison"]


def _audit(engine="ollama:m", extra=None):
    q = {"question_id": "q1", "template": "definition_term", "question": "Q ?", "options": ["a", "b", "c", "d"],
         "answer": "a", "answer_index": 0}
    c = {"name": "c1", "generated": 2, "valid": 1, "rejections": {"E5": 1}, "valid_items": [q], "chosen": [q],
         "rejected_items": [], "conditions": {"semantic_engine": engine}}
    return {"tag": "t", "manifest": {"date": "x", "empreinte_module": "m", "reglages": {}}, "courses": [dict(c, **(extra or {}))]}


def test_compare_content_only_and_conditions_reported():
    a, b = _audit(), _audit("spacy")
    b["manifest"]["date"] = "y"
    same, _ = CA.compare(a, b)
    assert same                                              # date et moteur : conditions, pas contenu
    assert any("moteur de sens différent" in n for n in CA.conditions_diff(a, b))
    c = copy.deepcopy(a)
    c["courses"][0]["chosen"] = []
    assert CA.compare(a, c)[0] is False
    old = {"tag": "o", "courses": [{k: v for k, v in a["courses"][0].items() if k not in ("rejected_items", "conditions")}]}
    assert CA.compare(a, old)[0]                             # mesure ancienne : rejetées non comparées
    assert any("non enregistrées" in n for n in CA.conditions_diff(a, old))


class FakeRewriter:
    TEMPLATES = ("definition_meaning", "evaluation_")

    def __init__(self, replies):
        self.replies, self.enabled, self.stats = list(replies), True, {}

    def rewrite(self, q):
        kind, text = self.replies.pop(0)
        if kind == "down":
            self.enabled = False
            self.stats["indisponible"] = self.stats.get("indisponible", 0) + 1
            return q
        RW_CAPTURED.append(text)
        if kind == "ok":
            self.stats["reformulée"] = self.stats.get("reformulée", 0) + 1
            return dict(q, question=text, question_template=q["question"], rewritten=True)
        self.stats["refusée"] = self.stats.get("refusée", 0) + 1
        return q


RW_CAPTURED: list = []


def _q(i, tpl="definition_meaning"):
    return {"question_id": f"q{i}", "template": tpl, "question": "Que désigne « Registry » ?",
            "options": ["Dépôt privé d'images", "Instance exécutée", "Fichier texte", "Modèle en lecture seule"],
            "answer": "Dépôt privé d'images", "answer_index": 0, "language": "fr", "course_id": "c1",
            "sentence_id": f"c1::{i}", "source_text": "Registry : Dépôt privé d'images", "page": 1}


def test_rewrite_statuses_follow_the_service_logic():
    chosen = [_q(1, "definition_term"), _q(2), _q(3), _q(4), _q(5), _q(6)]
    rw = FakeRewriter([("ok", "Que désigne donc « Registry » ?"),          # acceptée
                       ("ok", "Que désigne exactement ici vraiment « Registry » ?"),   # > 2 mots nouveaux
                       ("bad", "Registry ?"),                              # refusée par rewrite_ok
                       ("down", None)])                                    # indisponible, puis non tentée
    out = RW.rewrite_course(chosen, None, 10, rw, RW_CAPTURED)
    assert [o["statut"] for o in out] == ["non_concernee", "acceptee", "refusee_controles", "refusee_rewrite_ok",
                                         "indisponible", "non_tentee"]
    assert out[1]["reformule"] == "Que désigne donc « Registry » ?" and out[3]["propose"] == "Registry ?"
    s = RW.summarize(out)
    assert s["concernees"] == 5 and s["statuts"]["acceptee"] == 1


def test_ranking_metrics():
    m = IR.ranking_metrics([(0.9, 1), (0.8, 0), (0.7, 1), (0.1, 0)])
    assert m["p@5"] == 0.5 and m["r@8"] == 1.0 and m["hasard"] == 0.5
    assert m["ap"] == round((1 / 1 + 2 / 3) / 2, 3)
    assert IR.ndcg_at([1, 1, 0], 8) == 1.0 and IR.ndcg_at([0, 0], 8) is None
    assert IR.precision_at([], 5) is None
