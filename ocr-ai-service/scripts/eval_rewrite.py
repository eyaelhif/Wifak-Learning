# -*- coding: utf-8 -*-
"""Étape 0 — mesure de la reformulation Ollama des énoncés (quality.StemRewriter), sans rien modifier.

Rejoue EXACTEMENT le chemin du service (quiz_service._generate_via_ds) sur les 31 cours classés :
génération -> validation -> choix des 8 questions -> reformulation -> revalidation (check_question +
rewrite_ok) -> question servie. Pour chaque question choisie, enregistre :
  non_concernee         gabarit hors de StemRewriter.TEMPLATES (l'énoncé du gabarit est servi) ;
  acceptee              reformulation servie ;
  refusee_rewrite_ok    texte proposé par Ollama refusé par rewrite_ok (guillemets, mots nouveaux, longueur…) ;
  refusee_controles     texte accepté par rewrite_ok mais refusé à la revalidation (codes E) ;
  indisponible          Ollama n'a pas répondu (le service coupe alors la reformulation pour ce cours) ;
  non_tentee            après une indisponibilité, comme dans le service.
Le texte proposé par Ollama est gardé même quand il est refusé (pour l'évaluation A/B à venir).
Conditions enregistrées : modèle, digest, adresse, délai, température (0, fixée dans quality.py).

    .venv\\Scripts\\python -m scripts.eval_rewrite [tag] [--repeat 2] [--ref apres_C_pc2]
Résultats : data/quiz_eval/eval_rewrite_<tag>.json et .md
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
EVAL = ROOT / "data" / "quiz_eval"


def course_questions(course: dict, limit: int = 8):
    """Questions choisies (dictionnaires complets) + mots du cours, comme le service."""
    from app.quiz import quality as qa
    from app.quiz.question_generator import generate_questions
    from app.quiz.validator import validate_quiz
    from app.services.quiz_service import QuizGenerator
    from scripts.audit_quiz import retype
    classified = retype(course["classified"])
    sentences = classified.get("sentences", [])
    course_words = qa.course_word_counts([s.get("text") or "" for s in sentences])
    generated = generate_questions(classified, course.get("structured_content"))
    valid, _ = validate_quiz(generated, course_words=course_words, n_sentences=len(sentences))
    return QuizGenerator._pick_spread(valid, limit), course_words, len(sentences)


def rewrite_course(chosen: list[dict], course_words, n_sentences: int, rewriter, captured: list) -> list[dict]:
    """Même logique que quiz_service (lignes « reformulation des énoncés »), avec le détail de chaque cas."""
    from app.quiz import quality as qa
    from app.quiz.validator import check_question
    out = []
    for q in chosen:
        rec = {"question_id": q["question_id"], "template": q["template"], "original": q["question"],
               "answer": q.get("answer"), "language": q.get("language")}
        if not str(q.get("template", "")).startswith(rewriter.TEMPLATES):
            rec["statut"] = "non_concernee"
            out.append(rec)
            continue
        if not rewriter.enabled:
            rec["statut"] = "non_tentee"
            out.append(rec)
            continue
        before = Counter(rewriter.stats)
        captured.clear()
        t = time.perf_counter()
        r = rewriter.rewrite(dict(q))
        rec["secondes"] = round(time.perf_counter() - t, 2)
        rec["propose"] = captured[-1] if captured else None
        delta = Counter(rewriter.stats) - before
        if r.get("rewritten"):
            errors, _w = check_question(r, course_words, n_sentences)
            ok = qa.rewrite_ok(q["question"], r["question"], q.get("answer", ""), q.get("language") or "fr")
            if errors or not ok:
                rec.update(statut="refusee_controles", erreurs=errors, rewrite_ok=ok)
            else:
                rec.update(statut="acceptee", reformule=r["question"])
        elif delta.get("indisponible"):
            rec["statut"] = "indisponible"
        else:
            rec["statut"] = "refusee_rewrite_ok"
        out.append(rec)
    return out


def _capture_rewrite_ok(captured: list) -> None:
    """Garde le texte proposé par Ollama (rewrite_ok est appelé par StemRewriter.rewrite) ; le résultat
    de rewrite_ok n'est pas modifié."""
    from app.quiz import quality as qa
    if getattr(qa.rewrite_ok, "_eval_capture", False):
        return
    original = qa.rewrite_ok

    def capture(orig, rewritten, answer, lang):
        captured.append(rewritten)
        return original(orig, rewritten, answer, lang)

    capture._eval_capture = True
    qa.rewrite_ok = capture


def summarize(items: list[dict]) -> dict:
    by_tpl = defaultdict(Counter)
    for it in items:
        by_tpl[it["template"]][it["statut"]] += 1
    concerned = [it for it in items if it["statut"] != "non_concernee"]
    secs = [it["secondes"] for it in items if "secondes" in it]
    return {"questions_choisies": len(items), "concernees": len(concerned),
            "statuts": dict(Counter(it["statut"] for it in items)),
            "par_gabarit": {k: dict(v) for k, v in sorted(by_tpl.items())},
            "erreurs_revalidation": dict(Counter(e for it in items for e in it.get("erreurs", []))),
            "secondes_moyennes_par_appel": round(sum(secs) / len(secs), 2) if secs else None}


def main(argv=None) -> None:
    from app.core.config import settings
    from app.quiz import quality as qa
    from scripts.audit_quiz import load_courses, ollama_models
    ap = argparse.ArgumentParser(description="Mesure de la reformulation Ollama (aucune modification).")
    ap.add_argument("tag", nargs="?", default="ref0")
    ap.add_argument("--repeat", type=int, default=1, help="2 = deux passages pour vérifier la reproductibilité")
    ap.add_argument("--ref", default=None, help="audit_<ref>.json : vérifie que les questions choisies sont les mêmes")
    a = ap.parse_args(argv)
    captured: list = []
    _capture_rewrite_ok(captured)
    ref = None
    if a.ref:
        ref = {c["name"]: [q["question_id"] for q in c["chosen"]]
               for c in json.loads((EVAL / f"audit_{a.ref}.json").read_text(encoding="utf-8"))["courses"]}
    runs, mismatch = [], []
    t0 = time.perf_counter()
    for rep in range(max(1, a.repeat)):
        items = []
        for course in load_courses():
            chosen, words, n = course_questions(course)
            if ref is not None and rep == 0 and [q["question_id"] for q in chosen] != ref.get(course["name"]):
                mismatch.append(course["name"])
            rw = qa.StemRewriter(settings)          # un par cours, comme dans le service
            for it in rewrite_course(chosen, words, n, rw, captured):
                items.append({"course": course["name"], **it})
        runs.append(items)
        print(f"passage {rep + 1} : {summarize(items)['statuts']}")
    rw = qa.StemRewriter(settings)
    cond = {"modele": rw.model, "adresse": rw.base, "delai_s": rw.timeout, "temperature": 0,
            "active": bool(getattr(settings, "quiz_rewrite_llm", True)),
            "ollama": ollama_models(rw.base), "secondes": round(time.perf_counter() - t0, 1)}
    summary = summarize(runs[0])
    if len(runs) > 1:
        a1 = {(i["course"], i["question_id"]): i.get("propose") for i in runs[0]}
        a2 = {(i["course"], i["question_id"]): i.get("propose") for i in runs[1]}
        comparable = [k for k in a1 if a1[k] is not None and a2.get(k) is not None]
        summary["reproductibilite"] = {"comparees": len(comparable),
                                       "identiques": sum(a1[k] == a2[k] for k in comparable)}
    if ref is not None:
        summary["questions_choisies_identiques_a_la_reference"] = not mismatch
        summary["cours_differents_de_la_reference"] = mismatch
    out = {"tag": a.tag, "conditions": cond, "resume": summary, "questions": runs[0]}
    (EVAL / f"eval_rewrite_{a.tag}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    md = [f"# Reformulation Ollama — mesure {a.tag}", "",
          f"Modèle `{cond['modele']}` · Ollama : {cond['ollama']} · délai {cond['delai_s']} s · température 0 · "
          f"{cond['secondes']} s au total.", "",
          f"{summary['questions_choisies']} questions choisies, {summary['concernees']} concernées (gabarits "
          f"{', '.join(rw.TEMPLATES)}).", "", "| Statut | Questions |", "|---|---|"]
    md += [f"| {k} | {v} |" for k, v in sorted(summary["statuts"].items())]
    md += ["", "| Gabarit | " + " | ".join(sorted(summary["statuts"])) + " |",
           "|---|" + "---|" * len(summary["statuts"])]
    for tpl, c in summary["par_gabarit"].items():
        md.append(f"| {tpl} | " + " | ".join(str(c.get(s, 0)) for s in sorted(summary["statuts"])) + " |")
    if summary["erreurs_revalidation"]:
        md += ["", f"Codes de la revalidation : {summary['erreurs_revalidation']}"]
    if "reproductibilite" in summary:
        r = summary["reproductibilite"]
        md += ["", f"Reproductibilité : {r['identiques']} textes proposés identiques sur {r['comparees']} entre deux passages."]
    md += ["", "## Exemples (original → proposé)", "", "| cours | statut | original | proposé |", "|---|---|---|---|"]
    for it in [i for i in runs[0] if i.get("propose")][:40]:
        cell = lambda t: str(t or "").replace("|", "/").replace("\n", " ")[:120]  # noqa: E731
        md.append(f"| {it['course'][:25]} | {it['statut']} | {cell(it['original'])} | {cell(it['propose'])} |")
    (EVAL / f"eval_rewrite_{a.tag}.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    print("Rapport :", EVAL / f"eval_rewrite_{a.tag}.md")


if __name__ == "__main__":
    main()
