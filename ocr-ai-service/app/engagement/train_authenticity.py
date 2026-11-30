# -*- coding: utf-8 -*-
"""Indice d'authenticité : évaluation des 3 méthodes, choix du modèle, rapport et résultats.

    python -m app.engagement.train_authenticity                    # évaluation sur simulation (vérité connue)
    python -m app.engagement.train_authenticity --source mysql     # + indice des vraies formations Wifak

Protocole (simulation, authenticity_sim.py) :
  - 3 proportions de formations bâclées (5 %, 10 %, 20 %) × 5 simulations (graines différentes) ;
  - séparation PAR APPRENANT : 50 % des apprenants pour entraîner (sans étiquettes) et choisir le
    seuil d'alerte (avec étiquettes), 50 % jamais vus pour mesurer ;
  - métriques : PR AUC (principale, classes rares), ROC AUC, rappel et précision au seuil,
    fausses alertes sur les experts rapides, stabilité (Spearman entre deux entraînements) ;
  - IC 95 % par bootstrap et écart apparié au meilleur modèle contre les règles (10 %, 5 graines).
Sorties : models/engagement/authenticity.joblib, authenticity_report.md, figures/authenticite_*.png,
          results/authenticity.json (vraies formations, si --source mysql ou csv).
"""
from __future__ import annotations

import argparse
import time
from datetime import datetime

import joblib
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.metrics import average_precision_score, precision_recall_curve, roc_auc_score

from app.engagement import attention
from app.engagement import authenticity as A
from app.engagement.authenticity_sim import simulate_authenticity
from app.engagement.common import MODELS_DIR, RESULTS_DIR, write_json
from app.engagement.events import load, normalize
from app.engagement.features import slide_features
from app.engagement.sessions import build_visits

PROPS = (0.05, 0.10, 0.20)
N_REPS = 5
N_USERS = 600
MIN_PRECISION = 0.8
COLORS = {"regles": "#9AA0A6", "isolation_forest": "#1C4E8B", "lof": "#CF293E"}


def signals_from_events(events: pd.DataFrame, n_states: int | None = 4):
    visits, _ = build_visits(events)
    sf = slide_features(visits)
    bundle = attention.fit(sf, n_states=n_states)
    decoded = attention.decode(bundle, sf)
    return A.compute_signals(events, decoded)


def _split_users(sig: pd.DataFrame, rng) -> np.ndarray:
    users = sig["user_id"].unique()
    test_users = set(rng.choice(users, size=len(users) // 2, replace=False).tolist())
    return sig["user_id"].isin(test_users).to_numpy()


def evaluate_once(prop: float, seed: int, log=print) -> dict:
    events, labels = simulate_authenticity(N_USERS, prop_bacle=prop, seed=seed)
    sig = signals_from_events(normalize(events)).merge(labels, on=["user_id", "course_id"], how="inner")
    test = _split_users(sig, np.random.default_rng(seed))
    tr, te = sig[~test].reset_index(drop=True), sig[test].reset_index(drop=True)
    ytr, yte = tr["bacle"].to_numpy(), te["bacle"].to_numpy()
    out = {"prop": prop, "seed": seed, "n_test": len(te), "n_bacle_test": int(yte.sum()), "base_rate": float(yte.mean()),
           "methods": {}, "test": te[["user_id", "course_id", "groupe", "mode", "bacle"]].copy()}
    for m in A.METHODS:
        b = A.fit(tr, m, seed=seed)
        s_tr, s_te = A.score(b, tr, in_sample=True), A.score(b, te)
        thr = A.choose_threshold(s_tr, ytr, MIN_PRECISION)
        alert = s_te >= thr
        tp = int((alert & (yte == 1)).sum())
        experts = (te["groupe"] == "expert").to_numpy()
        # stabilité : deux entraînements sur deux sous-échantillons (80 %) différents de l'entraînement
        r = np.random.default_rng(seed + 99)
        sub1 = tr.sample(frac=0.8, random_state=int(r.integers(1e6)))
        sub2 = tr.sample(frac=0.8, random_state=int(r.integers(1e6)))
        stab = spearmanr(A.score(A.fit(sub1, m, seed=seed + 1), te), A.score(A.fit(sub2, m, seed=seed + 2), te))[0]
        out["methods"][m] = {
            "pr_auc": float(average_precision_score(yte, s_te)), "roc_auc": float(roc_auc_score(yte, s_te)),
            "rappel": tp / max(int(yte.sum()), 1), "precision": tp / max(int(alert.sum()), 1),
            "alertes": int(alert.sum()), "fausses_alertes_experts": float(alert[experts].mean()) if experts.any() else np.nan,
            "stabilite": float(stab) if np.isfinite(stab) else 1.0,
            "rappel_par_mode": {md: float(alert[(te["mode"] == md).to_numpy()].mean())
                                for md in ("cocheur", "sauteur", "absent")
                                if ((te["mode"] == md) & (te["bacle"] == 1)).any()},
        }
        out["test"][f"indice_{m}"] = A.to_index(b, s_te)
        out["test"][f"alerte_{m}"] = alert
    log(f"  {prop:.0%} graine {seed} : " + " · ".join(
        f"{A.METHOD_LABELS[m]} PR AUC {out['methods'][m]['pr_auc']:.3f}" for m in A.METHODS))
    return out


def _boot(y, s, n=1000, seed=0):
    rng = np.random.default_rng(seed)
    vals = []
    for _ in range(n):
        i = rng.integers(0, len(y), len(y))
        if y[i].sum() == 0 or y[i].sum() == len(i):
            continue
        vals.append(average_precision_score(y[i], s[i]))
    return np.percentile(vals, [2.5, 97.5])


def _paired(y, a, b, n=2000, seed=0):
    rng = np.random.default_rng(seed)
    d = []
    for _ in range(n):
        i = rng.integers(0, len(y), len(y))
        if y[i].sum() == 0:
            continue
        d.append(average_precision_score(y[i], a[i]) - average_precision_score(y[i], b[i]))
    return float(np.mean(d)), *np.percentile(d, [2.5, 97.5])


def figures(runs, pooled, best, fig_dir):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig_dir.mkdir(parents=True, exist_ok=True)
    paths = {}
    y = pooled["bacle"].to_numpy()
    # 1. courbes précision-rappel (10 %, 5 graines regroupées, score = indice)
    fig, ax = plt.subplots(figsize=(6.4, 4.6))
    for m in A.METHODS:
        p, r, _ = precision_recall_curve(y, -pooled[f"indice_{m}"].to_numpy())
        ax.plot(r, p, color=COLORS[m], lw=2.2 if m == best else 1.4,
                label=f"{A.METHOD_LABELS[m]} (PR AUC {average_precision_score(y, -pooled[f'indice_{m}']):.2f})")
    ax.axhline(y.mean(), ls="--", color="#BBB", lw=1, label=f"Hasard ({y.mean():.2f})")
    ax.set_xlabel("Rappel (part des formations bâclées retrouvées)"); ax.set_ylabel("Précision (part d'alertes justes)")
    ax.set_title("Formations bâclées : précision et rappel (10 % bâclées)", loc="left", fontsize=11)
    ax.legend(frameon=False, fontsize=8.5); ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout(); paths["pr"] = fig_dir / "authenticite_pr.png"; fig.savefig(paths["pr"], dpi=150); plt.close(fig)
    # 2. PR AUC selon la proportion de bâcleurs
    fig, ax = plt.subplots(figsize=(6.4, 4.8))
    for j, m in enumerate(A.METHODS):
        mean, lo, hi = [], [], []
        for p in PROPS:
            v = [r["methods"][m]["pr_auc"] for r in runs if r["prop"] == p]
            mean.append(np.mean(v)); lo.append(np.mean(v) - min(v)); hi.append(max(v) - np.mean(v))
        x = np.arange(len(PROPS)) + (j - 1) * 0.22
        ax.bar(x, mean, width=0.2, color=COLORS[m], yerr=[lo, hi], capsize=3, label=A.METHOD_LABELS[m])
    ax.plot(np.arange(len(PROPS)), PROPS, "k_", ms=28, mew=1.5, label="Hasard (= part de bâclées)")
    ax.set_xticks(np.arange(len(PROPS))); ax.set_xticklabels([f"{p:.0%} bâclées" for p in PROPS])
    ax.set_ylim(0, 1.05); ax.set_ylabel("PR AUC (moyenne, min-max sur 5 simulations)")
    ax.set_title("La méthode reste fiable quand la part de bâcleurs change", loc="left", fontsize=11)
    ax.legend(frameon=False, fontsize=8.5, loc="upper center", bbox_to_anchor=(0.5, -0.1), ncol=2)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout(); paths["props"] = fig_dir / "authenticite_proportions.png"; fig.savefig(paths["props"], dpi=150); plt.close(fig)
    # 3. indice par groupe
    order = ["attentif", "distrait", "survoleur", "expert", "absent", "sauteur", "cocheur"]
    order = [o for o in order if o in set(pooled["mode"])]
    fig, ax = plt.subplots(figsize=(7.2, 4.2))
    data = [pooled.loc[pooled["mode"] == o, f"indice_{best}"].to_numpy() for o in order]
    bp = ax.boxplot(data, patch_artist=True, widths=0.55, showfliers=False)
    for patch, o in zip(bp["boxes"], order):
        patch.set_facecolor("#F3C7CD" if o in ("absent", "sauteur", "cocheur") else ("#CFE0F5" if o == "expert" else "#E8EAED"))
    ax.set_xticklabels([o + ("\n(bâclé)" if o in ("absent", "sauteur", "cocheur") else "") for o in order], fontsize=9)
    ax.set_ylabel("Indice d'authenticité (0-100)")
    ax.set_title(f"Indice par comportement ({A.METHOD_LABELS[best]}, apprenants jamais vus)", loc="left", fontsize=11)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout(); paths["groupes"] = fig_dir / "authenticite_groupes.png"; fig.savefig(paths["groupes"], dpi=150); plt.close(fig)
    return paths


def score_real(source: str, final: dict | None = None, log=print):
    """Indice des VRAIES formations : la méthode retenue (authenticity.joblib) est ré-entraînée sur les
    formations de la plateforme (sans étiquettes) ; le seuil d'alerte (indice) vient de la simulation.
    Écrit results/authenticity.json (lu par l'API). Renvoie le tableau, ou None si trop peu de données."""
    if final is None:
        path = MODELS_DIR / "authenticity.joblib"
        if not path.exists():
            raise SystemExit("Modèle absent : lance d'abord python -m app.engagement.train_authenticity")
        final = joblib.load(path)
    log(f"Vraies formations ({source})")
    ev, _, _ = load(source)
    rsig = signals_from_events(ev, n_states=None)
    meta = {"methode": final["method"], "indice_alerte": final["alert_index"], "date": datetime.now().isoformat(),
            "source": source, "n_formations": int(len(rsig))}
    if len(rsig) < 5:
        log("   moins de 5 formations terminées : indice non calculé")
        write_json(RESULTS_DIR / "authenticity.json", {**meta, "formations": [],
                                                       "message": "Moins de 5 formations terminées : indice non calculé."})
        return None
    rb = A.fit(rsig, final["method"], seed=42)
    rs = A.score(rb, rsig, in_sample=True)
    ridx = A.to_index(rb, rs)
    rows = []
    for (_, row), ix in zip(rsig.iterrows(), ridx):
        rows.append({"user_id": int(row["user_id"]), "course_id": int(row["course_id"]),
                     "indice": round(float(ix), 1), "niveau": A.level(ix, final["alert_index"]),
                     "raisons": A.reasons(rb, row), "fin_quiz": row.get("fin_quiz"),
                     **{s: round(float(row[s]), 4) for s in A.SIGNALS}})
    real = pd.DataFrame(rows).sort_values("indice")
    write_json(RESULTS_DIR / "authenticity.json", {**meta, "formations": real.to_dict(orient="records")})
    log(f"   {len(real)} formations, {int((real['niveau'] == 'douteux').sum())} douteuses -> {RESULTS_DIR / 'authenticity.json'}")
    return real


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source", default=None, help="mysql ou fichier CSV : calcule aussi l'indice des vraies formations")
    ap.add_argument("--reps", type=int, default=N_REPS)
    a = ap.parse_args()
    t0 = time.time()
    print("1. Évaluation sur simulation (vérité connue)")
    runs = [evaluate_once(p, 7 + k) for p in PROPS for k in range(a.reps)]

    # résumé par proportion et par méthode
    summary = {}
    for p in PROPS:
        for m in A.METHODS:
            rs = [r["methods"][m] for r in runs if r["prop"] == p]
            summary[(p, m)] = {k: float(np.nanmean([x[k] for x in rs])) for k in
                               ("pr_auc", "roc_auc", "rappel", "precision", "fausses_alertes_experts", "stabilite")}
            summary[(p, m)]["pr_min"] = min(x["pr_auc"] for x in rs)
            summary[(p, m)]["pr_max"] = max(x["pr_auc"] for x in rs)
    best = max(("isolation_forest", "lof"), key=lambda m: summary[(0.10, m)]["pr_auc"])
    pooled = pd.concat([r["test"] for r in runs if r["prop"] == 0.10], ignore_index=True)
    y = pooled["bacle"].to_numpy()
    ci = {m: _boot(y, -pooled[f"indice_{m}"].to_numpy()) for m in A.METHODS}
    gain = _paired(y, -pooled[f"indice_{best}"].to_numpy(), -pooled["indice_regles"].to_numpy())
    modes = {m: {md: float(np.mean([r["methods"][m]["rappel_par_mode"].get(md, np.nan) for r in runs if r["prop"] == 0.10]))
                 for md in ("cocheur", "sauteur", "absent")} for m in A.METHODS}
    print(f"   -> méthode retenue : {A.METHOD_LABELS[best]}")

    print("2. Modèle final (simulation 10 %, toutes les formations)")
    events, labels = simulate_authenticity(N_USERS, prop_bacle=0.10, seed=7)
    sig = signals_from_events(normalize(events)).merge(labels, on=["user_id", "course_id"])
    final = A.fit(sig, best, seed=42)
    s_all = A.score(final, sig, in_sample=True)
    thr = A.choose_threshold(s_all, sig["bacle"].to_numpy(), MIN_PRECISION)
    alert_index = float(A.to_index(final, np.array([thr]))[0])
    final.update(threshold=thr, alert_index=alert_index, trained_on="simulation 10 %", created=datetime.now().isoformat())
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump(final, MODELS_DIR / "authenticity.joblib")
    examples = []
    idx = A.to_index(final, s_all)
    sig = sig.assign(indice=idx)
    for md in ("cocheur", "sauteur", "absent", "expert"):
        r = sig[sig["mode"] == md].sort_values("indice").head(1)
        if len(r):
            row = r.iloc[0]
            examples.append((md, float(row["indice"]), A.reasons(final, row)))

    real = score_real(a.source, final) if a.source else None

    paths = figures(runs, pooled, best, MODELS_DIR / "figures")
    write_report(summary, best, ci, gain, modes, alert_index, examples, real, paths, runs, time.time() - t0)
    write_eval_json(summary, best, ci, gain, modes, alert_index, runs)
    print(f"Terminé en {(time.time() - t0) / 60:.1f} min -> {MODELS_DIR / 'authenticity_report.md'}")


def write_eval_json(summary, best, ci, gain, modes, alert_index, runs):
    """Résultats de l'évaluation sur simulation, lus par le backoffice (GET /engagement/authenticity/evaluation)."""
    p0 = 0.10
    write_json(RESULTS_DIR / "authenticity_eval.json", {
        "date": datetime.now().isoformat(timespec="seconds"),
        "source": "simulation",
        "protocole": {"n_simulations": len(runs), "n_apprenants": N_USERS, "proportions": list(PROPS),
                      "proportion_principale": p0, "precision_min": MIN_PRECISION,
                      "separation": "par apprenant, 50 % entraînement / 50 % test jamais vu"},
        "methode_retenue": best,
        "hasard": p0,
        "methodes": [{"id": m, "label": A.METHOD_LABELS[m], "retenue": m == best,
                      "pr_auc": summary[(p0, m)]["pr_auc"], "ic": [float(ci[m][0]), float(ci[m][1])],
                      "roc_auc": summary[(p0, m)]["roc_auc"], "rappel": summary[(p0, m)]["rappel"],
                      "precision": summary[(p0, m)]["precision"],
                      "fausses_alertes_experts": summary[(p0, m)]["fausses_alertes_experts"],
                      "stabilite": summary[(p0, m)]["stabilite"],
                      "par_proportion": {f"{p:.2f}": summary[(p, m)]["pr_auc"] for p in PROPS}}
                     for m in A.METHODS],
        "gain_sur_regles": {"moyenne": float(gain[0]), "ic": [float(gain[1]), float(gain[2])],
                            "significatif": bool(gain[1] > 0)},
        "rappel_par_mode": modes[best],
        "indice_alerte": alert_index,
    })


def write_report(summary, best, ci, gain, modes, alert_index, examples, real, paths, runs, seconds):
    f = lambda x: f"{x:.3f}"
    pc = lambda x: f"{100 * x:.0f} %"
    L = ["# Indice d'authenticité des formations - rapport", "",
         "> Résultats sur SIMULATION (vérité connue) : ils valident la méthode, pas la plateforme réelle. "
         "La validation sur la vraie plateforme passe par l'expérience avec des collègues.", "",
         f"Protocole : {len(runs)} simulations ({N_USERS} apprenants chacune), 3 proportions de formations bâclées "
         f"(5, 10, 20 %), séparation par apprenant (50 % entraînement, 50 % test jamais vu). "
         f"Seuil d'alerte choisi sur l'entraînement pour une précision ≥ {MIN_PRECISION:.0%}. Durée : {seconds / 60:.1f} min.", "",
         f"## Résultat principal (10 % de formations bâclées, 5 simulations)", "",
         f"Méthode retenue : **{A.METHOD_LABELS[best]}** (meilleure PR AUC moyenne à 10 %).", "",
         "| Méthode | PR AUC | IC 95 % (test regroupé) | ROC AUC | Rappel au seuil | Précision au seuil | Fausses alertes experts | Stabilité |",
         "|---|---|---|---|---|---|---|---|"]
    for m in A.METHODS:
        s = summary[(0.10, m)]
        L.append(f"| {'**' + A.METHOD_LABELS[m] + '**' if m == best else A.METHOD_LABELS[m]} | {f(s['pr_auc'])} | "
                 f"[{f(ci[m][0])} ; {f(ci[m][1])}] | {f(s['roc_auc'])} | {pc(s['rappel'])} | {pc(s['precision'])} | "
                 f"{pc(s['fausses_alertes_experts'])} | {f(s['stabilite'])} |")
    L += ["", f"Hasard : PR AUC = part de formations bâclées (≈ 0,10). "
          f"Gain apparié de {A.METHOD_LABELS[best]} sur les règles (PR AUC) : {gain[0]:+.3f} "
          f"(IC 95 % {gain[1]:+.3f} ; {gain[2]:+.3f}) - "
          + ("significatif." if gain[1] > 0 else ("les règles font mieux." if gain[2] < 0 else "non significatif : à dire honnêtement.")), "",
          "## Selon la proportion de formations bâclées (PR AUC, moyenne et min-max sur 5 simulations)", "",
          "| Méthode | " + " | ".join(f"{p:.0%} bâclées" for p in PROPS) + " |", "|---|" + "---|" * len(PROPS)]
    for m in A.METHODS:
        L.append(f"| {A.METHOD_LABELS[m]} | " + " | ".join(
            f"{f(summary[(p, m)]['pr_auc'])} ({f(summary[(p, m)]['pr_min'])}-{f(summary[(p, m)]['pr_max'])})" for p in PROPS) + " |")
    L += ["", "## Rappel au seuil selon la façon de bâcler (10 %)", "",
          "| Méthode | Cocheur (fait défiler) | Sauteur (saute au quiz) | Absent (autre onglet / inactif) |", "|---|---|---|---|"]
    for m in A.METHODS:
        L.append(f"| {A.METHOD_LABELS[m]} | {pc(modes[m]['cocheur'])} | {pc(modes[m]['sauteur'])} | {pc(modes[m]['absent'])} |")
    L += ["", "## Exemples d'alertes expliquées (modèle final)", ""]
    for md, ix, rs in examples:
        L.append(f"- **{md}** - indice {ix:.0f} / 100 : " + ("; ".join(rs) if rs else "aucun signal anormal"))
    L += ["", f"Indice d'alerte du modèle final : une formation est **douteuse** si son indice ≤ {alert_index:.1f}, "
          "**à vérifier** si son indice ≤ 20, **fiable** au-delà. L'indice est la part des formations de référence "
          "au moins aussi suspectes (100 = tout à fait normal).", ""]
    if real is not None:
        L += [f"## Vraies formations de Wifak ({len(real)} formations terminées)", "",
              "Pas de vérité connue : l'indice est indicatif. Les 5 formations les plus suspectes :", "",
              "| Apprenant | Cours | Indice | Niveau | Raisons |", "|---|---|---|---|---|"]
        for _, r in real.head(5).iterrows():
            L.append(f"| {r['user_id']} | {r['course_id']} | {r['indice']:.0f} | {r['niveau']} | {'; '.join(r['raisons']) or '-'} |")
        L.append("")
    L += ["## Signaux utilisés", "", "| Signal | Suspect quand |", "|---|---|"]
    for s in A.SIGNALS:
        L.append(f"| {A.LABELS[s]} | {'élevé' if A.DIRECTION[s] > 0 else 'faible'} |")
    L += ["", "## Limites", "",
          "- La simulation reflète nos hypothèses sur la façon de bâcler : de vrais bâcleurs peuvent se comporter autrement. "
          "Les règles ont été écrites en connaissant ces hypothèses, ce qui les avantage.",
          "- Le nombre de voisins de LOF (35) a été fixé après un essai sur une simulation. LOF compare chaque formation "
          "à ses voisines : des bâcleurs qui se ressemblent forment un petit groupe dense et paraissent « normaux » "
          "entre eux, d'où ses mauvais résultats ici.",
          "- Sur Wifak, une réponse au quiz est définitive et le quiz ne se passe qu'une fois : « quiz refait sans relire » "
          "n'entre donc pas dans le modèle (il reste affiché dans les raisons). Changer d'onglet ou quitter la page "
          "termine le quiz : c'est aussi affiché comme raison.",
          "- Un apprenant qui laisse la page ouverte sans bouger n'est vu inactif qu'après 60 s : une partie de son absence compte comme lecture.",
          "- L'indice est RELATIF : il classe les formations entre elles. Sur une plateforme où personne ne bâcle, "
          "les formations les plus atypiques auront quand même un indice bas : c'est pourquoi l'indice signale "
          "des formations à examiner, sans jamais conclure seul.",
          "- L'indice signale, il ne sanctionne pas : la décision reste à l'administrateur.", "",
          "## Figures", ""] + [f"- `{p}`" for p in paths.values()]
    (MODELS_DIR / "authenticity_report.md").write_text("\n".join(L) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
