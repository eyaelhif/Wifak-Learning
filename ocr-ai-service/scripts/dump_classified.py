# -*- coding: utf-8 -*-
"""Audit du quiz (outil de dev) : enregistre, pour chaque cours analysé, les phrases CLASSÉES
(importance, type, difficulté, concept) et le contenu structuré. Permet de rejouer la génération
des questions sans les modèles entraînés. Les cours ne sont jamais modifiés.

    .venv\\Scripts\\python -m scripts.dump_classified
Résultat : data/quiz_eval/classified/*.json
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main() -> None:
    os.chdir(ROOT)
    from app.ml.predictor import CoursePredictor
    from app.quiz.evaluate_quiz import _latest_analyses
    out = ROOT / "data" / "quiz_eval" / "classified"
    out.mkdir(parents=True, exist_ok=True)
    predictor = CoursePredictor.load()
    analyses = _latest_analyses()
    for n, (name, path) in enumerate(sorted(analyses.items())):
        print(f"\r{n + 1}/{len(analyses)} {name[:50]:50s}", end="", flush=True)
        d = json.loads(path.read_text(encoding="utf-8"))
        d["course_id"] = d.get("course_id") or path.stem
        classified = predictor.classify(d)
        safe = re.sub(r"[^\w.-]+", "_", name)[:80]
        (out / f"{safe}.json").write_text(json.dumps(
            {"name": name, "classified": classified, "structured_content": d.get("structured_content")},
            ensure_ascii=False), encoding="utf-8")
    print(f"\n{len(analyses)} cours -> {out}")


if __name__ == "__main__":
    main()
