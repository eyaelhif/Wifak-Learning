# -*- coding: utf-8 -*-
"""Schéma du dataset d'entraînement du module Data Science (Phase 1).

Une ligne = une phrase/segment d'un cours, avec :
  - la traçabilité vers le cours d'origine (course_id, section, page, texte) ;
  - des features structurelles brutes (issues des TextBlock de l'OCR) ;
  - des SUGGESTIONS automatiques (heuristiques) pour accélérer l'annotation ;
  - les LABELS à annoter à la main (importance, type de connaissance, difficulté).

Aucune donnée n'est inventée : chaque ligne provient d'un vrai extrait de cours.

Colonnes (dans l'ordre) — voir COLUMNS :

  Traçabilité
    row_id           identifiant unique de la ligne (course_id + index)
    course_id        analyse d'origine (storage/results/<course_id>.json)
    source_file      nom du PDF source — clé du split train/test PAR DOCUMENT
    language         langue détectée du cours (fr / en) — pour le preprocessing
    section_id       index de la section/chapitre dans le cours
    section_title    titre de la section (si disponible)
    page             numéro de page/slide source (1re page si phrase fusionnée)
    block_type       type du bloc OCR (paragraph, list, chapter_title…)
    n_merged_blocks  nb de blocs OCR fusionnés pour reconstituer la phrase

  Texte
    text             phrase originale (JAMAIS modifiée : traçabilité)

  Features structurelles (brutes, réutilisées en Phase 3)
    char_count       nombre de caractères
    word_count       nombre de mots
    is_title         1 si la phrase provient d'un titre/sous-titre
    is_bold          1 si le bloc est en gras
    indent_level     niveau d'imbrication de liste (0 = pas une liste)
    has_number       1 si la phrase contient un nombre
    has_definition_cue 1 si un marqueur de définition est présent (est un/désigne…)
    position_in_section  position relative dans la section (0-1)
    position_in_course   position relative dans le cours (0-1)

  Suggestions automatiques (à VÉRIFIER/CORRIGER par l'annotateur)
    importance_suggested
    knowledge_type_suggested
    difficulty_suggested
    concept_suggested

  Labels à annoter (vides au départ)
    importance       IMPORTANT | NON_IMPORTANT
    knowledge_type   DEFINITION | FACT | PROCESS | COMPARISON | ADVANTAGE | DISADVANTAGE | APPLICATION
    difficulty       EASY | MEDIUM | HARD
    concept          nom du concept principal (texte libre court)
    annotator        provenance du label : ai-assisted | human | adjudicated
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

# ── Vocabulaires de labels (source de vérité pour la validation) ───────────
IMPORTANCE_LABELS = ["IMPORTANT", "NON_IMPORTANT"]
KNOWLEDGE_TYPE_LABELS = [
    "DEFINITION", "FACT", "PROCESS", "COMPARISON",
    "ADVANTAGE", "DISADVANTAGE", "APPLICATION",
]
DIFFICULTY_LABELS = ["EASY", "MEDIUM", "HARD"]

# ── Colonnes du dataset (ordre stable pour le CSV) ─────────────────────────
COLUMNS = [
    # traçabilité
    "row_id", "course_id", "source_file", "language",
    "section_id", "section_title", "page", "block_type", "n_merged_blocks",
    # texte
    "text",
    # features structurelles
    "char_count", "word_count", "is_title", "is_bold", "indent_level",
    "has_number", "has_definition_cue", "position_in_section", "position_in_course",
    # suggestions automatiques
    "importance_suggested", "knowledge_type_suggested", "difficulty_suggested",
    "concept_suggested",
    # labels à annoter
    "importance", "knowledge_type", "difficulty", "concept",
    # provenance du label (ai-assisted | human | adjudicated)
    "annotator",
]

LABEL_COLUMNS = ["importance", "knowledge_type", "difficulty", "concept"]


def empty_row() -> dict:
    return {c: "" for c in COLUMNS}


def write_csv(rows: list[dict], path: str | Path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS, extrasaction="ignore")
        writer.writeheader()
        for r in rows:
            writer.writerow({c: r.get(c, "") for c in COLUMNS})


def read_csv(path: str | Path) -> list[dict]:
    with Path(path).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def read_xlsx(path: str | Path, sheet: str = "Annotation") -> list[dict]:
    """Lit le classeur d'annotation (.xlsx) produit par annotation_excel.py."""
    from openpyxl import load_workbook
    wb = load_workbook(path, read_only=True, data_only=True)
    ws = wb[sheet] if sheet in wb.sheetnames else wb.active
    it = ws.iter_rows(values_only=True)
    header = [str(h) if h is not None else "" for h in next(it)]
    rows = []
    for values in it:
        if values is None or all(v is None for v in values):
            continue
        rows.append({h: ("" if v is None else str(v)) for h, v in zip(header, values) if h})
    wb.close()
    return rows


def read_dataset(path: str | Path) -> list[dict]:
    """Lit un dataset annoté, qu'il soit en .xlsx ou en .csv."""
    return read_xlsx(path) if str(path).lower().endswith((".xlsx", ".xlsm")) else read_csv(path)


def write_jsonl(rows: list[dict], path: str | Path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps({c: r.get(c, "") for c in COLUMNS}, ensure_ascii=False) + "\n")


def validate_labeled_row(row: dict) -> list[str]:
    """Renvoie la liste des problèmes d'une ligne ANNOTÉE (vide = valide)."""
    errs = []
    if not (row.get("text") or "").strip():
        errs.append("texte vide")
    imp = (row.get("importance") or "").strip().upper()
    if imp and imp not in IMPORTANCE_LABELS:
        errs.append(f"importance invalide: {imp}")
    kt = (row.get("knowledge_type") or "").strip().upper()
    if kt and kt not in KNOWLEDGE_TYPE_LABELS:
        errs.append(f"knowledge_type invalide: {kt}")
    diff = (row.get("difficulty") or "").strip().upper()
    if diff and diff not in DIFFICULTY_LABELS:
        errs.append(f"difficulty invalide: {diff}")
    return errs


def dataset_stats(rows: list[dict]) -> dict:
    """Statistiques rapides pour le rapport PFE (distribution des classes)."""
    def dist(col):
        c = {}
        for r in rows:
            v = (r.get(col) or "").strip().upper()
            if v:
                c[v] = c.get(v, 0) + 1
        return dict(sorted(c.items(), key=lambda kv: -kv[1]))

    labeled = [r for r in rows if (r.get("importance") or "").strip()]
    return {
        "total_rows": len(rows),
        "labeled_rows": len(labeled),
        "importance": dist("importance"),
        "knowledge_type": dist("knowledge_type"),
        "difficulty": dist("difficulty"),
        "courses": len({(r.get("course_id") or "") for r in rows}),
        "source_files": len({(r.get("source_file") or "") for r in rows}),
    }
