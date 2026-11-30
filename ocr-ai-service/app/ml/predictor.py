# -*- coding: utf-8 -*-
"""Phase 7 — Classification d'un NOUVEAU cours.

Entrée : l'analyse OCR d'un cours telle que le service la produit déjà
(`storage/results/<course_id>.json`, champ `structured_content`). Le code OCR
n'est pas modifié : on ne fait que LIRE son résultat.

Sortie : chaque phrase du cours avec
  - traçabilité : sentence_id, course_id, section_id, section_title, page, block_type, texte original ;
  - importance (IMPORTANT / NON_IMPORTANT) + importance_score (probabilité) ;
  - type de connaissance (DEFINITION / FACT / PROCESS / EVALUATION) + sous-type
    (ex. ADVANTAGE / DISADVANTAGE pour une EVALUATION) — seulement si IMPORTANT ;
  - difficulté a priori (EASY / MEDIUM / HARD) + détail des points — seulement si IMPORTANT ;
  - concept principal (+ règle utilisée).

Les phrases sont reconstruites EXACTEMENT comme pour le dataset d'entraînement
(`app.nlp.build_dataset._rows_for_course`) : mêmes phrases, mêmes features, pas de
décalage entre entraînement et production.

Usage :
    python -m app.ml.predictor --analysis storage/results/<id>.json
    python -m app.ml.predictor --latest          # dernière analyse de storage/results
    # -> data/processed/<course_id>_classified.json (+ .csv pour relecture)

Depuis le code (API, Phase 8+) :
    from app.ml.predictor import CoursePredictor
    result = CoursePredictor.load().classify(analysis_dict)
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import time
from collections import Counter
from pathlib import Path

try:
    from app.ml.difficulty import prior_difficulty
    from app.ml.rules import rule_type
    from app.nlp.build_dataset import _rows_for_course
    from app.nlp.concept_extraction import extract_concept
except Exception:  # noqa: BLE001
    raise

ROOT = Path(__file__).resolve().parents[2]          # ocr-ai-service/
# Garde-fou issu de la grille d'annotation (« méta : plan, objectifs, références… » ->
# NON_IMPORTANT) : appliqué après le modèle, car celui-ci se trompait sur ces phrases
# (ex. « You will master the main linguistic issues for NLP », section « At the end of the course »).
# Titres « méta » : expressions complètes (objectifs DU COURS, pas « Objectifs de l'intégration
# continue ») ou titres qui ne contiennent QUE le mot (« References », « Plan », « Sommaire »).
_META_SECTION = re.compile(r"at the end of the (?:course|lecture|class)|(?:course|learning|lecture) objectives?|"
                           r"objectifs? (?:du cours|pédagogiques?|de (?:la séance|ce cours))|learning outcomes|"
                           r"table of contents|table des matières|course organi[sz]ation|organisation du cours|"
                           r"^\W*(?:outline|plan|sommaire|agenda|references?|références?|bibliograph\w*|"
                           r"acknowledg\w*|remerciements|contacts?|prerequisites|prérequis|questions?)\W*$|"
                           # organisation / logistique (test « LectureSentimentAnalysis_Intro » : « Presentation of the
                           # course. Master X », intervenants, « Today program », modalités de notation)
                           r"presentation of the (?:course|lecture|class)|présentation (?:du|de ce) cours|"
                           r"\bplan (?:du |de |de ce )?(?:cours|module|chapitre|séance)\b|\bplan module\b|course (?:plan|outline)|"
                           r"pedagogical team|équipe pédagogique|teaching team|lecturers?\b|intervenants?|"
                           r"(?:today'?s?|next lectures?'?s?|course|lecture) program(?:me)?|programme (?:du jour|de la séance|du cours)|"
                           # « notation » et « assessment » seuls attrapaient « Data AnNOTATION » et
                           # « RNN-LMs: Assessment » (contenu technique) : limités à la notation du cours
                           r"grading|(?:course|module|student|final)\s+assessment|^\W*assessment\W*$|"
                           r"modalités d'évaluation|évaluation du module|\bnotation\b(?!\s+(?:BIO|IOB|mathématique|"
                           r"math|vectorielle|matricielle))|"
                           r"to go further|going further|further reading|pour aller plus loin|lectures? complémentaires?", re.I)
_META_SENTENCE = re.compile(r"^\W*(?:you will|vous (?:allez|serez|saurez|pourrez)|in this (?:course|lecture)|"
                            r"dans ce cours)\b", re.I)
MODELS_DIR = ROOT / "models"
TOP_SHARE = 0.10        # part du cours retenue par le classement (en plus des phrases IMPORTANT)
TOP_MIN = 8
SUBTYPES = {"EVALUATION": {"ADVANTAGE", "DISADVANTAGE"}, "FACT": {"COMPARISON", "APPLICATION"}}


def _load_hybrid(models_dir: Path, meta: dict):
    """Classificateur hybride si le réglage le demande ET si son fichier existe ; sinon None (règles)."""
    try:
        from app.core.config import settings
        if str(getattr(settings, "type_classifier", "rules")).lower() != "hybrid":
            return None
    except Exception:  # noqa: BLE001
        return None
    path = Path(models_dir) / "knowledge_type_hybrid" / "model.joblib"
    if not path.exists():
        meta["knowledge_type_hybrid"] = {"absent": str(path), "repli": "règles"}
        return None
    import joblib
    meta["knowledge_type_hybrid"] = {"model": "hybride règles + régression logistique", "path": str(path)}
    return joblib.load(path)


class CoursePredictor:
    """Charge une fois les modèles sauvegardés (importance, type) et classe des cours."""

    _instance: "CoursePredictor | None" = None

    def __init__(self, importance_model, type_model, meta: dict, type_hybrid=None):
        self.importance_model = importance_model
        self.type_model = type_model
        self.meta = meta
        self.type_hybrid = type_hybrid          # classificateur hybride (réglage type_classifier = "hybrid")

    @classmethod
    def load(cls, models_dir: Path | str = MODELS_DIR) -> "CoursePredictor":
        """Chargement paresseux et unique (singleton) : l'API ne recharge pas les modèles à chaque requête."""
        if cls._instance is None:
            import joblib
            models_dir = Path(models_dir)
            imp_path = models_dir / "importance" / "model.joblib"
            typ_path = models_dir / "knowledge_type" / "model.joblib"
            for p in (imp_path, typ_path):
                if not p.exists():
                    raise FileNotFoundError(f"Modèle absent : {p} (lancer run_train_importance.bat / "
                                            f"run_train_knowledge_type.bat)")
            meta = {}
            for name in ("importance", "knowledge_type"):
                mp = models_dir / name / "metadata.json"
                if mp.exists():
                    m = json.loads(mp.read_text(encoding="utf-8"))
                    meta[name] = {"model": m.get("model"), "created": m.get("created"), "sklearn": m.get("sklearn")}
            cls._instance = cls(joblib.load(imp_path), joblib.load(typ_path), meta, _load_hybrid(models_dir, meta))
        return cls._instance

    # ── classification ─────────────────────────────────────────────────────
    def classify(self, analysis: dict) -> dict:
        t0 = time.time()
        data = dict(analysis)
        data["_source_file"] = (analysis.get("metadata") or {}).get("filename") or analysis.get("title") or ""
        rows = _rows_for_course(data)
        if not rows:
            return {"course_id": analysis.get("course_id"), "sentences": [], "summary": {"n_sentences": 0}}

        imp = self.importance_model.predict(rows)
        # pipeline simple ou ensemble (SoftVote) : les deux exposent classes_ et predict_proba
        classes = getattr(self.importance_model, "classes_", None)
        scores = [None] * len(rows)
        if classes is not None and hasattr(self.importance_model, "predict_proba"):
            proba = self.importance_model.predict_proba(rows)
            k = list(classes).index("IMPORTANT")
            scores = [round(float(p[k]), 3) for p in proba]
        imp = list(imp)
        rules = [None] * len(rows)
        for i, r in enumerate(rows):
            # marqué pour TOUTES les phrases (pas seulement celles prédites IMPORTANT) : le générateur de
            # quiz utilise aussi des phrases secondaires et ne doit jamais interroger sur l'organisation
            # du cours (« You will master sequential models for NLP », « Lab … - Matthieu Labeau »)
            if _META_SECTION.search(r.get("section_title") or "") or _META_SENTENCE.match(r.get("text") or ""):
                imp[i], rules[i] = "NON_IMPORTANT", "meta_section"
        important_idx = [i for i, v in enumerate(imp) if v == "IMPORTANT"]
        # Candidats pour le quiz = phrases IMPORTANT + les mieux CLASSÉES du cours (top-k par score).
        # Après la vérification humaine des labels (round 4), IMPORTANT est rare et strict (≈ 12 %,
        # 2 à 4 % sur certains cours) : le label seul laisserait trop peu de phrases pour un quiz.
        # Le classement, lui, est la qualité mesurée du modèle (AUC ROC, précision@k par cours).
        cand_rule = {i: "important" for i in important_idx}
        eligible = [i for i, r in enumerate(rows)
                    if rules[i] != "meta_section" and scores[i] is not None and not r.get("is_title")
                    and "title" not in (r.get("block_type") or "") and not (r.get("text") or "").rstrip().endswith("?")
                    and len((r.get("text") or "").split()) >= 5]
        k_top = max(TOP_MIN, round(TOP_SHARE * len(rows)))
        for i in sorted(eligible, key=lambda i: -scores[i])[:k_top]:
            cand_rule.setdefault(i, "top_rank")
        cand_idx = sorted(cand_rule)
        types, traces = {}, {}
        if cand_idx:
            if self.type_hybrid is not None:
                ex = self.type_hybrid.explain([rows[i] for i in cand_idx])
                types = {i: d["label"] for i, d in zip(cand_idx, ex)}
                traces = {i: {k: d[k] for k in ("source", "ml_confidence", "rule_id", "needs_review", "abstained",
                                                 "reason")} for i, d in zip(cand_idx, ex)}
            else:
                pred_t = self.type_model.predict([rows[i] for i in cand_idx])
                types = dict(zip(cand_idx, pred_t))

        sentences = []
        for i, r in enumerate(rows):
            concept, concept_rule = extract_concept(r)
            s = {
                "sentence_id": r["row_id"], "course_id": r["course_id"], "section_id": r["section_id"],
                "section_title": r["section_title"], "page": r["page"], "block_type": r["block_type"],
                "text": r["text"], "language": r["language"],
                "importance": str(imp[i]), "importance_score": scores[i], "importance_rule": rules[i],
                "knowledge_type": None, "knowledge_subtype": None,
                "difficulty": None, "difficulty_score": None, "difficulty_detail": None,
                "concept": concept, "concept_rule": concept_rule,
                "quiz_candidate": i in cand_rule, "candidate_rule": cand_rule.get(i),
            }
            if i in types:
                kt = str(types[i])
                fine = rule_type(r)
                s["knowledge_type"] = kt
                s["knowledge_subtype"] = fine if fine in SUBTYPES.get(kt, set()) else kt
                lvl, score, detail = prior_difficulty(r, kt)
                s.update({"difficulty": lvl, "difficulty_score": score, "difficulty_detail": detail})
                if i in traces:                 # seulement en mode hybride : trace de la décision
                    s["type_decision"] = traces[i]
            sentences.append(s)

        imp_s = [s for s in sentences if s["importance"] == "IMPORTANT"]
        summary = {
            "n_sentences": len(sentences), "n_important": len(imp_s),
            "n_quiz_candidates": sum(1 for s in sentences if s["quiz_candidate"]),
            "by_type": dict(Counter(s["knowledge_type"] for s in imp_s)),
            "by_difficulty": dict(Counter(s["difficulty"] for s in imp_s)),
            "concepts": [c for c, _ in Counter(s["concept"] for s in imp_s if s["concept"]).most_common(15)],
            "seconds": round(time.time() - t0, 2),
        }
        return {"course_id": analysis.get("course_id"), "title": analysis.get("title"),
                "source_file": data["_source_file"], "language": analysis.get("language"),
                "models": self.meta, "summary": summary, "sentences": sentences}


def _html(result: dict) -> str:
    """Vue HTML locale (s'ouvre dans le navigateur, sans Excel) pour relire la classification."""
    import html as h
    s = result["summary"]
    color = {"DEFINITION": "#2f5bd3", "FACT": "#5b6472", "PROCESS": "#1f8a4c", "EVALUATION": "#b45309"}
    rows = []
    for x in result["sentences"]:
        imp = x["importance"] == "IMPORTANT"
        kt = x["knowledge_type"] or ""
        badge = (f'<span class="b" style="background:{color.get(kt, "#999")}">{h.escape(x["knowledge_subtype"] or kt)}'
                 f'</span>') if imp else ""
        rows.append(f'<tr class="{"imp" if imp else "non"}"><td>{h.escape(str(x["page"]))}</td>'
                    f'<td>{h.escape(x["section_title"])}</td><td>{h.escape(x["text"])}</td>'
                    f'<td>{badge}</td><td>{h.escape(x["difficulty"] or "")}</td><td>{h.escape(x["concept"])}</td>'
                    f'<td>{x["importance_score"] if x["importance_score"] is not None else ""}</td></tr>')
    return f"""<!doctype html><html lang="fr"><meta charset="utf-8"><title>Classification — {h.escape(str(result.get('source_file')))}</title>
<style>body{{font:14px/1.45 "Segoe UI",Arial,sans-serif;margin:16px;color:#1d2330;background:#f6f7f9}}
table{{border-collapse:collapse;width:100%;background:#fff}}td,th{{border-bottom:1px solid #e3e6ec;padding:6px 8px;vertical-align:top;text-align:left}}
th{{position:sticky;top:0;background:#fff}}tr.non td{{color:#9aa1ad}}tr.imp td:nth-child(3){{font-weight:600}}
.b{{color:#fff;border-radius:6px;padding:1px 7px;font-size:12px;white-space:nowrap}}label{{margin-left:12px}}</style>
<h2>{h.escape(str(result.get('source_file')))}</h2>
<p>{s['n_sentences']} phrases · <b>{s['n_important']} IMPORTANT</b> · types {h.escape(str(s.get('by_type')))} ·
difficulté {h.escape(str(s.get('by_difficulty')))}<label><input type="checkbox" id="only"> seulement IMPORTANT</label></p>
<table><tr><th>Page</th><th>Section</th><th>Phrase (texte original)</th><th>Type</th><th>Difficulté</th><th>Concept</th><th>Score</th></tr>
{''.join(rows)}</table>
<script>document.getElementById('only').onchange=e=>{{for(const r of document.querySelectorAll('tr.non'))r.style.display=e.target.checked?'none':''}}</script>
</html>"""


def _write_outputs(result: dict, out_dir: Path) -> tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    cid = result.get("course_id") or "course"
    jp = out_dir / f"{cid}_classified.json"
    jp.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    cp = out_dir / f"{cid}_classified.csv"
    cols = ["sentence_id", "page", "section_title", "importance", "importance_score", "knowledge_type",
            "knowledge_subtype", "difficulty", "concept", "text"]
    with cp.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(result["sentences"])
    (out_dir / f"{cid}_classified.html").write_text(_html(result), encoding="utf-8")
    return jp, cp


def main() -> None:
    ap = argparse.ArgumentParser(description="Classe les phrases d'un cours analysé (Phase 7).")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--analysis", help="Fichier d'analyse JSON (storage/results/<id>.json)")
    g.add_argument("--latest", action="store_true", help="Dernière analyse de storage/results")
    ap.add_argument("--results-dir", default="storage/results")
    ap.add_argument("--out", default="data/processed")
    args = ap.parse_args()
    if args.latest:
        files = [f for f in Path(args.results_dir).glob("*.json")]
        if not files:
            raise SystemExit(f"Aucune analyse dans {args.results_dir}")
        path = max(files, key=lambda f: f.stat().st_mtime)
    else:
        path = Path(args.analysis)
    analysis = json.loads(path.read_text(encoding="utf-8"))
    result = CoursePredictor.load().classify(analysis)
    jp, cp = _write_outputs(result, Path(args.out))
    s = result["summary"]
    print(f"[predictor] {result.get('source_file')} ({result.get('language')}) — analyse {path.name}")
    print(f"[predictor] {s['n_sentences']} phrases, {s['n_important']} IMPORTANT ({s['seconds']} s)")
    print(f"[predictor] types : {s.get('by_type')} | difficulté : {s.get('by_difficulty')}")
    print(f"[predictor] concepts principaux : {', '.join(s.get('concepts', [])[:10])}")
    print("\n[predictor] exemples de phrases IMPORTANT :")
    for x in [x for x in result["sentences"] if x["importance"] == "IMPORTANT"][:8]:
        print(f"  p.{x['page']} [{x['knowledge_type']}/{x['knowledge_subtype']}, {x['difficulty']}, "
              f"score {x['importance_score']}] ({x['concept']}) {x['text'][:90]}")
    print(f"\n[predictor] -> {jp}\n[predictor] -> {cp}\n[predictor] -> {jp.with_suffix('.html')}")


if __name__ == "__main__":
    main()
