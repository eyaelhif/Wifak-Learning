# -*- coding: utf-8 -*-
"""Évaluation de la QUALITÉ des quiz générés (Phase 9 bis) — le modèle d'importance a ses
métriques (F1, AUC…), les questions ont besoin des leurs.

Trois niveaux :
  1. automatique (sans humain) : nombre de questions par cours, pages couvertes, gabarits
     différents, taux de rejet par le validateur (E1-E12) ;
  2. humain, EN AVEUGLE : un outil HTML présente les 8 questions que verrait un étudiant pour
     chaque cours, mélangées, sans le nom du gabarit ; grille à 4 critères :
       - réponse correcte d'après le cours ?      oui / ambiguë / non
       - question claire, bien formée ?           oui / non
       - utile pour réviser (notion importante) ? oui / moyen / non
       - mauvaises réponses plausibles             0, 1, 2 ou 3
     Question ACCEPTABLE = correcte (oui) + claire (oui) + utile (oui ou moyen).
  3. avec de vrais étudiants (plus tard) : taux de réussite et discrimination de chaque question
     (`app/analytics/learning_analytics.item_analysis`).

Honnêteté : les filtres du générateur ont été mis au point en regardant certains cours. Les
résultats sont donc donnés séparément pour les cours « vus pendant la mise au point » et les
cours « nouveaux » (jamais utilisés pour régler le générateur) : seuls ces derniers mesurent
la qualité attendue sur un cours inconnu.

    python -m app.quiz.evaluate_quiz prepare            # -> data/quiz_eval/quiz_eval_tool_r2.html
    python -m app.quiz.evaluate_quiz report             # après l'export -> data/quiz_eval/quiz_eval_report_r2.md
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import random
from collections import Counter, defaultdict
from pathlib import Path

OUT = Path("data/quiz_eval")
RESULTS = Path("storage/results")
# cours regardés pendant la mise au point du générateur (tests des sessions précédentes)
DEV_COURSES = {"LectureSentimentAnalysis_Intro.pdf", "DevOps 3 - Livraison continue_Docker.pdf",
               "LectureSentimentAnalysis_HybridMethods.pdf", "DeepLearning_WordEmbeddings.pdf",
               "Chapitre 2 - CI-Jenkins.pdf", "SonarQube.pdf", "Clustering.pdf", "Evaluation.pdf",
               "BackToDeepLearning.pdf", "SentimentAnalysis_Data.pdf", "georgieva.pdf",
               # évalués au round 1 puis utilisés pour corriger le générateur : ce ne sont plus des cours « nouveaux »
               "Chap1_Introduction_Big_Data.pdf", "Chap2_Hadoop.pdf", "DeepLearningIntro.pdf", "Sequence_Modeling_Part1.pdf"}
ROUND = 2       # round 1 : échelle « plausible » mal comprise (0 utilisé pour « aucun problème »), voir DS_MODULE.md
# documents qui ne sont pas des cours (formulaires, notices, images de test)
NOT_COURSES = {"Staff Privacy Notice", "Life And Disability", "Hand-Picked", "test-ocr", "georgieva"}


def _latest_analyses() -> dict[str, Path]:
    """Dernière analyse de chaque fichier (un cours ré-uploadé n'est compté qu'une fois)."""
    by_name: dict[str, Path] = {}
    for f in sorted(RESULTS.glob("*.json"), key=lambda p: p.stat().st_mtime):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            continue
        name = (d.get("metadata") or {}).get("filename")
        if name and d.get("structured_content") and not any(x in name for x in NOT_COURSES):
            by_name[name] = f
    return by_name


def _quiz_for(path: Path, limit: int = 8) -> tuple[list[dict], dict]:
    """Exactement le quiz qu'obtient l'étudiant : classification -> génération -> validation -> choix."""
    from app.ml.predictor import CoursePredictor
    from app.quiz.question_generator import generate_questions
    from app.quiz.validator import validate_quiz
    from app.services.quiz_service import QuizGenerator
    d = json.loads(path.read_text(encoding="utf-8"))
    d["course_id"] = d.get("course_id") or path.stem      # anciennes analyses : identifiant = nom du fichier
    from app.quiz import quality as qa
    classified = CoursePredictor.load().classify(d)
    generated = generate_questions(classified, d.get("structured_content"))
    sentences = classified.get("sentences", [])
    valid, report = validate_quiz(generated, course_words=qa.course_word_counts([x.get("text") or "" for x in sentences]),
                                  n_sentences=len(sentences))
    chosen = QuizGenerator._pick_spread(valid, limit)
    auto = {"n_sentences": classified["summary"]["n_sentences"], "generated": len(generated), "valid": len(valid),
            "chosen": len(chosen), "pages": len({q.get("page") for q in chosen}),
            "templates": len({q["template"] for q in chosen}), "rejections": dict(report.get("rejections", {}))}
    return chosen, auto


def prepare(seed: int = 5) -> None:
    from app.nlp.annotation_tool import _js   # sérialisation JSON sûre pour le HTML
    items, auto_rows = [], []
    for name, path in sorted(_latest_analyses().items()):
        chosen, auto = _quiz_for(path)
        auto_rows.append({"course": name, "set": "dev" if name in DEV_COURSES else "nouveau", **auto})
        print(f"[quiz-eval] {name[:50]:50s} {auto['chosen']} questions · {auto['pages']} pages · "
              f"{auto['templates']} gabarits · {auto['valid']}/{auto['generated']} validées")
        for q in chosen:
            qid = hashlib.sha1(f"{name}|{q['question_id']}".encode()).hexdigest()[:12]
            items.append({"id": qid, "course": name, "set": "dev" if name in DEV_COURSES else "nouveau",
                          "page": q.get("page"), "question": q["question"], "options": q["options"],
                          "answer_index": q["answer_index"], "source": q.get("source_text", ""),
                          "template": q["template"], "knowledge_type": q.get("knowledge_type") or "",
                          "difficulty": q.get("difficulty") or ""})
    random.Random(seed).shuffle(items)          # ordre mélangé : cours et gabarits alternent
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"quiz_eval_items_r{ROUND}.json").write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
    (OUT / f"quiz_eval_auto_r{ROUND}.json").write_text(json.dumps(auto_rows, ensure_ascii=False, indent=1), encoding="utf-8")
    shown = [{k: v for k, v in it.items() if k not in ("template", "knowledge_type", "difficulty", "set")}
             for it in items]                    # l'évaluatrice ne voit pas la méthode
    (OUT / f"quiz_eval_tool_r{ROUND}.html").write_text(_TEMPLATE.replace("__ITEMS__", _js(shown)), encoding="utf-8")
    print(f"[quiz-eval] {len(items)} questions à évaluer -> {OUT / f'quiz_eval_tool_r{ROUND}.html'}")


def _wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if not n:
        return 0.0, 0.0
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def report(human_path: Path) -> None:
    items = {it["id"]: it for it in json.loads((OUT / f"quiz_eval_items_r{ROUND}.json").read_text(encoding="utf-8"))}
    auto = json.loads((OUT / f"quiz_eval_auto_r{ROUND}.json").read_text(encoding="utf-8"))
    rows = []
    with human_path.open(encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            if r.get("id") in items and r.get("correct"):
                rows.append({**items[r["id"]], **r})
    if not rows:
        raise SystemExit("Aucune évaluation trouvée dans l'export.")
    for r in rows:
        r["acceptable"] = r["correct"] == "oui" and r["clear"] == "oui" and r["useful"] in ("oui", "moyen")

    def block(sub: list[dict]) -> str:
        n, k = len(sub), sum(r["acceptable"] for r in sub)
        lo, hi = _wilson(k, n)
        plaus = sum(int(r.get("plausible") or 0) for r in sub) / max(n, 1)
        return (f"{n} | {100 * k / max(n, 1):.0f} % [{100 * lo:.0f} – {100 * hi:.0f}] | "
                f"{100 * sum(r['correct'] == 'oui' for r in sub) / n:.0f} % | "
                f"{100 * sum(r['correct'] == 'ambiguë' for r in sub) / n:.0f} % | "
                f"{100 * sum(r['clear'] == 'oui' for r in sub) / n:.0f} % | "
                f"{100 * sum(r['useful'] == 'oui' for r in sub) / n:.0f} % | {plaus:.1f} / 3")

    head = ("| | n | acceptables [IC 95 %] | correctes | ambiguës | claires | utiles | mauvaises réponses plausibles |\n"
            "|---|---|---|---|---|---|---|---|")
    L = ["# Qualité des quiz générés — évaluation humaine en aveugle", "",
         f"{len(rows)} questions évaluées (les 8 questions que voit un étudiant, pour chaque cours). "
         "Acceptable = réponse correcte + question claire + utile (oui ou moyen). "
         "IC 95 % : intervalle de Wilson.", "", "## Résultat global", "", head,
         f"| **tous les cours** | {block(rows)} |"]
    for s, label in (("nouveau", "cours NOUVEAUX (mesure honnête)"), ("dev", "cours vus pendant la mise au point")):
        sub = [r for r in rows if r["set"] == s]
        if sub:
            L.append(f"| {label} | {block(sub)} |")
    L += ["", "## Par gabarit de question", "", head.replace("| |", "| gabarit |", 1)]
    for t, sub in sorted(_group(rows, "template").items(), key=lambda x: -len(x[1])):
        L.append(f"| {t} | {block(sub)} |")
    L += ["", "## Par cours", "", head.replace("| |", "| cours |", 1)]
    for c, sub in sorted(_group(rows, "course").items()):
        L.append(f"| {c} | {block(sub)} |")
    L += ["", "## Mesures automatiques (sans humain)", "",
          "| cours | ensemble | phrases | questions générées | validées | dans le quiz | pages couvertes | gabarits différents |",
          "|---|---|---|---|---|---|---|---|"]
    for a in auto:
        L.append(f"| {a['course']} | {a['set']} | {a['n_sentences']} | {a['generated']} | {a['valid']} | "
                 f"{a['chosen']} | {a['pages']} | {a['templates']} |")
    bad = [r for r in rows if not r["acceptable"]]
    if bad:
        L += ["", "## Questions non acceptables (pour corriger le générateur)", "",
              "| cours | gabarit | problème | question | commentaire |", "|---|---|---|---|---|"]
        for r in bad:
            why = ", ".join(x for x, ok in (("réponse fausse" if r["correct"] == "non" else "réponse ambiguë",
                                             r["correct"] != "oui"), ("pas claire", r["clear"] != "oui"),
                                            ("pas utile", r["useful"] == "non")) if ok)
            L.append(f"| {r['course'][:30]} | {r['template']} | {why} | {r['question'][:90].replace('|', '/')} | "
                     f"{(r.get('comment') or '').replace('|', '/')} |")
    out = OUT / f"quiz_eval_report_r{ROUND}.md"
    out.write_text("\n".join(L), encoding="utf-8")
    print("\n".join(L[:12]))
    print(f"\n[quiz-eval] rapport -> {out}")


def _group(rows, key):
    g = defaultdict(list)
    for r in rows:
        g[r[key]].append(r)
    return g


_TEMPLATE = """<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Évaluation des quiz</title>
<style>
:root{--bg:#f6f7f9;--card:#fff;--ink:#1d2330;--muted:#5b6472;--line:#dde2ea;--acc:#2f5bd3;--ok:#1f8a4c}
@media (prefers-color-scheme: dark){:root{--bg:#14171c;--card:#1d2129;--ink:#e8ebf0;--muted:#9aa3b2;--line:#2c323d;--acc:#7aa2ff;--ok:#4cc38a}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 system-ui,sans-serif}
.wrap{max-width:820px;margin:0 auto;padding:16px}.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:18px;margin-top:12px}
.meta{color:var(--muted);font-size:13px}.q{font-weight:600;white-space:pre-wrap;margin:8px 0 10px}
.opt{padding:6px 10px;border:1px solid var(--line);border-radius:8px;margin:4px 0}.opt.good{border-color:var(--ok);font-weight:600}
.src{color:var(--muted);font-size:13px;border-left:3px solid var(--line);padding-left:10px;margin-top:10px}
.crit{margin-top:14px}.crit b{display:block;margin-bottom:4px}.crit button{margin:2px 6px 2px 0;padding:6px 12px;border-radius:8px;border:1px solid var(--line);background:var(--card);color:var(--ink);cursor:pointer}
.crit button.on{background:var(--acc);border-color:var(--acc);color:#fff}textarea{width:100%;margin-top:6px;border-radius:8px;border:1px solid var(--line);background:var(--card);color:var(--ink);padding:6px}
.nav{display:flex;gap:8px;flex-wrap:wrap;margin-top:12px}.nav button{padding:8px 14px;border-radius:8px;border:1px solid var(--line);background:var(--card);color:var(--ink);cursor:pointer}
.bar{height:6px;background:var(--line);border-radius:3px;margin-top:8px}.bar i{display:block;height:6px;background:var(--acc);border-radius:3px}
</style></head><body><div class="wrap">
<h2 style="margin:4px 0">Évaluation des quiz — en aveugle</h2>
<div class="meta">Pour chaque question : jugez-la comme si vous étiez l'enseignante. La bonne réponse est en vert, la phrase du cours est affichée en dessous. Progression enregistrée dans ce navigateur. Export à la fin (ou à tout moment).</div>
<div class="bar"><i id="prog"></i></div><div class="meta" id="count"></div>
<div id="card" class="card"></div>
<div class="nav"><button onclick="go(-1)">← Précédente</button><button onclick="go(1)">Suivante →</button>
<button onclick="nextTodo()">Prochaine non évaluée</button><button onclick="exportCsv()">Exporter (CSV)</button></div>
</div><script>
const ITEMS=__ITEMS__;const KEY="wifak_quiz_eval_r2";let S={};try{S=JSON.parse(localStorage.getItem(KEY)||"{}")}catch(e){}
let i=0;const CRIT=[["correct","Réponse correcte d'après le cours ?",["oui","ambiguë","non"]],["clear","Question claire, bien formée ?",["oui","non"]],
["useful","Utile pour réviser (notion importante du cours) ?",["oui","moyen","non"]],["plausible","Parmi les 3 MAUVAISES réponses, combien pourraient tromper un étudiant qui a peu révisé ? (0 = toutes absurdes, 3 = toutes crédibles)",["0","1","2","3"]]];
function esc(s){return String(s??"").replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;","\\"":"&quot;"}[c]))}
function save(){try{localStorage.setItem(KEY,JSON.stringify(S))}catch(e){}}
function done(it){const r=S[it.id]||{};return CRIT.every(c=>r[c[0]])}
function render(){const it=ITEMS[i],r=S[it.id]||{};let h=`<div class="meta">${i+1} / ${ITEMS.length} · ${esc(it.course)} · page ${esc(it.page)}</div><div class="q">${esc(it.question)}</div>`;
it.options.forEach((o,k)=>{h+=`<div class="opt ${k===it.answer_index?"good":""}">${String.fromCharCode(65+k)}. ${esc(o)}${k===it.answer_index?" ✔":""}</div>`});
h+=`<div class="src">Phrase du cours : « ${esc(it.source)} »</div>`;
CRIT.forEach(([k,label,vals])=>{h+=`<div class="crit"><b>${label}</b>`+vals.map(v=>`<button class="${r[k]===v?"on":""}" onclick="setv('${k}','${v}')">${v}</button>`).join("")+`</div>`});
h+=`<div class="crit"><b>Commentaire (facultatif)</b><textarea rows="2" oninput="setc(this.value)">${esc(r.comment||"")}</textarea></div>`;
document.getElementById("card").innerHTML=h;const n=ITEMS.filter(done).length;document.getElementById("prog").style.width=(100*n/ITEMS.length)+"%";
document.getElementById("count").textContent=`${n} évaluée(s) sur ${ITEMS.length}`}
function setv(k,v){const id=ITEMS[i].id;S[id]=S[id]||{};S[id][k]=v;save();if(done(ITEMS[i])&&k==="plausible"&&i<ITEMS.length-1){i++;}render()}
function setc(v){const id=ITEMS[i].id;S[id]=S[id]||{};S[id].comment=v;save()}
function go(d){i=Math.max(0,Math.min(ITEMS.length-1,i+d));render()}
function nextTodo(){const k=ITEMS.findIndex(x=>!done(x));if(k>=0){i=k;render()}}
function exportCsv(){const cols=["id","course","correct","clear","useful","plausible","comment"];const q=v=>'"'+String(v??"").replace(/"/g,'""')+'"';
const lines=[cols.join(",")].concat(ITEMS.map(it=>{const r=S[it.id]||{};return [it.id,it.course,r.correct,r.clear,r.useful,r.plausible,r.comment].map(q).join(",")}));
const b=new Blob(["\\ufeff"+lines.join("\\n")],{type:"text/csv"});const a=document.createElement("a");a.href=URL.createObjectURL(b);a.download="quiz_eval_human_r2.csv";a.click()}
render();
</script></body></html>"""


def main() -> None:
    ap = argparse.ArgumentParser(description="Évaluation de la qualité des quiz générés.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("prepare")
    r = sub.add_parser("report")
    r.add_argument("--human", default=str(OUT / f"quiz_eval_human_r{ROUND}.csv"))
    args = ap.parse_args()
    if args.cmd == "prepare":
        prepare()
    else:
        report(Path(args.human))


if __name__ == "__main__":
    main()
