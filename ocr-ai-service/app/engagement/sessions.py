# -*- coding: utf-8 -*-
"""Des événements bruts aux VISITES de diapositives.

Une visite = l'apprenant ouvre une diapositive (slide_open) jusqu'à l'événement suivant qui la
quitte (slide_open suivant, course_leave, ou dernier signe de vie de la séance). Pour chaque visite :

  duration_s   temps passé (plafonné à 10 min : une diapositive oubliée pendant le déjeuner)
  expected_s   temps de lecture attendu (mots ÷ 200 mots/min, au moins 10 s)
  ratio_temps  log(duration ÷ expected) : 0 = rythme normal, < 0 = survol, > 0 = lent ou parti
  hors_page_s  secondes passées sur un autre onglet (tab_hidden -> tab_visible) pendant la visite
  part_inactif part de la visite sans souris ni clavier (idle_start -> idle_end), en ne comptant pas
               l'inactivité pendant le temps de lecture toléré (IDLE_GRACE × temps attendu) : un lecteur
               lent qui ne bouge pas la souris n'est pas « inactif »
  retour       1 si la diapositive a un numéro plus petit que la précédente (retour en arrière)
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from app.engagement import common
from app.engagement.common import MAX_VISIT_S, expected_seconds


def _intervals(ev: pd.DataFrame, start_type: str, end_type: str, session_end: pd.Timestamp) -> list:
    """Paires (début, fin) : tab_hidden -> tab_visible, idle_start -> idle_end."""
    out, opened = [], None
    for typ, ts in zip(ev["event_type"].to_numpy(), ev["ts"].to_numpy()):
        if typ == start_type and opened is None:
            opened = ts
        elif typ == end_type and opened is not None:
            out.append((opened, ts))
            opened = None
    if opened is not None:
        out.append((opened, np.datetime64(session_end)))
    return out


def _overlap_s(intervals: list, a, b) -> float:
    total = 0.0
    for s, e in intervals:
        lo, hi = max(s, a), min(e, b)
        if hi > lo:
            total += (hi - lo) / np.timedelta64(1, "s")
    return total


def build_visits(events: pd.DataFrame, idle_grace: float | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Renvoie (visits, sessions) :
    - visits   : une ligne par diapositive vue ;
    - sessions : une ligne par séance (début, fin, nombre de diapositives du cours, quiz)."""
    grace_factor = common.IDLE_GRACE if idle_grace is None else idle_grace
    visit_rows, session_rows, idle_by_session = [], [], {}
    for sid, ev in events.groupby("session_id", sort=False):
        ev = ev.sort_values("ts", kind="stable")
        user_id, course_id = int(ev["user_id"].iloc[0]), int(ev["course_id"].iloc[0])
        t0, t_end = ev["ts"].iloc[0], ev["ts"].iloc[-1]
        total = next((m.get("total_slides") for t, m in zip(ev["event_type"], ev["meta"])
                      if t == "course_open" and m.get("total_slides")), None)
        quiz = [m.get("correct") for t, m in zip(ev["event_type"], ev["meta"]) if t == "quiz_answer"]
        hidden = _intervals(ev, "tab_hidden", "tab_visible", t_end)
        idle = _intervals(ev, "idle_start", "idle_end", t_end)
        idle_by_session[sid] = idle
        types = ev["event_type"].to_numpy()
        stamps = ev["ts"].to_numpy()
        opens = np.flatnonzero(types == "slide_open")
        prev_idx, seq = None, 0
        for k, i in enumerate(opens):
            # fin de la visite : le prochain slide_open / course_leave, sinon la fin de la séance
            later = [j for j in range(i + 1, len(types)) if types[j] in ("slide_open", "course_leave")]
            end = stamps[later[0]] if later else stamps[-1]
            dur = (end - stamps[i]) / np.timedelta64(1, "s")
            if dur <= 0:                       # dernière diapositive sans signe de vie : durée inconnue
                continue
            meta = ev["meta"].iloc[i]
            idx = ev["slide_index"].iloc[i]
            idx = int(idx) if pd.notna(idx) else -1
            expected = expected_seconds(meta.get("words", 0))
            capped = min(dur, MAX_VISIT_S)
            away = min(_overlap_s(hidden, stamps[i], end), capped)
            idle_raw = min(_overlap_s(idle, stamps[i], end), capped)
            visit_rows.append({
                "_t0": stamps[i], "_t1": end, "_idle_raw": idle_raw,
                "session_id": sid, "user_id": user_id, "course_id": course_id, "seq": seq, "slide_index": idx,
                "start": pd.Timestamp(stamps[i]), "duration_s": capped, "expected_s": expected,
                "ratio_temps": float(np.clip(math.log(max(capped, 0.5) / expected), -4.0, 4.0)),
                "hors_page_s": away, "part_inactif": 0.0,
                "retour": int(prev_idx is not None and idx < prev_idx), "words": meta.get("words", 0),
                "kind": meta.get("kind", "slide"),
            })
            prev_idx, seq = idx, seq + 1
        session_rows.append({
            "session_id": sid, "user_id": user_id, "course_id": course_id, "start": t0, "end": t_end,
            "total_slides": total, "n_tab_hidden": int((types == "tab_hidden").sum()),
            "quiz_answered": len(quiz), "quiz_correct": int(sum(bool(q) for q in quiz)),
        })
    visits = pd.DataFrame(visit_rows)
    sessions = pd.DataFrame(session_rows)
    if visits.empty:
        return visits, sessions
    # Rythme personnel : vitesse habituelle de l'apprenant (temps passé ÷ temps attendu) sur ses visites
    # « propres » (ni autre onglet, ni inactivité). Un lecteur lent a donc droit à plus de temps sans
    # bouger la souris avant d'être compté inactif ; sans visite propre, rythme moyen (1).
    clean = visits[(visits["hors_page_s"] == 0) & (visits["_idle_raw"] == 0) & (visits["kind"] != "quiz")]
    speed = (clean["duration_s"] / clean["expected_s"]).groupby(clean["user_id"]).median()
    speed = speed.clip(lower=1.0, upper=4.0)
    factor = visits["user_id"].map(speed).fillna(1.0) * common.IDLE_PERSONAL if common.IDLE_PERSONAL else 0.0
    grace = np.maximum(grace_factor, factor) * visits["expected_s"]
    inactive = []
    for sid, t0, t1, g, raw, cap in zip(visits["session_id"], visits["_t0"], visits["_t1"], grace,
                                        visits["_idle_raw"], visits["duration_s"]):
        if raw <= 0:
            inactive.append(0.0)
            continue
        start = t0 + np.timedelta64(int(g * 1000), "ms")
        inactive.append(min(_overlap_s(idle_by_session[sid], max(t0, start), t1), cap))
    visits["part_inactif"] = np.where(visits["duration_s"] > 0, np.array(inactive) / visits["duration_s"], 0.0)
    visits["vitesse_perso"] = visits["user_id"].map(speed).fillna(1.0)
    return visits.drop(columns=["_t0", "_t1", "_idle_raw"]), sessions
