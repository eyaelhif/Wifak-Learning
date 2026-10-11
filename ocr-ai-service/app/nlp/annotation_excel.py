# -*- coding: utf-8 -*-
"""Classeur Excel d'annotation (Phase 1).

Transforme l'échantillon à annoter en un fichier .xlsx pratique :
  - colonnes de labels en JAUNE avec une LISTE DÉROULANTE (pas de faute de frappe
    possible : « DEFINTION » ferait une classe fantôme à l'entraînement) ;
  - suggestions automatiques en gris, juste à côté, pour aider ;
  - colonnes techniques (features) masquées mais conservées (l'entraînement
    relit le fichier tel quel) ;
  - onglet « Guide » : règles d'annotation, exemple, compteur de progression.

Ne JAMAIS écraser un fichier déjà annoté : si le fichier existe, on ne fait rien
(sauf overwrite=True).
"""
from __future__ import annotations

from pathlib import Path

try:
    from app.nlp.dataset_schema import (COLUMNS, IMPORTANCE_LABELS,
                                        KNOWLEDGE_TYPE_LABELS, DIFFICULTY_LABELS)
except Exception:  # noqa: BLE001
    from dataset_schema import (COLUMNS, IMPORTANCE_LABELS,  # type: ignore
                                KNOWLEDGE_TYPE_LABELS, DIFFICULTY_LABELS)

# Colonnes visibles, dans l'ordre de lecture de l'annotateur.
VISIBLE = [
    "row_id", "source_file", "page", "section_title", "text",
    "importance_suggested", "knowledge_type_suggested", "difficulty_suggested", "concept_suggested",
    "importance", "knowledge_type", "difficulty", "concept",
]
HIDDEN = [c for c in COLUMNS if c not in VISIBLE]
ORDER = VISIBLE + HIDDEN

WIDTHS = {"row_id": 16, "source_file": 22, "page": 6, "section_title": 26, "text": 80,
          "importance_suggested": 14, "knowledge_type_suggested": 16,
          "difficulty_suggested": 12, "concept_suggested": 16,
          "importance": 16, "knowledge_type": 18, "difficulty": 12, "concept": 22}

DROPDOWNS = {
    "importance": IMPORTANCE_LABELS,
    "knowledge_type": KNOWLEDGE_TYPE_LABELS,
    "difficulty": DIFFICULTY_LABELS,
}


def write_annotation_xlsx(rows: list[dict], path: str | Path, overwrite: bool = False) -> bool:
    """Écrit le classeur. Renvoie False (sans rien écrire) s'il existe déjà."""
    path = Path(path)
    if path.exists() and not overwrite:
        print(f"[excel] {path} existe déjà -> NON écrasé (tes annotations sont protégées).")
        return False

    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.datavalidation import DataValidation

    font = Font(name="Arial", size=10)
    bold = Font(name="Arial", size=10, bold=True)
    grey = Font(name="Arial", size=10, color="808080")
    yellow = PatternFill("solid", fgColor="FFF2CC")
    header_fill = PatternFill("solid", fgColor="D9E1F2")
    label_header_fill = PatternFill("solid", fgColor="FFD966")

    wb = Workbook()
    ws = wb.active
    ws.title = "Annotation"
    n = len(rows)

    for j, col in enumerate(ORDER, start=1):
        c = ws.cell(row=1, column=j, value=col)
        c.font = bold
        c.fill = label_header_fill if col in ("importance", "knowledge_type", "difficulty", "concept") else header_fill
        c.alignment = Alignment(vertical="center", wrap_text=True)
    for i, r in enumerate(rows, start=2):
        for j, col in enumerate(ORDER, start=1):
            val = r.get(col, "")
            if col in ("page", "section_id", "char_count", "word_count", "is_title", "is_bold",
                       "indent_level", "has_number", "has_definition_cue", "n_merged_blocks"):
                try:
                    val = int(val)
                except (TypeError, ValueError):
                    pass
            elif col in ("position_in_section", "position_in_course"):
                try:
                    val = float(val)
                except (TypeError, ValueError):
                    pass
            c = ws.cell(row=i, column=j, value=val)
            if isinstance(val, str):
                # Texte TOUJOURS brut : une phrase qui commence par « = » ou « + »
                # (ex. « => make up your… ») ne doit pas devenir une formule Excel
                # (erreur #VALUE! et risque d'injection de formule).
                c.data_type = "s"
            if col.endswith("_suggested"):
                c.font = grey
            else:
                c.font = font
            if col in ("importance", "knowledge_type", "difficulty", "concept"):
                c.fill = yellow
            if col == "text":
                c.alignment = Alignment(wrap_text=True, vertical="top")
            else:
                c.alignment = Alignment(vertical="top")

    # Largeurs, colonnes masquées, volet figé, filtres.
    for j, col in enumerate(ORDER, start=1):
        letter = get_column_letter(j)
        ws.column_dimensions[letter].width = WIDTHS.get(col, 12)
        if col in HIDDEN:
            ws.column_dimensions[letter].hidden = True
    ws.freeze_panes = "F2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(ORDER))}{n + 1}"

    # Listes déroulantes sur les colonnes de labels.
    for col, values in DROPDOWNS.items():
        j = ORDER.index(col) + 1
        letter = get_column_letter(j)
        dv = DataValidation(type="list", formula1='"' + ",".join(values) + '"',
                            allow_blank=True, showDropDown=False)
        dv.error = "Choisis une valeur dans la liste."
        dv.errorTitle = "Valeur invalide"
        dv.showErrorMessage = True
        ws.add_data_validation(dv)
        dv.add(f"{letter}2:{letter}{n + 1}")

    # Onglet Guide.
    g = wb.create_sheet("Guide")
    g.column_dimensions["A"].width = 26
    g.column_dimensions["B"].width = 95
    imp_col = get_column_letter(ORDER.index("importance") + 1)
    kt_col = get_column_letter(ORDER.index("knowledge_type") + 1)
    dif_col = get_column_letter(ORDER.index("difficulty") + 1)
    lines = [
        ("GUIDE D'ANNOTATION", ""),
        ("Où écrire", "Onglet « Annotation », colonnes JAUNES uniquement (importance, knowledge_type, difficulty, concept). "
                      "Clique dans la cellule : une flèche apparaît, choisis la valeur. Les colonnes grises "
                      "*_suggested sont des propositions automatiques, souvent fausses : vérifie toujours."),
        ("", ""),
        ("importance", "IMPORTANT = la phrase pourrait servir à une question d'examen. "
                       "NON_IMPORTANT = transition, anecdote, texte administratif, fragment sans contenu."),
        ("knowledge_type", "DEFINITION = dit ce qu'est une notion · FACT = énonce un fait · "
                           "PROCESS = décrit des étapes · COMPARISON = compare deux notions · "
                           "ADVANTAGE = un avantage · DISADVANTAGE = un inconvénient/limite · "
                           "APPLICATION = un usage concret."),
        ("difficulty", "EASY = à retenir tel quel · MEDIUM = demande de comprendre · "
                       "HARD = relie plusieurs notions ou chiffres."),
        ("concept", "La notion principale, 1 à 3 mots (ex. « Docker », « K-means », « word2vec »)."),
        ("NON_IMPORTANT", "Pour une phrase NON_IMPORTANT, tu peux laisser knowledge_type et difficulty vides."),
        ("", ""),
        ("EXEMPLE (ne pas copier)", "« Docker est une plateforme qui permet de créer des conteneurs. » → "
                                    "importance = IMPORTANT · knowledge_type = DEFINITION · difficulty = EASY · concept = Docker"),
        ("", ""),
        ("PROGRESSION", ""),
        ("Lignes au total", f"=COUNTA(Annotation!A2:A{n + 1})"),
        ("importance remplie", f"=COUNTA(Annotation!{imp_col}2:{imp_col}{n + 1})"),
        ("knowledge_type rempli", f"=COUNTA(Annotation!{kt_col}2:{kt_col}{n + 1})"),
        ("difficulty remplie", f"=COUNTA(Annotation!{dif_col}2:{dif_col}{n + 1})"),
        ("% avancement", f"=IFERROR(B14/B13,0)"),
    ]
    for i, (a, b) in enumerate(lines, start=1):
        ca = g.cell(row=i, column=1, value=a)
        cb = g.cell(row=i, column=2, value=b)
        ca.font = bold if a else font
        cb.font = font
        cb.alignment = Alignment(wrap_text=True, vertical="top")
        ca.alignment = Alignment(vertical="top")
    g["A1"].font = Font(name="Arial", size=12, bold=True)
    g["B17"].number_format = "0%"

    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    print(f"[excel] classeur d'annotation -> {path}")
    return True
