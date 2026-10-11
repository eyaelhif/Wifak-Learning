# -*- coding: utf-8 -*-
"""Outil d'annotation local (Phase 1) — un fichier HTML autonome.

Génère `annotation_tool.html` : ouvert dans le navigateur (double-clic), il affiche
les phrases de l'échantillon une par une avec des boutons / raccourcis clavier
pour les 4 labels. 100 % local : le fichier ne charge rien depuis Internet et
n'envoie aucune donnée ; les données du cours sont incluses dans le fichier.

  - progression sauvegardée automatiquement dans le navigateur ;
  - bouton « Exporter » -> télécharge annotation_sample_v1_labeled.csv
    (à placer dans data/datasets/ : c'est le fichier lu par l'entraînement) ;
  - bouton « Importer » -> reprend un CSV exporté (sauvegarde de secours).

Usage :
    python -m app.nlp.annotation_tool --sample data/datasets/annotation_sample_v1.csv \
        --out data/datasets/annotation_tool.html
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

try:
    from app.nlp.dataset_schema import (COLUMNS, IMPORTANCE_LABELS, KNOWLEDGE_TYPE_LABELS,
                                        DIFFICULTY_LABELS, read_dataset)
except Exception:  # noqa: BLE001
    from dataset_schema import (COLUMNS, IMPORTANCE_LABELS, KNOWLEDGE_TYPE_LABELS,  # type: ignore
                                DIFFICULTY_LABELS, read_dataset)

STORAGE_KEY = "wifak_annotation_v1"
EXPORT_NAME = "annotation_sample_v1_labeled.csv"

_TEMPLATE = r"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__ — Wifak Learning</title>
<style>
:root{--bg:#f6f7f9;--card:#fff;--ink:#1d2330;--muted:#6b7280;--line:#e3e6ec;--accent:#2f5bd3;
--accent-soft:#e8eefc;--ok:#1f8a4c;--ok-soft:#e5f5ec;--warn:#b45309;--warn-soft:#fdf1e3;}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 "Segoe UI",Arial,sans-serif}
header{position:sticky;top:0;z-index:5;background:var(--card);border-bottom:1px solid var(--line);
padding:10px 16px;display:flex;gap:12px;align-items:center;flex-wrap:wrap}
header h1{font-size:16px;margin:0;font-weight:600}
.bar{flex:1;min-width:160px;height:8px;background:var(--line);border-radius:4px;overflow:hidden}
.bar i{display:block;height:100%;background:var(--ok);width:0}
.count{font-variant-numeric:tabular-nums;color:var(--muted);font-size:13px;white-space:nowrap}
button{font:inherit;border:1px solid var(--line);background:var(--card);color:var(--ink);
border-radius:8px;padding:6px 12px;cursor:pointer}
button:hover{border-color:var(--accent)}
button.primary{background:var(--accent);color:#fff;border-color:var(--accent)}
main{max-width:980px;margin:0 auto;padding:16px}
.meta{color:var(--muted);font-size:13px;margin-bottom:6px;display:flex;gap:10px;flex-wrap:wrap}
.meta b{color:var(--ink);font-weight:600}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:18px;margin-bottom:12px}
.ctx{color:var(--muted);font-size:14px;margin:4px 0}
.sentence{font-size:20px;line-height:1.45;margin:10px 0;padding:12px 14px;border-left:4px solid var(--accent);
background:var(--accent-soft);border-radius:6px;word-wrap:break-word}
.sugg{font-size:13px;color:var(--muted);margin-top:8px}
.sugg span{background:var(--bg);border:1px solid var(--line);border-radius:6px;padding:1px 7px;margin-right:4px}
.group{margin:14px 0}
.group h2{font-size:13px;text-transform:uppercase;letter-spacing:.04em;color:var(--muted);margin:0 0 6px}
.opts{display:flex;flex-wrap:wrap;gap:8px}
.opts button{min-width:110px;text-align:left}
.opts button kbd{float:right;margin-left:10px;color:var(--muted);font:12px ui-monospace,Consolas,monospace}
.opts button.sel{background:var(--accent);border-color:var(--accent);color:#fff}
.opts button.sel kbd{color:#dfe6fb}
input[type=text]{font:inherit;width:100%;max-width:420px;padding:7px 10px;border:1px solid var(--line);border-radius:8px}
.nav{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
.status{font-size:13px;padding:2px 8px;border-radius:6px}
.status.done{background:var(--ok-soft);color:var(--ok)}
.status.todo{background:var(--warn-soft);color:var(--warn)}
details{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:10px 16px}
details summary{cursor:pointer;font-weight:600}
details li{margin:3px 0}
.note{font-size:13px;color:var(--muted)}
.badge{display:inline-block;font-size:12px;font-weight:700;letter-spacing:.05em;padding:2px 8px;border-radius:6px;
background:var(--warn-soft);color:var(--warn);border:1px solid #f3d3ad;margin-bottom:4px}
.badge[hidden]{display:none}
@media (max-width:600px){.sentence{font-size:17px}.opts button{min-width:0;flex:1 1 45%}}
</style>
</head>
<body>
<header>
  <h1>__TITLE__</h1>
  <div class="bar"><i id="barFill"></i></div>
  <span class="count" id="count"></span>
  <button id="btnNext0" title="Aller à la première phrase non annotée">Prochaine à faire</button>
  <button class="primary" id="btnExport">Exporter le CSV</button>
  <label><button id="btnImport" type="button">Importer…</button>
    <input id="fileImport" type="file" accept=".csv" hidden></label>
</header>
<main>
  <div class="card">
    <div class="meta"><span>Ligne <b id="pos"></b></span><span>Document <b id="src"></b></span>
      <span>Page <b id="page"></b></span><span>Section <b id="sec"></b></span>
      <span class="status" id="status"></span></div>
    <div class="ctx" id="prevCtx"></div>
    <div id="titleBadge" class="badge" hidden title="Cette phrase est un titre ou un sous-titre du cours">TITRE</div>
    <div class="sentence" id="text"></div>
    <div class="ctx" id="nextCtx"></div>
    <div class="sugg" id="sugg"></div>

    <div class="group"><h2>Importance</h2><div class="opts" id="g_importance"></div></div>
    <div class="group"><h2>Type de connaissance</h2><div class="opts" id="g_knowledge_type"></div></div>
    <div class="group" id="grp_difficulty"><h2>Difficulté</h2><div class="opts" id="g_difficulty"></div></div>
    <div class="group"><h2>Concept (1 à 3 mots)</h2>
      <input type="text" id="concept" autocomplete="off" placeholder="ex. Docker, K-means, word2vec">
    </div>
    <div class="nav">
      <button id="btnPrev">← Précédente</button>
      <button class="primary" id="btnNext">Suivante →</button>
      <button id="btnSugg" title="Recopier les suggestions (à vérifier !)">Reprendre les suggestions</button>
      <button id="btnClear">Effacer cette ligne</button>
    </div>
  </div>

  <details>
    <summary>Guide et raccourcis clavier</summary>
    <ul>
      <li><b>Importance</b> : <kbd>1</kbd> IMPORTANT (on peut écrire une question de quiz dont la réponse est dans la phrase, avec seulement la phrase et le titre de section) · <kbd>2</kbd> NON_IMPORTANT (titre, question du cours, transition, fragment, étiquette, sujet introuvable, données, code/URL). Détails : <code>docs\ANNOTATION_GUIDELINES.md</code>.</li>
      <li>Un badge <b>TITRE</b> au-dessus de la phrase signale un titre ou un sous-titre : toujours NON_IMPORTANT.</li>
      <li><b>Type</b> : <kbd>D</kbd> DEFINITION · <kbd>F</kbd> FACT · <kbd>P</kbd> PROCESS (étapes) · <kbd>C</kbd> COMPARISON · <kbd>A</kbd> ADVANTAGE · <kbd>L</kbd> DISADVANTAGE (limite) · <kbd>U</kbd> APPLICATION (usage).</li>
      <li class="diffhelp"><b>Difficulté</b> : <kbd>E</kbd> EASY (à retenir tel quel) · <kbd>M</kbd> MEDIUM (demande de comprendre) · <kbd>H</kbd> HARD (relie plusieurs notions).</li>
      <li><b>Concept</b> : clique dans la case et tape 1 à 3 mots ; <kbd>Entrée</kbd> valide et passe à la suivante.</li>
      <li><kbd>→</kbd> / <kbd>Entrée</kbd> suivante · <kbd>←</kbd> précédente · <kbd>S</kbd> reprendre les suggestions.</li>
      <li>Pour une phrase NON_IMPORTANT, les autres champs peuvent rester vides.</li>
    </ul>
    <p class="note">Ta progression est gardée automatiquement dans ce navigateur. Par sécurité, clique
      régulièrement sur <b>Exporter le CSV</b> : le fichier téléchargé
      (<code>__EXPORT__</code>) est à placer dans <code>ocr-ai-service\data\datasets\</code> — c'est
      lui que lira l'entraînement. <b>Importer…</b> permet de reprendre à partir d'un CSV exporté.</p>
    <p class="note">Outil 100 % local : aucune donnée n'est envoyée sur Internet.</p>
  </details>
</main>

<script>
const ROWS = __ROWS__;
const COLUMNS = __COLUMNS__;
const OPTIONS = __OPTIONS__;
const KEY = "__KEY__";
const EXPORT_NAME = "__EXPORT__";
const ANNOTATOR = "__ANNOTATOR__";
const HIDE_SUGG = __HIDE__;
const ASK_DIFF = __ASKDIFF__;
const SHORT = {importance:{"1":"IMPORTANT","2":"NON_IMPORTANT"},
  knowledge_type:{"d":"DEFINITION","f":"FACT","p":"PROCESS","c":"COMPARISON","a":"ADVANTAGE","l":"DISADVANTAGE","u":"APPLICATION"},
  difficulty:{"e":"EASY","m":"MEDIUM","h":"HARD"}};
const LABELS = ["importance","knowledge_type","difficulty","concept"];

let labels = {};   // row_id -> {importance, knowledge_type, difficulty, concept}
let idx = 0;

function load(){
  try{ const s = localStorage.getItem(KEY); if(s){ const d = JSON.parse(s); labels = d.labels||{}; idx = d.idx||0; } }catch(e){}
  // labels déjà présents dans les données (CSV réimporté) :
  for(const r of ROWS){ if(!labels[r.row_id] && (r.importance||r.knowledge_type||r.difficulty||r.concept)){
    labels[r.row_id] = {importance:r.importance||"",knowledge_type:r.knowledge_type||"",difficulty:r.difficulty||"",concept:r.concept||""}; } }
  if(idx<0||idx>=ROWS.length) idx = 0;
}
function save(){ try{ localStorage.setItem(KEY, JSON.stringify({labels, idx})); }catch(e){} }
function lab(i){ const id = ROWS[i].row_id; if(!labels[id]) labels[id] = {importance:"",knowledge_type:"",difficulty:"",concept:""}; return labels[id]; }
function isDone(l){ if(!l||!l.importance) return false; if(l.importance==="NON_IMPORTANT") return true; return !!(l.knowledge_type&&(l.difficulty||!ASK_DIFF)); }
function isTitle(r){ return r.is_title==="1" || /title/i.test(r.block_type||""); }
const GROUPS = ASK_DIFF ? ["importance","knowledge_type","difficulty"] : ["importance","knowledge_type"];
function doneCount(){ let n=0; for(const r of ROWS) if(isDone(labels[r.row_id])) n++; return n; }

function buildGroup(name){
  const box = document.getElementById("g_"+name); box.innerHTML = "";
  const keyOf = {}; for(const [k,v] of Object.entries(SHORT[name])) keyOf[v]=k;
  for(const v of OPTIONS[name]){
    const b = document.createElement("button"); b.type="button"; b.dataset.value=v;
    b.innerHTML = v + (keyOf[v] ? ' <kbd>'+keyOf[v].toUpperCase()+'</kbd>' : '');
    b.onclick = () => setLabel(name, v); box.appendChild(b);
  }
}
function setLabel(name, v){
  const l = lab(idx); l[name] = (l[name]===v) ? "" : v; save(); render();
}
function esc(s){ return String(s??"").replace(/[&<>"]/g, c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c])); }
function sameDoc(i){ return i>=0 && i<ROWS.length && ROWS[i].source_file===ROWS[idx].source_file; }

function render(){
  const r = ROWS[idx], l = lab(idx);
  document.getElementById("pos").textContent = (idx+1)+" / "+ROWS.length;
  document.getElementById("src").textContent = r.source_file||"—";
  document.getElementById("page").textContent = r.page||"—";
  document.getElementById("sec").textContent = r.section_title||"—";
  document.getElementById("text").textContent = r.text;
  document.getElementById("titleBadge").hidden = !isTitle(r);
  // contexte : fourni explicitement (échantillon mélangé) ou lignes voisines du même document
  const pc = ("ctx_prev" in r) ? r.ctx_prev : (sameDoc(idx-1) ? ROWS[idx-1].text : "");
  const nc = ("ctx_next" in r) ? r.ctx_next : (sameDoc(idx+1) ? ROWS[idx+1].text : "");
  document.getElementById("prevCtx").textContent = pc ? "… "+pc : "";
  document.getElementById("nextCtx").textContent = nc ? nc+" …" : "";
  document.getElementById("sugg").innerHTML = HIDE_SUGG ? "" : "Suggestions automatiques (à vérifier) : "
    + ["importance_suggested","knowledge_type_suggested","difficulty_suggested","concept_suggested"]
      .map(k=>r[k]?'<span>'+esc(r[k])+'</span>':"").join("");
  for(const g of GROUPS)
    for(const b of document.querySelectorAll("#g_"+g+" button")) b.classList.toggle("sel", b.dataset.value===l[g]);
  const c = document.getElementById("concept"); if(document.activeElement!==c) c.value = l.concept||"";
  const st = document.getElementById("status"); const d = isDone(l);
  st.textContent = d ? "annotée" : "à faire"; st.className = "status "+(d?"done":"todo");
  const n = doneCount();
  document.getElementById("count").textContent = n+" / "+ROWS.length+" annotées ("+Math.round(100*n/ROWS.length)+" %)";
  document.getElementById("barFill").style.width = (100*n/ROWS.length)+"%";
}
function go(i){ idx = Math.max(0, Math.min(ROWS.length-1, i)); save(); render(); }
function nextTodo(){ for(let k=1;k<=ROWS.length;k++){ const i=(idx+k)%ROWS.length; if(!isDone(labels[ROWS[i].row_id])){ go(i); return; } } alert("Tout est annoté 🎉 — pense à exporter le CSV."); }
function takeSuggestions(){ if(HIDE_SUGG) return; const r=ROWS[idx], l=lab(idx);
  l.importance=r.importance_suggested||l.importance; l.knowledge_type=r.knowledge_type_suggested||l.knowledge_type;
  l.difficulty=r.difficulty_suggested||l.difficulty; if(!l.concept) l.concept=r.concept_suggested||""; save(); render(); }

function csvCell(v){ v = String(v??""); return /[",\n\r;]/.test(v) ? '"'+v.replace(/"/g,'""')+'"' : v; }
function exportCsv(){
  const lines = [COLUMNS.join(",")];
  for(const r of ROWS){ const l = labels[r.row_id]||{}; const row = {...r};
    for(const k of LABELS) row[k] = l[k]||"";
    if("annotator" in row || COLUMNS.includes("annotator")) row.annotator = (l.importance ? ANNOTATOR : "");
    lines.push(COLUMNS.map(c=>csvCell(row[c])).join(",")); }
  const blob = new Blob(["﻿"+lines.join("\r\n")], {type:"text/csv;charset=utf-8"});
  const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = EXPORT_NAME;
  document.body.appendChild(a); a.click(); setTimeout(()=>{URL.revokeObjectURL(a.href); a.remove();}, 500);
}
function parseCsv(text){
  text = text.replace(/^﻿/,""); const rows=[]; let row=[], cell="", q=false;
  for(let i=0;i<text.length;i++){ const ch=text[i];
    if(q){ if(ch==='"'){ if(text[i+1]==='"'){cell+='"';i++;} else q=false; } else cell+=ch; }
    else if(ch==='"') q=true; else if(ch===','){row.push(cell);cell="";}
    else if(ch==='\n'||ch==='\r'){ if(ch==='\r'&&text[i+1]==='\n') i++; row.push(cell); rows.push(row); row=[]; cell=""; }
    else cell+=ch; }
  if(cell!==""||row.length){ row.push(cell); rows.push(row); }
  return rows;
}
function importCsv(file){
  const fr = new FileReader();
  fr.onload = () => { const rows = parseCsv(fr.result); const h = rows.shift()||[];
    const id = h.indexOf("row_id"); let n=0;
    if(id<0){ alert("Fichier non reconnu (pas de colonne row_id)."); return; }
    for(const vals of rows){ const rid = vals[id]; if(!rid) continue; const l={};
      for(const k of LABELS){ const j=h.indexOf(k); l[k] = j>=0 ? (vals[j]||"") : ""; }
      if(l.importance||l.knowledge_type||l.difficulty||l.concept){ labels[rid]=l; n++; } }
    save(); render(); alert(n+" lignes annotées importées."); };
  fr.readAsText(file, "utf-8");
}

document.addEventListener("keydown", e => {
  const inInput = document.activeElement && document.activeElement.id==="concept";
  if(inInput){ if(e.key==="Enter"){ e.preventDefault(); document.activeElement.blur(); go(idx+1); } return; }
  if(e.ctrlKey||e.metaKey||e.altKey) return;
  const k = e.key.toLowerCase();
  if(k==="arrowright"||k==="enter"){ e.preventDefault(); go(idx+1); return; }
  if(k==="arrowleft"){ e.preventDefault(); go(idx-1); return; }
  if(k==="s"){ takeSuggestions(); return; }
  for(const g of GROUPS)
    if(SHORT[g][k]){ e.preventDefault(); setLabel(g, SHORT[g][k]); return; }
});
document.getElementById("concept").addEventListener("input", e => { lab(idx).concept = e.target.value.trim(); save(); });
document.getElementById("btnPrev").onclick = () => go(idx-1);
document.getElementById("btnNext").onclick = () => go(idx+1);
document.getElementById("btnNext0").onclick = nextTodo;
document.getElementById("btnSugg").onclick = takeSuggestions;
document.getElementById("btnClear").onclick = () => { labels[ROWS[idx].row_id] = {importance:"",knowledge_type:"",difficulty:"",concept:""}; save(); render(); };
document.getElementById("btnExport").onclick = exportCsv;
document.getElementById("btnImport").onclick = () => document.getElementById("fileImport").click();
document.getElementById("fileImport").onchange = e => { if(e.target.files[0]) importCsv(e.target.files[0]); e.target.value=""; };

if(HIDE_SUGG) document.getElementById("btnSugg").style.display = "none";
if(!ASK_DIFF){ document.getElementById("grp_difficulty").style.display = "none";
  for(const li of document.querySelectorAll(".diffhelp")) li.style.display = "none"; }
load(); for(const g of GROUPS) buildGroup(g); render();
</script>
</body>
</html>
"""


def _js(obj) -> str:
    # JSON inclus dans <script> : on neutralise « </ » pour ne jamais fermer la balise.
    return json.dumps(obj, ensure_ascii=False).replace("</", "<\\/")


def build_annotation_html(rows: list[dict], path: str | Path, *, title: str = "Annotation du dataset",
                          storage_key: str = STORAGE_KEY, export_name: str = EXPORT_NAME,
                          hide_suggestions: bool = False, annotator: str = "human",
                          ask_difficulty: bool = True) -> Path:
    """Écrit l'outil HTML. Sans risque de perte : les annotations vivent dans le
    navigateur et dans les CSV exportés, pas dans ce fichier.

    hide_suggestions=True : annotation EN AVEUGLE (validation), aucune proposition
    affichée pour ne pas influencer l'annotateur.
    ask_difficulty=False : la difficulté n'est pas demandée (grille v2 : elle n'est
    plus annotée à la main).
    Un badge TITRE signale les titres/sous-titres (block_type *title*, is_title=1)."""
    path = Path(path)
    data = []
    for r in rows:
        d = {c: str(r.get(c, "") or "") for c in COLUMNS}
        if "ctx_prev" in r:  # contexte explicite (échantillon dans un ordre mélangé)
            d["ctx_prev"] = str(r.get("ctx_prev") or "")
            d["ctx_next"] = str(r.get("ctx_next") or "")
        data.append(d)
    if hide_suggestions:
        for d in data:
            for c in ("importance_suggested", "knowledge_type_suggested",
                      "difficulty_suggested", "concept_suggested"):
                d[c] = ""
    html = (_TEMPLATE
            .replace("__ROWS__", _js(data))
            .replace("__COLUMNS__", _js(COLUMNS))
            .replace("__OPTIONS__", _js({"importance": IMPORTANCE_LABELS,
                                          "knowledge_type": KNOWLEDGE_TYPE_LABELS,
                                          "difficulty": DIFFICULTY_LABELS}))
            .replace("__KEY__", storage_key)
            .replace("__EXPORT__", export_name)
            .replace("__ANNOTATOR__", annotator)
            .replace("__HIDE__", "true" if hide_suggestions else "false")
            .replace("__ASKDIFF__", "true" if ask_difficulty else "false")
            .replace("__TITLE__", title))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(html, encoding="utf-8")
    print(f"[annotation] outil d'annotation -> {path}")
    return path


def main() -> None:
    ap = argparse.ArgumentParser(description="Génère l'outil d'annotation HTML (local).")
    ap.add_argument("--sample", default="data/datasets/annotation_sample_v1.csv")
    ap.add_argument("--out", default="data/datasets/annotation_tool.html")
    args = ap.parse_args()
    build_annotation_html(read_dataset(args.sample), args.out)


if __name__ == "__main__":
    main()
