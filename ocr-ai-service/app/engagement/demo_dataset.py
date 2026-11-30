# -*- coding: utf-8 -*-
"""Jeu de TEST étiqueté pour évaluer les modèles d'engagement sur les VRAIS cours de la plateforme.

Pourquoi : sur de vrais apprenants, on ne sait pas s'ils étaient attentifs ; on ne peut donc pas
mesurer si le modèle a raison. Ce module fabrique des apprenants de test dont on connaît la vérité
(attentif / distrait sur CHAQUE diapositive, type d'apprenant), sur la structure réelle des cours
(nombre de diapositives, nombre de mots de chaque diapositive, diapositives de quiz), lue dans la
table learning_events.

Ce jeu de test est volontairement DIFFÉRENT de la simulation qui sert à l'entraînement
(app/engagement/simulate.py) : vrais cours, vitesse de lecture propre à chaque apprenant, et un type
absent de l'entraînement, le « lecteur lent » qui lit attentivement sans toucher la souris (piège
connu : l'inactivité de plus de 60 s est enregistrée alors qu'il lit). On mesure ainsi si les
modèles se généralisent, pas s'ils retrouvent ce qu'on leur a appris.

Tout est marqué comme démonstration :
  - identifiants de séance « demo-… », apprenants 900001, 900002… (« Démo n° … » dans le backoffice) ;
  - suppression en une commande (--supprimer) ou en SQL :
        DELETE FROM learning_events WHERE session_id LIKE 'demo-%';

Commandes (dans ocr-ai-service, .venv activé) :
    python -m app.engagement.demo_dataset generer               # CSV + vérité dans data/engagement/demo/
    python -m app.engagement.demo_dataset evaluer               # entraîne sur la simulation, teste ici
    python -m app.engagement.demo_dataset inserer               # ajoute le jeu dans learning_events
    python -m app.engagement.demo_dataset supprimer             # retire le jeu de learning_events
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

from app.engagement.common import COMPLETED_PROGRESS, MODELS_DIR, SEED, expected_seconds

DEMO_DIR = Path("data/engagement/demo")
DEMO_PREFIX = "demo-"
DEMO_USER_START = 900_001

# type d'apprenant -> (part, P(attentif -> distrait), P(distrait -> attentif), comportements quand distrait,
#                      diapositives par séance, jours entre séances, P(abandon après une séance))
TYPES = {
    "attentif":         (0.25, 0.04, 0.70, {"survol": 0.5, "onglet": 0.3, "inactif": 0.2}, (8, 16), (1, 3), 0.03),
    "lecteur_lent":     (0.15, 0.04, 0.70, {"survol": 0.3, "onglet": 0.4, "inactif": 0.3}, (5, 10), (1, 4), 0.05),
    "survoleur":        (0.20, 0.45, 0.25, {"survol": 0.9, "onglet": 0.05, "inactif": 0.05}, (12, 30), (1, 4), 0.06),
    "distrait_onglets": (0.20, 0.30, 0.30, {"survol": 0.15, "onglet": 0.75, "inactif": 0.10}, (5, 12), (1, 5), 0.10),
    "inactif":          (0.10, 0.30, 0.30, {"survol": 0.10, "onglet": 0.15, "inactif": 0.75}, (4, 10), (2, 6), 0.20),
    "decrocheur":       (0.10, 0.20, 0.30, {"survol": 0.40, "onglet": 0.35, "inactif": 0.25}, (6, 10), (2, 6), 0.50),
}
# profil attendu (K-means) pour chaque type : sert seulement au tableau croisé de l'évaluation
EXPECTED_PROFILE = {"attentif": "attentif", "lecteur_lent": "attentif", "survoleur": "survol",
                    "distrait_onglets": "onglets", "inactif": "inactif", "decrocheur": "variable"}


# ── structure des vrais cours ─────────────────────────────────────────────────
def course_structure(events: pd.DataFrame) -> dict[int, list[tuple[int, str]]]:
    """{course_id: [(mots, type), …] pour chaque diapositive 0..n-1}, d'après les vraies séances."""
    ev = events[~events["session_id"].str.startswith(DEMO_PREFIX)]
    out = {}
    for cid, g in ev.groupby("course_id"):
        totals = [m.get("total_slides") for t, m in zip(g["event_type"], g["meta"])
                  if t == "course_open" and m.get("total_slides")]
        opens = g[g["event_type"] == "slide_open"]
        seen: dict[int, tuple[int, str]] = {}
        for idx, m in zip(opens["slide_index"], opens["meta"]):
            if pd.notna(idx) and m.get("words") is not None:
                seen[int(idx)] = (int(m["words"]), str(m.get("kind", "slide")))
        if not totals or not seen:
            continue
        n = int(max(totals))
        median = int(np.median([w for w, _ in seen.values()]))
        out[int(cid)] = [seen.get(i, (median, "slide")) for i in range(n)]
    return out


# ── génération ────────────────────────────────────────────────────────────────
def generate(courses: dict[int, list[tuple[int, str]]], n_users: int = 40, days: int = 60,
             now: pd.Timestamp | None = None, seed: int = 2026) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Renvoie (events, truth). truth : une ligne par diapositive vue (même ordre que les visites)."""
    if not courses:
        raise SystemExit("Aucun cours avec des diapositives dans learning_events : ouvre au moins un cours "
                         "sur la plateforme avant de générer le jeu de test.")
    rng = np.random.default_rng(seed)
    now = (now or pd.Timestamp.now()).floor("s")
    start = now - pd.Timedelta(days=days)
    names = list(TYPES)
    probs = np.array([TYPES[t][0] for t in names])
    ev_rows, truth_rows = [], []
    course_ids = list(courses)

    for u in range(n_users):
        user_id = DEMO_USER_START + u
        ltype = names[rng.choice(len(names), p=probs / probs.sum())]
        _, p_ad, p_da, modes, span, gap, p_quit = TYPES[ltype]
        speed = float(rng.lognormal(0.0, 0.25))           # vitesse de lecture propre à l'apprenant
        if ltype == "lecteur_lent":
            speed = float(rng.uniform(1.6, 2.6))
        k = int(rng.integers(1, min(3, len(course_ids)) + 1))
        for cid in rng.choice(course_ids, size=k, replace=False):
            slides = courses[int(cid)]
            n = len(slides)
            day = float(rng.uniform(0, days * 0.8))
            pos, n_sess, states_seen = 0, 0, []
            while pos < n:
                n_sess += 1
                t = start + pd.Timedelta(days=day) + pd.Timedelta(hours=float(rng.uniform(8, 21)))
                if t >= now - pd.Timedelta(hours=1):
                    break
                sid = f"{DEMO_PREFIX}{user_id}-{int(cid)}-{n_sess}-{int(rng.integers(1_000_000)):06d}"
                ev_rows.append((user_id, int(cid), sid, "course_open", None, t, {"total_slides": n}))
                fatigue = 1.0 + (0.7 * (n_sess - 1) if ltype == "decrocheur" else 0.0)
                length = max(2, int(rng.integers(span[0], span[1] + 1) / fatigue))
                state, seq = ("A" if rng.random() < 0.85 else "D"), 0
                for _ in range(length):
                    if pos >= n:
                        break
                    words, kind = slides[pos]
                    e = expected_seconds(words)
                    ev_rows.append((user_id, int(cid), sid, "slide_open", pos, t, {"words": words, "kind": kind}))
                    if state == "A":
                        behaviour = "lecture"
                        dur = e * speed * float(rng.lognormal(0.0, 0.30))
                        # lit sans toucher la souris : inactivité enregistrée au-delà de 60 s
                        if ltype == "lecteur_lent" and dur > 60 and rng.random() < 0.7:
                            behaviour = "lecture_sans_souris"
                            ev_rows.append((user_id, int(cid), sid, "idle_start", None, t + pd.Timedelta(seconds=60), {}))
                            ev_rows.append((user_id, int(cid), sid, "idle_end", None,
                                            t + pd.Timedelta(seconds=dur - 0.5), {}))
                    else:
                        behaviour = str(rng.choice(list(modes), p=np.array(list(modes.values()))))
                        if behaviour == "survol":
                            dur = max(0.8, e * float(rng.lognormal(-1.8, 0.5)))
                        elif behaviour == "onglet":
                            read = e * float(rng.lognormal(-0.4, 0.4))
                            away = float(rng.lognormal(np.log(90), 0.7))
                            t_hide = t + pd.Timedelta(seconds=read)
                            ev_rows.append((user_id, int(cid), sid, "tab_hidden", None, t_hide, {}))
                            ev_rows.append((user_id, int(cid), sid, "tab_visible", None,
                                            t_hide + pd.Timedelta(seconds=away), {}))
                            dur = read + away + float(rng.uniform(1, 4))
                        else:  # inactif
                            read = e * float(rng.lognormal(-0.3, 0.4))
                            idle = float(rng.uniform(70, 300))
                            t_idle = t + pd.Timedelta(seconds=read + 60)
                            ev_rows.append((user_id, int(cid), sid, "idle_start", None, t_idle, {}))
                            ev_rows.append((user_id, int(cid), sid, "idle_end", None,
                                            t_idle + pd.Timedelta(seconds=idle - 60), {}))
                            dur = read + idle + float(rng.uniform(1, 3))
                    if kind == "quiz":
                        frac = (sum(s == "A" for s in states_seen) + 1) / (len(states_seen) + 2)
                        for q in range(3):
                            ok = bool(rng.random() < 0.3 + 0.65 * frac)
                            ev_rows.append((user_id, int(cid), sid, "quiz_answer", pos,
                                            t + pd.Timedelta(seconds=dur * (q + 1) / 4), {"question": q, "correct": ok}))
                    truth_rows.append({"session_id": sid, "user_id": user_id, "course_id": int(cid), "seq": seq,
                                       "slide_index": pos, "etat_vrai": state, "comportement": behaviour,
                                       "type_apprenant": ltype})
                    states_seen.append(state)
                    seq += 1
                    pos += 1
                    t = t + pd.Timedelta(seconds=float(dur))
                    p_switch = p_ad * fatigue if state == "A" else p_da
                    if rng.random() < min(0.9, p_switch):
                        state = "D" if state == "A" else "A"
                ev_rows.append((user_id, int(cid), sid, "course_leave", None, t + pd.Timedelta(seconds=1), {}))
                if pos < n and rng.random() < p_quit:
                    break
                day += float(rng.uniform(gap[0], gap[1] + 1))
    events = pd.DataFrame(ev_rows, columns=["user_id", "course_id", "session_id", "event_type", "slide_index", "ts", "meta"])
    events["slide_index"] = events["slide_index"].astype("Int64")
    events["ts"] = pd.to_datetime(events["ts"]).dt.round("ms")
    events = events.sort_values(["session_id", "ts"], kind="stable").reset_index(drop=True)
    return events, pd.DataFrame(truth_rows)


def save(events: pd.DataFrame, truth: pd.DataFrame) -> None:
    DEMO_DIR.mkdir(parents=True, exist_ok=True)
    events.assign(meta=events["meta"].map(lambda m: json.dumps(m) if m else "")).to_csv(
        DEMO_DIR / "demo_events.csv", index=False)
    truth.to_csv(DEMO_DIR / "demo_truth.csv", index=False)


def load_saved() -> tuple[pd.DataFrame, pd.DataFrame]:
    from app.engagement.events import from_csv
    path = DEMO_DIR / "demo_events.csv"
    if not path.exists():
        raise SystemExit("Jeu de test absent : lance d'abord  python -m app.engagement.demo_dataset generer")
    return from_csv(str(path)), pd.read_csv(DEMO_DIR / "demo_truth.csv")


# ── MySQL ─────────────────────────────────────────────────────────────────────
def _connect():
    from urllib.parse import unquote, urlparse
    import os
    import pymysql
    from app.engagement.events import _url_from_settings
    url = os.getenv("ENGAGEMENT_DB_URL") or _url_from_settings()
    if not url:
        raise SystemExit("ENGAGEMENT_DB_URL absent du fichier .env")
    u = urlparse(url.replace("mysql+pymysql://", "mysql://"))
    return pymysql.connect(host=u.hostname or "localhost", port=u.port or 3306, user=unquote(u.username or "root"),
                           password=unquote(u.password or ""), database=u.path.lstrip("/"), charset="utf8mb4")


def insert(events: pd.DataFrame) -> int:
    now = pd.Timestamp.now().strftime("%Y-%m-%d %H:%M:%S")
    rows = [(int(r.user_id), int(r.course_id), r.session_id, r.event_type,
             None if pd.isna(r.slide_index) else int(r.slide_index),
             pd.Timestamp(r.ts).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3],
             json.dumps(r.meta) if r.meta else None, now) for r in events.itertuples()]
    conn = _connect()
    try:
        with conn.cursor() as cur:
            cur.executemany("INSERT INTO learning_events (user_id, course_id, session_id, event_type, slide_index, "
                            "ts, meta, received_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)", rows)
        conn.commit()
    finally:
        conn.close()
    return len(rows)


def delete() -> int:
    conn = _connect()
    try:
        with conn.cursor() as cur:
            n = cur.execute("DELETE FROM learning_events WHERE session_id LIKE 'demo-%%'")
        conn.commit()
    finally:
        conn.close()
    return int(n)


# ── évaluation ────────────────────────────────────────────────────────────────
def evaluate(events: pd.DataFrame, truth: pd.DataFrame, seed: int = SEED) -> dict:
    """Entraîne HMM et K-means sur la SIMULATION (données d'entraînement), puis les applique au
    jeu de test : aucune donnée de test n'est vue pendant l'entraînement."""
    from sklearn.metrics import adjusted_rand_score
    from app.engagement import attention, profiles
    from app.engagement.events import load
    from app.engagement.features import session_features, slide_features
    from app.engagement.sessions import build_visits

    t0 = time.time()
    sim_events, _, _ = load("simulation", n_users=240, seed=7)
    sv, ss = build_visits(sim_events)
    hmm = attention.fit(slide_features(sv), seed=seed)
    prof = profiles.fit(session_features(sv, ss), seed=seed)

    visits, sessions = build_visits(events)
    slides = slide_features(visits)
    decoded = attention.decode(hmm, slides)
    decoded["regle"] = attention.rule_baseline(decoded)
    merged = decoded.merge(truth, on=["session_id", "seq"], how="inner", suffixes=("", "_vrai"))
    merged = merged[merged["slide_index"] == merged["slide_index_vrai"]]
    y = (merged["etat_vrai"] == "D").to_numpy()

    def scores(pred: np.ndarray) -> dict:
        tp, fp, fn = np.sum(pred & y), np.sum(pred & ~y), np.sum(~pred & y)
        p, r = tp / max(tp + fp, 1), tp / max(tp + fn, 1)
        return {"exactitude": float((pred == y).mean()), "precision_distrait": float(p),
                "rappel_distrait": float(r), "f1_distrait": float(2 * p * r / max(p + r, 1e-9))}

    hmm_pred = (merged["etat"] == "D").to_numpy()
    rule_pred = merged["regle"].to_numpy().astype(bool)
    by_behaviour = []
    for b, g in merged.groupby("comportement"):
        truth_d = (g["etat_vrai"] == "D").to_numpy()
        by_behaviour.append({"comportement": b, "n": int(len(g)), "verite": "distrait" if truth_d.all() else "attentif",
                             "hmm_correct": float(((g["etat"] == "D").to_numpy() == truth_d).mean()),
                             "regle_correcte": float((g["regle"].to_numpy().astype(bool) == truth_d).mean())})

    sfeat = session_features(visits, sessions)
    assigned = profiles.assign(prof, sfeat)
    stype = truth.groupby("session_id")["type_apprenant"].first()
    assigned["type_apprenant"] = assigned["session_id"].map(stype)
    assigned = assigned.dropna(subset=["type_apprenant"])
    table = pd.crosstab(assigned["type_apprenant"], assigned["profil"])
    expected = assigned["type_apprenant"].map(EXPECTED_PROFILE)
    found = assigned["profil"].map(_profile_key)
    checked = expected != "variable"            # le décrocheur change de comportement : pas de profil attendu
    agreement = float((expected[checked] == found[checked]).mean()) if checked.any() else float("nan")
    return {
        "n_apprenants": int(truth["user_id"].nunique()), "n_seances": int(truth["session_id"].nunique()),
        "n_diapositives": int(len(merged)), "part_distrait_reelle": float(y.mean()),
        "cours": sorted(int(c) for c in truth["course_id"].unique()),
        "attention": {"hmm": scores(hmm_pred), "regle_simple": scores(rule_pred),
                      "etats_hmm": hmm["names"], "par_comportement": by_behaviour},
        "profils": {"k": int(prof["k"]), "ari_types": float(adjusted_rand_score(assigned["type_apprenant"],
                                                                                 assigned["profil"])),
                    "accord_profil_attendu": agreement, "tableau": table.to_dict("index")},
        "secondes": round(time.time() - t0, 1),
    }


def _profile_key(name: str) -> str:
    """Nom de profil K-means -> attentif / survol / onglets / inactif (d'après les mots du nom)."""
    n = str(name).lower()
    if "onglet" in n or "distrait" in n:
        return "onglets"
    if "survol" in n:
        return "survol"
    if "inactif" in n:
        return "inactif"
    if "attentif" in n or "lecteur" in n:
        return "attentif"
    return "autre"


def write_report(r: dict) -> Path:
    a, p = r["attention"], r["profils"]
    L = ["# Évaluation sur le jeu de test étiqueté (vrais cours, apprenants de test)", "",
         f"{r['n_apprenants']} apprenants de test · {r['n_seances']} séances · {r['n_diapositives']} diapositives "
         f"({100 * r['part_distrait_reelle']:.0f} % réellement distraites) · cours {r['cours']}.", "",
         "Les modèles sont entraînés sur la simulation (app/engagement/simulate.py) puis appliqués à ce jeu "
         "de test, qui n'a jamais été vu à l'entraînement et suit d'autres règles : vrais cours, vitesse de "
         "lecture propre à chaque apprenant, « lecteur lent » qui lit sans toucher la souris.", "",
         "⚠ Ce jeu est généré : il mesure si les modèles retrouvent des comportements connus, pas la "
         "performance sur de vrais apprenants.", "",
         "## Attention (HMM) contre la règle simple", "",
         "| Méthode | Exactitude | Précision distrait | Rappel distrait | F1 distrait |", "|---|---|---|---|---|"]
    for name, key in (("HMM", "hmm"), ("Règle simple", "regle_simple")):
        x = a[key]
        L.append(f"| {name} | {x['exactitude']:.3f} | {x['precision_distrait']:.3f} | "
                 f"{x['rappel_distrait']:.3f} | {x['f1_distrait']:.3f} |")
    L += ["", "Taux de bonnes réponses selon le comportement réel :", "",
          "| Comportement | Vérité | Diapositives | HMM | Règle simple |", "|---|---|---|---|---|"]
    for b in a["par_comportement"]:
        L.append(f"| {b['comportement']} | {b['verite']} | {b['n']} | {100 * b['hmm_correct']:.0f} % | "
                 f"{100 * b['regle_correcte']:.0f} % |")
    cols = sorted({c for row in p["tableau"].values() for c in row})
    L += ["", "## Profils (K-means)", "",
          f"k = {p['k']} ; séances classées dans le profil attendu : **{100 * p['accord_profil_attendu']:.0f} %** "
          "(décrocheurs exclus : leur comportement change d'une séance à l'autre) ; "
          f"ARI avec les vrais types : {p['ari_types']:.2f} (1 = parfait, 0 = hasard).", "",
          "| Type réel | " + " | ".join(cols) + " |", "|---|" + "---|" * len(cols)]
    for t, row in p["tableau"].items():
        L.append(f"| {t} | " + " | ".join(str(row.get(c, 0)) for c in cols) + " |")
    out = MODELS_DIR / "demo_evaluation.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(L), encoding="utf-8")
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description="Jeu de test étiqueté (démonstration) pour le module d'engagement.")
    ap.add_argument("action", choices=["generer", "evaluer", "inserer", "supprimer"])
    ap.add_argument("--apprenants", type=int, default=40)
    ap.add_argument("--jours", type=int, default=60)
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--source", default="mysql", help="d'où lire la structure des cours (mysql ou un CSV)")
    a = ap.parse_args()

    if a.action == "supprimer":
        print(f"[demo] {delete()} événements de démonstration supprimés de learning_events")
        return
    if a.action == "generer":
        from app.engagement.events import load
        real, _, _ = load(a.source)
        courses = course_structure(real)
        events, truth = generate(courses, n_users=a.apprenants, days=a.jours, seed=a.seed)
        save(events, truth)
        print(f"[demo] {len(events)} événements, {events.session_id.nunique()} séances, "
              f"{events.user_id.nunique()} apprenants, cours {sorted(courses)} -> {DEMO_DIR}")
        print("[demo] types : " + ", ".join(f"{k} {v}" for k, v in
                                            truth.groupby('user_id')['type_apprenant'].first().value_counts().items()))
        return
    events, truth = load_saved()
    if a.action == "inserer":
        print(f"[demo] {insert(events)} événements ajoutés à learning_events "
              "(séances demo-… ; retrait : python -m app.engagement.demo_dataset supprimer)")
        return
    r = evaluate(events, truth)
    out = write_report(r)
    h, g = r["attention"]["hmm"], r["attention"]["regle_simple"]
    print(f"[demo] attention : HMM exactitude {h['exactitude']:.3f}, F1 distrait {h['f1_distrait']:.3f} "
          f"| règle simple exactitude {g['exactitude']:.3f}, F1 {g['f1_distrait']:.3f}")
    print(f"[demo] profils : k = {r['profils']['k']}, profil attendu retrouvé dans "
          f"{100 * r['profils']['accord_profil_attendu']:.0f} % des séances (ARI {r['profils']['ari_types']:.2f})")
    print(f"[demo] rapport -> {out}")


if __name__ == "__main__":
    main()
