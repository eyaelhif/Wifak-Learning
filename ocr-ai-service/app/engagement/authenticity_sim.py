# -*- coding: utf-8 -*-
"""Simulation pour l'indice d'authenticité : formations HONNÊTES, EXPERTS rapides et formations BÂCLÉES.

Point de départ : le simulateur existant (simulate.py), dont les 4 types d'apprenants (attentif,
survoleur, distrait, décrocheur) sont tous considérés comme HONNÊTES : ils suivent le cours,
même mal. On y ajoute, avec une vérité connue :

  - des EXPERTS rapides (honnêtes) : lisent ~2 fois plus vite que le temps attendu, restent sur
    la page et réussissent le quiz. Ils servent à vérifier que l'indice ne punit pas ceux qui
    lisent vite (faux positifs) ;
  - des formations BÂCLÉES, choisies AU NIVEAU DE L'INSCRIPTION (un apprenant peut bâcler un
    cours obligatoire et suivre normalement les autres), selon 3 façons de tricher :
      cocheur  : fait défiler le cours (5 à 30 % du temps attendu sur la plupart des diapositives,
                 quelques-unes lues), répond vite au quiz, le refait parfois sans relire ;
      sauteur  : lit 20 à 60 % du cours puis saute directement au quiz ;
      absent   : laisse une grande partie des diapositives ouvertes en partant sur un autre onglet
                 ou en restant inactif (le temps « passé » est gonflé, la lecture est fausse).
    L'intensité de chaque comportement est tirée au hasard (certains bâcleurs lisent une partie
    du cours, certains connaissent déjà le sujet et réussissent le quiz) : les cas ne sont pas
    tous caricaturaux.

Le simulateur d'origine répond aux 8 questions en ~1 s chacune (le temps de la diapositive quiz) :
on re-date ces réponses avec un temps réaliste (~15 s par question) pour les apprenants honnêtes.

Les résultats sur simulation valident la MÉTHODE, pas la plateforme réelle.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from app.engagement.common import expected_seconds
from app.engagement.simulate import simulate

MODES = ("cocheur", "sauteur", "absent")


def _course_words(events: pd.DataFrame) -> dict:
    """Mots par diapositive de chaque cours, reconstruits à partir des diapositives vues."""
    so = events[events["event_type"] == "slide_open"]
    out = {}
    for cid, g in so.groupby("course_id"):
        w = {}
        for idx, m in zip(g["slide_index"], g["meta"]):
            if pd.notna(idx):
                w.setdefault(int(idx), m.get("words", 0))
        n = max(w) + 1
        out[int(cid)] = [w.get(i, 70) for i in range(n)]
    return out


def _retime_quiz(events: pd.DataFrame, rng: np.random.Generator, median_s=14.0, sigma=0.45) -> pd.DataFrame:
    """Temps de réponse réaliste pour les réponses au quiz du simulateur d'origine."""
    ev = events.copy()
    ev["ts"] = pd.to_datetime(ev["ts"])
    parts = []
    for sid, g in ev.groupby("session_id", sort=False):
        q = g.index[g["event_type"] == "quiz_answer"]
        if len(q) == 0:
            parts.append(g)
            continue
        g = g.copy()
        first = q[0]
        opened = g.loc[g.index < first]
        opened = opened[opened["event_type"] == "slide_open"]
        t = opened["ts"].iloc[-1] if len(opened) else g.loc[first, "ts"]
        old_last = g.loc[q[-1], "ts"]
        for i in q:
            t = t + pd.Timedelta(seconds=float(rng.lognormal(np.log(median_s), sigma)))
            g.loc[i, "ts"] = t
        shift = t - old_last
        after = g.index[(g.index > q[-1])]
        g.loc[after, "ts"] = g.loc[after, "ts"] + shift
        parts.append(g)
    return pd.concat(parts).sort_values(["session_id", "ts"], kind="stable").reset_index(drop=True)


def _quiz(rows, rng, uid, cid, sid, idx, t, acc, median_s, sigma=0.4, questions=8):
    for q in range(questions):
        t = t + pd.Timedelta(seconds=float(rng.lognormal(np.log(median_s), sigma)))
        rows.append((uid, cid, sid, "quiz_answer", idx, t, {"question": q, "correct": bool(rng.random() < acc)}))
    return t


def _enrolment(rng, uid, cid, words, t0, mode):
    """Événements d'une inscription générée de bout en bout (expert ou bâclée)."""
    rows, n = [], len(words)
    quiz_idx = n - 1
    sid = f"auth-{mode}-{uid}-{cid}-{int(rng.integers(1_000_000)):06d}"
    t = t0
    rows.append((uid, cid, sid, "course_open", 0, t, {"total_slides": n}))

    def open_slide(idx, dur, extra=None):
        nonlocal t
        rows.append((uid, cid, sid, "slide_open", idx, t, {"words": words[idx], "kind": "quiz" if idx == quiz_idx else "slide"}))
        if extra:
            extra(idx)
        t = t + pd.Timedelta(seconds=float(dur))

    if mode == "expert":
        speed = rng.uniform(0.4, 0.7)                            # lit 1,4 à 2,5 fois plus vite que la moyenne
        for idx in range(quiz_idx):
            open_slide(idx, expected_seconds(words[idx]) * speed * rng.lognormal(0.0, 0.25) + rng.uniform(0.5, 1.5))
        rows.append((uid, cid, sid, "slide_open", quiz_idx, t, {"words": words[quiz_idx], "kind": "quiz"}))
        t = _quiz(rows, rng, uid, cid, sid, quiz_idx, t, acc=0.9, median_s=9.0, sigma=0.35)
    elif mode == "cocheur":
        # fait défiler le cours : quelques diapositives lues, la plupart survolées
        speed = rng.uniform(0.05, 0.30)
        for idx in range(quiz_idx):
            if rng.random() < rng.uniform(0.0, 0.3):
                open_slide(idx, expected_seconds(words[idx]) * rng.lognormal(np.log(0.8), 0.4))
            else:
                open_slide(idx, expected_seconds(words[idx]) * speed * rng.lognormal(0.0, 0.6) + rng.uniform(0.3, 1.5))
        rows.append((uid, cid, sid, "slide_open", quiz_idx, t, {"words": words[quiz_idx], "kind": "quiz"}))
        acc = rng.uniform(0.3, 0.75)
        t = _quiz(rows, rng, uid, cid, sid, quiz_idx, t, acc=acc, median_s=rng.uniform(3, 8), sigma=0.5)
        if rng.random() < 0.3:                                   # refait le quiz sans relire
            t = _quiz(rows, rng, uid, cid, sid, quiz_idx, t + pd.Timedelta(seconds=5), acc=acc, median_s=4.0, sigma=0.5)
    elif mode == "sauteur":
        # lit le début du cours puis saute au quiz
        k = max(1, int(quiz_idx * rng.uniform(0.2, 0.6)))
        for idx in range(k):
            open_slide(idx, expected_seconds(words[idx]) * rng.lognormal(np.log(0.6), 0.5))
        rows.append((uid, cid, sid, "slide_open", quiz_idx, t, {"words": words[quiz_idx], "kind": "quiz"}))
        acc = rng.uniform(0.3, 0.75)
        t = _quiz(rows, rng, uid, cid, sid, quiz_idx, t, acc=acc, median_s=rng.uniform(4, 10), sigma=0.5)
        if rng.random() < 0.3:
            t = _quiz(rows, rng, uid, cid, sid, quiz_idx, t + pd.Timedelta(seconds=5), acc=acc, median_s=5.0, sigma=0.5)
    elif mode == "absent":
        # laisse les diapositives ouvertes : part sur un autre onglet ou reste inactif
        p_away = rng.uniform(0.4, 0.9)
        for idx in range(quiz_idx):
            e = expected_seconds(words[idx])
            if rng.random() > p_away:
                open_slide(idx, e * rng.lognormal(np.log(0.9), 0.35))
                continue
            read = e * rng.lognormal(np.log(0.3), 0.5)
            away = float(rng.uniform(40, 240))
            if rng.random() < 0.6:
                def extra(i, read=read, away=away):
                    th = t + pd.Timedelta(seconds=read)
                    rows.append((uid, cid, sid, "tab_hidden", i, th, {}))
                    rows.append((uid, cid, sid, "tab_visible", i, th + pd.Timedelta(seconds=away), {}))
            else:
                away = max(away, 70.0)
                def extra(i, read=read, away=away):
                    ti = t + pd.Timedelta(seconds=read + 60)
                    rows.append((uid, cid, sid, "idle_start", i, ti, {}))
                    rows.append((uid, cid, sid, "idle_end", i, ti + pd.Timedelta(seconds=away - 60), {}))
            open_slide(idx, read + away + rng.uniform(0.5, 2.0), extra)
        rows.append((uid, cid, sid, "slide_open", quiz_idx, t, {"words": words[quiz_idx], "kind": "quiz"}))
        t = _quiz(rows, rng, uid, cid, sid, quiz_idx, t, acc=rng.uniform(0.35, 0.8), median_s=rng.uniform(6, 12), sigma=0.5)
    rows.append((uid, cid, sid, "course_leave", None, t + pd.Timedelta(seconds=2), {}))
    return rows


def simulate_authenticity(n_users: int = 600, prop_bacle: float = 0.10, prop_expert: float = 0.08,
                          n_courses: int = 6, seed: int = 7):
    """Renvoie (events, labels) :
    - events : même format que learning_events ;
    - labels : une ligne par inscription TERMINÉE (au moins une réponse au quiz) : user_id, course_id,
      groupe (honnete / expert / bacle), mode (type d'apprenant ou façon de bâcler), bacle (0/1)."""
    rng = np.random.default_rng(seed + 1000)
    base, truth = simulate(n_users, n_courses, seed=seed)
    base = _retime_quiz(base, rng)
    words = _course_words(base)
    utype = truth["user_type"]

    done = base[base["event_type"] == "quiz_answer"][["user_id", "course_id"]].drop_duplicates()
    done = done.reset_index(drop=True)
    n_bad = int(round(prop_bacle * len(done)))
    bad_idx = set(rng.choice(len(done), size=n_bad, replace=False).tolist())
    keys_bad = {(int(done.loc[i, "user_id"]), int(done.loc[i, "course_id"])) for i in bad_idx}

    # remplace les événements des inscriptions bâclées (même apprenant, même cours, même date de début)
    key = list(zip(base["user_id"].astype(int), base["course_id"].astype(int)))
    mask_bad = np.array([k in keys_bad for k in key])
    first_ts = base[mask_bad].groupby(["user_id", "course_id"])["ts"].min()
    rows, labels = [], []
    for (uid, cid), t0 in first_ts.items():
        mode = MODES[int(rng.integers(len(MODES)))]
        rows += _enrolment(rng, int(uid), int(cid), words[int(cid)], t0, mode)
        labels.append({"user_id": int(uid), "course_id": int(cid), "groupe": "bacle", "mode": mode, "bacle": 1})

    # experts : nouveaux apprenants, 1 à 3 cours, tous terminés honnêtement mais vite
    n_exp = int(round(prop_expert * n_users))
    start = base["ts"].min()
    for e in range(n_exp):
        uid = 90_000 + e
        for cid in rng.choice(sorted(words), size=int(rng.integers(1, 4)), replace=False):
            t0 = start + pd.Timedelta(days=float(rng.uniform(0, 50)), hours=float(rng.uniform(8, 20)))
            rows += _enrolment(rng, uid, int(cid), words[int(cid)], t0, "expert")
            labels.append({"user_id": uid, "course_id": int(cid), "groupe": "expert", "mode": "expert", "bacle": 0})

    extra = pd.DataFrame(rows, columns=["user_id", "course_id", "session_id", "event_type", "slide_index", "ts", "meta"])
    events = pd.concat([base[~mask_bad], extra], ignore_index=True)
    events["slide_index"] = pd.to_numeric(events["slide_index"], errors="coerce").astype("Int64")
    events = events.sort_values(["session_id", "ts"], kind="stable").reset_index(drop=True)

    for _, r in done.iterrows():
        k = (int(r["user_id"]), int(r["course_id"]))
        if k not in keys_bad:
            labels.append({"user_id": k[0], "course_id": k[1], "groupe": "honnete",
                           "mode": utype.get(k[0], "?"), "bacle": 0})
    return events, pd.DataFrame(labels)
