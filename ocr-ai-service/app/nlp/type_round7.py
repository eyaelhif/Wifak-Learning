# -*- coding: utf-8 -*-
"""Round 7 — plus d'exemples pour le modèle du TYPE DE CONNAISSANCE.

Constat : le type n'était annoté que pour les phrases IMPORTANT (262 dans annotation_v3), alors
qu'il ne dépend pas de l'importance (« Jenkins est un serveur d'intégration continue » reste une
DEFINITION même si la phrase n'a pas été retenue pour le quiz). La grille v2.1 classe en plus les
étapes de TP NON_IMPORTANT : presque toutes les vraies procédures n'avaient donc pas de type.

Répartition du travail (fixée AVANT toute annotation) :
  - ENTRAÎNEMENT (~400 phrases NON_IMPORTANT des 20 cours d'annotation_v3) : pré-annotées par une
    IA (annotateur `ai-claude-v7`) avec la grille v2.1 (docs/ANNOTATION_GUIDELINES_fr.md). Sélection
    qui sur-représente les classes rares (procédures, avantages, inconvénients…) ;
  - TEST (cours de test du round 6 : Hadoop, SQL, DeepLearningIntro, JAMAIS utilisés pour entraîner) :
    annoté UNIQUEMENT par l'humaine, en aveugle ;
  - TÉMOINS : 50 phrases d'entraînement tirées au hasard AVANT l'annotation IA, annotées aussi par
    l'humaine en aveugle -> accord IA / humaine (κ) ; le label humain remplace celui de l'IA.

    python -m app.nlp.type_round7 prepare      # sélection + outil HTML (une seule fois ; --force pour refaire)
    python -m app.nlp.type_round7 merge        # lit type_v7_ia.csv + type_v7_human.csv
    puis :
    python -m app.ml.train_knowledge_type --data data/datasets/annotation_v4_types.csv --train-all-typed \
        --gold data/datasets/type_test_v7.csv --gold-all-typed --out models/knowledge_type_v7
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import random
import re
from collections import Counter
from pathlib import Path

from app.nlp.dataset_schema import COLUMNS, KNOWLEDGE_TYPE_LABELS, read_dataset, write_csv

DATA = Path("data/datasets")
BASE = DATA / "annotation_v3_labeled.csv"
TEST_SRC = DATA / "test_cours_v6.csv"
GOLD_OLD = [DATA / "gold_test_v2.csv", DATA / "gold_test_v3.csv"]
TODO = DATA / "type_v7_todo.csv"                  # phrases d'entraînement à typer (IA)
SEL = DATA / "type_v7_selection.json"             # test + témoins (fixés avant l'annotation)
TOOL = DATA / "type_tool_v7.html"                 # outil de l'humaine
AI_LABELS = DATA / "type_v7_ia.csv"               # row_id, knowledge_type (IA)
EXPORT = "type_v7_human.csv"
OUT_TRAIN = DATA / "annotation_v4_types.csv"
OUT_TEST = DATA / "type_test_v7.csv"
REPORT = DATA / "type_report_v7.md"
N_CONTROLS = 50
NONE = "AUCUN"                                    # pas une phrase typable (titre, fragment, code…)
# même regroupement que app/ml/train_knowledge_type.py (règle des 15 exemples)
SCHEME = {"DEFINITION": "DEFINITION", "FACT": "FACT", "PROCESS": "PROCESS", "ADVANTAGE": "EVALUATION",
          "DISADVANTAGE": "EVALUATION", "COMPARISON": "FACT", "APPLICATION": "FACT"}
RARE = {"PROCESS", "ADVANTAGE", "DISADVANTAGE", "COMPARISON", "APPLICATION"}
_STEP = re.compile(r"^\s*(?:(?:étape|step|phase)\s*\d|\d{1,2}\s*[.)]\s|\d{1,2}\s*[-–]\s|[a-z]\)\s)", re.I)
_SEQ = re.compile(r"\b(?:d'abord|ensuite|puis|enfin|first|then|finally|next|afterwards|avant de|after|before)\b", re.I)
_ACTION = re.compile(r"^\s*(?:[-•▪–*]\s*)?(?:(?:se|s'|to)\s+)?[A-Za-zÀ-ÿ]+(?:er|ir|re)\b|^\s*(?:[-•▪–*]\s*)?"
                     r"(?:use|run|install|create|define|compute|add|open|click|select|set|stop|start|apply|"
                     r"choose|build|deploy|configure|write|check|lancer|cliquer|ouvrir)\b", re.I)


def _key(text: str) -> str:
    return " ".join(re.sub(r"[^\w]+", " ", (text or "").lower()).split())


def _typable(r: dict) -> bool:
    t = (r.get("text") or "").strip()
    return ("title" not in (r.get("block_type") or "") and str(r.get("is_title")) != "1"
            and len(t.split()) >= 4 and not t.endswith("?"))


def _with_context(rows: list[dict]) -> dict[str, tuple[str, str]]:
    ctx = {}
    for k, r in enumerate(rows):
        same = lambda j: 0 <= j < len(rows) and rows[j]["source_file"] == r["source_file"]  # noqa: E731
        ctx[r["row_id"]] = (rows[k - 1]["text"] if same(k - 1) else "", rows[k + 1]["text"] if same(k + 1) else "")
    return ctx


def prepare(force: bool = False, n_def: int = 60, n_fact: int = 90) -> None:
    from app.ml.rules import rule_type
    if TODO.exists() and not force:
        raise SystemExit(f"{TODO} existe déjà (sélection fixée) : --force pour refaire")
    base = read_dataset(BASE)
    test_src = read_dataset(TEST_SRC)
    gold_ids = {r["row_id"] for g in GOLD_OLD if g.exists() for r in read_dataset(g)}
    test_files = {r["source_file"] for r in test_src}
    ctx = _with_context(base)
    pool = [r for r in base if r.get("importance") == "NON_IMPORTANT" and _typable(r)
            and r["row_id"] not in gold_ids and r["source_file"] not in test_files]
    rng = random.Random(77)
    seen, picked = set(), []

    def take(rows):
        for r in rows:
            k = _key(r["text"])
            if k not in seen:
                seen.add(k)
                picked.append(r)

    sugg = {r["row_id"]: rule_type(r) for r in pool}
    take([r for r in pool if sugg[r["row_id"]] in RARE])                       # classes rares (règles)
    take([r for r in pool if _STEP.match(r["text"]) or _SEQ.search(r["text"]) or _ACTION.match(r["text"])])
    defs = [r for r in pool if sugg[r["row_id"]] == "DEFINITION"]
    facts = [r for r in pool if sugg[r["row_id"]] == "FACT"]
    take(rng.sample(defs, min(n_def, len(defs))))
    take(rng.sample(facts, min(n_fact, len(facts))))
    picked.sort(key=lambda r: (r["source_file"], float(r.get("position_in_course") or 0)))
    rows = []
    for r in picked:
        d = {c: r.get(c, "") for c in COLUMNS}
        d["ctx_prev"], d["ctx_next"] = ctx[r["row_id"]]
        d["rule_suggestion"] = sugg[r["row_id"]]
        rows.append(d)
    with TODO.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["row_id", "source_file", "section_title", "ctx_prev", "text", "ctx_next",
                                          "rule_suggestion"], extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    controls = rng.sample([r["row_id"] for r in rows], N_CONTROLS)
    test_ctx = _with_context(test_src)
    test_ids = [r["row_id"] for r in test_src if r.get("importance") == "NON_IMPORTANT" and _typable(r)]
    SEL.write_text(json.dumps({"controls": controls, "test": test_ids}, ensure_ascii=False, indent=1), encoding="utf-8")
    by_id = {r["row_id"]: r for r in base + test_src}
    items = []
    for rid in test_ids + controls:
        r = by_id[rid]
        prev, nxt = (test_ctx if rid in test_ctx else ctx)[rid]
        items.append({"row_id": rid, "section": r.get("section_title") or "", "prev": prev, "text": r["text"],
                      "next": nxt, "file": r["source_file"]})
    rng.shuffle(items)                                  # test et témoins mélangés : aucun indice
    TOOL.write_text(_TOOL.replace("__ITEMS__", json.dumps(items, ensure_ascii=False).replace("</", "<\\/"))
                    .replace("__EXPORT__", EXPORT), encoding="utf-8")
    c = Counter(sugg[r["row_id"]] for r in rows)
    print(f"[round7] entraînement : {len(rows)} phrases à typer (IA) -> {TODO}  (suggestions des règles : {dict(c)})")
    print(f"[round7] humaine : {len(test_ids)} phrases de TEST + {N_CONTROLS} témoins = {len(items)} -> {TOOL}")


def _find_export() -> Path:
    for p in (DATA / EXPORT, Path(os.path.expanduser("~")) / "Downloads" / EXPORT):
        if p.exists():
            return p
    raise SystemExit(f"{EXPORT} introuvable : clique sur « Exporter » dans l'outil, puis mets le fichier dans {DATA}.")


def merge() -> None:
    from app.nlp.validation import cohen_kappa, confusion, interpret
    sel = json.loads(SEL.read_text(encoding="utf-8"))
    ai = {r["row_id"]: r["knowledge_type"].strip() for r in read_dataset(AI_LABELS)}
    with _find_export().open(encoding="utf-8-sig", newline="") as f:
        human = {r["row_id"]: r["knowledge_type"].strip() for r in csv.DictReader(f) if r.get("knowledge_type")}
    ok = set(KNOWLEDGE_TYPE_LABELS) | {NONE}
    bad = {k: v for k, v in list(ai.items()) + list(human.items()) if v not in ok}
    if bad:
        raise SystemExit(f"labels inconnus : {list(bad.items())[:5]}")
    missing = [i for i in sel["test"] + sel["controls"] if i not in human]
    if missing:
        print(f"[round7] ATTENTION : {len(missing)} phrases de l'outil non annotées (ignorées)")
    # 1. accord IA / humaine sur les témoins
    both = [i for i in sel["controls"] if i in human and i in ai]
    a7, h7 = [ai[i] for i in both], [human[i] for i in both]
    a4 = [SCHEME.get(x, x) for x in a7]
    h4 = [SCHEME.get(x, x) for x in h7]
    k7, k4 = cohen_kappa(a7, h7), cohen_kappa(a4, h4)
    acc = sum(x == y for x, y in zip(a4, h4)) / max(len(both), 1)
    # 2. données d'entraînement : v3 + types des phrases NON_IMPORTANT (humain prioritaire)
    base = read_dataset(BASE)
    n_new = Counter()
    for r in base:
        rid = r["row_id"]
        lab = human.get(rid) if rid in sel["controls"] and rid in human else ai.get(rid)
        if lab and r.get("importance") == "NON_IMPORTANT" and lab != NONE:
            r["knowledge_type"] = lab
            r["annotator"] = f"{r.get('annotator') or ''}+type:{'human-v7' if rid in sel['controls'] else 'ai-claude-v7'}"
            n_new[lab] += 1
    write_csv(base, OUT_TRAIN)
    # 3. test : cours jamais vus, types humains (IMPORTANT : round 6 ; NON_IMPORTANT : ce round)
    test = []
    for r in read_dataset(TEST_SRC):
        lab = r.get("knowledge_type") if r.get("importance") == "IMPORTANT" else human.get(r["row_id"])
        if lab and lab != NONE:
            test.append(dict(r, knowledge_type=lab))
    write_csv(test, OUT_TEST)
    typed = Counter(SCHEME.get(r["knowledge_type"], "") for r in base if r.get("knowledge_type") in SCHEME)
    lines = ["# Round 7 — type de connaissance : plus d'exemples", "",
             f"## Accord IA / humaine sur {len(both)} témoins (tirés avant l'annotation, en aveugle)", "",
             f"- 4 classes (schéma du modèle) : accord {100 * acc:.0f} %, κ = {k4:.2f} ({interpret(k4)})",
             f"- 7 classes (grille) : κ = {k7:.2f} ({interpret(k7)})", "",
             confusion(a4, h4, ["DEFINITION", "FACT", "PROCESS", "EVALUATION", NONE]), "",
             "## Données", "",
             f"- nouvelles phrases typées (NON_IMPORTANT) : {sum(n_new.values())} {dict(n_new)}",
             f"- entraînement, toutes phrases typées : {dict(typed)} -> {OUT_TRAIN}",
             f"- test (3 cours jamais utilisés, humain) : {len(test)} phrases "
             f"{dict(Counter(SCHEME.get(r['knowledge_type'], '') for r in test))} -> {OUT_TEST}"]
    REPORT.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))


_TOOL = r"""<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8"><title>Type de connaissance — round 7</title>
<style>body{font-family:system-ui,Segoe UI,sans-serif;max-width:900px;margin:24px auto;padding:0 16px;color:#1d2433;background:#f7f8fa}
.card{background:#fff;border:1px solid #dde2ea;border-radius:10px;padding:18px;margin:12px 0}
.ctx{color:#7a8496;font-size:14px;margin:4px 0}.sec{font-size:13px;color:#4b5a75;font-weight:600}
.txt{font-size:19px;margin:10px 0;line-height:1.45}button{font-size:15px;margin:4px;padding:8px 12px;border-radius:8px;border:1px solid #b9c3d3;background:#fff;cursor:pointer}
button.on{background:#1f5fbf;color:#fff;border-color:#1f5fbf}kbd{background:#eef1f6;border-radius:4px;padding:1px 5px;font-size:12px}
.bar{height:8px;background:#e3e7ee;border-radius:4px}.bar div{height:8px;background:#2e7d32;border-radius:4px}
details{font-size:14px}td{padding:3px 8px;vertical-align:top}</style></head><body>
<h2>Type de connaissance — round 7 (en aveugle)</h2>
<details><summary>Rappel de la grille v2.1 (tests dans l'ordre : le premier qui s'applique gagne)</summary><table>
<tr><td><b>D</b>éfinition</td><td>« X est un/une… », « X : explication », « X : permet de / sert à… » quand X est une notion du cours.</td></tr>
<tr><td><b>C</b>omparaison</td><td>deux notions NOMMÉES mises en regard (vs, contrairement à, alors que, plus/moins que, >).</td></tr>
<tr><td><b>P</b>rocédure</td><td>consigne à exécuter (Installer, Indiquer, Use, Stop…), étape, d'abord/ensuite/puis, condition d'arrêt ; « → » seulement entre deux actions. « SonarQube analyse le code » = description, pas procédure.</td></tr>
<tr><td>Inconvénient (<b>L</b>imite)</td><td>mot négatif explicite : limite, inconvénient, problème, risque, difficile, n'est pas garanti…</td></tr>
<tr><td><b>A</b>vantage</td><td>mot positif explicite : avantage, meilleur, plus facile, efficace, améliore, évite, réduit ; ou qualité en étiquette (« Évolutif : … »).</td></tr>
<tr><td>Application (<b>U</b>sage)</td><td>usage ou domaine explicite : utilisé pour/dans, appliqué à, cas d'usage.</td></tr>
<tr><td><b>F</b>ait</td><td>tout le reste : propriété, caractéristique, chiffre, fonctionnement, historique.</td></tr>
<tr><td><b>X</b> aucun</td><td>pas une phrase typable : titre, fragment coupé, code, adresse, mot isolé.</td></tr></table>
<p>L'importance ne compte pas ici : on demande seulement le TYPE. Le titre de partie et les lignes voisines sont là pour le contexte.</p></details>
<div class="bar"><div id="prog"></div></div><p id="count"></p>
<div class="card"><div class="sec" id="sec"></div><div class="ctx" id="prev"></div><div class="txt" id="txt"></div><div class="ctx" id="next"></div></div>
<div id="btns"></div>
<p><button id="back">← Précédente</button><button id="fwd">Suivante →</button><button id="todo">Prochaine non faite</button>
<button id="exp"><b>Exporter le CSV</b></button></p>
<p style="font-size:13px;color:#667">Raccourcis : <kbd>D</kbd> <kbd>F</kbd> <kbd>P</kbd> <kbd>C</kbd> <kbd>A</kbd> <kbd>L</kbd> <kbd>U</kbd> <kbd>X</kbd> · flèches ← →.
Sauvegarde automatique dans ce navigateur. À la fin : « Exporter le CSV » puis mets le fichier __EXPORT__ dans data\datasets\.</p>
<script>
const ITEMS = __ITEMS__;
const KEY = "wifak_type_v7";
const OPTS = [["d","DEFINITION","Définition"],["f","FACT","Fait"],["p","PROCESS","Procédure"],["c","COMPARISON","Comparaison"],
  ["a","ADVANTAGE","Avantage"],["l","DISADVANTAGE","Inconvénient"],["u","APPLICATION","Application"],["x","AUCUN","Aucun (pas une phrase)"]];
let labels = {}; try { labels = JSON.parse(localStorage.getItem(KEY) || "{}"); } catch(e) {}
let i = ITEMS.findIndex(it => !labels[it.row_id]); if (i < 0) i = 0;
function save(){ try { localStorage.setItem(KEY, JSON.stringify(labels)); } catch(e) {} }
function render(){ const it = ITEMS[i];
  document.getElementById("sec").textContent = (it.section ? "Partie : " + it.section : "") + "  ·  " + (i+1) + " / " + ITEMS.length;
  document.getElementById("prev").textContent = it.prev ? "… " + it.prev : "";
  document.getElementById("txt").textContent = it.text;
  document.getElementById("next").textContent = it.next ? it.next + " …" : "";
  const b = document.getElementById("btns"); b.innerHTML = "";
  for (const [k, lab, name] of OPTS) { const e = document.createElement("button"); e.textContent = name + " (" + k.toUpperCase() + ")";
    if (labels[it.row_id] === lab) e.className = "on"; e.onclick = () => pick(lab); b.appendChild(e); }
  const n = ITEMS.filter(x => labels[x.row_id]).length;
  document.getElementById("count").textContent = n + " / " + ITEMS.length + " annotées";
  document.getElementById("prog").style.width = (100 * n / ITEMS.length) + "%"; }
function pick(lab){ labels[ITEMS[i].row_id] = lab; save(); if (i < ITEMS.length - 1) i++; render(); }
document.addEventListener("keydown", e => { const o = OPTS.find(x => x[0] === e.key.toLowerCase());
  if (o) pick(o[1]); else if (e.key === "ArrowRight" && i < ITEMS.length - 1) { i++; render(); }
  else if (e.key === "ArrowLeft" && i > 0) { i--; render(); } });
document.getElementById("back").onclick = () => { if (i > 0) { i--; render(); } };
document.getElementById("fwd").onclick = () => { if (i < ITEMS.length - 1) { i++; render(); } };
document.getElementById("todo").onclick = () => { const j = ITEMS.findIndex(x => !labels[x.row_id]); if (j >= 0) { i = j; render(); } };
document.getElementById("exp").onclick = () => {
  const esc = s => '"' + String(s).replace(/"/g, '""') + '"';
  const rows = ["row_id,knowledge_type,annotator"].concat(ITEMS.filter(x => labels[x.row_id]).map(x => esc(x.row_id) + "," + labels[x.row_id] + ",human-v7"));
  const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob(["﻿" + rows.join("\n")], {type: "text/csv"}));
  a.download = "__EXPORT__"; a.click(); };
render();
</script></body></html>"""


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("step", choices=["prepare", "merge"])
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    if args.step == "prepare":
        prepare(force=args.force)
    else:
        merge()


if __name__ == "__main__":
    main()
