# -*- coding: utf-8 -*-
"""Données du classificateur de type de connaissance (classificateur hybride, novembre 2026).

Règles fixées AVANT toute expérience (audit validé le 6/11/2026) :
  - entraînement : `annotation_v4_types.csv`, phrases typées, SANS les documents du test humain v7 et
    SANS les 28 phrases de l'ancien test humain (gold_test_v2/v3) qui y figurent avec un type IA ;
  - chaque ligne garde l'ORIGINE de son type : « humain » ou « IA » (colonne `annotator`, partie
    « +type: » comprise). Les deux ne sont jamais présentées comme équivalentes : les scores de
    validation sont calculés sur les lignes humaines seulement ;
  - test final : `type_test_v7.csv` (124 phrases, 3 cours jamais vus, annotation humaine), utilisé
    UNE seule fois, après tous les réglages.
"""
from __future__ import annotations

from pathlib import Path

from app.ml.rules import COARSE
from app.nlp.dataset_schema import read_dataset

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data" / "datasets"
TRAIN_FILE = DATA / "annotation_v4_types.csv"
TEST_FILE = DATA / "type_test_v7.csv"
OLD_GOLD = [DATA / "gold_test_v2.csv", DATA / "gold_test_v3.csv"]
LABELS = ["DEFINITION", "FACT", "PROCESS", "EVALUATION"]


def label_source(annotator: str) -> str:
    """« humain » ou « IA » pour le TYPE (« human-relabel-v4+type:ai-claude-v7 » : type donné par l'IA)."""
    a = annotator or ""
    if "+type:" in a:
        return "humain" if "human" in a.split("+type:", 1)[1] else "IA"
    return "humain" if a.startswith("human") else "IA"


def _typed(rows: list[dict]) -> list[dict]:
    out = []
    for r in rows:
        fine = (r.get("knowledge_type") or "").strip().upper()
        if fine in COARSE:
            out.append(dict(r, fine=fine, y=COARSE[fine], source=label_source(r.get("annotator", "")),
                            group=r.get("source_file") or ""))
    return out


def load_test(path: Path = TEST_FILE) -> list[dict]:
    return _typed(read_dataset(path))


def load_train(path: Path = TRAIN_FILE, test_path: Path = TEST_FILE) -> tuple[list[dict], dict]:
    """Lignes d'entraînement + compte rendu des exclusions (pour le rapport)."""
    rows = _typed(read_dataset(path))
    test_docs = {r.get("source_file") for r in read_dataset(test_path)} if Path(test_path).exists() else set()
    old_gold = {r["row_id"] for g in OLD_GOLD if Path(g).exists() for r in read_dataset(g)}
    keep = [r for r in rows if r["group"] not in test_docs and r["row_id"] not in old_gold]
    info = {"typed": len(rows), "excluded_test_docs": sum(r["group"] in test_docs for r in rows),
            "excluded_old_gold": sum(r["row_id"] in old_gold and r["group"] not in test_docs for r in rows),
            "kept": len(keep), "documents": len({r["group"] for r in keep}),
            "human": sum(r["source"] == "humain" for r in keep), "ai": sum(r["source"] == "IA" for r in keep)}
    return keep, info
