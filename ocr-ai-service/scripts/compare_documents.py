# -*- coding: utf-8 -*-
"""Compare deux mesures du document du lecteur (outil de dev).

    .venv\\Scripts\\python -m scripts.compare_documents models\\titles\\document_auto_reference.json models\\titles\\document_auto.json
Vérifie, PDF par PDF, que titre, sommaire, blocs, statistiques et mesures de
fidélité sont identiques (les durées sont ignorées).
"""
import json
import sys


def load(path):
    return json.load(open(path, encoding="utf-8"))["docs"]


def main(a, b):
    A, B = load(a), load(b)
    same = 0
    for uid in A:
        da, db = A[uid], B.get(uid)
        if db is None or "document" not in da or "document" not in db:
            print(f"{uid[:8]}  ABSENT / ERREUR  {str(db.get('error') if db else '')[:120]}")
            continue
        diffs = []
        for key in ("title", "engine", "outline", "blocks", "stats", "pages", "metadata"):
            if da["document"].get(key) != db["document"].get(key):
                diffs.append(key)
        if da.get("fidelity") != db.get("fidelity"):
            diffs.append("fidelity")
        if da.get("raw") != db.get("raw"):
            diffs.append("raw")
        if diffs:
            print(f"{uid[:8]}  DIFFÉRENT : {', '.join(diffs)}")
        else:
            same += 1
            print(f"{uid[:8]}  identique")
    print(f"\n{same}/{len(A)} documents identiques")
    with open("models/titles/compare_documents.txt", "w", encoding="utf-8") as f:
        f.write(f"{same}/{len(A)}\n")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
