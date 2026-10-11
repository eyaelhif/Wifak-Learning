# -*- coding: utf-8 -*-
"""Optimisation du RAG LlamaIndex du chatbot — même protocole pour toutes les configurations.

Ce qu'on règle, et comment :
  A. MODÈLE D'EMBEDDINGS (servis par Ollama, en local) : paraphrase-multilingual, bge-m3,
     nomic-embed-text, all-minilm — découpage « section », recherche dense et hybride ;
  B. DÉCOUPAGE (taille des chunks) × MÉTHODE DE RECHERCHE, avec le meilleur modèle :
       découpages : section (≈ 700 car.), mots_40, mots_80 (SentenceSplitter), phrase_fenetre
                    (SentenceWindowNodeParser : une phrase + 2 voisines), page ;
       méthodes   : lexicale (BM25 + n-grammes), dense (cosinus des embeddings), hybride RRF
                    (QueryFusionRetriever « reciprocal_rerank »), hybride par scores
                    (« relative_score », poids α du dense = 0,3 / 0,5 / 0,7) ;
  C. NOMBRE DE PASSAGES donnés au modèle de langage (top_k) : le plus petit k qui retrouve
     ≥ 95 % de ce que retrouvent 8 passages (moins de texte = réponse plus rapide et plus ciblée) ;
  D. GARDE HORS COURS : garder la garde lexicale seule, ou accepter aussi une question dont le
     meilleur passage est très proche par le SENS (cosinus ≥ τ) — utile pour les synonymes.

Mesures (sur les questions « dans le cours », par page attendue) : hit@1, hit@3, MRR (rang
moyen inverse de la première bonne page) et rappel@k. Trois jeux de questions :
  auto        questions générées (définitions du cours, liens entre deux mots d'une phrase) ;
  manuel      questions d'étudiant écrites pendant la mise au point du chatbot ;
  paraphrase  questions avec d'AUTRES MOTS que le cours (« points faibles » pour
              « inconvénients », « défis » pour « Challenges ») : là où les embeddings doivent aider.
Score de sélection = moyenne des MRR des trois jeux (chaque jeu pèse autant). Départage : à
moins de 0,01 du meilleur, la configuration la plus simple / le modèle le plus léger.
Honnêteté : les jeux « auto » et « manuel » ont été construits avec la recherche lexicale sous
les yeux (biais en sa faveur) ; le jeu « paraphrase » a été écrit pour l'éviter.

    python -m app.chat.optimize_rag                 # tout (≈ 10 à 40 min selon la machine)
    python -m app.chat.optimize_rag --models paraphrase-multilingual all-minilm
Résultats : data/chat_eval/rag_optimisation.md (+ .png) ; réglage retenu : models/rag/rag_config.json
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np

from app.chat import course_chatbot as cb
from app.chat import vector_index as vi

OUT = Path("data/chat_eval")
RESULTS = Path("storage/results")
SETS = ("auto", "manuel", "paraphrase")              # jeux qui servent à CHOISIR
ALL_SETS = SETS + ("paraphrase_test",)                # + moitié des paraphrases jamais utilisée pour choisir
SIMPLICITY = {"section": 0, "page": 1, "mots_80": 2, "mots_40": 3, "phrase_fenetre": 4}
METHOD_SIMPLICITY = {"lexical": 0, "dense": 1, "hybride_rrf": 2, "hybride_score": 3, "hybride_adaptatif": 4}
MODEL_WEIGHT = {m: i for i, m in enumerate(vi.EMBED_MODELS)}            # du plus léger au plus lourd


def _settings():
    from app.core.config import settings
    return settings


def load_questions(analyses: dict) -> list[dict]:
    from app.chat.evaluate_chatbot import manual_questions, silver_questions
    qs = []
    for q in silver_questions(analyses):
        qs.append({**q, "jeu": "auto" if q["in_scope"] else "hors_cours"})
    n_par = 0
    for q in manual_questions():
        jeu = {"mise_au_point": "manuel"}.get(q["set"], q["set"])
        if jeu == "paraphrase":              # une paraphrase sur deux est mise de côté (test)
            jeu = "paraphrase" if n_par % 2 == 0 else "paraphrase_test"
            n_par += 1
        qs.append({**q, "jeu": jeu if q["in_scope"] else "hors_cours"})
    return [q for q in qs if q["course"] in analyses]


def _passage_pages(p) -> set:
    return {p.page} | {pg for _, pg in (p.lines or [])}


def _rank(hits: list, gold: list) -> int | None:
    for r, (p, _) in enumerate(hits, 1):
        if _passage_pages(p) & set(gold):
            return r
    return None


def evaluate(rag: vi.VectorRAG, qs: list[dict], analyses: dict, cfg: dict, kmax: int = 8) -> dict:
    """Mesures de recherche d'une configuration, par jeu de questions."""
    rag.disabled_until = 0.0
    per: dict[str, list] = {s: [] for s in ALL_SETS}
    t0 = time.time()
    for q in qs:
        if q["jeu"] not in per or "*" in q["pages"]:
            continue
        idx = cb.load_index(analyses[q["course"]].stem, RESULTS)
        hits, _ = rag.retrieve(idx, q["question"], kmax, cfg=cfg)
        per[q["jeu"]].append(_rank(hits, q["pages"]))
    out = {"seconds": round(time.time() - t0, 1)}
    for s, ranks in per.items():
        n = len(ranks)
        if not n:
            continue
        out[s] = {"n": n,
                  "hit1": sum(1 for r in ranks if r == 1) / n,
                  "hit3": sum(1 for r in ranks if r and r <= 3) / n,
                  "mrr": sum(1.0 / r for r in ranks if r) / n,
                  "recall": [sum(1 for r in ranks if r and r <= k) / n for k in range(1, kmax + 1)]}
    present = [s for s in SETS if s in out]
    out["score"] = float(np.mean([out[s]["mrr"] for s in present])) if present else 0.0
    return out


def _line(name: str, r: dict) -> str:
    cells = " · ".join(f"{s} {r[s]['mrr']:.3f}" for s in ALL_SETS if s in r)
    return f"  {name:58s} score {r['score']:.3f} | {cells} | {r['seconds']:.0f} s"


def build_all(rag: vi.VectorRAG, analyses: dict, model: str, chunking: str) -> dict:
    t0, chunks = time.time(), 0
    for p in analyses.values():
        idx = cb.load_index(p.stem, RESULTS)
        _, meta = vi.course_vector_index(idx, model, chunking, rag.base_url, rag.vector_dir)
        chunks += meta.get("n_chunks", 0)
    return {"chunks": chunks, "seconds": round(time.time() - t0, 1),
            "mo": round(vi.store_size(rag.vector_dir, model, chunking) / 1e6, 1)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", nargs="*", default=list(vi.EMBED_MODELS))
    args = ap.parse_args()
    if not vi.installed():
        raise SystemExit("llama-index-core n'est pas installé : lancer install_llamaindex.bat")
    st = _settings()
    OUT.mkdir(parents=True, exist_ok=True)
    from app.quiz.evaluate_quiz import _latest_analyses
    analyses = _latest_analyses()
    qs = load_questions(analyses)
    count = {j: sum(q["jeu"] == j for q in qs) for j in (*ALL_SETS, "hors_cours")}
    print(f"[rag-opt] {len(analyses)} cours · questions : {count}")
    if not count.get("paraphrase"):
        print("[rag-opt] attention : pas de questions « paraphrase » dans data/chat_eval/questions_manual.csv")
    avail = vi.ollama_models(st.ollama_base_url)
    models = [m for m in args.models if vi.has_model(m, avail)]
    missing = [m for m in args.models if m not in models]
    for m in missing:
        print(f"[rag-opt] modèle absent (ignoré) : {m}  -> pour l'inclure : ollama pull {m}")
    if not models:
        raise SystemExit("aucun modèle d'embeddings installé dans Ollama")
    rag = vi.VectorRAG(dict(vi.DEFAULT_CONFIG), st.ollama_base_url, st.vector_dir)
    L = ["# Optimisation du RAG LlamaIndex du chatbot", "",
         f"{len(analyses)} cours. Questions dans le cours : " + ", ".join(f"{s} {count.get(s, 0)}" for s in ALL_SETS)
         + f" ; hors cours : {count.get('hors_cours', 0)}. Mesure principale : MRR (1 = bonne page toujours "
         "en premier). Score de sélection = moyenne des MRR des jeux auto, manuel et paraphrase ; "
         "`paraphrase_test` (une paraphrase sur deux) n'est jamais utilisé pour choisir : c'est la "
         "mesure honnête sur des formulations nouvelles.", ""]

    # ── référence : recherche lexicale seule ────────────────────────────────
    print("[rag-opt] référence : recherche lexicale (BM25 + n-grammes de caractères)")
    base = evaluate(rag, qs, analyses, {"method": "lexical"})
    print(_line("lexicale (référence, sans embeddings)", base))

    # ── A. modèles d'embeddings ──────────────────────────────────────────────
    print("\n[rag-opt] A. modèles d'embeddings (découpage « section »)")
    L += ["## A. Modèle d'embeddings (découpage « section »)", "",
          "| Modèle | Taille | Langues | Texte max | Index (chunks / temps / disque) | Dense : score | Hybride RRF : score | "
          "paraphrase_test MRR (dense / hybride) |", "|---|---|---|---|---|---|---|---|"]
    resA = {}
    for m in models:
        try:
            b = build_all(rag, analyses, m, "section")
            rd = evaluate(rag, qs, analyses, {"embed_model": m, "chunking": "section", "method": "dense"})
            rh = evaluate(rag, qs, analyses, {"embed_model": m, "chunking": "section", "method": "hybride_rrf"})
        except Exception as e:  # noqa: BLE001  (mémoire insuffisante, modèle cassé…)
            print(f"  {m} : ÉCHEC ({type(e).__name__}: {str(e)[:150]}) -> ignoré")
            L.append(f"| {m} | | | | échec : {type(e).__name__} | | | |")
            continue
        resA[m] = (rd, rh, b)
        print(_line(f"{m} · dense", rd))
        print(_line(f"{m} · hybride RRF", rh))
        spec = vi.EMBED_MODELS.get(m, {})
        par = lambda r: f"{r['paraphrase_test']['mrr']:.3f}" if "paraphrase_test" in r else "–"  # noqa: E731
        L.append(f"| {m} | {spec.get('taille', '?')} | {spec.get('langues', '?')} | {spec.get('contexte', '?')} | {b['chunks']} / {b['seconds']} s / "
                 f"{b['mo']} Mo | {rd['score']:.3f} | {rh['score']:.3f} | {par(rd)} / {par(rh)} |")
    if not resA:
        raise SystemExit("aucun modèle n'a fonctionné")
    best_score = max(rh["score"] for _, rh, _ in resA.values())
    model = min((m for m, (_, rh, _) in resA.items() if rh["score"] >= best_score - 0.01),
                key=lambda m: MODEL_WEIGHT.get(m, 99))
    L += ["", f"Lexicale seule (référence) : score {base['score']:.3f}. **Modèle retenu : `{model}`** "
          "(meilleur score hybride ; à moins de 0,01, le plus léger).", ""]
    print(f"[rag-opt] -> modèle retenu : {model}")

    # ── B. découpage × méthode ───────────────────────────────────────────────
    print(f"\n[rag-opt] B. découpage × méthode (modèle {model})")
    L += [f"## B. Découpage (chunks) × méthode de recherche — modèle `{model}`", "",
          "| Découpage | Chunks | Méthode | Score | " + " | ".join(f"{s} MRR" for s in ALL_SETS) + " | hit@1 (moy.) |",
          "|---|---|---|---|" + "---|" * len(ALL_SETS) + "---|"]
    resB = []
    for chunking in vi.CHUNKINGS:
        try:
            b = build_all(rag, analyses, model, chunking)
        except Exception as e:  # noqa: BLE001
            print(f"  découpage {chunking} : ÉCHEC ({type(e).__name__}: {str(e)[:150]})")
            continue
        variants = [("dense", None), ("hybride_rrf", None)] + [(m, a) for m in ("hybride_score", "hybride_adaptatif")
                                                               for a in (0.3, 0.5, 0.7)]
        for method, alpha in variants:
            cfg = {"embed_model": model, "chunking": chunking, "method": method, "alpha": alpha or 0.5}
            r = evaluate(rag, qs, analyses, cfg)
            name = f"{chunking} · {method}" + (f" α={alpha}" if alpha else "")
            print(_line(name, r))
            resB.append((cfg, r, b["chunks"]))
            hit1 = np.mean([r[s]["hit1"] for s in SETS if s in r])
            L.append(f"| {chunking} | {b['chunks']} | {method}{f' α={alpha}' if alpha else ''} | {r['score']:.3f} | "
                     + " | ".join(f"{r[s]['mrr']:.3f}" if s in r else "–" for s in ALL_SETS) + f" | {hit1:.0%} |")
    L.append(f"| — | — | lexicale (référence) | {base['score']:.3f} | "
             + " | ".join(f"{base[s]['mrr']:.3f}" if s in base else "–" for s in ALL_SETS) + " | |")
    top = max(r["score"] for _, r, _ in resB)
    cfg_best, r_best, _ = min(((c, r, n) for c, r, n in resB if r["score"] >= top - 0.01),
                              key=lambda x: (SIMPLICITY.get(x[0]["chunking"], 9),
                                             METHOD_SIMPLICITY.get(x[0]["method"], 9), -x[1]["score"]))
    if base["score"] >= r_best["score"]:
        cfg_best, r_best = {"embed_model": model, "chunking": "section", "method": "lexical", "alpha": 0.5}, base
    desc = f"{cfg_best['chunking']} · {cfg_best['method']}" + (
        f" α={cfg_best['alpha']}" if cfg_best["method"] in ("hybride_score", "hybride_adaptatif") else "")
    L += ["", f"**Retenu : {desc}** (score {r_best['score']:.3f} contre {base['score']:.3f} pour la recherche "
          "lexicale seule ; à moins de 0,01 du meilleur, le découpage puis la méthode les plus simples).", ""]
    print(f"[rag-opt] -> retenu : {desc} (score {r_best['score']:.3f}, lexicale {base['score']:.3f})")

    # ── C. nombre de passages (top_k) ────────────────────────────────────────
    rec = np.mean([r_best[s]["recall"] for s in SETS if s in r_best], axis=0)
    k_best = next((k for k in range(2, 7) if rec[k - 1] >= 0.95 * rec[-1]), 6)
    L += ["## C. Nombre de passages donnés au modèle de langage (top_k)", "",
          "| k | " + " | ".join(str(k) for k in range(1, 9)) + " |", "|---|" + "---|" * 8,
          "| rappel@k (moy. des jeux) | " + " | ".join(f"{x:.0%}" for x in rec) + " |", "",
          f"**top_k = {k_best}** : le plus petit k (entre 2 et 6) qui retrouve au moins 95 % de ce que "
          f"retrouvent 8 passages ({rec[k_best - 1]:.0%} contre {rec[-1]:.0%}).", ""]
    print(f"[rag-opt] C. rappel@k : {[round(float(x), 3) for x in rec]} -> top_k = {k_best}")

    # ── D. garde hors cours ──────────────────────────────────────────────────
    print("\n[rag-opt] D. garde hors cours (lexicale seule, ou aussi cosinus ≥ τ)")
    # similarité par le SENS avec le modèle retenu (même si l'ordre retenu est lexical)
    gate_cfg = {"embed_model": model, "method": "dense",
                "chunking": cfg_best["chunking"] if cfg_best["method"] != "lexical" else "section"}
    rows = []
    for q in qs:
        idx = cb.load_index(analyses[q["course"]].stem, RESULTS)
        _, info = idx.search(q["question"], k_best)
        lex_ok = info["coverage"] >= cb._MIN_COVERAGE and info["top_score"] >= cb._MIN_SCORE
        _, dense_top = rag.retrieve(idx, q["question"], k_best, cfg=gate_cfg)
        rows.append((q["in_scope"], lex_ok, dense_top, q["jeu"]))
    test_rows = [r for r in rows if r[3] == "paraphrase_test"]
    rows = [r for r in rows if r[3] != "paraphrase_test"]

    def bal(tau):
        ok = [lex or (tau is not None and d >= tau) for _, lex, d, _ in rows]
        # « répond » = moyenne des taux de réponse de chaque jeu (chaque jeu pèse autant, comme pour le choix)
        ins = np.mean([np.mean([o for (i, _, _, j), o in zip(rows, ok) if i and j == s])
                       for s in SETS if any(i and j == s for i, _, _, j in rows)])
        outs = np.mean([not o for (i, *_), o in zip(rows, ok) if not i])
        return (ins + outs) / 2, ins, outs
    taus = [None] + [round(t, 2) for t in np.arange(0.40, 0.951, 0.05)]
    table = [(t, *bal(t)) for t in taus]
    best_b = max(b for _, b, _, _ in table)
    gate = next(t for t, b, _, _ in sorted(table, key=lambda x: (x[0] is not None, -(x[0] or 0)))
                if b >= best_b - 0.01)
    L += ["## D. Garde hors cours", "", "| Règle | Répond (dans le cours, moy. des jeux) | Refuse (hors cours) | Exactitude équilibrée |",
          "|---|---|---|---|"]
    for t, b, i, o in table:
        L.append(f"| {'lexicale seule' if t is None else f'lexicale OU cosinus ≥ {t}'} | {i:.0%} | {o:.0%} | {b:.3f} |")
    ans_test = np.mean([lex or (gate is not None and d >= gate) for _, lex, d, _ in test_rows]) if test_rows else 0
    ans_test_lex = np.mean([lex for _, lex, _, _ in test_rows]) if test_rows else 0
    L += ["", f"**Retenu : {'lexicale seule' if gate is None else f'lexicale OU cosinus ≥ {gate}'}** (à moins de "
          "0,01 de la meilleure, la règle la plus prudente). Sur `paraphrase_test` (jamais utilisé pour choisir), "
          f"le chatbot répond à {ans_test:.0%} des questions (garde lexicale seule : {ans_test_lex:.0%}).", ""]
    print(f"[rag-opt] -> garde : {'lexicale seule' if gate is None else f'lexicale OU cosinus ≥ {gate}'}")

    # ── réglage retenu ───────────────────────────────────────────────────────
    final = {"embed_model": model, "chunking": gate_cfg["chunking"] if cfg_best["method"] == "lexical"
             else cfg_best["chunking"], "method": cfg_best["method"],
             "alpha": cfg_best.get("alpha", 0.5), "top_k": int(k_best), "dense_gate": gate,
             "source": f"optimize_rag {time.strftime('%Y-%m-%d %H:%M')}",
             "scores": {"retenu": round(r_best["score"], 4), "lexical": round(base["score"], 4)}}
    vi.CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    vi.CONFIG_PATH.write_text(json.dumps(final, ensure_ascii=False, indent=1), encoding="utf-8")
    L += ["## Réglage enregistré (`models/rag/rag_config.json`)", "", "```json",
          json.dumps(final, ensure_ascii=False, indent=1), "```", ""]
    _plot(resB, cfg_best, base, rec, k_best, OUT / "rag_optimisation.png")
    L += ["![optimisation](rag_optimisation.png)", ""]
    (OUT / "rag_optimisation.md").write_text("\n".join(L), encoding="utf-8")
    print(f"\n[rag-opt] réglage -> {vi.CONFIG_PATH}\n[rag-opt] rapport -> {OUT / 'rag_optimisation.md'}")
    print("[rag-opt] redémarrer le backend pour que le chatbot utilise ce réglage")


def _plot(resB, cfg_best, base, rec, k_best, path: Path) -> None:
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception:  # noqa: BLE001
        return
    ink, ink2, surf, blue, gray = "#0b0b0b", "#52514e", "#fcfcfb", "#2a78d6", "#c9c8c2"
    rows = sorted(resB, key=lambda x: x[1]["score"])
    names = [f"{c['chunking']} · {c['method']}" + (f" α={c['alpha']}" if c["method"] in ("hybride_score", "hybride_adaptatif") else "")
             for c, _, _ in rows] + ["lexicale (référence)"]
    vals = [r["score"] for _, r, _ in rows] + [base["score"]]
    colors = [blue if c is cfg_best else gray for c, _, _ in rows] + [blue if cfg_best["method"] == "lexical" else "#8a8984"]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(13, max(4.5, 0.28 * len(names))), facecolor=surf,
                                 gridspec_kw={"width_ratios": [1.6, 1]})
    for ax in (a1, a2):
        ax.set_facecolor(surf)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        ax.spines["left"].set_color(gray)
        ax.spines["bottom"].set_color(gray)
        ax.tick_params(colors=ink2, labelsize=8)
    a1.barh(range(len(names)), vals, color=colors, height=0.7)
    a1.set_yticks(range(len(names)), names)
    a1.set_xlabel("score (moyenne des MRR des jeux de questions)", color=ink2, fontsize=9)
    a1.set_title("Découpage × méthode de recherche (configuration retenue en bleu)", color=ink, fontsize=10, loc="left")
    for i, v in enumerate(vals):
        a1.text(v + 0.005, i, f"{v:.3f}", va="center", fontsize=7, color=ink2)
    a1.set_xlim(0, max(vals) * 1.12)
    ks = list(range(1, len(rec) + 1))
    a2.plot(ks, rec, color=blue, linewidth=2, marker="o", markersize=5)
    a2.scatter([k_best], [rec[k_best - 1]], s=90, facecolor=surf, edgecolor=blue, linewidth=2, zorder=3)
    a2.annotate(f"top_k = {k_best}", (k_best, rec[k_best - 1]), xytext=(8, -14), textcoords="offset points",
                fontsize=9, color=ink)
    a2.set_xticks(ks)
    a2.set_ylim(0, 1.02)
    a2.grid(axis="y", color=gray, linewidth=0.5, alpha=0.6)
    a2.set_xlabel("nombre de passages retrouvés (k)", color=ink2, fontsize=9)
    a2.set_ylabel("rappel@k (bonne page parmi les k)", color=ink2, fontsize=9)
    a2.set_title("Combien de passages donner au modèle ?", color=ink, fontsize=10, loc="left")
    fig.tight_layout()
    tmp = path.with_suffix(".tmp.png")
    fig.savefig(tmp, dpi=130, facecolor=surf)
    plt.close(fig)
    try:
        tmp.replace(path)
    except OSError:
        pass


if __name__ == "__main__":
    main()
