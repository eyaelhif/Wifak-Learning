"""Mauvaises réponses : proximité de sens (piste 2). Sans Ollama : on vérifie le secours vers les
vecteurs spaCy et le réglage « off » (comportement d'origine).
Lancer : python -m pytest tests/test_distractors_semantic.py
"""
import pytest

from app.core.config import settings
from app.nlp import wordvectors as wv
from app.quiz.distractor_generator import CourseVocabulary


def vocab(terms):
    v = CourseVocabulary.__new__(CourseVocabulary)
    v.terms = {t.lower(): t for t in terms}
    v._sem = None
    return v


def test_off_keeps_original_behaviour(monkeypatch):
    monkeypatch.setattr(settings, "quiz_distractors_semantic", "off")
    assert vocab(["Jenkins", "Travis"])._semantic_sim("Jenkins", "Travis") is None


@pytest.mark.skipif(not wv.available(), reason="vecteurs spaCy absents")
def test_unreachable_ollama_falls_back_to_spacy(monkeypatch):
    monkeypatch.setattr(settings, "quiz_distractors_semantic", "ollama")
    monkeypatch.setattr(settings, "ollama_base_url", "http://127.0.0.1:9")   # personne n'écoute ici
    v = vocab(["Jenkins", "Travis", "Maven"])
    s = v._semantic_sim("Jenkins", "Travis")
    assert v.semantic_engine == "spacy" and s is not None and -1.0 <= s <= 1.0
