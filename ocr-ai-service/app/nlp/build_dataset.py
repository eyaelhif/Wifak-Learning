# -*- coding: utf-8 -*-
"""Phase 1 — Construction du dataset à annoter à partir des analyses existantes (v2).

Lit les analyses produites par le pipeline (storage/results/*.json), parcourt
leur `structured_content` (TextBlock de l'OCR), reconstitue les phrases et écrit :

  1. data/datasets/annotation_v1.csv        — TOUTES les phrases uniques
  2. data/datasets/annotation_sample_v1.csv — échantillon STRATIFIÉ à annoter

Corrections v2 (diagnostiquées sur les données réelles) :
  - dédoublonnage des analyses : 100 analyses pour 15 PDF distincts (cours
    ré-analysés pendant la mise au point de l'OCR). On garde UNE analyse par
    fichier source : la plus récente (meilleure version du pipeline) ;
  - reconstruction des phrases coupées entre deux blocs OCR (25 % des paires
    de blocs consécutifs étaient une même phrase coupée en deux lignes) ;
  - détection des titres : types réels `chapter_title` / `subchapter_title` ;
  - dédoublonnage global des phrases (évite la fuite train/test) ;
  - colonnes `source_file` et `language` (split par document, preprocessing).

L'OCR et les analyses existantes ne sont PAS modifiés : la reconstruction se
fait uniquement dans le dataset, avec traçabilité (page du 1er bloc,
nombre de blocs fusionnés).

Usage :
    python -m app.nlp.build_dataset --input storage/results
    python -m app.nlp.build_dataset --input storage/results --exclude "Privacy,DUE" --sample 600
    python -m app.nlp.build_dataset --input storage/results --all-analyses   # sans dédoublonnage
"""
from __future__ import annotations

import argparse
import json
import random
import re
import unicodedata
from pathlib import Path

try:  # exécuté comme module (app.nlp.build_dataset) ou en direct
    from app.nlp.dataset_schema import empty_row, write_csv, dataset_stats
except Exception:  # noqa: BLE001
    from dataset_schema import empty_row, write_csv, dataset_stats  # type: ignore

# ── Marqueurs linguistiques (FR + EN) pour les suggestions automatiques ─────
# Ordre de PRIORITÉ : indices structurels forts (comparaison, procédure) >
# définition > avantage/inconvénient/application > fait générique.
_CUE_ORDER = ["COMPARISON", "PROCESS", "DEFINITION", "DISADVANTAGE",
              "ADVANTAGE", "APPLICATION"]
_CUE = {
    "COMPARISON": r"\b(contrairement|tandis que|alors que|à la différence|différence entre|"
                  r"par rapport à|versus|compared to|whereas|unlike|difference between)\b",
    "PROCESS": r"\b(d'abord|ensuite|puis|enfin|étapes?|phases?|processus|procédure|"
               r"first,|then,|finally,|the steps)\b",
    "DEFINITION": r"\b(est un|est une|sont des|désigne|se définit|consiste (?:à|en)|"
                  r"appelée?|correspond à|définition|refers to|defined as|is defined)\b",
    "DISADVANTAGE": r"\b(inconvénients?|limites?|défauts?|drawbacks?|disadvantages?|limitations?)\b",
    "ADVANTAGE": r"\b(avantages?|permet de|bénéfices?|atouts?|advantages?|benefits?)\b",
    "APPLICATION": r"\b(utilisé pour|utilise pour|s'applique|cas d'usage|used for|use case)\b",
}
_NUMBER = re.compile(r"\b\d+(?:[.,]\d+)?\b")
_DEF_CUE = re.compile(_CUE["DEFINITION"], re.I)
_ACRONYM = re.compile(r"\b[A-ZÀ-Ý]{2,6}\d*\b")
_CAP = re.compile(r"\b[A-ZÀ-Ý][a-zà-ÿ]{3,}(?:\s+[A-ZÀ-Ý][a-zà-ÿ]{3,})*\b")
_END_PUNCT = re.compile(r"[.!?:;»)\]]$")
_STARTS_LOWER = re.compile(r"^[a-zà-ÿ(]")
_IMAGE_EXT = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp"}


def is_title_type(btype: str) -> bool:
    return "title" in (btype or "").lower()


def split_sentences(text: str) -> list[str]:
    text = re.sub(r"\s+", " ", (text or "").replace("\r\n", "\n")).strip()
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]


def _norm_key(s: str) -> str:
    """Clé de dédoublonnage : minuscules, sans accents ni ponctuation."""
    s = unicodedata.normalize("NFKD", s.lower())
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


# ── Suggestions automatiques (aide à l'annotation, à vérifier) ─────────────
def _suggest_knowledge_type(sentence: str) -> str:
    for label in _CUE_ORDER:
        if re.search(_CUE[label], sentence, re.I):
            return label
    return "FACT"


def _suggest_difficulty(word_count: int, sentence: str) -> str:
    n_numbers = len(_NUMBER.findall(sentence))
    if word_count <= 12 and n_numbers == 0:
        return "EASY"
    if word_count >= 28 or n_numbers >= 2:
        return "HARD"
    return "MEDIUM"


def _suggest_importance(is_title: bool, is_bold: bool, has_def: bool,
                        has_num: bool, word_count: int) -> str:
    if is_title or is_bold or has_def or has_num:
        return "IMPORTANT"
    return "IMPORTANT" if 6 <= word_count <= 40 else "NON_IMPORTANT"


def _suggest_concept(sentence: str) -> str:
    m = _ACRONYM.search(sentence)
    if m:
        return m.group(0)
    caps = _CAP.findall(sentence)
    return max(caps, key=len) if caps else ""


# ── Sélection des analyses ─────────────────────────────────────────────────
def select_analyses(files: list[Path], all_analyses: bool, exclude: list[str]) -> list[dict]:
    """Charge les analyses ; par défaut garde la plus récente par fichier source."""
    loaded = []
    for f in files:
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except Exception as e:  # noqa: BLE001
            print(f"[dataset] ignoré {f.name}: {e}")
            continue
        if not d.get("structured_content"):
            continue
        src = (d.get("metadata") or {}).get("filename") or f.stem
        if Path(src).suffix.lower() in _IMAGE_EXT:
            continue  # images de test (test-ocr.png…), pas des cours
        if any(x and x.lower() in src.lower() for x in exclude):
            print(f"[dataset] exclu (--exclude): {src}")
            continue
        d["_source_file"] = src
        loaded.append(d)

    if all_analyses:
        return loaded
    latest: dict[str, dict] = {}
    for d in loaded:
        src = d["_source_file"]
        if src not in latest or (d.get("created_at") or "") > (latest[src].get("created_at") or ""):
            latest[src] = d
    print(f"[dataset] {len(loaded)} analyses -> {len(latest)} documents distincts "
          f"(1 analyse par document : la plus récente)")
    return list(latest.values())


# ── Reconstruction des phrases coupées entre blocs ─────────────────────────
def merge_continuations(blocks: list[dict]) -> list[dict]:
    """Fusionne un bloc avec le suivant quand la phrase continue sur la ligne
    suivante (même type, même page, pas de ponctuation finale, suite en
    minuscule, pas un nouvel élément de liste). Garde la page du 1er bloc."""
    out: list[dict] = []
    for b in blocks:
        b = dict(b)
        b["_merged"] = 1
        if out:
            prev = out[-1]
            pc = (prev.get("content") or "").strip()
            bc = (b.get("content") or "").strip()
            if (prev.get("type") == b.get("type")
                    and b.get("type") in ("paragraph", "list")
                    and prev.get("page") == b.get("page")
                    and pc and bc
                    and not _END_PUNCT.search(pc)
                    and _STARTS_LOWER.match(bc)
                    and not b.get("marker")):
                prev["content"] = pc + " " + bc
                prev["is_bold"] = bool(prev.get("is_bold")) or bool(b.get("is_bold"))
                prev["_merged"] += 1
                continue
        out.append(b)
    return out


def _rows_for_course(data: dict) -> list[dict]:
    course_id = str(data.get("course_id") or "")
    source_file = data.get("_source_file") or ""
    language = data.get("language") or ""
    blocks = merge_continuations(data.get("structured_content") or [])

    tmp: list[dict] = []
    section_id, section_title = 0, ""
    for block in blocks:
        btype = str(block.get("type") or "").lower()
        content = (block.get("content") or "").strip()
        is_title = is_title_type(btype)
        if is_title:
            section_id += 1
            section_title = re.sub(r"\s+", " ", content)[:120]
        is_bold = 1 if block.get("is_bold") else 0
        indent = int(block.get("indent_level") or 0)
        page = block.get("page")
        units = [re.sub(r"\s+", " ", content)] if is_title else split_sentences(content)
        for sent in units:
            wc = len(sent.split())
            # titres : >= 2 mots ; contenu : >= 4 mots et >= 25 caractères
            if is_title and wc < 2:
                continue
            if not is_title and (wc < 4 or len(sent) < 25):
                continue
            has_num = 1 if _NUMBER.search(sent) else 0
            has_def = 1 if _DEF_CUE.search(sent) else 0
            row = empty_row()
            row.update({
                "course_id": course_id,
                "source_file": source_file,
                "language": language,
                "section_id": section_id,
                "section_title": section_title,
                "page": page if page is not None else "",
                "block_type": btype,
                "n_merged_blocks": block.get("_merged", 1),
                "text": sent,
                "char_count": len(sent),
                "word_count": wc,
                "is_title": 1 if is_title else 0,
                "is_bold": is_bold,
                "indent_level": indent,
                "has_number": has_num,
                "has_definition_cue": has_def,
                "importance_suggested": _suggest_importance(is_title, bool(is_bold), bool(has_def), bool(has_num), wc),
                "knowledge_type_suggested": _suggest_knowledge_type(sent),
                "difficulty_suggested": _suggest_difficulty(wc, sent),
                "concept_suggested": _suggest_concept(sent),
                "_section_id": section_id,
            })
            tmp.append(row)

    # positions relatives (cours / section)
    n = len(tmp)
    sec_total: dict[int, int] = {}
    for r in tmp:
        sec_total[r["_section_id"]] = sec_total.get(r["_section_id"], 0) + 1
    sec_idx: dict[int, int] = {}
    for i, r in enumerate(tmp):
        sid = r.pop("_section_id")
        r["row_id"] = f"{course_id}::{i:04d}"
        r["position_in_course"] = round(i / (n - 1), 3) if n > 1 else 0.0
        k, tot = sec_idx.get(sid, 0), sec_total.get(sid, 1)
        r["position_in_section"] = round(k / (tot - 1), 3) if tot > 1 else 0.0
        sec_idx[sid] = k + 1
    return tmp


def dedupe_rows(rows: list[dict]) -> list[dict]:
    seen, out = set(), []
    for r in rows:
        k = _norm_key(r["text"])
        if k and k not in seen:
            seen.add(k)
            out.append(r)
    return out


def stratified_sample(rows: list[dict], n: int, seed: int = 42) -> list[dict]:
    """Échantillon à annoter : réparti entre documents ET types suggérés,
    en sur-représentant les types rares (sinon ~95 % de FACT)."""
    rng = random.Random(seed)
    buckets: dict[tuple, list[dict]] = {}
    for r in rows:
        buckets.setdefault((r["source_file"], r["knowledge_type_suggested"]), []).append(r)
    for b in buckets.values():
        rng.shuffle(b)
    keys = sorted(buckets)
    rng.shuffle(keys)
    sample: list[dict] = []
    while len(sample) < n and any(buckets[k] for k in keys):
        for k in keys:  # tourniquet : chaque (document, type) fournit une ligne à tour de rôle
            if buckets[k] and len(sample) < n:
                sample.append(buckets[k].pop())
    sample.sort(key=lambda r: (r["source_file"], r["row_id"]))
    return sample


def _dist(rows: list[dict], col: str) -> dict:
    c: dict[str, int] = {}
    for r in rows:
        v = str(r.get(col, ""))
        c[v] = c.get(v, 0) + 1
    return dict(sorted(c.items(), key=lambda kv: -kv[1]))


def build(input_path: Path, out_path: Path, sample_path: Path, sample_n: int,
          all_analyses: bool, exclude: list[str]) -> None:
    files = sorted(input_path.rglob("*.json")) if input_path.is_dir() else [input_path]
    analyses = select_analyses(files, all_analyses, exclude)
    if not analyses:
        raise SystemExit(f"Aucune analyse exploitable dans {input_path}")

    all_rows: list[dict] = []
    for d in sorted(analyses, key=lambda d: d["_source_file"]):
        rows = _rows_for_course(d)
        merged = sum(1 for r in rows if int(r["n_merged_blocks"]) > 1)
        print(f"[dataset] {d['_source_file']:<50} {len(rows):5d} phrases "
              f"({merged} reconstituées) [{d.get('language')}]")
        all_rows.extend(rows)

    before = len(all_rows)
    all_rows = dedupe_rows(all_rows)
    print(f"[dataset] dédoublonnage : {before} -> {len(all_rows)} phrases uniques")

    write_csv(all_rows, out_path)
    sample = stratified_sample(all_rows, sample_n)
    write_csv(sample, sample_path)
    xlsx_path = sample_path.with_suffix(".xlsx")
    try:
        try:
            from app.nlp.annotation_excel import write_annotation_xlsx
        except Exception:  # noqa: BLE001
            from annotation_excel import write_annotation_xlsx  # type: ignore
        write_annotation_xlsx(sample, xlsx_path)  # n'écrase jamais un fichier existant
    except ImportError:
        print("[dataset] openpyxl absent : pas de classeur Excel (pip install openpyxl).")
    # Outil d'annotation dans le navigateur (aucune dépendance, 100 % local).
    try:
        from app.nlp.annotation_tool import build_annotation_html
    except Exception:  # noqa: BLE001
        from annotation_tool import build_annotation_html  # type: ignore
    html_path = build_annotation_html(sample, sample_path.parent / "annotation_tool.html")

    stats = dataset_stats(all_rows)
    print(f"\n[dataset] {stats['total_rows']} lignes -> {out_path}")
    print(f"[dataset] {len(sample)} lignes à annoter -> {sample_path}")
    print(f"[dataset] documents : {stats['source_files']} | langues : {_dist(all_rows, 'language')}")
    print(f"[dataset] titres : {_dist(all_rows, 'is_title')}")
    print(f"[dataset] types suggérés (complet)     : {_dist(all_rows, 'knowledge_type_suggested')}")
    print(f"[dataset] types suggérés (échantillon) : {_dist(sample, 'knowledge_type_suggested')}")
    print(f"[dataset] À FAIRE : ouvre {html_path} dans ton navigateur et annote "
          f"(ou {xlsx_path} si tu as Excel/LibreOffice).")


def main() -> None:
    ap = argparse.ArgumentParser(description="Construit le dataset à annoter (Phase 1, v2).")
    ap.add_argument("--input", required=True, help="Dossier d'analyses JSON (ex. storage/results) ou un fichier.")
    ap.add_argument("--out", default="data/datasets/annotation_v1.csv")
    ap.add_argument("--sample-out", default="data/datasets/annotation_sample_v1.csv")
    ap.add_argument("--sample", type=int, default=600, help="Taille de l'échantillon à annoter.")
    ap.add_argument("--all-analyses", action="store_true",
                    help="Garde toutes les analyses (pas de dédoublonnage par document).")
    ap.add_argument("--exclude", default="",
                    help="Fichiers à exclure (sous-chaînes séparées par des virgules), ex. 'Privacy,DUE'.")
    args = ap.parse_args()
    exclude = [x.strip() for x in args.exclude.split(",") if x.strip()]
    build(Path(args.input), Path(args.out), Path(args.sample_out), args.sample,
          args.all_analyses, exclude)


if __name__ == "__main__":
    main()
