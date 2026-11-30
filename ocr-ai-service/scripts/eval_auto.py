# -*- coding: utf-8 -*-
"""Évaluation AUTOMATIQUE des questions de quiz (outil d'audit) — sans humain, sans rien installer.

Méthode 1 — « étudiant simulé » : le modèle local d'Ollama (le même que le chatbot) répond à chaque
question, dans trois conditions, en faisant TOURNER l'ordre des options (la bonne réponse passe à
chaque position, ce qui neutralise la préférence d'un modèle pour « A ») :
  * options_seules : l'énoncé est caché. S'il trouve quand même, les options trahissent la réponse
    (longueur, forme, distracteurs absurdes) ;
  * sans_cours     : la question complète, sans le cours. S'il trouve, la question se devine
    (indices, culture générale, distracteurs faibles) ;
  * avec_source    : la question + la phrase du cours. S'il échoue, la question est suspecte
    (ambiguë, mal formée, ou réponse attendue discutable).
Méthode 2 — similarité des mauvaises réponses : cosinus (embeddings Ollama du module,
`quiz_distractors_embed_model`) entre chaque mauvaise réponse et la bonne. ATTENTION : c'est le même
modèle que celui qui aide à choisir les distracteurs, la mesure est donc en partie circulaire ; elle
n'a de valeur qu'après calibration sur des étiquettes humaines.

Calibration : les signaux automatiques sont comparés, s'ils existent, à
  * data/quiz_eval/eval_r3_humain.csv          (évaluation humaine — la référence) ;
  * data/quiz_eval/eval_r3_preannotation_IA.csv (pré-annotation IA — PAS une vérité terrain).
Le modèle simulé n'est jamais une vérité : ses verdicts sont des SIGNAUX à confirmer.

Rien n'est modifié dans le module de quiz. Les réponses d'Ollama sont mises en cache
(data/quiz_eval/eval_auto_cache.jsonl) : une exécution interrompue reprend où elle s'était arrêtée.

    .venv\\Scripts\\python -m scripts.eval_auto                      # questions choisies de audit_apres_C_pc2
    .venv\\Scripts\\python -m scripts.eval_auto --tag apres_pc --rotations 2 --limit 20
Résultats : data/quiz_eval/eval_auto_<tag>.json et eval_auto_<tag>.md
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import re
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
EVAL = ROOT / "data" / "quiz_eval"
LETTERS = "ABCDEFGH"
CONDITIONS = ("options_seules", "sans_cours", "avec_source")

SYSTEM = ("Tu es un étudiant qui passe un QCM. Réponds UNIQUEMENT par la lettre de l'option choisie "
          "(une seule lettre), sans explication.")
# seuils des signaux (sur la part des rotations où le modèle a la bonne réponse)
GUESS = 0.75       # >= : se devine (options seules / sans le cours)
SUSPECT = 0.5      # <= : échoue alors qu'il a la phrase du cours sous les yeux


# ── accès à Ollama (remplaçable dans les tests) ─────────────────────────────
class Ollama:
    def __init__(self, cache_path: Path | None = None):
        import httpx  # déjà une dépendance du projet
        from app.core.config import settings
        self.httpx = httpx
        self.base = str(settings.ollama_base_url).rstrip("/")
        self.model = getattr(settings, "chat_model", None) or settings.ollama_model
        self.embed_model = getattr(settings, "quiz_distractors_embed_model", None) or "paraphrase-multilingual"
        self.cache_path = cache_path
        self.cache: dict[str, str] = {}
        if cache_path and cache_path.exists():
            for line in cache_path.read_text(encoding="utf-8").splitlines():
                try:
                    d = json.loads(line)
                    self.cache[d["k"]] = d["r"]
                except (ValueError, KeyError):
                    continue

    def check(self) -> None:
        r = self.httpx.get(f"{self.base}/api/tags", timeout=10)
        names = {m.get("name") for m in r.json().get("models", [])}
        missing = [m for m in (self.model, self.embed_model)
                   if m not in names and f"{m}:latest" not in names]
        if missing:
            raise RuntimeError(f"modèle(s) absent(s) d'Ollama : {missing} (présents : {sorted(names)})")

    def ask(self, prompt: str) -> str:
        key = hashlib.sha1(f"{self.model}\n{SYSTEM}\n{prompt}".encode("utf-8")).hexdigest()
        if key in self.cache:
            return self.cache[key]
        r = self.httpx.post(f"{self.base}/api/generate", timeout=120, json={
            "model": self.model, "system": SYSTEM, "prompt": prompt, "stream": False,
            "options": {"temperature": 0, "seed": 0, "num_predict": 4, "num_ctx": 2048}})
        r.raise_for_status()
        out = (r.json().get("response") or "").strip()
        self.cache[key] = out
        if self.cache_path:
            with self.cache_path.open("a", encoding="utf-8") as f:
                f.write(json.dumps({"k": key, "r": out}, ensure_ascii=False) + "\n")
        return out

    def embed(self, texts: list[str]) -> list[list[float]]:
        r = self.httpx.post(f"{self.base}/api/embed", timeout=120,
                            json={"model": self.embed_model, "input": texts})
        r.raise_for_status()
        return r.json()["embeddings"]


# ── construction des invites ────────────────────────────────────────────────
def rotations(n: int, k: int) -> list[list[int]]:
    """k ordres des options (rotations) : avec k = n, la bonne réponse occupe chaque position une fois."""
    return [[(j + s) % n for j in range(n)] for s in range(min(k, n))]


def prompt_for(q: dict, order: list[int], condition: str) -> str:
    opts = "\n".join(f"{LETTERS[i]}. {q['options'][j]}" for i, j in enumerate(order))
    if condition == "options_seules":
        return ("L'énoncé de cette question de QCM est caché. Voici seulement ses options. "
                f"Laquelle est le plus probablement la bonne réponse ?\n{opts}\nLettre :")
    head = ""
    if condition == "avec_source":
        head = f"Extrait du cours : « {q.get('source_text') or ''} »\nRéponds d'après cet extrait.\n\n"
    return f"{head}Question : {q['question']}\n{opts}\nLettre :"


def parse_letter(text: str, n: int) -> int | None:
    text = (text or "").strip()
    m = (re.match(r"^\W*([A-H])(?![a-zà-ÿ])", text)
         or re.search(r"\b(?:réponse|answer|option)(?:\s+(?:est|is))?\s*:?\s*\(?([A-H])\b", text, re.I)
         or re.search(r"\(([A-H])\)|\b([A-H])[.)]", text))
    if not m:
        return None
    letter = next(g for g in m.groups() if g)
    i = LETTERS.index(letter.upper())
    return i if i < n else None


# ── mesures ─────────────────────────────────────────────────────────────────
def simulate(q: dict, client, k: int) -> dict:
    n = len(q["options"])
    res = {}
    for cond in CONDITIONS:
        if cond == "options_seules" and q.get("template") in ("true_false", "order_steps"):
            continue          # « Vrai / Faux » ou des permutations : sans énoncé, cela n'a pas de sens
        picks = []
        for order in rotations(n, k):
            i = parse_letter(client.ask(prompt_for(q, order, cond)), n)
            picks.append(None if i is None else order[i])        # index de l'option d'origine
        valid = [p for p in picks if p is not None]
        res[cond] = {"choix": picks, "reponses_valides": len(valid),
                     "taux_bonne": round(sum(p == q["answer_index"] for p in valid) / len(valid), 3) if valid else None,
                     "hasard": round(1 / n, 3)}
    return res


def cosine(a, b) -> float:
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(x * x for x in b))
    return sum(x * y for x, y in zip(a, b)) / (na * nb) if na and nb else 0.0


def similarity(q: dict, client) -> dict | None:
    if q.get("template") in ("true_false", "order_steps"):
        return None
    vecs = client.embed([q["options"][q["answer_index"]]] + [o for i, o in enumerate(q["options"]) if i != q["answer_index"]])
    a = vecs[0]
    return {"cos_reponse": [round(cosine(a, v), 3) for v in vecs[1:]]}


def signals(sim: dict) -> dict:
    g = lambda c: (sim.get(c) or {}).get("taux_bonne")  # noqa: E731
    return {"options_trahissent": g("options_seules") is not None and g("options_seules") >= GUESS,
            "se_devine": g("sans_cours") is not None and g("sans_cours") >= GUESS,
            "suspecte": g("avec_source") is not None and g("avec_source") <= SUSPECT}


# ── calibration ─────────────────────────────────────────────────────────────
def kappa(pairs: list[tuple[bool, bool]]) -> float | None:
    n = len(pairs)
    if not n:
        return None
    po = sum(a == b for a, b in pairs) / n
    pa, pb = sum(a for a, _ in pairs) / n, sum(b for _, b in pairs) / n
    pe = pa * pb + (1 - pa) * (1 - pb)
    return round((po - pe) / (1 - pe), 3) if pe < 1 else None


def auc(pos: list[float], neg: list[float]) -> float | None:
    """Probabilité qu'un élément « pos » ait un score plus grand qu'un « neg » (Mann-Whitney)."""
    if not pos or not neg:
        return None
    s = sum((p > q) + 0.5 * (p == q) for p in pos for q in neg)
    return round(s / (len(pos) * len(neg)), 3)


def read_labels(path: Path, human: bool) -> dict[str, dict]:
    if not path.exists():
        return {}
    out = {}
    with path.open(encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            qid = r.get("id") or r.get("question_id")
            if human:
                if not r.get("verdict"):
                    continue
                out[qid] = {"evidente": "O" in (r.get("flags") or ""),
                            "probleme": r.get("correct") in ("non", "ambiguë") or r.get("clarte") == "0"
                            or r.get("fidelite") == "0" or "A" in (r.get("flags") or ""),
                            "codes": r.get("distracteurs_codes") or ""}
            else:
                out[qid] = {"evidente": "O" in (r.get("drapeaux") or ""),
                            "probleme": r.get("fidelite") == "0" or r.get("clarte") == "0"
                            or "A" in (r.get("drapeaux") or ""),
                            "codes": r.get("distracteurs_codes") or ""}
    return out


def calibrate(items: list[dict], labels: dict[str, dict]) -> dict:
    rows = [(it, labels[it["question_id"]]) for it in items if it["question_id"] in labels]
    if not rows:
        return {}
    out = {"questions_communes": len(rows)}
    for sig, lab in (("se_devine", "evidente"), ("options_trahissent", "evidente"), ("suspecte", "probleme")):
        pairs = [(it["signaux"][sig], lb[lab]) for it, lb in rows]
        tp = sum(a and b for a, b in pairs)
        out[f"{sig}_vs_{lab}"] = {"signal": sum(a for a, _ in pairs), "etiquette": sum(b for _, b in pairs),
                                  "les_deux": tp, "accord": round(sum(a == b for a, b in pairs) / len(pairs), 3),
                                  "kappa": kappa(pairs)}
    by_code: dict[str, list[float]] = {}
    for it, lb in rows:
        cos = (it.get("similarite") or {}).get("cos_reponse") or []
        for c, v in zip(lb["codes"], cos):
            if c in "ongvpb":
                by_code.setdefault(c, []).append(v)
    if by_code:
        out["cosinus_moyen_par_code"] = {c: {"n": len(v), "moyenne": round(sum(v) / len(v), 3)}
                                         for c, v in sorted(by_code.items())}
        good = by_code.get("o", [])
        weak = by_code.get("n", []) + by_code.get("b", [])
        close = by_code.get("v", []) + by_code.get("p", [])
        out["auc_correct_vs_non_credible"] = auc(good, weak)
        out["auc_trop_proche_vs_correct"] = auc(close, good)
    return out


# ── programme ───────────────────────────────────────────────────────────────
def load_questions(tag: str, use_valid: bool) -> list[dict]:
    data = json.loads((EVAL / f"audit_{tag}.json").read_text(encoding="utf-8"))
    key = "valid_items" if use_valid else "chosen"
    return [dict(q, course=c["name"]) for c in data["courses"] for q in c.get(key, [])]


def evaluate(questions: list[dict], client, k: int, embed: bool = True, log=print) -> list[dict]:
    items, t0 = [], time.perf_counter()
    for n, q in enumerate(questions, 1):
        sim = simulate(q, client, k)
        item = {"question_id": q["question_id"], "course": q["course"], "page": q.get("page"),
                "template": q["template"], "difficulty": q.get("difficulty"), "question": q["question"],
                "options": q["options"], "answer_index": q["answer_index"], "simulation": sim}
        if embed:
            try:
                item["similarite"] = similarity(q, client)
            except Exception as e:  # noqa: BLE001 — sans embeddings, la méthode 1 reste valable
                item["similarite"] = None
                item["erreur_embeddings"] = str(e)[:120]
        item["signaux"] = signals(sim)
        items.append(item)
        if n % 10 == 0 or n == len(questions):
            log(f"  {n}/{len(questions)} questions ({time.perf_counter() - t0:.0f} s)")
    return items


def summarize(items: list[dict], meta: dict) -> dict:
    def rate(cond):
        xs = [it["simulation"][cond]["taux_bonne"] for it in items
              if cond in it["simulation"] and it["simulation"][cond]["taux_bonne"] is not None]
        ch = [it["simulation"][cond]["hasard"] for it in items if cond in it["simulation"]]
        return {"n": len(xs), "taux_bonne_moyen": round(sum(xs) / len(xs), 3) if xs else None,
                "hasard_moyen": round(sum(ch) / len(ch), 3) if ch else None}
    invalid = sum(p is None for it in items for c in it["simulation"].values() for p in c["choix"])
    total = sum(len(c["choix"]) for it in items for c in it["simulation"].values())
    by_tpl: dict[str, Counter] = {}
    for it in items:
        c = by_tpl.setdefault(it["template"], Counter())
        c["n"] += 1
        for k, v in it["signaux"].items():
            c[k] += v
    cos = [v for it in items for v in ((it.get("similarite") or {}).get("cos_reponse") or [])]
    cos.sort()
    pct = (lambda p: cos[min(len(cos) - 1, int(p * len(cos)))]) if cos else (lambda p: None)  # noqa: E731
    return {**meta, "questions": len(items),
            "reponses_illisibles": f"{invalid}/{total}",
            "par_condition": {c: rate(c) for c in CONDITIONS},
            "signaux": {k: sum(it["signaux"][k] for it in items) for k in ("options_trahissent", "se_devine", "suspecte")},
            "signaux_par_gabarit": {t: dict(c) for t, c in sorted(by_tpl.items(), key=lambda kv: -kv[1]["n"])},
            "cosinus_distracteurs": {"n": len(cos), "p10": pct(0.1), "mediane": pct(0.5), "p90": pct(0.9)},
            "calibration_humain": calibrate(items, read_labels(EVAL / "eval_r3_humain.csv", human=True)),
            "calibration_IA": calibrate(items, read_labels(EVAL / "eval_r3_preannotation_IA.csv", human=False))}


def report_md(summary: dict, items: list[dict]) -> str:
    s = summary
    L = [f"# Évaluation automatique — {s['tag']}", "",
         f"Modèle simulé : `{s['modele']}` · embeddings : `{s['embeddings']}` · {s['rotations']} ordre(s) des options "
         f"par question · {s['questions']} questions · {s['secondes']} s · réponses illisibles : {s['reponses_illisibles']}.",
         "", "**Ces résultats sont des signaux d'un petit modèle, pas une vérité.** Ils ne valent que dans la mesure "
         "où ils s'accordent avec l'évaluation humaine (section Calibration).", "",
         "## Taux de bonnes réponses du modèle", "", "| Condition | questions | bonnes réponses | hasard |", "|---|---|---|---|"]
    for c, v in s["par_condition"].items():
        L.append(f"| {c} | {v['n']} | {v['taux_bonne_moyen']} | {v['hasard_moyen']} |")
    L += ["", "## Signaux", "",
          f"* options qui trahissent la réponse (trouvée sans l'énoncé dans ≥ {GUESS:.0%} des ordres) : **{s['signaux']['options_trahissent']}**",
          f"* question qui se devine sans le cours (≥ {GUESS:.0%}) : **{s['signaux']['se_devine']}**",
          f"* question suspecte (≤ {SUSPECT:.0%} de bonnes réponses AVEC la phrase du cours) : **{s['signaux']['suspecte']}**",
          "", "| Gabarit | n | options trahissent | se devine | suspecte |", "|---|---|---|---|---|"]
    for t, c in s["signaux_par_gabarit"].items():
        L.append(f"| {t} | {c['n']} | {c.get('options_trahissent', 0)} | {c.get('se_devine', 0)} | {c.get('suspecte', 0)} |")
    cd = s["cosinus_distracteurs"]
    L += ["", "## Similarité mauvaise réponse / bonne réponse", "",
          f"{cd['n']} mauvaises réponses · 10 % sous {cd['p10']} · médiane {cd['mediane']} · 10 % au-dessus de {cd['p90']}.",
          "Aucun seuil n'est fixé tant que la calibration humaine n'a pas montré que ce cosinus sépare les bons et les mauvais distracteurs.",
          "", "## Calibration"]
    for name, cal in (("humain (référence)", s["calibration_humain"]), ("pré-annotation IA (pas une vérité)", s["calibration_IA"])):
        L += ["", f"### Contre l'évaluation {name}", ""]
        if not cal:
            L.append("Pas d'étiquettes disponibles pour ces questions.")
            continue
        L.append(f"{cal['questions_communes']} questions communes.")
        L += ["", "| Signal automatique | étiquette | signal | étiquette | les deux | accord | κ |", "|---|---|---|---|---|---|---|"]
        for k, v in cal.items():
            if isinstance(v, dict) and "kappa" in v:
                sig, lab = k.split("_vs_")
                L.append(f"| {sig} | {lab} | {v['signal']} | {v['etiquette']} | {v['les_deux']} | {v['accord']} | {v['kappa']} |")
        if "cosinus_moyen_par_code" in cal:
            L += ["", "Cosinus moyen par code de mauvaise réponse : " + ", ".join(
                f"{c} {v['moyenne']} (n={v['n']})" for c, v in cal["cosinus_moyen_par_code"].items()),
                f"AUC « correcte » contre « non crédible / bruit » : {cal.get('auc_correct_vs_non_credible')} "
                f"(0,5 = le cosinus ne les distingue pas) · AUC « trop proche / pourrait être juste » contre « correcte » : "
                f"{cal.get('auc_trop_proche_vs_correct')}"]
    L += ["", "## Questions signalées", "", "| cours | p. | gabarit | signaux | question |", "|---|---|---|---|---|"]
    for it in items:
        sg = [k for k, v in it["signaux"].items() if v]
        if sg:
            L.append(f"| {it['course'][:30]} | {it['page']} | {it['template']} | {', '.join(sg)} | "
                     f"{it['question'][:110].replace('|', '/').replace(chr(10), ' ')} |")
    return "\n".join(L) + "\n"


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--tag", default="apres_C_pc2", help="audit_<tag>.json à évaluer")
    ap.add_argument("--rotations", type=int, default=4, help="ordres des options par question (4 = chaque position)")
    ap.add_argument("--valid", action="store_true", help="toutes les questions validées, pas seulement les choisies")
    ap.add_argument("--limit", type=int, default=0, help="n'évaluer que les N premières questions (essai)")
    ap.add_argument("--no-embed", action="store_true", help="sans la méthode 2 (similarité)")
    a = ap.parse_args(argv)
    client = Ollama(EVAL / "eval_auto_cache.jsonl")
    client.check()
    qs = load_questions(a.tag, a.valid)
    if a.limit:
        qs = qs[: a.limit]
    print(f"{len(qs)} questions · modèle {client.model} · embeddings {client.embed_model} · {a.rotations} ordre(s)")
    t = time.perf_counter()
    items = evaluate(qs, client, a.rotations, embed=not a.no_embed)
    meta = {"tag": a.tag + ("_valid" if a.valid else ""), "modele": client.model,
            "embeddings": None if a.no_embed else client.embed_model, "rotations": a.rotations,
            "secondes": round(time.perf_counter() - t, 1)}
    summary = summarize(items, meta)
    name = f"eval_auto_{meta['tag']}"
    (EVAL / f"{name}.json").write_text(json.dumps({"resume": summary, "questions": items}, ensure_ascii=False, indent=1),
                                       encoding="utf-8")
    (EVAL / f"{name}.md").write_text(report_md(summary, items), encoding="utf-8")
    print(json.dumps({k: summary[k] for k in ("par_condition", "signaux", "reponses_illisibles")}, ensure_ascii=False, indent=1))
    print("Rapport :", EVAL / f"{name}.md")


if __name__ == "__main__":
    main()
