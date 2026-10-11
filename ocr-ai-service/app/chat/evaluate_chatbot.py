# -*- coding: utf-8 -*-
"""Évaluation du chatbot du cours (`app/chat/course_chatbot.py`).

Deux jeux de questions, sur les 14 cours analysés :

  1. MANUEL (`data/chat_eval/questions_manual.csv`) : questions écrites à la main, formulées
     comme un étudiant (« Quels sont les inconvénients de Docker ? », « Qui a créé Docker ? »),
     avec la ou les pages où se trouve la réponse ; plus des questions HORS COURS
     (« Qu'est-ce que Kubernetes ? » dans le cours Docker, « Qui a créé Hadoop ? » alors que le
     cours ne le dit pas) auxquelles le chatbot doit répondre « Je ne trouve pas… ».
     Colonne `origine` : « mise_au_point » = les 85 questions écrites PENDANT le développement
     (leurs erreurs ont servi à corriger le chatbot : mesure optimiste) ; ajouter ses propres
     questions avec l'origine « nouveau » (jamais vues pendant le développement) : ce sont elles
     qui mesurent la qualité attendue. Le rapport donne les deux séparément.
  2. AUTOMATIQUE (« silver », plus grand, sans humain) :
     - dans le cours : pour chaque phrase-définition du cours (« Dockerfile : fichier texte… »),
       la question « Qu'est-ce que Dockerfile ? » ; bonne page = page de cette phrase ;
     - hors cours (facile) : « Qu'est-ce que <terme défini dans un AUTRE cours> ? » ;
     - hors cours (difficile) : « Quel est le lien entre <terme de CE cours> et <terme d'un autre
       cours> ? » — la moitié des mots est dans le cours, mais pas la réponse.
     Limite : les questions « dans le cours » sont fabriquées avec le même motif de définition
     que celui utilisé pour répondre ; ce jeu mesure surtout la RECHERCHE et sert à régler les
     seuils. Les résultats qui comptent sont ceux du jeu manuel.

Mesures :
  - dans le cours : taux de réponse (pas de refus), bonne page en 1re source (hit@1), dans les
    3 premières (hit@3), page citée dans la réponse correcte ;
  - hors cours : taux de refus correct ;
  - exactitude équilibrée = (taux de réponse dans le cours + taux de refus hors cours) / 2 ;
  - avec --llm (Ollama allumé) : part des réponses rédigées acceptées par la vérification,
    rejetées (non fondées -> repli extractif), temps de réponse ; toutes les réponses sont
    écrites dans le rapport pour être relues.

Les seuils « hors cours » (couverture, score) sont choisis sur le jeu AUTOMATIQUE (balayage),
puis appliqués tels quels au jeu manuel : le jeu manuel n'a pas servi à les régler.

    python -m app.chat.evaluate_chatbot            # extractif seul, ~10 s
    python -m app.chat.evaluate_chatbot --llm      # + réponses rédigées par Ollama (plusieurs minutes)
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import random
import re
import time
from collections import defaultdict
from pathlib import Path

from app.chat import course_chatbot as cb

OUT = Path("data/chat_eval")
RESULTS = Path("storage/results")
SEED = 7
MAX_DEF_PER_COURSE = 15
MAX_NEG_PER_COURSE = 6


def _analyses() -> dict[str, Path]:
    from app.quiz.evaluate_quiz import _latest_analyses
    return _latest_analyses()


def _wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if not n:
        return 0.0, 0.0
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def _pct(k: int, n: int) -> str:
    lo, hi = _wilson(k, n)
    return f"{100 * k / n:.0f} % [{100 * lo:.0f}–{100 * hi:.0f}] ({k}/{n})" if n else "–"


# ── jeu automatique ─────────────────────────────────────────────────────────
def _definition_terms(idx: cb.CourseIndex) -> list[tuple[str, str, int | None]]:
    """(terme, phrase, page) pour les phrases « terme : définition » / « terme est … » du cours."""
    out, seen = [], set()
    for p in idx.passages:
        for s, pg in p.sentences:
            m = cb._DEF_SENT.match(s)
            if not m or "http" in s:
                continue
            head = m.group("head").strip(" -–•→○▪*").strip()
            body = s[m.end():]
            words = head.split()
            if not (1 <= len(words) <= 4) or len(body.split()) < 4 or re.match(r"^[\d(\[]", head):
                continue
            if head.lower() in {"exemple", "example", "principe", "principle", "remarque", "note", "objectif",
                                "source", "task", "tâche", "input", "output", "ex", "definition", "définition"}:
                continue
            terms = cb._terms(head, idx.language)
            if not terms or head.lower() in seen:
                continue
            seen.add(head.lower())
            out.append((head, s, pg))
    return out


def _ask_form(term: str, lang: str) -> str:
    return f"Qu'est-ce que {term} ?" if lang == "fr" else f"What is {term}?"


def _rare_words(idx: cb.CourseIndex, text: str, k: int = 2) -> list[str]:
    """Les k mots les plus rares (IDF) d'une phrase, sous leur forme écrite dans le cours."""
    seen, out = set(), []
    for w in re.findall(r"[A-Za-zÀ-ÿ][A-Za-zÀ-ÿ-]{4,}", text):
        t = cb._terms(w, idx.language)
        if len(t) != 1 or t[0] in seen or not w.isalpha():
            continue
        seen.add(t[0])
        out.append((idx.idf.get(t[0], 0.0), w))
    return [w for _, w in sorted(out, reverse=True)[:k]]


def _link_form(a: str, b: str, lang: str) -> str:
    return f"Quel est le lien entre {a} et {b} ?" if lang == "fr" else f"What is the link between {a} and {b}?"


def silver_questions(analyses: dict[str, Path]) -> list[dict]:
    """Quatre familles, construites de façon SYMÉTRIQUE (mêmes formulations dans et hors cours) :
      auto_definition   « Qu'est-ce que <terme défini dans CE cours> ? »          -> répondre
      auto_lien         « Quel est le lien entre <mot rare> et <mot rare> ? », deux mots d'une
                        même phrase de CE cours                                  -> répondre
      auto_neg_facile   « Qu'est-ce que <terme défini dans un AUTRE cours> ? »    -> refuser
      auto_neg_difficile« Quel est le lien entre <mot rare de CE cours> et <mot rare d'un AUTRE
                        cours, absent de celui-ci> ? »                           -> refuser"""
    rng = random.Random(SEED)
    idxs = {name: cb.load_index(p.stem, RESULTS) for name, p in analyses.items()}
    defs = {name: _definition_terms(idx) for name, idx in idxs.items()}
    words = {}
    for name, idx in idxs.items():
        sents = [(s, pg) for p in idx.passages if not cb._META_SECTION.search(p.section or "")
                 for s, pg in p.sentences if len(s.split()) >= 8 and "http" not in s]
        rng.shuffle(sents)
        words[name] = [(_rare_words(idx, s), s, pg) for s, pg in sents]
    qs: list[dict] = []
    for name, idx in idxs.items():
        mine = defs[name][:]
        rng.shuffle(mine)
        for term, s, pg in mine[:MAX_DEF_PER_COURSE]:
            pages = sorted({pg2 for t2, _, pg2 in defs[name] if t2.lower() == term.lower() and pg2 is not None})
            qs.append({"set": "auto_definition", "course": name, "question": _ask_form(term, idx.language),
                       "in_scope": 1, "pages": pages or ([pg] if pg else ["*"]), "gold_sentence": s})
        pos = [(w, s, pg) for w, s, pg in words[name] if len(w) == 2][:MAX_NEG_PER_COURSE]
        for (a, b), s, pg in pos:
            qs.append({"set": "auto_lien", "course": name, "question": _link_form(a, b, idx.language),
                       "in_scope": 1, "pages": [pg] if pg else ["*"], "gold_sentence": s})

        def absent(text: str) -> bool:
            q = idx.query_terms(text)
            return bool(q) and not (set(q) & idx.vocab)
        other_defs = [t for n2, d in defs.items() if n2 != name for t, _, _ in d if absent(t)]
        other_words = [w for n2, ws in words.items() if n2 != name for wl, _, _ in ws for w in wl[:1] if absent(w)]
        rng.shuffle(other_defs)
        rng.shuffle(other_words)
        for t in other_defs[:MAX_NEG_PER_COURSE]:
            qs.append({"set": "auto_neg_facile", "course": name, "question": _ask_form(t, idx.language),
                       "in_scope": 0, "pages": []})
        for ((a, _), _, _), other in zip(pos, other_words):
            qs.append({"set": "auto_neg_difficile", "course": name, "question": _link_form(a, other, idx.language),
                       "in_scope": 0, "pages": []})
    return qs


def manual_questions() -> list[dict]:
    path = OUT / "questions_manual.csv"
    rows = []
    with path.open(encoding="utf-8") as f:
        for r in csv.DictReader(f, delimiter=";"):
            pages = [x.strip() for x in (r.get("pages") or "").split(",") if x.strip()]
            rows.append({"set": (r.get("origine") or "nouveau").strip(), "course": r["course"], "question": r["question"],
                         "in_scope": int(r["in_scope"]), "pages": [int(x) if x.isdigit() else x for x in pages]})
    return rows


# ── exécution ───────────────────────────────────────────────────────────────
_BOT = None


def _bot():
    global _BOT
    if _BOT is None:
        _BOT = cb.CourseChatbot(results_dir=RESULTS, use_llm=False)
    return _BOT


def run_retrieval(qs: list[dict], analyses: dict[str, Path]) -> None:
    """Recherche (celle du chatbot : RAG LlamaIndex s'il est actif, sinon lexicale) + réponse
    extractive, SANS seuil lexical (appliqué après, pour le balayage)."""
    bot = _bot()
    for q in qs:
        if q["course"] not in analyses:
            q["skip"] = True
            continue
        cid = analyses[q["course"]].stem
        idx = cb.load_index(cid, RESULTS)
        lang = cb.question_language(q["question"], idx.language)
        hits, info = bot.retrieve(idx, q["question"], bot.top_k)
        q["coverage"], q["top_score"] = info["coverage"], info["top_score"]
        gate = bot.rag.cfg.get("dense_gate") if bot.rag is not None else None
        q["dense_ok"] = gate is not None and info.get("dense_top", 0.0) >= float(gate)
        q["retrieval"] = info.get("retrieval", "")
        ext, used = (bot._extractive(idx, q["question"], hits, lang, semantic=bot._semantic_ok(info))
                     if hits else (None, []))
        # sources dans l'ordre affiché à l'étudiant : passages de la réponse d'abord
        q["source_pages"] = [p.page for p, _ in cb._merge_sources(used, hits, bot.top_k)]
        q["extractive"] = ext or cb.NOT_FOUND[lang]
        q["has_answer"] = ext is not None
        q["answer_pages"] = [int(x) for x in re.findall(r"\(p\. (\d+)", q["extractive"])]


def _answered(q: dict, cov: float, score: float) -> bool:
    lexical = q["coverage"] >= cov and q["top_score"] >= score
    return bool(q.get("has_answer")) and (lexical or bool(q.get("dense_ok")))


def _page_ok(pages: list, gold: list) -> bool:
    return "*" in gold or any(p in gold for p in pages if p is not None)


def metrics(qs: list[dict], cov: float, score: float) -> dict:
    ins = [q for q in qs if q["in_scope"] and not q.get("skip")]
    outs = [q for q in qs if not q["in_scope"] and not q.get("skip")]
    ans = [q for q in ins if _answered(q, cov, score)]
    m = {"n_in": len(ins), "n_out": len(outs),
         "answered": sum(1 for _ in ans),
         "hit1": sum(_page_ok(q["source_pages"][:1], q["pages"]) for q in ins),
         "hit3": sum(_page_ok(q["source_pages"][:3], q["pages"]) for q in ins),
         "answer_page": sum(_page_ok(q["answer_pages"], q["pages"]) or ("*" in q["pages"]) for q in ans),
         "refused": sum(not _answered(q, cov, score) for q in outs)}
    ra = m["answered"] / m["n_in"] if m["n_in"] else 0
    rr = m["refused"] / m["n_out"] if m["n_out"] else 0
    m["balanced"] = (ra + rr) / 2
    return m


def sweep(qs: list[dict]) -> tuple[float, float, list[tuple[float, float, float]]]:
    grid = []
    for cov in (0.3, 0.4, 0.5, 0.6, 0.7, 0.8):
        for score in (0.0, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7):
            grid.append((metrics(qs, cov, score)["balanced"], cov, score))
    # règle de départage (comme pour le modèle d'importance) : parmi les réglages à moins de 0,01 du
    # meilleur, le plus PRUDENT (couverture puis score les plus hauts) — pour un chatbot limité au
    # cours, dire « je ne trouve pas » vaut mieux que répondre à côté
    top_b = max(g[0] for g in grid)
    best = max((g for g in grid if g[0] >= top_b - 0.01), key=lambda g: (g[1], g[2]))
    return best[1], best[2], sorted(grid, reverse=True)[:8]


def run_llm(qs: list[dict], analyses: dict[str, Path]) -> None:
    bot = cb.CourseChatbot(results_dir=RESULTS, use_llm=True)
    for i, q in enumerate(qs, 1):
        if q.get("skip"):
            continue
        a = bot.ask(analyses[q["course"]].stem, q["question"])
        q["llm"] = {"mode": a.mode, "answer": a.answer, "seconds": a.seconds,
                    "status": a.detail.get("llm_status", "-" if a.mode == "not_found" else "?"),
                    "support": a.detail.get("grounding_support"), "rejected": a.detail.get("llm_rejected_answer")}
        print(f"  [{i}/{len(qs)}] {a.mode:10s} {q['llm']['status']:11s} {a.seconds:5.1f} s  {q['question'][:60]}")


def _block(title: str, m: dict) -> list[str]:
    return [f"**{title}** — {m['n_in']} questions dans le cours, {m['n_out']} hors cours", "",
            "| Mesure | Valeur [IC 95 %] |", "|---|---|",
            f"| Dans le cours : a répondu | {_pct(m['answered'], m['n_in'])} |",
            f"| Dans le cours : bonne page en 1re source (hit@1) | {_pct(m['hit1'], m['n_in'])} |",
            f"| Dans le cours : bonne page dans les 3 premières (hit@3) | {_pct(m['hit3'], m['n_in'])} |",
            f"| Réponses données : page citée correcte | {_pct(m['answer_page'], m['answered'])} |",
            f"| Hors cours : refus correct | {_pct(m['refused'], m['n_out'])} |",
            f"| Exactitude équilibrée | {m['balanced']:.3f} |", ""]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--llm", action="store_true", help="interroger aussi Ollama (jeu manuel)")
    ap.add_argument("--sans-rag", action="store_true", help="recherche lexicale seule (comparaison)")
    args = ap.parse_args()
    if args.sans_rag:
        _bot().rag = None
    OUT.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    analyses = _analyses()
    silver = silver_questions(analyses)
    manual = manual_questions()
    run_retrieval(silver, analyses)
    run_retrieval(manual, analyses)
    cov, score, top = sweep(silver)
    print(f"[chat-eval] {len(analyses)} cours · {len(silver)} questions automatiques · {len(manual)} manuelles "
          f"({time.time() - t0:.1f} s)")
    print(f"[chat-eval] seuils choisis sur le jeu automatique : couverture ≥ {cov}, score ≥ {score} "
          f"(actuels dans course_chatbot.py : {cb._MIN_COVERAGE}, {cb._MIN_SCORE})")
    L = ["# Évaluation du chatbot du cours", "",
         f"{len(analyses)} cours. Recherche : {_bot().rag.describe() if _bot().rag else 'lexicale (BM25 + n-grammes)'}. "
         f"Réponse **extractive** (phrases exactes du cours), seuils hors cours actuels : "
         f"couverture ≥ {cb._MIN_COVERAGE}, score ≥ {cb._MIN_SCORE}.", ""]
    groups = [(f"Jeu MANUEL « {o} »" + (" (écrit pendant la mise au point : optimiste)" if o == "mise_au_point"
                                         else " (questions jamais vues pendant le développement)"),
               [q for q in manual if q["set"] == o]) for o in sorted({q["set"] for q in manual})]
    for name, qs in groups + [("Jeu AUTOMATIQUE (définitions du cours / termes d'autres cours)", silver)]:
        m = metrics(qs, cb._MIN_COVERAGE, cb._MIN_SCORE)
        L += _block(name, m)
        print(f"  {name[:40]:40s} répond {m['answered']}/{m['n_in']} · hit@1 {m['hit1']}/{m['n_in']} · "
              f"hit@3 {m['hit3']}/{m['n_in']} · refus hors cours {m['refused']}/{m['n_out']} · "
              f"équilibrée {m['balanced']:.3f}")
    by = defaultdict(list)
    for q in silver:
        by[q["set"]].append(q)
    L += ["Détail du jeu automatique : " + " · ".join(
        f"{k} : {len(v)}" for k, v in sorted(by.items())) + ".", "",
        "## Réglage des seuils « hors cours » (balayage sur le jeu automatique)", "",
        "Règle : parmi les réglages à moins de 0,01 du meilleur, le plus prudent (couverture puis score "
        "les plus hauts).", "", "| Couverture min. | Score min. | Exactitude équilibrée |", "|---|---|---|"]
    L += [f"| {c} | {s} | {b:.3f} |" for b, c, s in top]
    L += ["", f"Meilleur réglage : couverture ≥ {cov}, score ≥ {score}. Sur le jeu manuel, ce réglage donne "
          f"une exactitude équilibrée de {metrics(manual, cov, score)['balanced']:.3f}.", ""]

    L += ["## Questions du jeu manuel (réponse extractive)", "",
          "| Cours | Question | Attendu | Réponse | Pages sources |", "|---|---|---|---|---|"]
    for q in manual:
        if q.get("skip"):
            continue
        ok = _answered(q, cb._MIN_COVERAGE, cb._MIN_SCORE)
        ans = (q["extractive"] if ok else cb.NOT_FOUND["fr" if q["question"][:1] in "QCDEÀP" else "en"])
        L.append(f"| {q['course'][:28]} | {q['question']} | {'p. ' + ','.join(map(str, q['pages'])) if q['in_scope'] else 'refus'} "
                 f"| {ans[:220].replace('|', '/')} | {q['source_pages'][:3] if ok else ''} |")

    if args.llm:
        print("[chat-eval] réponses rédigées par Ollama sur le jeu manuel…")
        run_llm(manual, analyses)
        done = [q for q in manual if "llm" in q]
        ins = [q for q in done if q["in_scope"]]
        outs = [q for q in done if not q["in_scope"]]
        st = defaultdict(int)
        for q in ins:
            st[q["llm"]["status"]] += 1
        secs = sorted(q["llm"]["seconds"] for q in done if q["llm"]["mode"] != "not_found")
        L += ["", "## Mode hybride (Ollama) sur le jeu manuel", "",
              f"Modèle : `{cb.CourseChatbot(results_dir=RESULTS).model}`.", "",
              "| Mesure | Valeur |", "|---|---|",
              f"| Dans le cours : réponse rédigée ACCEPTÉE par la vérification | {_pct(st['ok'], len(ins))} |",
              f"| Dans le cours : réponse rédigée REJETÉE (non fondée) -> phrases du cours | {_pct(st['ungrounded'], len(ins))} |",
              f"| Dans le cours : le modèle a dit « je ne trouve pas » | {_pct(st['refused'], len(ins))} |",
              f"| Ollama indisponible / délai dépassé | {_pct(st['unavailable'] + st['empty'], len(ins))} |",
              f"| Hors cours : refus correct | {_pct(sum(q['llm']['mode'] == 'not_found' for q in outs), len(outs))} |",
              f"| Temps de réponse médian / max | "
              f"{(secs[len(secs) // 2] if secs else 0):.1f} s / {(secs[-1] if secs else 0):.1f} s |", "",
              "| Question | Mode | Réponse | Réponse rejetée (si non fondée) |", "|---|---|---|---|"]
        for q in done:
            r = q["llm"]
            L.append(f"| {q['question']} | {r['mode']} ({r['status']}) | {r['answer'][:260].replace('|', '/')} "
                     f"| {(r['rejected'] or '')[:160].replace('|', '/')} |")
    out = OUT / "chat_eval_report.md"
    out.write_text("\n".join(L) + "\n", encoding="utf-8")
    (OUT / "chat_eval_results.json").write_text(json.dumps({"manual": manual, "silver": silver}, ensure_ascii=False,
                                                           indent=1, default=str), encoding="utf-8")
    print(f"[chat-eval] rapport -> {out}")


if __name__ == "__main__":
    main()
