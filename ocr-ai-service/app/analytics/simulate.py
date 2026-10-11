# -*- coding: utf-8 -*-
"""Phase 12 — Évaluation du suivi de maîtrise et du quiz adaptatif par SIMULATION.

Il n'y a pas encore de vrais apprenants : on simule des apprenants dont on connaît la
« vraie » maîtrise de chaque concept, ce qui permet de mesurer ce qu'on ne peut pas
mesurer sur des données réelles. Les résultats sont présentés comme SIMULÉS dans le
rapport, avec toutes les hypothèses.

Modèle d'apprenant (hypothèses, déclarées) :
  - maîtrise vraie θ(u, c) = a_u + e_c,   a_u ~ N(0 ; 0,8)  (niveau général),
    e_c ~ N(0 ; 0,8)  (facilité propre au concept pour cet apprenant) ;
  - difficulté d'une question : EASY −1, MEDIUM 0, HARD +1 (+ bruit N(0 ; 0,3)) ;
  - P(bonne réponse) = 0,25 + 0,75 · σ(θ − b)   (modèle de Rasch + 25 % de hasard sur 4 options) ;
  - apprentissage : après une question sur c, θ(u, c) augmente de 0,15 si la réponse était
    fausse (l'apprenant voit la correction et la phrase du cours), de 0,05 si elle était juste.

Protocole : 6 sessions (1 par jour) de 8 questions ; deux politiques comparées sur les
MÊMES apprenants (même graine) : quiz adaptatif (Phase 11) et quiz aléatoire.

Mesures :
  1. qualité de l'estimation de maîtrise (Phase 10) : corrélation de Spearman entre le
     score estimé et la vraie maîtrise ; détection des concepts faibles (précision, rappel) ;
     comparaison avec le taux de réussite brut (sans lissage ni récence) ;
  2. ciblage : part des questions posées sur des concepts réellement faibles ;
  3. progression (dépend de l'hypothèse d'apprentissage) : gain de maîtrise sur les
     concepts initialement faibles.

    python -m app.analytics.simulate                       # banque réelle (data/processed/*_quiz.json) + banque synthétique
    python -m app.analytics.simulate --quiz data/processed/<id>_quiz.json
"""
from __future__ import annotations

import argparse
import glob
import json
import math
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

from scipy.stats import spearmanr

from app.analytics.adaptive_engine import select_questions
from app.analytics.mastery import concept_key, concept_mastery
from app.analytics.store import AnswerStore

B = {"EASY": -1.0, "MEDIUM": 0.0, "HARD": 1.0}
WEAK_THETA = -0.13          # P(réussir une question MEDIUM) < 0,60
LEARN_WRONG, LEARN_RIGHT = 0.15, 0.05


def sigmoid(x: float) -> float:
    return 1 / (1 + math.exp(-x))


def p_correct(theta: float, b: float) -> float:
    return 0.25 + 0.75 * sigmoid(theta - b)


def synthetic_bank(n_concepts: int = 20, per_concept: int = 6, seed: int = 0) -> list[dict]:
    rng = random.Random(seed)
    bank = []
    for c in range(n_concepts):
        for j in range(per_concept):
            d = ["EASY", "MEDIUM", "HARD"][j % 3]
            bank.append({"question_id": f"syn-{c}-{j}", "concept": f"concept {c}", "difficulty": d,
                         "knowledge_type": rng.choice(["DEFINITION", "FACT", "PROCESS", "EVALUATION"]),
                         "course_id": "synthetic", "sentence_id": f"syn::{c}", "page": c + 1})
    return bank


def _smoothed_recency(answers: list[dict], key: str, now: datetime) -> float:
    """Première version du score (Phase 10 v1), gardée pour comparaison : taux de réussite
    pondéré par la récence et lissé vers 0,5 (2 réponses fictives), sans tenir compte
    de la difficulté des questions."""
    from app.analytics.mastery import _parse
    sw = swc = 0.0
    for a in answers:
        if concept_key(a.get("concept")) != key:
            continue
        w = 0.5 ** (max((now - _parse(a["answered_at"])).total_seconds() / 86400, 0) / 14)
        sw += w
        swc += w * int(a["correct"])
    return (swc + 2 * 0.5) / (sw + 2)


def run(bank: list[dict], policy: str, n_users: int, sessions: int, per_session: int, seed: int) -> dict:
    rng = random.Random(seed)
    concepts = sorted({concept_key(q.get("concept")) for q in bank})
    qb = {q["question_id"]: B.get(q.get("difficulty") or "MEDIUM", 0.0) + rng.gauss(0, 0.3) for q in bank}
    store = AnswerStore(":memory:")
    t0 = datetime(2026, 1, 5, 9, tzinfo=timezone.utc)
    theta, theta0 = {}, {}
    for u in range(n_users):
        a = rng.gauss(0, 0.8)
        for c in concepts:
            theta[(u, c)] = theta0[(u, c)] = a + rng.gauss(0, 0.8)
    asked_weak = asked = 0
    for s in range(sessions):
        now = t0 + timedelta(days=s)
        for u in range(n_users):
            hist = store.answers(str(u))
            if policy == "adaptive":
                quiz = select_questions(bank, hist, per_session, now=now, seed=seed * 1000 + u * 10 + s)
            else:
                quiz = rng.sample(bank, min(per_session, len(bank)))
            for k, q in enumerate(quiz):
                c = concept_key(q.get("concept"))
                asked += 1
                asked_weak += theta[(u, c)] < WEAK_THETA
                ok = rng.random() < p_correct(theta[(u, c)], qb[q["question_id"]])
                store.record(str(u), q, ok, answered_at=(now + timedelta(minutes=k)).isoformat())
                theta[(u, c)] += LEARN_RIGHT if ok else LEARN_WRONG
    # 1. estimation (score Phase 10 vs vraie maîtrise, en fin de parcours)
    end = t0 + timedelta(days=sessions)
    est, raw, smooth, true, pred_weak, is_weak = [], [], [], [], [], []
    for u in range(n_users):
        ans = store.answers(str(u))
        m = concept_mastery(ans, end)
        for c, st in m.items():
            est.append(st["score"])
            raw.append(st["accuracy_raw"])
            smooth.append(_smoothed_recency(ans, c, end))
            true.append(theta[(u, c)])
            pred_weak.append(st["level"] == "WEAK")
            is_weak.append(theta[(u, c)] < WEAK_THETA)
    tp = sum(p and w for p, w in zip(pred_weak, is_weak))
    prec = tp / max(sum(pred_weak), 1)
    rec = tp / max(sum(is_weak), 1)
    init_weak = [(u, c) for (u, c), v in theta0.items() if v < WEAK_THETA]
    gain = sum(theta[k] - theta0[k] for k in init_weak) / max(len(init_weak), 1)
    still_weak = sum(theta[k] < WEAK_THETA for k in init_weak) / max(len(init_weak), 1)
    return {"policy": policy, "answers": asked, "share_on_weak": asked_weak / max(asked, 1),
            "spearman_score": spearmanr(est, true).statistic if len(est) > 2 else float("nan"),
            "spearman_raw": spearmanr(raw, true).statistic if len(raw) > 2 else float("nan"),
            "spearman_smooth": spearmanr(smooth, true).statistic if len(smooth) > 2 else float("nan"),
            "weak_precision": prec, "weak_recall": rec,
            "weak_f1": 2 * prec * rec / max(prec + rec, 1e-9), "n_pairs": len(est),
            "gain_initially_weak": gain, "still_weak": still_weak, "n_initially_weak": len(init_weak)}


def _agg(runs: list[dict], key: str) -> tuple[float, float]:
    vals = [r[key] for r in runs]
    m = sum(vals) / len(vals)
    sd = (sum((v - m) ** 2 for v in vals) / max(len(vals) - 1, 1)) ** 0.5
    return m, sd


METRICS = [("share_on_weak", "Part des questions sur des concepts réellement faibles", "pct"),
           ("spearman_score", "Spearman maîtrise estimée (Rasch) ↔ vraie maîtrise", "f"),
           ("spearman_smooth", "Spearman v1 (réussite lissée + récence, sans difficulté)", "f"),
           ("spearman_raw", "Spearman taux de réussite brut (référence)", "f"),
           ("weak_precision", "Détection des concepts faibles : précision", "pct"),
           ("weak_recall", "Détection des concepts faibles : rappel", "pct"),
           ("gain_initially_weak", "Gain de maîtrise sur les concepts initialement faibles (θ)", "sf"),
           ("still_weak", "Concepts initialement faibles encore faibles à la fin", "pct")]


def _fmt(m: float, sd: float, kind: str) -> str:
    if kind == "pct":
        return f"{100 * m:.1f} % ± {100 * sd:.1f}"
    if kind == "sf":
        return f"{m:+.3f} ± {sd:.3f}"
    return f"{m:.3f} ± {sd:.3f}"


def main() -> None:
    ap = argparse.ArgumentParser(description="Évalue maîtrise + quiz adaptatif par simulation.")
    ap.add_argument("--quiz", nargs="*", default=None, help="fichiers *_quiz.json (défaut : data/processed)")
    ap.add_argument("--users", type=int, default=150)
    ap.add_argument("--sessions", type=int, default=6)
    ap.add_argument("--per-session", type=int, default=8)
    ap.add_argument("--seeds", type=int, default=5, help="nombre de répétitions (graines 1..n)")
    ap.add_argument("--out", default="data/processed/simulation_report.md")
    args = ap.parse_args()
    files = args.quiz if args.quiz is not None else sorted(glob.glob("data/processed/*_quiz.json"))
    real = []
    for f in files:
        real += json.loads(Path(f).read_text(encoding="utf-8"))["questions"]
    banks = []
    if real:
        banks.append((f"banque réelle ({len(real)} questions validées, "
                      f"{len({concept_key(q.get('concept')) for q in real})} concepts)", real))
    banks.append(("banque synthétique (20 concepts × 6 questions)", synthetic_bank()))

    L = ["# Évaluation par simulation — maîtrise (Phase 10) et quiz adaptatif (Phase 11)", "",
         "**Données SIMULÉES** (aucun vrai apprenant). Hypothèses : voir `app/analytics/simulate.py` "
         "(Rasch + 25 % de hasard, apprentissage +0,15 après une erreur corrigée, +0,05 après une réussite).",
         f"{args.users} apprenants simulés, {args.sessions} sessions de {args.per_session} questions ; "
         f"moyenne ± écart-type sur {args.seeds} répétitions (graines 1 à {args.seeds}) : un seul tirage "
         "ne suffit pas, les écarts entre politiques sont de l'ordre du bruit d'un tirage à l'autre.", ""]
    for name, bank in banks:
        runs = {p: [run(bank, p, args.users, args.sessions, args.per_session, sd) for sd in range(1, args.seeds + 1)]
                for p in ("adaptive", "random")}
        L += [f"## {name}", "", "| Mesure | Quiz adaptatif | Quiz aléatoire |", "|---|---|---|"]
        print(f"\n[simulation] {name}")
        for key, label, kind in METRICS:
            a, r = _agg(runs["adaptive"], key), _agg(runs["random"], key)
            L.append(f"| {label} | {_fmt(*a, kind)} | {_fmt(*r, kind)} |")
            print(f"  {label:62s} adaptatif {_fmt(*a, kind):18s} aléatoire {_fmt(*r, kind)}")
        L.append("")
    L += ["## Lecture", "",
          "- Le ciblage et la qualité d'estimation ne dépendent pas de l'hypothèse d'apprentissage ;",
          "  le gain de maîtrise, lui, en dépend (il est donc indicatif).",
          "- Un écart plus petit que les écarts-types n'est pas une différence démontrée.",
          "- À refaire sur de vraies réponses dès que l'application sera utilisée "
          "(les mêmes fonctions lisent la base `storage/analytics/answers.sqlite`)."]
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text("\n".join(L), encoding="utf-8")
    print(f"\n[simulation] rapport -> {args.out}")


if __name__ == "__main__":
    main()
