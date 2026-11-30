# -*- coding: utf-8 -*-
"""Diagnostic (outil d'audit) : pour chaque cours, quel moteur de SENS les mauvaises réponses utilisent
réellement (Ollama ou le secours spaCy), en combien de temps, et si deux appels successifs donnent
les mêmes vecteurs. Ne modifie rien.

    .venv\\Scripts\\python -m scripts.diag_ollama
"""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main() -> None:
    import numpy as np
    from app.quiz import quality as qa
    from app.quiz.distractor_generator import CourseVocabulary
    from scripts.audit_quiz import load_courses, retype
    for course in load_courses():
        cl = retype(course["classified"])
        lang = qa.course_language(cl.get("sentences", []), cl.get("language"))
        sents = [dict(s, language=lang) for s in cl.get("sentences", [])]
        runs = []
        for _ in range(2):
            v = CourseVocabulary(sents)
            t = time.perf_counter()
            table = v._semantic_table()
            runs.append((v.semantic_engine, round(time.perf_counter() - t, 1), table))
        (e1, s1, t1), (e2, s2, t2) = runs
        same = e1 == e2 and t1.keys() == t2.keys() and all(np.allclose(t1[k], t2[k]) for k in t1)
        print(f"{course['name'][:40]:40s} termes={len(v.terms):4d}  appel 1 : {e1:32s} {s1:5.1f} s   "
              f"appel 2 : {e2:32s} {s2:5.1f} s   identiques={same}")


if __name__ == "__main__":
    main()
