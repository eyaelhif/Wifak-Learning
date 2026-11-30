# -*- coding: utf-8 -*-
"""Audit du module de quiz (outil de dev) : rejoue la génération sur les cours déjà classés
(data/quiz_eval/classified, produit par scripts.dump_classified) et mesure, SANS humain :
questions générées / validées / choisies, gabarits, rejets, et des indicateurs de risque.
Sans la reformulation Ollama (énoncés des gabarits ; voir scripts.eval_rewrite). Les cours ne sont
jamais modifiés, le module de quiz non plus (cet outil ne fait que l'appeler).

Étape 0 (mesures, novembre 2026) — en plus des résultats d'avant, identiques :
  * `rejected_items` : chaque question REJETÉE avec son contenu (énoncé, options, réponse, source) et
    ses codes, pour analyser les faux rejets ;
  * `conditions` par cours : moteur de sens RÉELLEMENT utilisé pour les distracteurs (ollama:<modèle>,
    spacy ou off) et repli éventuel ; `manifest` : empreintes des fichiers du module, réglages utiles,
    modèles Ollama présents (nom + digest), versions, entrées ; tout ce qu'il faut pour refaire la mesure ;
  * `--semantic` impose le moteur de sens pour une exécution (référence avec ET sans Ollama).

    .venv\\Scripts\\python -m scripts.audit_quiz [tag] [--semantic config|ollama|spacy|off]
Résultat : data/quiz_eval/audit_<tag>.json (comparer deux mesures : scripts.compare_audit)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import platform
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
CLASSIFIED = ROOT / "data" / "quiz_eval" / "classified"
# fichiers dont dépend le quiz : leur empreinte identifie la version mesurée
MODULE_FILES = ["app/quiz/question_generator.py", "app/quiz/distractor_generator.py", "app/quiz/validator.py",
                "app/quiz/quality.py", "app/quiz/knowledge.py", "app/services/quiz_service.py", "app/ml/rules.py",
                "app/ml/difficulty.py", "app/ml/predictor.py", "app/nlp/feature_extraction.py",
                "app/nlp/concept_extraction.py", "app/nlp/preprocessing.py", "app/nlp/wordvectors.py",
                "app/ml/hybrid_type.py", "app/nlp/type_features.py"]
# réglages utiles à la mesure (liste fermée : aucun secret n'est lu ni écrit)
SETTINGS_KEYS = ["quiz_distractors_semantic", "quiz_distractors_embed_model", "type_rules_v2", "type_classifier",
                 "quiz_rewrite_llm",
                 "quiz_rewrite_timeout", "ollama_model", "chat_model", "ollama_base_url"]


def load_courses() -> list[dict]:
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(CLASSIFIED.glob("*.json"))]


SCHEME = {"DEFINITION": "DEFINITION", "FACT": "FACT", "PROCESS": "PROCESS", "ADVANTAGE": "EVALUATION",
          "DISADVANTAGE": "EVALUATION", "COMPARISON": "FACT", "APPLICATION": "FACT"}


def _hybrid_model():
    """Classificateur hybride si le réglage type_classifier = "hybrid" (comme le prédicteur), sinon None."""
    try:
        from app.core.config import settings
        if str(getattr(settings, "type_classifier", "rules")).lower() != "hybrid":
            return None
        path = ROOT / "models" / "knowledge_type_hybrid" / "model.joblib"
        if not path.exists():
            return None
        import joblib
        return joblib.load(path)
    except Exception:  # noqa: BLE001
        return None


def retype(classified: dict) -> dict:
    """Recalcule le type (règles actuelles de app/ml/rules.py, comme le modèle déployé) et la difficulté
    a priori des phrases candidates : les fichiers classés ont été produits avec les règles d'avant."""
    from app.ml.difficulty import prior_difficulty
    from app.ml.rules import rule_type
    hybrid = _hybrid_model()
    out = dict(classified, sentences=[])
    for s in classified.get("sentences", []):
        s = dict(s)
        if s.get("knowledge_type"):
            fine = rule_type(s)
            kt = str(hybrid.predict([s])[0]) if hybrid is not None else SCHEME[fine]
            s["knowledge_type"] = kt
            s["knowledge_subtype"] = fine if fine != kt and SCHEME[fine] == kt else kt  # comme predictor.py (SUBTYPES)
            lvl, score, detail = prior_difficulty(s, kt)
            s.update(difficulty=lvl, difficulty_score=score, difficulty_detail=detail)
        out["sentences"].append(s)
    return out


# ── moteur de sens réellement utilisé (observé, sans modifier le module) ─────────────────────
_ENGINES: list[str] = []


def _watch_semantic_engine() -> None:
    """Enveloppe CourseVocabulary._semantic_table pour noter le moteur choisi (ollama:<modèle> / spacy / off).
    Le comportement est inchangé : la méthode d'origine est appelée telle quelle."""
    from app.quiz.distractor_generator import CourseVocabulary
    if getattr(CourseVocabulary._semantic_table, "_audit_watch", False):
        return
    original = CourseVocabulary._semantic_table

    def watched(self):
        first = getattr(self, "_sem", None) is None
        table = original(self)
        if first:
            _ENGINES.append((self.semantic_engine, len(getattr(self, "terms", {}) or {})))
        return table

    watched._audit_watch = True
    CourseVocabulary._semantic_table = watched


def requested_engine() -> str:
    try:
        from app.core.config import settings
        return str(getattr(settings, "quiz_distractors_semantic", "ollama") or "off").lower()
    except Exception:  # noqa: BLE001
        return "inconnu"


KEEP = ("question_id", "template", "question", "options", "answer", "answer_index", "explanation",
        "source_text", "page", "section_title", "knowledge_type", "difficulty", "concept", "priority")


def run_course(course: dict, limit: int = 8) -> dict:
    from app.quiz import quality as qa
    from app.quiz.question_generator import generate_questions
    from app.quiz.validator import validate_quiz
    from app.services.quiz_service import QuizGenerator
    _watch_semantic_engine()
    start = len(_ENGINES)
    classified = retype(course["classified"])
    sentences = classified.get("sentences", [])
    generated = generate_questions(classified, course.get("structured_content"))
    valid, report = validate_quiz(generated, course_words=qa.course_word_counts([s.get("text") or "" for s in sentences]),
                                  n_sentences=len(sentences))
    chosen = QuizGenerator._pick_spread(valid, limit)
    engines = _ENGINES[start:]
    asked = requested_engine()
    engine, n_terms = engines[-1] if engines else ("non utilisé (aucune recherche de distracteur)", 0)
    rejected = [{**{k: q.get(k) for k in KEEP}, "errors": q["validation"]["errors"],
                 "warnings": q["validation"]["warnings"], "sentence_id": q.get("sentence_id")}
                for q in generated if q.get("validation", {}).get("errors")]
    return {"name": course["name"], "n_sentences": len(sentences), "generated": len(generated), "valid": len(valid),
            "rejections": report.get("rejections", {}),
            "valid_templates": dict(Counter(q["template"] for q in valid)),
            "chosen": [{k: q.get(k) for k in KEEP} for q in chosen],
            "valid_items": [{k: q.get(k) for k in KEEP} for q in valid],
            "rejected_items": rejected,
            "language": qa.course_language(sentences, classified.get("language")),
            "conditions": {"semantic_engine": engine, "semantic_requested": asked,
                           "semantic_fallback": bool(n_terms) and asked in ("ollama", "spacy")
                           and not engine.startswith(asked)}}


def _md5(path: Path) -> str | None:
    try:
        return hashlib.md5(path.read_bytes()).hexdigest()
    except OSError:
        return None


def ollama_models(base: str | None) -> dict:
    """Modèles présents dans Ollama (nom -> digest), ou la raison de l'absence."""
    if not base:
        return {"disponible": False, "raison": "pas d'adresse"}
    try:
        import httpx
        r = httpx.get(f"{base.rstrip('/')}/api/tags", timeout=5)
        r.raise_for_status()
        return {"disponible": True, "modeles": {m.get("name"): (m.get("digest") or "")[:12]
                                                 for m in r.json().get("models", [])}}
    except Exception as e:  # noqa: BLE001
        return {"disponible": False, "raison": f"{type(e).__name__}"}


def manifest(semantic: str) -> dict:
    """Conditions de la mesure : versions, empreintes, réglages (liste fermée), modèles Ollama, entrées."""
    import numpy
    import sklearn
    try:
        from app.core.config import settings
        conf = {k: getattr(settings, k, None) for k in SETTINGS_KEYS}
    except Exception:  # noqa: BLE001
        conf = {}
    files = {f: _md5(ROOT / f) for f in MODULE_FILES}
    module = hashlib.md5("".join(f"{k}:{v}" for k, v in sorted(files.items())).encode()).hexdigest()
    inputs = {p.name: _md5(p) for p in sorted(CLASSIFIED.glob("*.json"))}
    return {"date": time.strftime("%Y-%m-%d %H:%M:%S"), "python": platform.python_version(),
            "plateforme": platform.platform(), "numpy": numpy.__version__, "sklearn": sklearn.__version__,
            "semantic_impose": semantic, "reglages": conf, "ollama": ollama_models(conf.get("ollama_base_url")),
            "empreinte_module": module, "fichiers": files,
            "empreinte_entrees": hashlib.md5(json.dumps(inputs, sort_keys=True).encode()).hexdigest(),
            "entrees": inputs}


def force_semantic(mode: str) -> None:
    """Impose le moteur de sens pour CETTE exécution seulement (le fichier de réglages n'est pas touché)."""
    if mode == "config":
        return
    from app.core.config import settings
    setattr(settings, "quiz_distractors_semantic", mode)


def summarize(cs: list[dict]) -> dict:
    chosen = [q for c in cs for q in c["chosen"]]
    return {"cours": len(cs), "generees": sum(c["generated"] for c in cs), "validees": sum(c["valid"] for c in cs),
            "choisies": len(chosen), "cours_sans_quiz": sum(1 for c in cs if not c["chosen"]),
            "cours_quiz_incomplet": sum(1 for c in cs if 0 < len(c["chosen"]) < 8),
            "gabarits_choisis": dict(Counter(q["template"] for q in chosen).most_common()),
            "rejets": dict(sum((Counter(c["rejections"]) for c in cs), Counter()).most_common()),
            "rejetees_enregistrees": sum(len(c.get("rejected_items", [])) for c in cs),
            "moteurs_semantiques": dict(Counter(c["conditions"]["semantic_engine"] for c in cs if "conditions" in c)),
            "replis_moteur": sum(1 for c in cs if c.get("conditions", {}).get("semantic_fallback"))}


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="Audit du quiz (mesures, aucune modification du module).")
    ap.add_argument("tag", nargs="?", default="avant")
    ap.add_argument("--semantic", choices=["config", "ollama", "spacy", "off"], default="config",
                    help="moteur de sens des distracteurs pour cette exécution (défaut : réglage du service)")
    a = ap.parse_args(argv)
    force_semantic(a.semantic)
    t0 = time.perf_counter()
    out = {"tag": a.tag, "manifest": manifest(a.semantic), "courses": [run_course(c) for c in load_courses()]}
    out["manifest"]["secondes"] = round(time.perf_counter() - t0, 1)
    out["summary"] = summarize(out["courses"])
    target = ROOT / "data" / "quiz_eval" / f"audit_{a.tag}.json"
    target.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(out["summary"], ensure_ascii=False, indent=1))
    if out["summary"]["replis_moteur"]:
        print(f"ATTENTION : repli du moteur de sens sur {out['summary']['replis_moteur']} cours "
              "(Ollama n'a pas répondu) : mesure non comparable à une mesure faite avec Ollama.")
    print("Détail :", target)


if __name__ == "__main__":
    main()
