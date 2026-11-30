# -*- coding: utf-8 -*-
"""Expérience avec des collègues : l'indice d'authenticité sur de VRAIES personnes.

Sur simulation, la vérité est connue par construction. Ici, de vraies personnes suivent de
vrais cours sur la plateforme en jouant un comportement tiré au sort, que l'organisatrice
note SANS regarder l'écran. On mesure ensuite si l'indice retrouve les formations bâclées.

Scénarios (tirés au hasard, environ la moitié honnêtes) :
  honnete       lit chaque diapositive normalement, puis fait le quiz          -> attendu : fiable
  rapide        connaît le sujet : lit tout, environ 2 fois plus vite          -> attendu : fiable (ne doit pas être puni)
  cocheur       fait défiler les diapositives en 2-3 s, répond vite au quiz    -> attendu : douteux
  sauteur       lit 2-3 diapositives puis va directement au quiz               -> attendu : douteux
  absent        sur la moitié des diapositives, autre onglet ou inactif 1-3 min -> attendu : douteux ou à vérifier

Étapes :
  1. python -m app.evaluation.authenticity_experiment prepare --participants 8 --formations 2
     -> data/authenticity_experiment/plan.csv (secret : qui joue quoi) + cartes.html (une carte par personne)
  2. Chaque personne fait ses formations (une formation = un compte + un cours, quiz compris).
     Dans plan.csv, compléter user_id, course_id (visibles dans le backoffice) et fait = oui.
  3. Backoffice > Engagement > Authenticité > « Recalculer » (ou run_authenticity.bat).
  4. python -m app.evaluation.authenticity_experiment score
     -> models/engagement/authenticity_experiment.md
"""
from __future__ import annotations

import argparse
import csv
import json
import random
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data" / "authenticity_experiment"
RESULTS = ROOT / "models" / "engagement" / "results" / "authenticity.json"
REPORT = ROOT / "models" / "engagement" / "authenticity_experiment.md"

SCENARIOS = {
    "honnete": ("Formation sérieuse", "Lis chaque diapositive normalement, comme pour une vraie formation, puis fais le "
                "quiz sérieusement."),
    "rapide": ("Lecteur rapide", "Tu connais déjà le sujet : lis TOUTES les diapositives, mais environ deux fois plus "
               "vite que d'habitude, sans quitter la page. Puis fais le quiz."),
    "cocheur": ("Je coche", "Fais défiler toutes les diapositives en 2 ou 3 secondes chacune, sans les lire. Puis "
                "réponds vite au quiz."),
    "sauteur": ("Je saute", "Lis seulement les 2 ou 3 premières diapositives, puis va directement au quiz."),
    "absent": ("Je m'absente", "Sur au moins la moitié des diapositives, va sur un autre onglet ou laisse "
               "l'ordinateur sans le toucher pendant 1 à 3 minutes. Puis fais le quiz."),
}
BACLE = {"cocheur", "sauteur", "absent"}
WEIGHTS = {"honnete": 0.35, "rapide": 0.15, "cocheur": 0.17, "sauteur": 0.17, "absent": 0.16}
COLS = ["participant", "formation", "scenario", "user_id", "course_id", "fait", "remarque"]


def prepare(participants: int, formations: int, seed: int) -> None:
    rng = random.Random(seed)
    n = participants * formations
    pool = []
    for s, w in WEIGHTS.items():
        pool += [s] * round(w * n)
    while len(pool) < n:
        pool.append("honnete")
    rng.shuffle(pool)
    pool = pool[:n]
    OUT.mkdir(parents=True, exist_ok=True)
    plan = OUT / "plan.csv"
    if plan.exists():
        raise SystemExit(f"{plan} existe déjà : supprimez-le d'abord si vous voulez un nouveau tirage.")
    rows = []
    for p in range(participants):
        for f in range(formations):
            rows.append({"participant": f"P{p + 1:02d}", "formation": f + 1, "scenario": pool[p * formations + f],
                         "user_id": "", "course_id": "", "fait": "", "remarque": ""})
    with open(plan, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=COLS, delimiter=";")
        w.writeheader()
        w.writerows(rows)
    cards = []
    for p in range(participants):
        pid = f"P{p + 1:02d}"
        items = "".join(
            f"<li><b>Formation {r['formation']} — {SCENARIOS[r['scenario']][0]}</b><br>{SCENARIOS[r['scenario']][1]}</li>"
            for r in rows if r["participant"] == pid)
        cards.append(f"<div class='card'><h2>Participant {pid}</h2><ol>{items}</ol>"
                     "<p class='rules'>Une formation = un cours différent, du début jusqu'à la fin du quiz. "
                     "Pendant le quiz, reste sur la page (changer d'onglet termine le quiz). "
                     "Ne montre pas cette carte et ne dis pas ton scénario.</p></div>")
    (OUT / "cartes.html").write_text(
        "<!doctype html><html lang='fr'><head><meta charset='utf-8'><title>Cartes de scénarios</title><style>"
        "body{font-family:Segoe UI,Arial,sans-serif;margin:24px;color:#1d2433}"
        ".card{border:2px dashed #1b2b5e;border-radius:10px;padding:16px 20px;margin:0 0 18px;page-break-inside:avoid}"
        "h2{margin:0 0 8px;color:#1b2b5e}li{margin:8px 0;line-height:1.45}.rules{font-size:13px;color:#555}"
        "</style></head><body><h1>Expérience Wifak Learning — cartes à découper</h1>"
        "<p>Imprimez, découpez, donnez une carte par personne. Gardez <code>plan.csv</code> pour vous.</p>"
        + "".join(cards) + "</body></html>", encoding="utf-8")
    c = Counter(r["scenario"] for r in rows)
    print(f"{n} formations tirées : " + ", ".join(f"{k} {v}" for k, v in c.items()))
    print(f"-> {plan}\n-> {OUT / 'cartes.html'}")


def _auc_pr(y, s):
    from sklearn.metrics import average_precision_score
    return float(average_precision_score(y, s))


def _auc_roc(y, s):
    from sklearn.metrics import roc_auc_score
    return float(roc_auc_score(y, s))


def _boot(y, s, groups, fn, n=2000, seed=0):
    rng = np.random.default_rng(seed)
    keys = np.unique(groups)
    idx = {k: np.flatnonzero(groups == k) for k in keys}
    vals = []
    for _ in range(n):
        pick = np.concatenate([idx[k] for k in rng.choice(keys, size=len(keys))])
        if 0 < y[pick].sum() < len(pick):
            vals.append(fn(y[pick], s[pick]))
    return (float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5))) if vals else (None, None)


def _rate(k, n):
    return None if not n else k / n


def score() -> dict:
    plan = OUT / "plan.csv"
    if not plan.exists():
        raise SystemExit(f"{plan} introuvable : lancez d'abord « prepare ».")
    if not RESULTS.exists():
        raise SystemExit("authenticity.json introuvable : cliquez sur « Recalculer » dans le backoffice (Engagement).")
    with open(plan, encoding="utf-8-sig", newline="") as fh:
        rows = [r for r in csv.DictReader(fh, delimiter=";")]
    data = json.loads(RESULTS.read_text(encoding="utf-8"))
    by_key = {(int(f["user_id"]), int(f["course_id"])): f for f in data.get("formations", [])}
    matched, missing = [], []
    for r in rows:
        if (r.get("fait") or "").strip().lower() not in ("oui", "o", "yes", "1", "x"):
            continue
        try:
            key = (int(r["user_id"]), int(r["course_id"]))
        except ValueError:
            missing.append((r, "user_id ou course_id vide"))
            continue
        f = by_key.get(key)
        if f is None:
            missing.append((r, "pas dans l'indice (quiz non répondu, ou indice pas recalculé)"))
            continue
        matched.append({**r, "indice": float(f["indice"]), "niveau": f["niveau"], "raisons": f.get("raisons", [])})
    if not matched:
        raise SystemExit("Aucune formation de l'expérience retrouvée dans l'indice.")
    y = np.array([1 if m["scenario"] in BACLE else 0 for m in matched])
    s = np.array([-m["indice"] for m in matched])                       # plus haut = plus suspect
    g = np.array([m["participant"] for m in matched])
    douteux = np.array([m["niveau"] == "douteux" for m in matched])
    signale = np.array([m["niveau"] in ("douteux", "a_verifier") for m in matched])
    res = {"date": datetime.now().isoformat(timespec="seconds"), "n_formations": len(matched),
           "n_participants": int(len(set(g))), "n_baclees": int(y.sum()), "manquantes": len(missing)}
    if 0 < y.sum() < len(y):
        res["pr_auc"], res["pr_auc_ic"] = _auc_pr(y, s), _boot(y, s, g, _auc_pr)
        res["roc_auc"], res["roc_auc_ic"] = _auc_roc(y, s), _boot(y, s, g, _auc_roc)
        res["hasard_pr_auc"] = float(y.mean())
    for name, flag in (("douteux", douteux), ("signale", signale)):
        res[name] = {"rappel": _rate(int((flag & (y == 1)).sum()), int(y.sum())),
                     "precision": _rate(int((flag & (y == 1)).sum()), int(flag.sum())),
                     "fausses_alertes": _rate(int((flag & (y == 0)).sum()), int((y == 0).sum()))}
    per = defaultdict(lambda: Counter())
    for m in matched:
        per[m["scenario"]][m["niveau"]] += 1
    res["par_scenario"] = {k: dict(v) for k, v in per.items()}
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(report(res, matched, missing), encoding="utf-8")
    print(json.dumps({k: v for k, v in res.items() if k != "par_scenario"}, ensure_ascii=False, indent=2))
    print(f"-> {REPORT}")
    return res


def _p(x):
    return "–" if x is None else f"{100 * x:.0f} %"


def _f(x):
    return "–" if x is None else f"{x:.3f}".replace(".", ",")


def report(res, matched, missing) -> str:
    L = ["# Indice d'authenticité — expérience avec des collègues", "",
         f"{res['date'][:16].replace('T', ' ')} · {res['n_formations']} formations de {res['n_participants']} personnes, "
         f"dont {res['n_baclees']} bâclées volontairement (scénario tiré au sort, noté sans regarder l'écran).", ""]
    if "pr_auc" in res:
        L += ["| Mesure | Valeur [IC 95 %, bootstrap par personne] |", "|---|---|",
              f"| PR AUC | {_f(res['pr_auc'])} [{_f(res['pr_auc_ic'][0])} ; {_f(res['pr_auc_ic'][1])}] "
              f"(hasard : {_f(res['hasard_pr_auc'])}) |",
              f"| ROC AUC | {_f(res['roc_auc'])} [{_f(res['roc_auc_ic'][0])} ; {_f(res['roc_auc_ic'][1])}] |", ""]
    L += ["| Seuil | Bâclées retrouvées (rappel) | Alertes justes (précision) | Formations honnêtes signalées |",
          "|---|---|---|---|",
          f"| « douteux » | {_p(res['douteux']['rappel'])} | {_p(res['douteux']['precision'])} | {_p(res['douteux']['fausses_alertes'])} |",
          f"| « douteux » ou « à vérifier » | {_p(res['signale']['rappel'])} | {_p(res['signale']['precision'])} | "
          f"{_p(res['signale']['fausses_alertes'])} |", "",
          "## Par scénario", "", "| Scénario | Fiable | À vérifier | Douteux |", "|---|---|---|---|"]
    for k in SCENARIOS:
        if k in res["par_scenario"]:
            v = res["par_scenario"][k]
            L.append(f"| {SCENARIOS[k][0]} | {v.get('fiable', 0)} | {v.get('a_verifier', 0)} | {v.get('douteux', 0)} |")
    L += ["", "## Détail", "", "| Personne | Formation | Scénario | Indice | Niveau | Raisons |", "|---|---|---|---|---|---|"]
    for m in sorted(matched, key=lambda m: (m["participant"], int(m["formation"]))):
        L.append(f"| {m['participant']} | {m['formation']} | {m['scenario']} | {m['indice']:.0f} | {m['niveau']} | "
                 f"{'; '.join(m['raisons']) or '-'} |")
    if missing:
        L += ["", f"Formations non retrouvées ({len(missing)}) : " + "; ".join(
            f"{r['participant']}-{r['formation']} ({why})" for r, why in missing)]
    L += ["", "Limites : petit échantillon (intervalles larges) ; les participants savent qu'ils jouent un rôle ; "
          "l'indice est relatif aux autres formations de la base (dont les apprenants de démonstration).", ""]
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("action", choices=["prepare", "score"])
    ap.add_argument("--participants", type=int, default=8)
    ap.add_argument("--formations", type=int, default=2)
    ap.add_argument("--seed", type=int, default=2026)
    a = ap.parse_args()
    prepare(a.participants, a.formations, a.seed) if a.action == "prepare" else score()


if __name__ == "__main__":
    main()
