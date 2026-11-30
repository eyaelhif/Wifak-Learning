"""Outil d'évaluation automatique (scripts/eval_auto.py) : lecture des réponses du modèle, rotations
des options, signaux, κ, AUC, calibration et rapport — avec un faux Ollama (aucun appel réseau).

Lancer : python -m pytest tests/test_eval_auto.py
"""
from scripts import eval_auto as E

Q = {"question_id": "q1", "course": "c.pdf", "page": 3, "template": "definition_term", "difficulty": "EASY",
     "question": "Quel terme désigne : « Dépôt privé d'images Docker » ?",
     "options": ["Léger", "Registry", "Portable", "Conteneur"], "answer_index": 1,
     "source_text": "Registry : Dépôt privé d'images Docker"}


class Fake:
    """Répond toujours l'option dont le texte est `favori` (ou une lettre fixe), quel que soit l'ordre."""

    def __init__(self, favori="Registry", lettre=None, reply="{}"):
        self.favori, self.lettre, self.reply, self.prompts = favori, lettre, reply, []

    def ask(self, prompt):
        self.prompts.append(prompt)
        if self.lettre:
            return self.reply.format(self.lettre)
        for line in prompt.splitlines():
            if line[:3] in {f"{c}. " for c in "ABCD"} and line[3:] == self.favori:
                return self.reply.format(line[0])
        return "?"

    def embed(self, texts):
        return [[1.0, 0.0] if t == "Registry" else [0.6, 0.8] for t in texts]


def test_parse_letter_variants_and_rejects():
    assert E.parse_letter("B", 4) == 1
    assert E.parse_letter(" (C) ", 4) == 2
    assert E.parse_letter("La réponse est D.", 4) == 3
    assert E.parse_letter("Answer: A", 4) == 0
    assert E.parse_letter("Aucune idée", 4) is None
    assert E.parse_letter("E", 4) is None                 # hors des options


def test_rotations_put_the_answer_in_every_position():
    rots = E.rotations(4, 4)
    assert sorted(r.index(1) for r in rots) == [0, 1, 2, 3]
    assert len(E.rotations(2, 4)) == 2


def test_simulation_counts_original_option_whatever_the_order():
    sim = E.simulate(Q, Fake("Registry"), 4)
    assert sim["sans_cours"]["taux_bonne"] == 1.0 and sim["sans_cours"]["hasard"] == 0.25
    assert E.signals(sim) == {"options_trahissent": True, "se_devine": True, "suspecte": False}
    biased = E.simulate(Q, Fake(lettre="A"), 4)            # toujours « A » : 1 fois sur 4 juste
    assert biased["avec_source"]["taux_bonne"] == 0.25
    assert E.signals(biased)["suspecte"] is True


def test_conditions_and_prompts():
    f = Fake()
    E.simulate(Q, f, 1)
    assert "caché" in f.prompts[0] and "Dépôt privé" not in f.prompts[0]          # options seules
    assert "Extrait du cours" in f.prompts[2] and "Registry : Dépôt" in f.prompts[2]
    tf = dict(Q, template="true_false", options=["Vrai", "Faux"], answer_index=0)
    assert "options_seules" not in E.simulate(tf, Fake("Vrai"), 2)


def test_kappa_auc_and_similarity():
    assert E.kappa([(True, True), (False, False)] * 5) == 1.0
    assert E.kappa([(True, False), (False, True)] * 5) < 0
    assert E.auc([0.9, 0.8], [0.1, 0.2]) == 1.0 and E.auc([0.5], [0.5]) == 0.5
    assert E.similarity(Q, Fake())["cos_reponse"] == [0.6, 0.6, 0.6]
    assert E.similarity(dict(Q, template="order_steps"), Fake()) is None


def test_calibration_and_report(tmp_path, monkeypatch):
    items = E.evaluate([Q, dict(Q, question_id="q2", answer_index=0)], Fake("Registry"), 4, log=lambda *_: None)
    labels = {"q1": {"evidente": True, "probleme": False, "codes": "noo"},
              "q2": {"evidente": False, "probleme": True, "codes": "ooo"}}
    cal = E.calibrate(items, labels)
    assert cal["questions_communes"] == 2
    assert cal["se_devine_vs_evidente"]["accord"] == 1.0
    assert cal["suspecte_vs_probleme"]["les_deux"] == 1
    monkeypatch.setattr(E, "EVAL", tmp_path)                 # aucune étiquette sur disque
    summary = E.summarize(items, {"tag": "t", "modele": "m", "embeddings": "e", "rotations": 4, "secondes": 0})
    assert summary["signaux"]["se_devine"] == 1 and summary["calibration_humain"] == {}
    md = E.report_md(summary, items)
    assert "pas une vérité" in md and "Questions signalées" in md


def test_read_labels_human_csv(tmp_path):
    p = tmp_path / "h.csv"
    p.write_text('id,correct,clarte,fidelite,verdict,distracteurs_codes,flags\n'
                 'q1,oui,2,2,garder,ono,O\nq2,ambiguë,1,2,corriger,ooo,\nq3,oui,2,2,,ooo,\n', encoding="utf-8")
    lab = E.read_labels(p, human=True)
    assert set(lab) == {"q1", "q2"}                         # q3 pas encore évaluée
    assert lab["q1"]["evidente"] and not lab["q1"]["probleme"] and lab["q2"]["probleme"]
