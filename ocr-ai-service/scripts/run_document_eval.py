# -*- coding: utf-8 -*-
"""Mesure du document hiérarchique sur des PDF représentatifs (outil de dev).

Usage (dans ocr-ai-service, service arrêté ou non) :
    .venv\\Scripts\\python -m scripts.run_document_eval pipeline
    .venv\\Scripts\\python -m scripts.run_document_eval auto      (Docling)
Résultat : models/titles/document_<moteur>.json
"""
import sys

UPLOADS = [
    "08ad3edc-df1d-4aa3-bf64-2e8be22fa1f2",  # convention de stage scannée (OCR)
    "57b79435-a596-43d2-b8e2-44d43ca3dcab",  # notice Amazon bilingue, 2 colonnes
    "94e36c53-4d2d-4897-b49d-a2f3f18e48fc",  # cours SQL
    "01bec9d3-2c78-4b8c-9d8d-6df6b142b2ef",  # Hadoop, diapositives paysage
    "ae253a11-91bf-4eff-86eb-4abcba47d517",  # services Web REST
    "15d13170-b656-4f6f-a9ca-0ada4c438bd2",  # génie logiciel, chapitre 2
    "1072ef25-dac9-4045-b853-179711391fb1",  # article commerce mondial
    "f3e29deb-1ce1-4942-bd93-1ed0686cf524",  # accord par articles
]

if __name__ == "__main__":
    engine = sys.argv[1] if len(sys.argv) > 1 else "pipeline"
    extra = sys.argv[2:]  # identifiants supplémentaires (ex. SOX 128 pages)
    double = "double" in extra  # ancienne façon : PDF rouvert à l'étape 8
    extra = [x for x in extra if x != "double"]
    from app.evaluation.document_eval import run
    out = run(UPLOADS + extra, tag=engine + ("_double" if double else ""), engine=engine,
              single_read=not double)
    print("Résultat :", out)
