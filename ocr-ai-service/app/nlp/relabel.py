# -*- coding: utf-8 -*-
"""Round 4 — vérification humaine des labels d'ENTRAÎNEMENT (réduction du bruit des labels).

Pourquoi : le modèle d'importance apprend sur l'annotation IA (grille v2.1), qui n'est d'accord
avec l'annotatrice humaine qu'à F1 macro 0,784 (κ 0,570, test humain des rounds 2 + 3). Le modèle
atteint déjà 99 % de ce plafond : pour progresser, il faut des labels plus justes, pas un autre
algorithme.

Sélection (critères fixés AVANT la relecture, jamais d'après les scores) :
  A. toutes les phrases que l'IA a marquées IMPORTANT (c'est la classe rare, où le bruit pèse le plus) ;
  B. les phrases NON_IMPORTANT selon l'IA mais que le modèle, en validation croisée par document
     (il n'a jamais vu le cours), juge probablement importantes (probabilité ≥ 0,5) ;
  C. 30 phrases NON_IMPORTANT tirées au hasard parmi les autres (témoins : l'annotatrice ne peut
     pas deviner que « tout est important », et on estime le bruit restant dans cette classe).
  Les phrases du test humain (rounds 2 + 3) ne sont JAMAIS reprises : elles restent le test final.

Relecture EN AVEUGLE (aucun label IA affiché), ordre mélangé, contexte (phrases voisines) visible.

    python -m app.nlp.relabel prepare     # -> data/datasets/relabel_sample_v4.csv + relabel_tool_v4.html
    python -m app.nlp.relabel merge --human data/datasets/relabel_v4_human.csv
        # -> annotation_v2_2_labeled.csv (labels humains prioritaires) + relabel_report_v4.md
"""
from __future__ import annotations

import argparse
import json
import random
from collections import Counter
from pathlib import Path

import numpy as np

from app.nlp.annotation_tool import build_annotation_html
from app.nlp.dataset_schema import read_dataset, write_csv
from app.nlp.validation import cohen_kappa, confusion, interpret

DATA = Path("data/datasets")
SRC = DATA / "annotation_v2_1_labeled.csv"
OUT = DATA / "annotation_v2_2_labeled.csv"
GOLD = [DATA / "gold_test_v2.csv", DATA / "gold_test_v3.csv"]
SAMPLE, TOOL, EXPORT = "relabel_sample_v4.csv", "relabel_tool_v4.html", "relabel_v4_human.csv"
THRESHOLD_B = 0.5
N_CONTROL = 30
ANNOTATOR = "human-relabel-v4"


def _gold_ids() -> set[str]:
    return {r["row_id"] for g in GOLD if g.exists() for r in read_dataset(g)}


def prepare(seed: int = 11) -> None:
    from app.ml.train_importance import ensembles          # modèle retenu (ensemble), même protocole
    from app.ml.training_display import oof_scores
    rows = read_dataset(SRC)
    for i, r in enumerate(rows):                            # contexte réel (lignes voisines)
        same_prev = i > 0 and rows[i - 1]["source_file"] == r["source_file"]
        same_next = i + 1 < len(rows) and rows[i + 1]["source_file"] == r["source_file"]
        r["ctx_prev"] = rows[i - 1]["text"] if same_prev else ""
        r["ctx_next"] = rows[i + 1]["text"] if same_next else ""
    gold = _gold_ids()
    data = [r for r in rows if r["row_id"] not in gold and r["importance"] in ("IMPORTANT", "NON_IMPORTANT")]
    y = np.array([r["importance"] for r in data])
    groups = np.array([r["source_file"] for r in data])
    fac = ensembles()["vote_lr+rf|word+struct·struct"][0]
    p = oof_scores(fac, data, y, groups, "IMPORTANT")     # probabilités hors pli (cours jamais vu)

    a = [i for i in range(len(data)) if y[i] == "IMPORTANT"]
    b = [i for i in range(len(data)) if y[i] == "NON_IMPORTANT" and p[i] >= THRESHOLD_B]
    rest = [i for i in range(len(data)) if y[i] == "NON_IMPORTANT" and p[i] < THRESHOLD_B]
    rng = random.Random(seed)
    c = rng.sample(rest, min(N_CONTROL, len(rest)))
    picked = [(i, "A") for i in a] + [(i, "B") for i in b] + [(i, "C") for i in c]
    rng.shuffle(picked)

    blind, meta = [], {}
    for i, grp in picked:
        r = dict(data[i])
        meta[r["row_id"]] = {"group": grp, "ai_importance": r["importance"], "ai_type": r["knowledge_type"],
                             "model_proba": round(float(p[i]), 3)}
        for col in ("importance", "knowledge_type", "difficulty", "concept", "annotator"):
            r[col] = ""
        blind.append(r)
    write_csv(blind, DATA / SAMPLE)
    (DATA / "relabel_selection_v4.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    build_annotation_html(blind, DATA / TOOL, title="Vérification des labels — round 4 (en aveugle)",
                          storage_key="wifak_relabel_v4", export_name=EXPORT, hide_suggestions=True,
                          annotator="human", ask_difficulty=False)
    n = Counter(g for _, g in picked)
    print(f"[relabel] {len(blind)} phrases : A (IA = IMPORTANT) {n['A']} · B (IA = NON, modèle ≥ {THRESHOLD_B}) "
          f"{n['B']} · C (témoins) {n['C']} · test humain exclu : {len(gold)}")
    print(f"[relabel] outil -> {DATA / TOOL}")


def merge(human_path: Path) -> None:
    rows = read_dataset(SRC)
    meta = json.loads((DATA / "relabel_selection_v4.json").read_text(encoding="utf-8"))
    human = {h["row_id"]: h for h in read_dataset(human_path) if (h.get("importance") or "").strip()}
    gold = _gold_ids()
    changed, pairs = Counter(), []
    for r in rows:
        h = human.get(r["row_id"])
        if not h or r["row_id"] in gold:
            continue
        pairs.append((r["importance"], h["importance"], meta.get(r["row_id"], {}).get("group", "?")))
        if r["importance"] != h["importance"]:
            changed[f"{r['importance']} → {h['importance']}"] += 1
        r["importance"] = h["importance"]
        r["knowledge_type"] = h.get("knowledge_type", "") if h["importance"] == "IMPORTANT" else ""
        r["annotator"] = ANNOTATOR
    write_csv(rows, OUT)
    ai = [a for a, _, _ in pairs]
    hu = [b for _, b, _ in pairs]
    k = cohen_kappa(ai, hu) if pairs else float("nan")
    L = ["# Round 4 — vérification humaine des labels d'entraînement", "",
         f"Phrases relues en aveugle : **{len(pairs)}** sur {len(meta)} sélectionnées. "
         f"Nouveau fichier d'entraînement : `{OUT.name}`.", "",
         "| Groupe | n | label IA confirmé | label IA corrigé |", "|---|---|---|---|"]
    names = {"A": "A. IA = IMPORTANT", "B": "B. IA = NON, modèle ≥ 0,5", "C": "C. témoins (IA = NON)"}
    for g in ("A", "B", "C"):
        sub = [(a, b) for a, b, gg in pairs if gg == g]
        if sub:
            same = sum(a == b for a, b in sub)
            L.append(f"| {names[g]} | {len(sub)} | {same} ({100 * same / len(sub):.0f} %) | "
                     f"{len(sub) - same} ({100 * (len(sub) - same) / len(sub):.0f} %) |")
    L += ["", f"Accord IA / humain sur ces phrases : κ = {k:.3f} ({interpret(k)}). Échantillon **non aléatoire** "
          "(phrases choisies parce que douteuses) : ce κ n'est pas comparable à celui des rounds 2 et 3.", "",
          "Corrections : " + (", ".join(f"{t} : {n}" for t, n in changed.items()) or "aucune"), "",
          confusion(ai, hu, ["IMPORTANT", "NON_IMPORTANT"]), "",
          "Le test humain (rounds 2 + 3) n'a pas été modifié : il reste la mesure de référence."]
    (DATA / "relabel_report_v4.md").write_text("\n".join(L), encoding="utf-8")
    print("\n".join(L))
    print(f"\n[relabel] -> {OUT}  (relancer ensuite : python -m app.ml.train_importance)")


# ── Round 5 : cohérence du critère (ré-annotation du test humain) ─────────────
# Au round 4, 58 % des phrases IMPORTANT de l'IA ont été corrigées, contre 36 % aux rounds 2 + 3
# (18 confirmées sur 28) : le critère « important » est devenu plus strict. L'entraînement suit
# maintenant ce critère, le test (rounds 2 + 3) l'ancien. On ré-annote donc les 80 phrases du test,
# en aveugle et dans un nouvel ordre, pour (1) mesurer l'accord de l'annotatrice avec elle-même
# (accord intra-annotateur) et (2) évaluer avec le même critère que l'entraînement.
GOLD_TOOL, GOLD_EXPORT = "gold_tool_v5.html", "gold_v5_human.csv"


def prepare_gold(seed: int = 23) -> None:
    rows = read_dataset(SRC)
    for i, r in enumerate(rows):
        same_prev = i > 0 and rows[i - 1]["source_file"] == r["source_file"]
        same_next = i + 1 < len(rows) and rows[i + 1]["source_file"] == r["source_file"]
        r["ctx_prev"] = rows[i - 1]["text"] if same_prev else ""
        r["ctx_next"] = rows[i + 1]["text"] if same_next else ""
    ids = _gold_ids()
    blind = []
    for r in rows:
        if r["row_id"] in ids:
            b = dict(r)
            for col in ("importance", "knowledge_type", "difficulty", "concept", "annotator"):
                b[col] = ""
            blind.append(b)
    random.Random(seed).shuffle(blind)
    write_csv(blind, DATA / "gold_sample_v5.csv")
    build_annotation_html(blind, DATA / GOLD_TOOL, title="Round 5 — ré-annotation du test (en aveugle)",
                          storage_key="wifak_gold_v5", export_name=GOLD_EXPORT, hide_suggestions=True,
                          annotator="human", ask_difficulty=False)
    print(f"[round 5] {len(blind)} phrases -> {DATA / GOLD_TOOL}")


def consistency(human_path: Path) -> None:
    old = {r["row_id"]: r for g in GOLD if g.exists() for r in read_dataset(g)}
    new = {h["row_id"]: h for h in read_dataset(human_path) if (h.get("importance") or "").strip()}
    both = [k for k in old if k in new]
    a = [old[k]["importance"] for k in both]
    b = [new[k]["importance"] for k in both]
    k = cohen_kappa(a, b)
    out = []
    for key in both:
        r = dict(old[key])
        r["importance"] = new[key]["importance"]
        r["knowledge_type"] = new[key].get("knowledge_type", "") if r["importance"] == "IMPORTANT" else ""
        r["annotator"] = "human-v5"
        out.append(r)
    write_csv(out, DATA / "gold_test_v5.csv")
    L = ["# Round 5 — cohérence du critère « important » (accord intra-annotateur)", "",
         f"Mêmes {len(both)} phrases, annotées deux fois en aveugle par la même personne "
         "(rounds 2 + 3, puis round 5 après la vérification du round 4).", "",
         f"- Accord brut : {sum(x == y for x, y in zip(a, b)) / max(len(a), 1):.1%}",
         f"- κ de Cohen intra-annotateur : **{k:.3f}** ({interpret(k)})",
         f"- IMPORTANT : {a.count('IMPORTANT')} aux rounds 2 + 3 → {b.count('IMPORTANT')} au round 5", "",
         confusion(a, b, ["IMPORTANT", "NON_IMPORTANT"]), "",
         "Le nouveau test (`gold_test_v5.csv`) suit le même critère que les labels d'entraînement vérifiés "
         "(round 4) ; l'ancien reste affiché pour comparaison par `train_importance`."]
    (DATA / "consistency_report_v5.md").write_text("\n".join(L), encoding="utf-8")
    print("\n".join(L))


def main() -> None:
    ap = argparse.ArgumentParser(description="Round 4 : vérification humaine des labels d'entraînement.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("prepare")
    m = sub.add_parser("merge")
    m.add_argument("--human", default=str(DATA / EXPORT))
    sub.add_parser("prepare-gold")
    c = sub.add_parser("consistency")
    c.add_argument("--human", default=str(DATA / GOLD_EXPORT))
    args = ap.parse_args()
    if args.cmd == "prepare":
        prepare()
    elif args.cmd == "merge":
        merge(Path(args.human))
    elif args.cmd == "prepare-gold":
        prepare_gold()
    else:
        consistency(Path(args.human))


if __name__ == "__main__":
    main()
