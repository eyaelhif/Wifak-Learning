# -*- coding: utf-8 -*-
"""Simulateur d'apprenants : produit des événements AU MÊME FORMAT que la table `learning_events`.

Pourquoi : les modèles ont besoin de centaines de séances ; la plateforme n'en a pas encore.
La simulation sert à (1) développer et tester tout le pipeline, (2) VÉRIFIER que les modèles
retrouvent ce qu'on y a mis (on connaît la vérité : type de chaque apprenant, état attentif /
distrait de chaque diapositive, abandon). Les résultats sur simulation ne sont PAS des résultats
sur de vrais apprenants : ils valident la méthode.

Quatre types d'apprenants (proportions fixées) :
  - attentif   : lit au rythme attendu, rarement distrait, termine les cours ;
  - survoleur  : passe vite sur les diapositives (survol), séances longues en nombre de diapositives ;
  - distrait   : change souvent d'onglet, reste inactif, séances plus courtes ;
  - décrocheur : commence normalement, séances de plus en plus courtes, abandonne le plus souvent.

Dans chaque séance, l'état caché ATTENTIF / DISTRAIT suit une chaîne de Markov (c'est exactement
l'hypothèse du HMM) ; un apprenant distrait soit survole (temps très court), soit part sur un
autre onglet (tab_hidden ... tab_visible), soit reste inactif (idle_start ... idle_end).

    python -m app.engagement.simulate --users 240 --out data/engagement/simulated_events.csv

Version 2 (`version="v2"`, option --version v2) : la version 1 ne connaît que quatre types, alors que deux
comportements fréquents en formation en ligne lui manquent. Elle ajoute, avec des paramètres choisis à
partir du comportement attendu (et NON recopiés du jeu de démonstration, qui reste un test) :
  - lecteur_lent : attentif, mais lit 1,6 à 2,4 fois plus lentement et sans toucher la souris ; au-delà
    de 60 s, la plateforme enregistre une inactivité alors qu'il lit (vérité : ATTENTIF) ;
  - inactif      : quand il est distrait, il reste surtout inactif devant la page ; séances courtes,
    espacées, abandon fréquent.
Chaque apprenant v2 a aussi sa propre vitesse de lecture (log-normale, écart 0,2). La version 1 reste la
valeur par défaut : mêmes événements, même graine, mêmes résultats qu'avant.
"""
from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from app.engagement.common import COMPLETED_PROGRESS, expected_seconds

TYPES = {
    #               part   A->D   D->A   survol absent inactif  slides/séance  jours entre séances  abandon/séance
    "attentif":   (0.35, 0.05, 0.60, 0.40, 0.40, 0.20, (8, 15), (1, 3), 0.02),
    "survoleur":  (0.20, 0.35, 0.30, 0.85, 0.10, 0.05, (15, 30), (1, 4), 0.04),
    "distrait":   (0.25, 0.25, 0.30, 0.20, 0.55, 0.25, (6, 12), (1, 5), 0.06),
    "decrocheur": (0.20, 0.20, 0.30, 0.40, 0.40, 0.20, (6, 10), (2, 6), 0.45),
}

# version 2 : mêmes colonnes ; proportions revues pour faire place aux deux nouveaux types
TYPES_V2 = {
    "attentif":     (0.28, 0.05, 0.60, 0.40, 0.40, 0.20, (8, 15), (1, 3), 0.02),
    "lecteur_lent": (0.12, 0.05, 0.60, 0.40, 0.35, 0.25, (4, 9), (1, 4), 0.04),
    "survoleur":    (0.18, 0.35, 0.30, 0.85, 0.10, 0.05, (15, 30), (1, 4), 0.04),
    "distrait":     (0.18, 0.25, 0.30, 0.20, 0.55, 0.25, (6, 12), (1, 5), 0.06),
    "inactif":      (0.10, 0.25, 0.30, 0.10, 0.20, 0.70, (4, 9), (2, 6), 0.20),
    "decrocheur":   (0.14, 0.20, 0.30, 0.40, 0.40, 0.20, (6, 10), (2, 6), 0.45),
}
SIM_VERSIONS = {"v1": TYPES, "v2": TYPES_V2}


@dataclass
class Course:
    course_id: int
    words: list            # mots par diapositive ; la dernière est le quiz


def _courses(rng: np.random.Generator, n: int) -> list[Course]:
    out = []
    for c in range(n):
        n_slides = int(rng.integers(20, 46))
        words = [int(np.clip(rng.lognormal(np.log(70), 0.45), 8, 260)) for _ in range(n_slides - 1)] + [30]
        out.append(Course(course_id=1000 + c, words=words))
    return out


def simulate(n_users: int = 240, n_courses: int = 6, days: int = 75, seed: int = 7, version: str = "v1"):
    """Renvoie (events, truth) :
    - events : DataFrame user_id, course_id, session_id, event_type, slide_index, ts, meta (dict) ;
    - truth  : dict avec les vérités connues (type de chaque apprenant, états de chaque séance,
               abandon de chaque inscription) pour valider les modèles."""
    if version not in SIM_VERSIONS:
        raise ValueError(f"version inconnue : {version} (v1 ou v2)")
    types = SIM_VERSIONS[version]
    v2 = version == "v2"
    rng = np.random.default_rng(seed)
    courses = _courses(rng, n_courses)
    names = list(types)
    probs = np.array([types[t][0] for t in names])
    start = pd.Timestamp("2026-01-05 00:00:00")
    rows, states, user_type, enrol_truth = [], {}, {}, []

    for u in range(1, n_users + 1):
        user_id = 10_000 + u
        ltype = names[rng.choice(len(names), p=probs / probs.sum())]
        user_type[user_id] = ltype
        _, p_ad, p_da, m_skim, m_away, m_idle, span, gap, p_quit = types[ltype]
        speed = 1.0
        if v2:                                              # vitesse de lecture propre à l'apprenant
            speed = float(rng.uniform(1.6, 2.4)) if ltype == "lecteur_lent" else float(rng.lognormal(0.0, 0.2))
        for course in rng.choice(courses, size=int(rng.integers(1, 4)), replace=False):
            n = len(course.words)
            day = float(rng.uniform(0, days - 25))
            pos, n_sess, attentive, seen, quit_ = 0, 0, [], 0, False
            last_ts = None
            while pos < n and not quit_:
                n_sess += 1
                sid = f"sim-{user_id}-{course.course_id}-{n_sess}-{int(rng.integers(1_000_000)):06d}"
                t = start + pd.Timedelta(days=day) + pd.Timedelta(hours=float(rng.uniform(8, 22)))
                if t > start + pd.Timedelta(days=days):
                    break
                rows.append((user_id, course.course_id, sid, "course_open", pos, t, {"total_slides": n}))
                # le décrocheur raccourcit ses séances et décroche de plus en plus vite
                fatigue = 1.0 + (0.6 * (n_sess - 1) if ltype == "decrocheur" else 0.0)
                length = max(2, int(rng.integers(span[0], span[1] + 1) / fatigue))
                state, seq = ("A" if rng.random() < 0.85 else "D"), []
                prev_idx = None
                for _ in range(length):
                    if pos >= n:
                        break
                    idx = pos
                    # retour en arrière occasionnel (relecture)
                    if prev_idx is not None and prev_idx > 0 and rng.random() < (0.10 if ltype == "attentif" else 0.04):
                        idx = prev_idx - 1
                    words = course.words[idx]
                    e = expected_seconds(words)
                    kind = "quiz" if idx == n - 1 else "slide"
                    rows.append((user_id, course.course_id, sid, "slide_open", idx, t, {"words": words, "kind": kind}))
                    seq.append(state)
                    if state == "A":
                        dur = e * speed * rng.lognormal(0.0, 0.35)
                        # lit sans toucher la souris : la plateforme émet idle_start après 60 s (vérité : attentif)
                        if ltype == "lecteur_lent" and dur > 60 and rng.random() < 0.6:
                            rows.append((user_id, course.course_id, sid, "idle_start", idx, t + pd.Timedelta(seconds=60), {}))
                            rows.append((user_id, course.course_id, sid, "idle_end", idx,
                                         t + pd.Timedelta(seconds=float(dur) - 0.5), {}))
                    else:
                        mode = rng.choice(3, p=np.array([m_skim, m_away, m_idle]) / (m_skim + m_away + m_idle))
                        if mode == 0:                                   # survol
                            dur = e * rng.lognormal(-1.6, 0.4)
                        elif mode == 1:                                 # parti sur un autre onglet
                            read = e * rng.lognormal(-0.3, 0.4)
                            away = float(rng.lognormal(np.log(70), 0.6))
                            t_hide = t + pd.Timedelta(seconds=read * 0.5)
                            rows.append((user_id, course.course_id, sid, "tab_hidden", idx, t_hide, {}))
                            rows.append((user_id, course.course_id, sid, "tab_visible", idx,
                                         t_hide + pd.Timedelta(seconds=away), {}))
                            dur = read + away
                        else:                                           # inactif (sans souris ni clavier)
                            read = e * rng.lognormal(-0.2, 0.4)
                            idle = float(rng.uniform(60, 200))
                            t_idle = t + pd.Timedelta(seconds=read + 60)  # idle_start émis après 60 s sans activité
                            rows.append((user_id, course.course_id, sid, "idle_start", idx, t_idle, {}))
                            rows.append((user_id, course.course_id, sid, "idle_end", idx,
                                         t_idle + pd.Timedelta(seconds=idle - 60), {}))
                            dur = read + idle
                    if kind == "quiz":                                  # 8 questions à la fin du cours
                        frac = (sum(1 for s in attentive if s == "A") + 1) / (len(attentive) + 2)
                        for q in range(8):
                            ok = bool(rng.random() < 0.30 + 0.65 * frac)
                            rows.append((user_id, course.course_id, sid, "quiz_answer", idx,
                                         t + pd.Timedelta(seconds=dur * (q + 1) / 9), {"question": q, "correct": ok}))
                    t = t + pd.Timedelta(seconds=float(dur) + float(rng.uniform(0.5, 2.0)))
                    if idx == pos:
                        pos += 1
                    prev_idx = idx
                    attentive.append(state)
                    seen = max(seen, pos)
                    # transition de l'état caché (le décrocheur se distrait de plus en plus)
                    p_switch = p_ad * fatigue if state == "A" else p_da
                    if rng.random() < min(0.9, p_switch):
                        state = "D" if state == "A" else "A"
                if rng.random() < 0.9:
                    rows.append((user_id, course.course_id, sid, "course_leave", None, t, {}))
                else:                                                   # onglet fermé brutalement
                    rows.append((user_id, course.course_id, sid, "heartbeat", None, t, {}))
                states[sid] = seq
                last_ts = t
                if pos < n and rng.random() < p_quit:
                    quit_ = True
                day += float(rng.uniform(gap[0], gap[1] + 1)) + 0.01
            enrol_truth.append({"user_id": user_id, "course_id": course.course_id, "type": ltype,
                                "progress": seen / n, "completed": seen / n >= COMPLETED_PROGRESS,
                                "quit": quit_, "last_ts": last_ts})

    events = pd.DataFrame(rows, columns=["user_id", "course_id", "session_id", "event_type", "slide_index", "ts", "meta"])
    events = events.sort_values(["session_id", "ts"], kind="stable").reset_index(drop=True)
    events["slide_index"] = events["slide_index"].astype("Int64")
    now = start + pd.Timedelta(days=days)
    truth = {"user_type": user_type, "states": states, "enrolments": pd.DataFrame(enrol_truth), "now": now}
    return events, truth


def main() -> None:
    ap = argparse.ArgumentParser(description="Génère des événements d'apprenants simulés.")
    ap.add_argument("--users", type=int, default=240)
    ap.add_argument("--courses", type=int, default=6)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--version", default="v1", choices=sorted(SIM_VERSIONS))
    ap.add_argument("--out", default="data/engagement/simulated_events.csv")
    a = ap.parse_args()
    events, truth = simulate(a.users, a.courses, seed=a.seed, version=a.version)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    events.assign(meta=events["meta"].map(json.dumps)).to_csv(out, index=False)
    print(f"[simulate] {len(events)} événements, {events.session_id.nunique()} séances, "
          f"{events.user_id.nunique()} apprenants -> {out}")


if __name__ == "__main__":
    main()
