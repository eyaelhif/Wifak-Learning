# -*- coding: utf-8 -*-
"""Validation humaine de l'annotation (Phase 1) — accord inter-annotateurs.

Le dataset a été annoté avec assistance IA (annotator = ai-assisted). Pour le
rendre scientifiquement défendable, un humain ré-annote EN AVEUGLE un échantillon
(sans voir les labels existants), puis on mesure l'accord avec le kappa de Cohen.

    # 1) préparer l'échantillon de validation + l'outil (aveugle)
    python -m app.nlp.validation prepare --labeled data/datasets/annotation_v1_labeled.csv

    # 2) après annotation humaine (export du navigateur) : mesurer l'accord
    python -m app.nlp.validation agreement --labeled data/datasets/annotation_v1_labeled.csv \
        --human data/datasets/validation_v1_human.csv

Sorties de l'étape 2 :
  - rapport d'accord (kappa + % d'accord + matrices de confusion) -> validation_report.md
  - validation_disagreements.csv : les désaccords, pour arbitrage
  - gold_test_v1.csv : les labels humains = jeu de test de référence (jamais vu à l'entraînement)

Round 2 (grille v2 : importance + type, difficulté plus annotée) :

    python -m app.nlp.validation prepare --version v2 --labeled data/datasets/annotation_v2_labeled.csv \
        --exclude data/datasets/validation_sample_v1.csv --n-non 22 --n-per-type 4 --total 50 --no-difficulty
    python -m app.nlp.validation agreement --version v2 --labeled data/datasets/annotation_v2_labeled.csv \
        --human data/datasets/validation_v2_human.csv

  -> validation_sample_v2.csv, validation_tool_v2.html, puis validation_report_v2.md,
     validation_disagreements_v2.csv, gold_test_v2.csv.
  --exclude : phrases déjà vues par l'annotateur (round précédent) -> jamais retirées.
  --exclude-ids (agreement) : lignes où l'annotateur a vu le label de l'IA -> hors calcul.
"""
from __future__ import annotations

import argparse
import random
from collections import Counter
from pathlib import Path

try:
    from app.nlp.dataset_schema import read_dataset, write_csv, KNOWLEDGE_TYPE_LABELS, DIFFICULTY_LABELS
    from app.nlp.annotation_tool import build_annotation_html
except Exception:  # noqa: BLE001
    from dataset_schema import read_dataset, write_csv, KNOWLEDGE_TYPE_LABELS, DIFFICULTY_LABELS  # type: ignore
    from annotation_tool import build_annotation_html  # type: ignore

LABELS = ["importance", "knowledge_type", "difficulty", "concept"]


# ── Étape 1 : échantillon de validation ────────────────────────────────────
def _names(version: str) -> dict:
    """Noms de fichiers par round (v1 garde ses noms historiques)."""
    sfx = "" if version == "v1" else f"_{version}"
    return {"sample": f"validation_sample_{version}.csv", "tool": f"validation_tool{sfx}.html",
            "key": f"wifak_validation_{version}", "export": f"validation_{version}_human.csv",
            "report": f"validation_report{sfx}.md", "dis": f"validation_disagreements{sfx}.csv",
            "gold": f"gold_test_{version}.csv"}


def _read_ids(paths: list[Path] | None) -> set[str]:
    ids: set[str] = set()
    for p in paths or []:
        ids |= {r["row_id"] for r in read_dataset(p) if r.get("row_id")}
    return ids


def prepare(labeled_path: Path, out_dir: Path, n_non: int = 30, n_per_type: int = 10, seed: int = 7,
            version: str = "v1", exclude: list[Path] | None = None, total: int | None = None,
            ask_difficulty: bool = True) -> None:
    rows = read_dataset(labeled_path)
    names = _names(version)
    excluded = _read_ids(exclude)
    for i, r in enumerate(rows):  # contexte réel (lignes voisines du même document)
        prev_ok = i > 0 and rows[i - 1]["source_file"] == r["source_file"]
        next_ok = i + 1 < len(rows) and rows[i + 1]["source_file"] == r["source_file"]
        r["ctx_prev"] = rows[i - 1]["text"] if prev_ok else ""
        r["ctx_next"] = rows[i + 1]["text"] if next_ok else ""

    rng = random.Random(seed)
    buckets: dict[str, list[dict]] = {}
    for r in rows:
        if r["row_id"] in excluded:  # déjà vue par l'annotateur : jamais reprise
            continue
        key = r["knowledge_type"] if r["importance"] == "IMPORTANT" else "NON_IMPORTANT"
        buckets.setdefault(key, []).append(r)
    targets = {"NON_IMPORTANT": n_non, **{t: n_per_type for t in KNOWLEDGE_TYPE_LABELS}}
    sample: list[dict] = []
    for key, k in targets.items():
        pool = buckets.get(key, [])
        # répartit entre documents : tourniquet par document
        by_doc: dict[str, list[dict]] = {}
        for r in pool:
            by_doc.setdefault(r["source_file"], []).append(r)
        for lst in by_doc.values():
            rng.shuffle(lst)
        docs = sorted(by_doc)
        rng.shuffle(docs)
        picked: list[dict] = []
        while len(picked) < k and any(by_doc[d] for d in docs):
            for d in docs:
                if by_doc[d] and len(picked) < k:
                    picked.append(by_doc[d].pop())
        sample.extend(picked)
    if total and len(sample) < total:  # classes rares trop petites : complète avec des IMPORTANT
        taken = {r["row_id"] for r in sample}
        rest = [r for key, lst in buckets.items() if key != "NON_IMPORTANT" for r in lst
                if r["row_id"] not in taken]
        rng.shuffle(rest)
        sample.extend(rest[: total - len(sample)])
    rng.shuffle(sample)  # ordre mélangé : l'annotateur ne devine pas la classe

    blind = []
    for r in sample:
        b = dict(r)
        for c in LABELS + ["annotator"]:
            b[c] = ""
        blind.append(b)
    out_dir.mkdir(parents=True, exist_ok=True)
    write_csv(blind, out_dir / names["sample"])
    title = "Validation en aveugle" + ("" if version == "v1" else f" — round {version[1:]}")
    build_annotation_html(blind, out_dir / names["tool"], title=title,
                          storage_key=names["key"], export_name=names["export"],
                          hide_suggestions=True, annotator="human", ask_difficulty=ask_difficulty)
    print(f"[validation] {len(blind)} phrases -> {out_dir / names['sample']} (exclues : {len(excluded)})")
    print(f"[validation] répartition (labels IA, cachés) : "
          f"{dict(Counter(r['knowledge_type'] or 'NON_IMPORTANT' for r in sample))}")


# ── Étape 2 : accord inter-annotateurs ─────────────────────────────────────
def cohen_kappa(a: list[str], b: list[str]) -> float:
    """κ = (Po - Pe) / (1 - Pe) : accord corrigé du hasard."""
    n = len(a)
    if n == 0:
        return float("nan")
    po = sum(x == y for x, y in zip(a, b)) / n
    ca, cb = Counter(a), Counter(b)
    pe = sum(ca[k] * cb[k] for k in set(ca) | set(cb)) / (n * n)
    return 1.0 if pe == 1 else (po - pe) / (1 - pe)


def interpret(k: float) -> str:  # Landis & Koch (1977)
    return ("faible" if k < 0.21 else "passable" if k < 0.41 else "modéré"
            if k < 0.61 else "substantiel" if k < 0.81 else "presque parfait")


def confusion(a: list[str], b: list[str], labels: list[str]) -> str:
    labels = [l for l in labels if l in set(a) | set(b)]
    head = "| IA \\ humain | " + " | ".join(labels) + " |"
    sep = "|---" * (len(labels) + 1) + "|"
    lines = [head, sep]
    for la in labels:
        lines.append(f"| **{la}** | " + " | ".join(str(sum(1 for x, y in zip(a, b) if x == la and y == lb))
                                                  for lb in labels) + " |")
    return "\n".join(lines)


def agreement(labeled_path: Path, human_path: Path, out_dir: Path, version: str = "v1",
              exclude_ids: set[str] | None = None) -> None:
    names = _names(version)
    ai = {r["row_id"]: r for r in read_dataset(labeled_path)}
    human = [r for r in read_dataset(human_path) if (r.get("importance") or "").strip()
             and r["row_id"] not in (exclude_ids or set())]
    pairs = [(ai[h["row_id"]], h) for h in human if h["row_id"] in ai]
    if not pairs:
        raise SystemExit("Aucune ligne annotée par l'humain retrouvée dans le dataset.")

    report = [f"# Validation de l'annotation ({version}) — accord IA / humain", "",
              f"Échantillon annoté en aveugle par l'humain : **{len(pairs)} phrases**"
              + (f" ({len(exclude_ids)} exclues : label IA vu pendant l'annotation)" if exclude_ids else "") + ".", ""]
    res = {}
    a = [p[0]["importance"] for p in pairs]; b = [p[1]["importance"] for p in pairs]
    res["importance"] = (cohen_kappa(a, b), sum(x == y for x, y in zip(a, b)) / len(a), len(a))
    both = [(x, y) for x, y in pairs if x["importance"] == y["importance"] == "IMPORTANT"
            and y.get("knowledge_type")]
    for col in ("knowledge_type", "difficulty"):
        # n'évalue que les paires où les DEUX ont un label (difficulté plus annotée en v2)
        pp = [(x[col], y[col]) for x, y in both if x.get(col) and y.get(col)]
        if not pp:
            continue
        aa, bb = [p[0] for p in pp], [p[1] for p in pp]
        res[col] = (cohen_kappa(aa, bb), sum(x == y for x, y in pp) / len(pp), len(pp))

    report += ["| Label | n | Accord brut | Kappa de Cohen | Interprétation |", "|---|---|---|---|---|"]
    for col, (k, acc, n) in res.items():
        report.append(f"| {col} | {n} | {acc:.1%} | {k:.3f} | {interpret(k)} |")
    report += ["", "Le type (et la difficulté, si annotée) est comparé sur les phrases jugées IMPORTANT par les deux annotateurs.",
               "Échelle de Landis & Koch (1977) : 0,41-0,60 modéré ; 0,61-0,80 substantiel ; > 0,80 presque parfait.", "",
               "## Matrices de confusion", "", "### importance", "",
               confusion(a, b, ["IMPORTANT", "NON_IMPORTANT"]), "", "### knowledge_type", "",
               confusion([x["knowledge_type"] for x, y in both], [y["knowledge_type"] for x, y in both], KNOWLEDGE_TYPE_LABELS)]
    if "difficulty" in res:
        dd = [(x["difficulty"], y["difficulty"]) for x, y in both if x.get("difficulty") and y.get("difficulty")]
        report += ["", "### difficulty", "", confusion([p[0] for p in dd], [p[1] for p in dd], DIFFICULTY_LABELS)]
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / names["report"]).write_text("\n".join(report), encoding="utf-8")

    dis = []
    for x, y in pairs:
        diff = [c for c in ("importance", "knowledge_type", "difficulty")
                if (x.get(c) or "") != (y.get(c) or "") and (c != "difficulty" or (x.get(c) and y.get(c)))]
        if diff:
            d = dict(y)
            d.update({f"ai_{c}": x.get(c, "") for c in LABELS})
            d["desaccord_sur"] = ",".join(diff)
            dis.append(d)
    import csv
    with (out_dir / names["dis"]).open("w", encoding="utf-8-sig", newline="") as f:
        cols = ["row_id", "source_file", "text", "desaccord_sur", "importance", "ai_importance",
                "knowledge_type", "ai_knowledge_type", "difficulty", "ai_difficulty", "concept", "ai_concept"]
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore"); w.writeheader(); w.writerows(dis)

    gold = []
    for x, y in pairs:
        g = dict(x)
        for c in LABELS:
            g[c] = y.get(c, "")
        g["annotator"] = "human"
        gold.append(g)
    write_csv(gold, out_dir / names["gold"])

    print("\n".join(report[:12]))
    print(f"\n[validation] rapport -> {out_dir / names['report']}")
    print(f"[validation] {len(dis)} désaccords -> {out_dir / names['dis']}")
    print(f"[validation] jeu de test de référence -> {out_dir / names['gold']}")


def main() -> None:
    ap = argparse.ArgumentParser(description="Validation humaine de l'annotation.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p1 = sub.add_parser("prepare"); p1.add_argument("--labeled", required=True)
    p1.add_argument("--out-dir", default="data/datasets")
    p1.add_argument("--version", default="v1")
    p1.add_argument("--exclude", nargs="*", default=[], help="CSV de phrases déjà vues (rounds précédents)")
    p1.add_argument("--n-non", type=int, default=30)
    p1.add_argument("--n-per-type", type=int, default=10)
    p1.add_argument("--total", type=int, default=None)
    p1.add_argument("--seed", type=int, default=7)
    p1.add_argument("--no-difficulty", action="store_true", help="ne pas demander la difficulté (grille v2)")
    p2 = sub.add_parser("agreement"); p2.add_argument("--labeled", required=True)
    p2.add_argument("--human", required=True); p2.add_argument("--out-dir", default="data/datasets")
    p2.add_argument("--version", default="v1")
    p2.add_argument("--exclude-ids", default="", help="row_id séparés par des virgules, exclus du calcul")
    a = ap.parse_args()
    if a.cmd == "prepare":
        prepare(Path(a.labeled), Path(a.out_dir), n_non=a.n_non, n_per_type=a.n_per_type, seed=a.seed,
                version=a.version, exclude=[Path(p) for p in a.exclude], total=a.total,
                ask_difficulty=not a.no_difficulty)
    else:
        ids = {x.strip() for x in a.exclude_ids.split(",") if x.strip()}
        agreement(Path(a.labeled), Path(a.human), Path(a.out_dir), version=a.version, exclude_ids=ids)


if __name__ == "__main__":
    main()
