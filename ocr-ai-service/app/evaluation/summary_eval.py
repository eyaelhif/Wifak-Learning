# -*- coding: utf-8 -*-
"""Évaluation du résumé des cours (app/services/summary_service.py).

Il n'existe pas de résumé de référence écrit à la main pour ces cours : ROUGE n'a donc pas de
sens ici. L'évaluation se fait en deux temps.

1. CONTRÔLES AUTOMATIQUES (sans effort humain)
   Pour chaque cours (dernière analyse par fichier), le résumé du LLM et le résumé extractif
   (sans LLM, même plan) sont contrôlés :
   - format : « En bref », « Notions clés », « À retenir » présents ; longueur 150 à 300 mots ;
   - fidélité des chiffres : part des nombres du résumé qui existent dans le cours ;
   - fidélité des notions : part des termes en gras (**…**) dont tous les mots sont dans le cours ;
   - mots absents du cours : part des mots du résumé (≥ 5 lettres) introuvables dans le cours
     (indice d'invention ; une reformulation en ajoute aussi un peu) ;
   - couverture : part des chapitres (≥ 300 caractères) dont au moins 2 mots caractéristiques
     apparaissent dans le résumé.
   Ce sont des indicateurs approchés, pas un jugement de qualité.

2. ÉVALUATION HUMAINE À L'AVEUGLE
   `prepare` choisit des cours, produit pour chacun les deux résumés avec le code ACTUEL
   (le LLM via Ollama, l'extractif sans LLM), les présente dans un ordre tiré au hasard (A / B)
   dans un outil HTML ; on note fidélité, couverture et clarté (1 à 5), on signale une erreur
   factuelle et on indique sa préférence. La clé (quel résumé est le LLM) est dans un fichier à
   part, que l'outil ne lit pas. `score` calcule ensuite les résultats.

    python -m app.evaluation.summary_eval auto
    python -m app.evaluation.summary_eval prepare --n 15      # Ollama doit tourner (≈ 1 à 3 min par cours)
    python -m app.evaluation.summary_eval score
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import random
import re
import time
import unicodedata
from collections import Counter
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "storage" / "results"
OUT = ROOT / "data" / "summary_eval"
REPORT_DIR = ROOT / "models" / "summary"

STOP = set("""avec dans pour plus mais comme cette leurs elles entre sont être avoir fait faire
peut doit tous toutes tout aussi alors ainsi donc dont quand chaque autre autres sans selon
entre their there these those which while where about after before other where would could should
being have will with from that this into than then them they what when your more most such only""".split())


# --------------------------------------------------------------------------- outils texte
def fold(text: str) -> str:
    t = unicodedata.normalize("NFKD", (text or "").lower())
    return "".join(c for c in t if not unicodedata.combining(c))


def content_words(text: str, min_len: int = 5) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9]+", fold(text)) if len(w) >= min_len and w not in STOP]


def numbers(text: str) -> list[str]:
    out = []
    for m in re.findall(r"\d+(?:[.,]\d+)?", text or ""):
        n = m.replace(",", ".").rstrip("0").rstrip(".") if "." in m or "," in m else m.lstrip("0") or "0"
        if len(n) >= 1:
            out.append(n)
    return out


def course_text(d: dict) -> tuple[str, list[tuple[str, str]]]:
    """Texte du cours et liste (titre, contenu) des chapitres, tirés de l'analyse enregistrée."""
    chapters = []
    for c in d.get("chapters") or []:
        parts = [c.get("content") or ""]
        for s in c.get("subchapters") or []:
            parts.append(f"{s.get('title') or ''}\n{s.get('content') or ''}")
        chapters.append((c.get("title") or "", "\n".join(p for p in parts if p)))
    text = "\n\n".join(f"{t}\n{b}" for t, b in chapters)
    defs = "\n".join((x.get("content") or "") for x in d.get("definitions") or [])
    return (text + "\n" + defs).strip(), chapters


def is_extractive(summary: str) -> bool:
    return bool(re.search(r"Ce cours.{0,160}aborde :", summary or "", re.S))


def latest_analyses(min_chars: int = 0) -> list[dict]:
    best = {}
    for f in RESULTS.glob("*.json"):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            continue
        name = (d.get("metadata") or {}).get("filename") or f.stem
        if name not in best or (d.get("created_at") or "") > (best[name].get("created_at") or ""):
            d["_file"] = f.stem
            d["_name"] = name
            best[name] = d
    out = []
    for d in best.values():
        if len(course_text(d)[0]) >= min_chars:
            out.append(d)
    return sorted(out, key=lambda d: d["_name"].lower())


# --------------------------------------------------------------------------- contrôles automatiques
def checks(summary: str, text: str, chapters: list[tuple[str, str]]) -> dict:
    s_words = re.findall(r"\w+", summary)
    folded_text = fold(text)
    text_words = set(content_words(text, 3))
    nums = numbers(re.sub(r"(?m)^#+.*$", "", summary))
    text_nums = set(numbers(text))
    bold = re.findall(r"\*\*([^*]{2,80})\*\*", summary)
    bold = [b for b in bold if not re.match(r"\s*en bref", b, re.I)]
    bold_ok = [b for b in bold if all(w in folded_text for w in re.findall(r"[a-z0-9]{3,}", fold(b)))]
    sw = content_words(summary)
    absent = [w for w in sw if w not in text_words and w[:-1] not in text_words and w + "s" not in text_words]
    summary_set = set(sw)
    covered, total = 0, 0
    course_counts = Counter(content_words(text))
    for _, body in chapters:
        if len(body) < 300:
            continue
        total += 1
        cc = Counter(content_words(body))
        # mots CARACTÉRISTIQUES du chapitre : fréquents dans le chapitre, rares ailleurs dans le cours
        top = sorted(cc, key=lambda w: -(cc[w] * cc[w] / max(course_counts[w], 1)))[:8]
        if sum(1 for w in top if w in summary_set) >= 2:
            covered += 1
    low = summary.lower()
    return {
        "mots": len(s_words),
        "format_ok": int(all(k in low for k in ("en bref", "notions clés", "à retenir")) and 150 <= len(s_words) <= 300),
        "chiffres": len(nums),
        "chiffres_trouves": sum(1 for n in nums if n in text_nums),
        "notions": len(bold),
        "notions_trouvees": len(bold_ok),
        "mots_absents": len(absent) / max(len(sw), 1),
        "chapitres": total,
        "chapitres_couverts": covered,
    }


def _ratio(a, b):
    return None if not b else a / b


def auto() -> dict:
    from app.services.summary_service import SummaryGenerator
    gen = SummaryGenerator()
    rows = []
    for d in latest_analyses(min_chars=1500):
        text, chapters = course_text(d)
        llm = d.get("detailed_summary") or ""
        structure = {"title": d.get("title"), "chapters": d.get("chapters") or [], "definitions": d.get("definitions") or []}
        extr = gen._extractive_summary(text, structure, d.get("keywords") or [])
        for kind, summ in (("llm", llm if not is_extractive(llm) and "en bref" in llm.lower() else ""), ("extractif", extr)):
            if summ:
                rows.append({"cours": d["_name"], "type": kind, **checks(summ, text, chapters)})
    out = {}
    for kind in ("llm", "extractif"):
        R = [r for r in rows if r["type"] == kind]
        if not R:
            continue
        out[kind] = {
            "n_cours": len(R),
            "format_ok": sum(r["format_ok"] for r in R) / len(R),
            "mots_moyen": sum(r["mots"] for r in R) / len(R),
            "chiffres_fideles": _ratio(sum(r["chiffres_trouves"] for r in R), sum(r["chiffres"] for r in R)),
            "n_chiffres": sum(r["chiffres"] for r in R),
            "notions_fideles": _ratio(sum(r["notions_trouvees"] for r in R), sum(r["notions"] for r in R)),
            "n_notions": sum(r["notions"] for r in R),
            "mots_absents": sum(r["mots_absents"] for r in R) / len(R),
            "couverture": _ratio(sum(r["chapitres_couverts"] for r in R), sum(r["chapitres"] for r in R)),
        }
    OUT.mkdir(parents=True, exist_ok=True)
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    (REPORT_DIR / "auto_metrics.json").write_text(json.dumps({"resume": out, "cours": rows}, ensure_ascii=False, indent=2),
                                                  encoding="utf-8")
    write_report()
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return out


# --------------------------------------------------------------------------- évaluation humaine
def prepare(n: int, seed: int, reuse: bool) -> None:
    from app.services.summary_service import SummaryGenerator
    gen = SummaryGenerator()
    pool = [d for d in latest_analyses(min_chars=2500) if d["_name"].lower().endswith(".pdf")]
    rng = random.Random(seed)
    rng.shuffle(pool)
    items, key = [], {}
    for d in pool[:n]:
        text, chapters = course_text(d)
        structure = {"title": d.get("title"), "chapters": d.get("chapters") or [], "definitions": d.get("definitions") or []}
        kw = d.get("keywords") or []
        t0 = time.time()
        llm = d.get("detailed_summary") or ""
        if not (reuse and llm and not is_extractive(llm) and "en bref" in llm.lower()):
            llm = gen._summarize_with_llm(text, structure, kw)
            if not gen._looks_valid(llm):
                print(f"  {d['_name']} : le LLM n'a pas produit de résumé valide (Ollama lancé ?) -> cours ignoré")
                continue
        extr = gen._extractive_summary(text, structure, kw)
        sid = f"{len(items) + 1:02d}"
        llm_first = rng.random() < 0.5
        a, b = (llm, extr) if llm_first else (extr, llm)
        key[sid] = {"A": "llm" if llm_first else "extractif", "B": "extractif" if llm_first else "llm",
                    "cours": d["_name"], "fichier": d["_file"]}
        items.append({"id": sid, "cours": d.get("title") or d["_name"], "fichier": d["_name"],
                      "chapitres": [t for t, _ in chapters][:25], "extrait": text[:2500], "A": a, "B": b})
        print(f"  [{len(items)}] {d['_name']} ({time.time() - t0:.0f} s)", flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "summary_eval_key.json").write_text(json.dumps(key, ensure_ascii=False, indent=2), encoding="utf-8")
    html = _TEMPLATE.replace("__ITEMS__", json.dumps(items, ensure_ascii=False).replace("</", "<\\/"))
    (OUT / "summary_eval_tool.html").write_text(html, encoding="utf-8")
    print(f"{len(items)} cours -> {OUT / 'summary_eval_tool.html'} (clé à part : summary_eval_key.json)")


def _wilson(k, n, z=1.96):
    if not n:
        return (None, None)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (c - h, c + h)


def _boot_mean(vals, n=2000, seed=0):
    if not vals:
        return (None, None)
    rng = random.Random(seed)
    ms = sorted(sum(rng.choice(vals) for _ in vals) / len(vals) for _ in range(n))
    return (ms[int(0.025 * n)], ms[int(0.975 * n) - 1])


def score() -> dict:
    key = json.loads((OUT / "summary_eval_key.json").read_text(encoding="utf-8"))
    path = OUT / "summary_eval_human.csv"
    if not path.exists():
        raise SystemExit(f"Fichier introuvable : {path} (exportez le CSV depuis l'outil et placez-le ici).")
    with open(path, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    per = {"llm": {"fidelite": [], "couverture": [], "clarte": [], "erreur": []},
           "extractif": {"fidelite": [], "couverture": [], "clarte": [], "erreur": []}}
    pref = Counter()
    for r in rows:
        k = key.get(r["id"])
        if not k:
            continue
        for side in ("A", "B"):
            kind = k[side]
            for crit in ("fidelite", "couverture", "clarte"):
                v = r.get(f"{side}_{crit}", "")
                if v.strip().isdigit():
                    per[kind][crit].append(int(v))
            e = (r.get(f"{side}_erreur") or "").strip().lower()
            if e in ("oui", "non"):
                per[kind]["erreur"].append(1 if e == "oui" else 0)
        p = (r.get("preference") or "").strip().upper()
        pref[k[p] if p in ("A", "B") else "egal" if p else "?"] += 1
    res = {"n_cours": len(rows), "par_type": {}, "preference": dict(pref)}
    for kind, d in per.items():
        res["par_type"][kind] = {c: {"moyenne": (sum(v) / len(v)) if v else None, "ic": _boot_mean(v), "n": len(v)}
                                 for c, v in d.items() if c != "erreur"}
        e = d["erreur"]
        res["par_type"][kind]["sans_erreur"] = {"part": (1 - sum(e) / len(e)) if e else None,
                                                "ic": tuple(1 - x for x in reversed(_wilson(sum(e), len(e))))
                                                if e else (None, None), "n": len(e)}
    decided = pref["llm"] + pref["extractif"]
    res["preference_llm"] = {"part": pref["llm"] / decided if decided else None, "ic": _wilson(pref["llm"], decided),
                             "n": decided}
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    (REPORT_DIR / "human_metrics.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    write_report()
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return res


def _f(x, pct=False, d=2):
    if x is None:
        return "–"
    return (f"{100 * x:.0f} %" if pct else f"{x:.{d}f}").replace(".", ",")


def write_report() -> None:
    L = ["# Évaluation du résumé des cours", "", f"Mis à jour le {datetime.now():%d/%m/%Y %H:%M}", ""]
    a = REPORT_DIR / "auto_metrics.json"
    if a.exists():
        R = json.loads(a.read_text(encoding="utf-8"))["resume"]
        L += ["## 1. Contrôles automatiques (indicateurs approchés)", "",
              "| Indicateur | Résumé LLM | Résumé extractif |", "|---|---|---|"]
        g = lambda k, kind, pct=True: _f((R.get(kind) or {}).get(k), pct)  # noqa: E731
        L += [f"| Cours contrôlés | {(R.get('llm') or {}).get('n_cours', '–')} | {(R.get('extractif') or {}).get('n_cours', '–')} |",
              f"| Format respecté (plan + 150 à 300 mots) | {g('format_ok', 'llm')} | {g('format_ok', 'extractif')} |",
              f"| Chiffres présents dans le cours | {g('chiffres_fideles', 'llm')} | {g('chiffres_fideles', 'extractif')} |",
              f"| Notions en gras présentes dans le cours | {g('notions_fideles', 'llm')} | {g('notions_fideles', 'extractif')} |",
              f"| Mots du résumé absents du cours | {g('mots_absents', 'llm')} | {g('mots_absents', 'extractif')} |",
              f"| Chapitres couverts | {g('couverture', 'llm')} | {g('couverture', 'extractif')} |", "",
              "Un chiffre ou une notion absents du cours sont des inventions probables. Les « mots absents » comptent "
              "aussi les reformulations : l'extractif, qui recopie le cours, sert de point de comparaison.", ""]
    h = REPORT_DIR / "human_metrics.json"
    if h.exists():
        H = json.loads(h.read_text(encoding="utf-8"))
        L += ["## 2. Évaluation humaine à l'aveugle", "", f"{H['n_cours']} cours, les deux résumés présentés dans un "
              "ordre tiré au hasard, sans savoir lequel vient du LLM.", "",
              "| Critère (1 à 5) | Résumé LLM | Résumé extractif |", "|---|---|---|"]
        for c, lab in (("fidelite", "Fidélité au cours"), ("couverture", "Couverture"), ("clarte", "Clarté")):
            cells = []
            for kind in ("llm", "extractif"):
                v = H["par_type"][kind][c]
                cells.append(f"{_f(v['moyenne'])} [{_f(v['ic'][0])} ; {_f(v['ic'][1])}]")
            L.append(f"| {lab} | {cells[0]} | {cells[1]} |")
        cells = []
        for kind in ("llm", "extractif"):
            v = H["par_type"][kind]["sans_erreur"]
            cells.append(f"{_f(v['part'], True)} [{_f(v['ic'][0], True)} ; {_f(v['ic'][1], True)}]")
        L.append(f"| Résumés sans erreur factuelle | {cells[0]} | {cells[1]} |")
        p = H["preference_llm"]
        L += ["", f"Préférence : le résumé du LLM est préféré dans {_f(p['part'], True)} des cas tranchés "
              f"[{_f(p['ic'][0], True)} ; {_f(p['ic'][1], True)}] ({p['n']} cours tranchés ; égalités : "
              f"{H['preference'].get('egal', 0)}).", ""]
    else:
        L += ["## 2. Évaluation humaine à l'aveugle", "", "Pas encore faite : `run_summary_eval.bat` puis noter dans "
              "`data/summary_eval/summary_eval_tool.html`, exporter le CSV, relancer le `.bat`.", ""]
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    (REPORT_DIR / "report.md").write_text("\n".join(L), encoding="utf-8")


_TEMPLATE = r"""<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Évaluation des résumés</title>
<style>
body{font-family:system-ui,Segoe UI,Arial,sans-serif;margin:0;background:#f4f5f7;color:#1d2433}
header{background:#1b2b5e;color:#fff;padding:14px 24px;display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap}
main{max-width:1200px;margin:0 auto;padding:20px}
.card{background:#fff;border:1px solid #dde1e7;border-radius:10px;padding:18px;margin-bottom:16px}
.cols{display:grid;grid-template-columns:1fr 1fr;gap:16px}@media(max-width:900px){.cols{grid-template-columns:1fr}}
.sum{white-space:pre-wrap;font-size:14px;line-height:1.5;background:#fafbfc;border:1px solid #e6e9ee;border-radius:8px;padding:12px;max-height:420px;overflow:auto}
.ctx{font-size:12.5px;color:#555;white-space:pre-wrap;max-height:180px;overflow:auto;background:#fafbfc;padding:8px;border-radius:6px}
label{display:inline-flex;align-items:center;gap:4px;margin-right:10px;font-size:14px}
.q{margin:8px 0}.q b{display:inline-block;min-width:170px}
button{background:#c0392b;color:#fff;border:0;border-radius:6px;padding:9px 14px;font-weight:600;cursor:pointer}
button.sec{background:#fff;color:#1b2b5e;border:1px solid #1b2b5e}
.nav{display:flex;gap:8px;align-items:center}
.help{font-size:13px;color:#555}
</style></head><body>
<header><strong>Évaluation à l'aveugle des résumés</strong>
<span class="nav"><button class="sec" onclick="go(-1)">◀</button><span id="pos"></span><button class="sec" onclick="go(1)">▶</button>
<button onclick="exportCsv()">Exporter le CSV</button></span></header>
<main>
<div class="card help">Pour chaque cours, deux résumés A et B (l'ordre est tiré au hasard). Notez chacun de 1 (très mauvais) à 5 (excellent) :
<b>fidélité</b> (rien de faux ni d'inventé), <b>couverture</b> (l'essentiel du cours est là), <b>clarté</b>. Indiquez s'il contient une
<b>erreur factuelle</b>, puis votre préférence. Vos notes sont gardées dans ce navigateur ; à la fin, « Exporter le CSV » et placez le fichier
dans <code>data/summary_eval/summary_eval_human.csv</code>.</div>
<div id="app"></div></main>
<script>
const ITEMS=__ITEMS__;const KEY='summary_eval_v1';let st={};try{st=JSON.parse(localStorage.getItem(KEY)||'{}')}catch(e){st={}}
let i=0;
function save(){try{localStorage.setItem(KEY,JSON.stringify(st))}catch(e){}}
function esc(s){return String(s||'').replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]))}
function radios(name,vals){const v=(st[ITEMS[i].id]||{})[name]||'';return vals.map(x=>`<label><input type="radio" name="${name}" value="${x}" ${v==x?'checked':''} onchange="setv('${name}',this.value)">${x}</label>`).join('')}
function setv(k,v){const id=ITEMS[i].id;st[id]=st[id]||{};st[id][k]=v;save();pos()}
function side(s){return `<div><h3>Résumé ${s}</h3><div class="sum">${esc(ITEMS[i][s])}</div>
<div class="q"><b>Fidélité</b>${radios(s+'_fidelite',[1,2,3,4,5])}</div>
<div class="q"><b>Couverture</b>${radios(s+'_couverture',[1,2,3,4,5])}</div>
<div class="q"><b>Clarté</b>${radios(s+'_clarte',[1,2,3,4,5])}</div>
<div class="q"><b>Erreur factuelle ?</b>${radios(s+'_erreur',['oui','non'])}</div></div>`}
function done(id){const r=st[id]||{};return ['A','B'].every(s=>['fidelite','couverture','clarte','erreur'].every(c=>r[s+'_'+c]))&&r.preference}
function pos(){document.getElementById('pos').textContent=`${i+1} / ${ITEMS.length} · ${ITEMS.filter(x=>done(x.id)).length} terminés`}
function render(){const it=ITEMS[i];const c=(st[it.id]||{}).commentaire||'';
document.getElementById('app').innerHTML=`<div class="card"><h2>${esc(it.cours)}</h2><div class="help">${esc(it.fichier)} · chapitres : ${esc(it.chapitres.join(' · '))}</div>
<details><summary>Début du cours (pour vérifier)</summary><div class="ctx">${esc(it.extrait)}</div></details></div>
<div class="card cols">${side('A')}${side('B')}</div>
<div class="card"><div class="q"><b>Préférence</b>${radios('preference',['A','B','égal'])}</div>
<div class="q"><b>Commentaire</b><input style="width:70%" value="${esc(c)}" oninput="setv('commentaire',this.value)"></div></div>`;pos()}
function go(d){i=Math.max(0,Math.min(ITEMS.length-1,i+d));render();window.scrollTo(0,0)}
function exportCsv(){const cols=['id','A_fidelite','A_couverture','A_clarte','A_erreur','B_fidelite','B_couverture','B_clarte','B_erreur','preference','commentaire'];
const q=v=>'"'+String(v==null?'':v).replace(/"/g,'""')+'"';
const lines=[cols.join(',')].concat(ITEMS.map(it=>{const r=st[it.id]||{};return cols.map(c=>c==='id'?q(it.id):q(c==='preference'&&r[c]==='égal'?'egal':r[c])).join(',')}));
const blob=new Blob(['﻿'+lines.join('\n')],{type:'text/csv;charset=utf-8'});const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download='summary_eval_human.csv';a.click()}
render();
</script></body></html>"""


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("action", choices=["auto", "prepare", "score", "report"])
    ap.add_argument("--n", type=int, default=15)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--reuse", action="store_true", help="réutiliser les résumés LLM déjà enregistrés quand il y en a")
    a = ap.parse_args()
    if a.action == "auto":
        auto()
    elif a.action == "prepare":
        prepare(a.n, a.seed, a.reuse)
    elif a.action == "score":
        score()
    else:
        write_report()


if __name__ == "__main__":
    main()
