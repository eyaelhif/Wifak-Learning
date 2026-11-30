# -*- coding: utf-8 -*-
"""Entraîne tout le module d'engagement et écrit le rapport + les résultats lus par l'API.

    python -m app.engagement.train_engagement --source simulation     # apprenants simulés (vérité connue)
    python -m app.engagement.train_engagement --source mysql          # table learning_events (plateforme)
    python -m app.engagement.train_engagement --source export.csv     # export CSV de la table

Sorties (models/engagement/) :
  report.md, figures/*.png               rapport lisible (chiffres + graphiques)
  profiles.joblib, attention_hmm.json    modèles entraînés
  results/*.json                         résultats par séance, par cours et par apprenant (API)
"""
from __future__ import annotations

import argparse
import json
import time
from datetime import datetime

import joblib
import numpy as np
import pandas as pd

from app.engagement import attention, profiles, profiles_v2
from app.engagement.common import (MODELS_DIR, PROFILES_K, PROFILES_K_V2, PROFILES_LEVEL, PROFILES_V2, RESULTS_DIR,
                                   SEED, write_json)
from app.engagement.events import load
from app.engagement.features import session_features, slide_features
from app.engagement.sessions import build_visits

MIN_SESSIONS = 30


def _plt():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    return plt


def _figures(fig_dir, prof, assigned, att_bundle, decoded, slide_map) -> list[str]:
    plt = _plt()
    fig_dir.mkdir(parents=True, exist_ok=True)
    made = []
    colors = ["#1C4E8B", "#CF293E", "#2E8B57", "#E39B2D", "#6B4FA0", "#5d6470", "#0F1C3F", "#9F2834"]
    if prof:
        c = pd.DataFrame(prof["curve"])
        fig, ax = plt.subplots(1, 2, figsize=(10, 3.6))
        ax[0].plot(c["k"], c["inertie"], "o-", color=colors[0]); ax[0].set_title("Méthode du coude (inertie)")
        ax[1].plot(c["k"], c["silhouette"], "o-", color=colors[1]); ax[1].set_title("Score silhouette")
        for a in ax:
            a.axvline(prof["k"], ls="--", color="grey"); a.set_xlabel("nombre de profils k")
        fig.tight_layout(); fig.savefig(fig_dir / "profils_choix_k.png", dpi=130); plt.close(fig)
        fig, ax = plt.subplots(figsize=(7, 5))
        for j, (name, g) in enumerate(assigned.groupby("profil")):
            ax.scatter(g["pca_x"], g["pca_y"], s=10, alpha=0.6, label=f"{name} ({len(g)})", color=colors[j % 8])
        ax.set_title(("Profils des apprenants" if prof.get("level") == "apprenant" else "Profils des séances") + " (ACP, 2 axes)"); ax.legend(fontsize=8)
        fig.tight_layout(); fig.savefig(fig_dir / "profils_acp.png", dpi=130); plt.close(fig)
        cz = prof["centres_z"].copy()
        cz.index = [prof["names"][k] for k in cz.index]
        fig, ax = plt.subplots(figsize=(10, 0.6 * len(cz) + 1.6))
        im = ax.imshow(cz.to_numpy(), cmap="RdBu_r", vmin=-2, vmax=2, aspect="auto")
        ax.set_xticks(range(cz.shape[1])); ax.set_xticklabels(cz.columns, rotation=45, ha="right", fontsize=8)
        ax.set_yticks(range(len(cz))); ax.set_yticklabels(cz.index, fontsize=9)
        fig.colorbar(im, ax=ax, label="écart à la moyenne (écarts-types)")
        ax.set_title("Centres des profils"); fig.tight_layout()
        fig.savefig(fig_dir / "profils_centres.png", dpi=130); plt.close(fig)
        made += ["profils_choix_k.png", "profils_acp.png", "profils_centres.png"]
    if att_bundle:
        sid = decoded.groupby("session_id")["p_distrait"].agg(["mean", "size"])
        sid = sid[sid["size"] >= 10].sort_values("mean").index
        if len(sid):
            pick = sid[int(0.75 * (len(sid) - 1))]
            s = decoded[decoded["session_id"] == pick]
            fig, ax = plt.subplots(figsize=(10, 3.2))
            ax.bar(range(len(s)), s["p_distrait"].clip(lower=0.02), color=[colors[1] if e == "D" else colors[2] for e in s["etat"]])
            ax.axhline(attention.DROP_THRESHOLD, ls="--", color="grey")
            ax.set_xticks(range(len(s))); ax.set_xticklabels(s["slide_index"], fontsize=7)
            ax.set_xlabel("diapositive"); ax.set_ylabel("P(distrait)"); ax.set_ylim(0, 1)
            ax.set_title("Exemple de séance : vert = attentif, rouge = distrait (Viterbi)")
            fig.tight_layout(); fig.savefig(fig_dir / "attention_seance.png", dpi=130); plt.close(fig)
            made.append("attention_seance.png")
        top = slide_map.groupby("course_id")["n_vues"].sum().idxmax()
        m = slide_map[slide_map["course_id"] == top].sort_values("slide_index")
        fig, ax = plt.subplots(figsize=(10, 3.2))
        ax.bar(m["slide_index"], m["taux_distrait"], color=colors[0])
        ax.set_xlabel("diapositive"); ax.set_ylabel("part d'apprenants distraits"); ax.set_ylim(0, 1)
        ax.set_title(f"Carte des diapositives — cours {top}")
        fig.tight_layout(); fig.savefig(fig_dir / "attention_carte_cours.png", dpi=130); plt.close(fig)
        made.append("attention_carte_cours.png")
    return made


def _saved_hmm() -> dict:
    """Modèle d'attention enregistré au dernier entraînement complet (attention_hmm.json)."""
    from app.engagement.hmm import GaussianHMM
    d = json.loads((MODELS_DIR / "attention_hmm.json").read_text(encoding="utf-8"))
    model = GaussianHMM.from_dict(d["hmm"])
    return {"model": model, "mu": np.asarray(d["mu"]), "sd": np.asarray(d["sd"]), "names": d["names"],
            "attentive": d["attentive"], "n_states": len(d["names"]), "bic": None,
            "entraine_sur": d.get("entraine_sur", "simulation")}


def run(source: str = "simulation", users: int = 240, seed: int = SEED) -> dict:
    t0 = time.time()
    kw = {"n_users": users, "seed": 7} if source == "simulation" else {}
    events, truth, now = load(source, **kw)
    print(f"[engagement] source {source} : {len(events)} événements, {events.session_id.nunique()} séances, "
          f"{events.user_id.nunique()} apprenants, {events.course_id.nunique()} cours")
    visits, sessions = build_visits(events)
    if visits.empty:
        raise SystemExit("Aucune diapositive vue : pas encore assez de données (lance la simulation pour tester).")
    sfeat = session_features(visits, sessions)
    slides = slide_features(visits)
    meta = {"source": source, "date": datetime.now().isoformat(timespec="seconds"), "reference": str(now),
            "n_evenements": len(events), "n_seances": int(len(sfeat)), "n_apprenants": int(events.user_id.nunique()),
            "n_cours": int(events.course_id.nunique()), "n_diapositives_vues": int(len(visits)),
            "simulation": truth is not None,
            # séances du jeu de test étiqueté (app/engagement/demo_dataset.py), à signaler à l'affichage
            "n_seances_demo": int(sfeat["session_id"].astype(str).str.startswith("demo-").sum())}
    # Apprenants et séances PAR SOURCE (réel / démonstration / simulation) : affichés partout, pour ne jamais
    # présenter des données fabriquées comme des données d'employés.
    src = [profiles_v2.source_of(u, s) for u, s in zip(sfeat["user_id"], sfeat["session_id"])]
    by_src = pd.DataFrame({"source": src, "user_id": sfeat["user_id"]})
    meta["par_source"] = {k: {"apprenants": int(g["user_id"].nunique()), "seances": int(len(g))}
                          for k, g in by_src.groupby("source")}
    meta["donnees_reelles"] = "reel" in meta["par_source"]
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    n_demo = meta["n_seances_demo"]
    trained_on = source if source in ("simulation", "mysql") else "fichier CSV"
    if n_demo:
        trained_on += f" (dont {n_demo} séances de démonstration)"

    # ── attention (HMM) ──
    att_bundle, decoded, sess_att, slide_map, att_val = None, None, pd.DataFrame(), pd.DataFrame(), {}
    att_mode = None
    if len(sfeat) >= MIN_SESSIONS:
        att_bundle = attention.fit(slides, seed=seed)
        att_bundle["entraine_sur"] = trained_on
        att_mode = "entraine"
        (MODELS_DIR / "attention_hmm.json").write_text(json.dumps({
            "hmm": att_bundle["model"].to_dict(), "mu": att_bundle["mu"].tolist(), "sd": att_bundle["sd"].tolist(),
            "names": att_bundle["names"], "attentive": att_bundle["attentive"], "entraine_sur": trained_on,
            "n_seances": int(len(sfeat))}, indent=1), encoding="utf-8")
        print(f"[attention] {att_bundle['n_states']} états {att_bundle['names']} ; BIC " + str({k: round(float(v)) for k, v in att_bundle['bic'].items()}))
    elif (MODELS_DIR / "attention_hmm.json").exists():
        # pas assez de séances pour entraîner : on applique le modèle déjà entraîné (modèle de départ)
        att_bundle = _saved_hmm()
        att_mode = "pre_entraine"
        print(f"[attention] {len(sfeat)} séances (< {MIN_SESSIONS}) : modèle de départ appliqué "
              f"(entraîné sur : {att_bundle['entraine_sur']})")
    else:
        print(f"[attention] {len(sfeat)} séances (< {MIN_SESSIONS}) et aucun modèle de départ : "
              "lance d'abord --source simulation")
    if att_bundle is not None:
        decoded = attention.decode(att_bundle, slides)
        sess_att = attention.session_summary(decoded)
        slide_map = attention.course_slide_map(decoded)
        if truth is not None and att_mode == "entraine":
            att_val = attention.validate_against_truth(decoded, truth["states"])
    # ── profils (K-means) ──
    prof, assigned, quiz_diff, ari_truth, prof_mode = None, pd.DataFrame(), {}, None, None
    pmod = profiles_v2 if PROFILES_V2 else profiles
    learners_out = []
    too_few = None
    if len(sfeat) >= MIN_SESSIONS and PROFILES_V2:
        try:
            prof = profiles_v2.fit(sfeat, seed=seed, k=PROFILES_K_V2)
        except profiles_v2.NotEnoughLearners as e:   # ex. 30 séances d'un ou deux apprenants
            prof, too_few = None, str(e)
            print(f"[profils] {e} : modèle de départ appliqué s'il existe")
    elif len(sfeat) >= MIN_SESSIONS:
        prof = profiles.fit(sfeat, seed=seed, k=PROFILES_K, level=PROFILES_LEVEL)
    if prof is not None:
        prof_mode = "entraine"
        assigned = pmod.assign(prof, sfeat)
        quiz_diff = profiles.quiz_difference(assigned, sfeat, prof.get("level", "seance"))
        if truth is not None:
            ari_truth = profiles.ari_vs_truth(assigned, truth["user_type"])
        keep = ("scaler", "kmeans", "names", "pca", "k", "level", "features", "clip")
        keep += ("version", "preuves", "k_auto") if PROFILES_V2 else ()
        joblib.dump({**{k: prof[k] for k in keep}, "entraine_sur": trained_on}, MODELS_DIR / "profiles.joblib")
        print(f"[profils] niveau = {prof['level']} ({prof['n_points']} points) ; k = {prof['k']} {list(prof['names'].values())}")
    elif len(sfeat) and (MODELS_DIR / "profiles.joblib").exists():
        # pas assez de séances pour former les groupes : le modèle déjà entraîné classe les séances
        saved = joblib.load(MODELS_DIR / "profiles.joblib")
        saved.setdefault("entraine_sur", "simulation")
        prof_mode = "pre_entraine"
        pmod = profiles_v2 if saved.get("version") == 2 else profiles   # le module qui a produit le modèle
        assigned = pmod.assign(saved, sfeat)
        prof = {"k": saved["k"], "names": saved["names"], "entraine_sur": saved["entraine_sur"],
                "version": saved.get("version", 1), "preuves": saved.get("preuves", {})}
        print(f"[profils] {too_few or f'{len(sfeat)} séances (< {MIN_SESSIONS})'} : modèle de départ appliqué "
              f"(entraîné sur : {saved['entraine_sur']})")
    # ── résultats pour l'API ──
    # Les résultats précédents sont effacés SEULEMENT ICI, quand tout le calcul a réussi : jamais de mélange
    # simulation / données réelles, mais pendant le calcul (et s'il échoue, ex. base inaccessible) le
    # back-office garde les derniers résultats et peut suivre « entrainement_en_cours » dans /summary.
    for old in RESULTS_DIR.glob("*.json"):
        old.unlink()
    sess_out = sfeat[["session_id", "user_id", "course_id", "start", "duree_min", "nb_diapos", "score_quiz"]]
    if len(assigned):
        sess_out = sess_out.merge(assigned[["session_id", "profil", "pca_x", "pca_y"]], on="session_id", how="left")
    if len(sess_att):
        sess_out = sess_out.merge(sess_att[["session_id", "concentration", "decrochage_diapo"]], on="session_id", how="left")
    write_json(RESULTS_DIR / "sessions.json", sess_out.to_dict("records"))
    if decoded is not None:
        write_json(RESULTS_DIR / "attention_slides.json", {
            sid: g[["seq", "slide_index", "p_distrait", "etat", "etat_detail", "duration_s", "expected_s"]]
            .to_dict("records") for sid, g in decoded.groupby("session_id", sort=False)})
        write_json(RESULTS_DIR / "course_slides.json", slide_map.to_dict("records"))
    if len(assigned) and "statut" in assigned:
        # V2 : une ligne par apprenant (profil, statut, confiance, profil le plus proche, source, trajectoire)
        bundle_now = prof if prof_mode == "entraine" else saved
        for r in assigned.drop_duplicates("user_id").itertuples():
            learners_out.append({"user_id": int(r.user_id), "profil": r.profil,
                                 "code": profiles_v2.profile_code(r.profil), "statut": r.statut,
                                 "confiance": float(r.confiance), "profil_proche": r.profil_proche,
                                 "n_seances": int(r.n_seances), "source": r.source,
                                 "trajectoire": profiles_v2.trajectory(bundle_now, sfeat, r.user_id)})
        write_json(RESULTS_DIR / "learners.json", learners_out)
    if prof:
        write_json(RESULTS_DIR / "profiles.json", {
            "version": 2 if (prof.get("version") == 2) else 1,
            "preuves": {prof["names"][k]: v for k, v in (prof.get("preuves") or {}).items()},
            "sources": prof.get("sources", {}),
            "statuts": (pd.Series([x["statut"] for x in learners_out]).value_counts().to_dict() if learners_out else {}),
            "k": prof["k"], "noms": prof["names"], "mode": prof_mode,
            "codes": {n: profiles_v2.profile_code(n) for n in prof["names"].values()},
            "centres": ({prof["names"][k]: row for k, row in prof["centres"].round(3).to_dict("index").items()}
                        if "centres" in prof else {}),
            "repartition_par_cours": assigned.groupby(["course_id", "profil"]).size().unstack(fill_value=0)
            .to_dict("index")})

    fig_points = pmod.assign_points(prof, sfeat) if prof_mode == "entraine" else assigned
    figs = _figures(MODELS_DIR / "figures", prof if prof_mode == "entraine" else None, fig_points, att_bundle, decoded, slide_map)
    summary = {**meta, "secondes": round(time.time() - t0, 1),
               "attention": {"mode": att_mode, "entraine_sur": att_bundle["entraine_sur"],
                             "n_etats": att_bundle["n_states"], "etats": att_bundle["names"],
                             "bic": att_bundle.get("bic"), "transitions": att_bundle["model"].transmat_.round(3).tolist(),
                             "validation_simulation": att_val} if att_bundle else None,
               "seuils": {"min_seances": MIN_SESSIONS},
               "profils": ({"mode": prof_mode, "entraine_sur": trained_on, "k": prof["k"], "noms": prof["names"],
                            "niveau": prof.get("level"), "n_points": prof.get("n_points"),
                            "variables": prof.get("features"), "taille_groupes": {prof["names"][i]: n for i, n in enumerate(prof.get("taille_groupes", []))},
                            "silhouette": prof["curve"], "ari_stabilite": prof["ari_stabilite"], "quiz": quiz_diff,
                            "ari_verite": ari_truth, "version": prof.get("version", 1), "k_auto": prof.get("k_auto"),
                            "n_confirmes": prof.get("n_confirmes"), "forme_sur": prof.get("forme_sur"),
                            "preuves": {prof["names"][k]: v for k, v in (prof.get("preuves") or {}).items()},
                            "sources": prof.get("sources", {})} if prof_mode == "entraine" else
                           {"mode": prof_mode, "entraine_sur": prof["entraine_sur"], "k": prof["k"],
                            "noms": prof["names"]}) if prof else None}
    # pourquoi les profils n'ont pas été (re)formés : affiché tel quel dans le back-office
    summary["profils_raison"] = too_few
    write_json(RESULTS_DIR / "metadata.json", summary)
    _report(summary, figs, sess_att, slide_map)
    print(f"[engagement] terminé en {summary['secondes']} s -> {MODELS_DIR / 'report.md'}")
    return summary


def _report(s: dict, figs: list, sess_att: pd.DataFrame, slide_map: pd.DataFrame) -> None:
    sim = s["simulation"]
    L = [f"# Engagement des apprenants — rapport ({s['date']})", "",
         f"Source : **{s['source']}**" + (" — ⚠ données SIMULÉES : ces chiffres valident la méthode, "
                                          "ce ne sont pas des résultats sur de vrais apprenants." if sim else ""), "",
         f"{s['n_evenements']} événements · {s['n_seances']} séances · {s['n_apprenants']} apprenants · "
         f"{s['n_cours']} cours · {s['n_diapositives_vues']} diapositives vues.", ""]
    a = s.get("attention")
    if a:
        L += ["## Attention diapositive par diapositive (HMM)", ""]
        if a.get("mode") == "pre_entraine":
            L += [f"⚠ Moins de {s['seuils']['min_seances']} séances : le HMM n'a PAS été réentraîné. Le modèle de "
                  f"départ (entraîné sur : **{a['entraine_sur']}**) est appliqué à ces données ; résultats indicatifs.", ""]
        L += [f"États ({a['n_etats']}) : {', '.join(a['etats'])}.", ""]
        if a.get("bic"):
            L += ["| États | " + " | ".join(str(k) for k in a["bic"]) + " |", "|---|" + "---|" * len(a["bic"]),
                  "| BIC (plus bas = meilleur) | " + " | ".join(f"{v:.0f}" for v in a["bic"].values()) + " |", ""]
        L += ["Matrice de transition (ligne = état actuel, colonne = état suivant) :", "",
              "| | " + " | ".join(a["etats"]) + " |", "|---|" + "---|" * len(a["etats"])]
        for name, row in zip(a["etats"], a["transitions"]):
            L.append(f"| **{name}** | " + " | ".join(f"{x:.2f}" for x in row) + " |")
        v = a.get("validation_simulation")
        if v:
            L += ["", f"Validation sur la simulation ({v['n_diapositives']} diapositives, "
                      f"{100 * v['part_distrait_reelle']:.0f} % réellement distraites) :", "",
                  "| Méthode | Exactitude | Précision distrait | Rappel distrait | F1 distrait |", "|---|---|---|---|---|"]
            for name, key in (("HMM", "hmm"), ("Règle simple", "regle_simple")):
                x = v[key]
                L.append(f"| {name} | {x['exactitude']:.3f} | {x['precision_distrait']:.3f} | "
                         f"{x['rappel_distrait']:.3f} | {x['f1_distrait']:.3f} |")
        if len(sess_att):
            L += ["", f"Concentration moyenne des séances : {sess_att['concentration'].mean():.1f} % ; "
                      f"séances avec un décrochage détecté : {100 * sess_att['decrochage_diapo'].notna().mean():.0f} %."]
        if len(slide_map):
            worst = slide_map[slide_map["n_vues"] >= 5].sort_values("taux_distrait", ascending=False).head(5)
            L += ["", "Diapositives qui font le plus décrocher (au moins 5 vues) :", "",
                  "| Cours | Diapositive | Part distraite | Mots | Vues |", "|---|---|---|---|---|"]
            L += [f"| {int(r.course_id)} | {int(r.slide_index)} | {100 * r.taux_distrait:.0f} % | {r.mots:.0f} | {int(r.n_vues)} |"
                  for r in worst.itertuples()]
        L.append("")
    p = s.get("profils")
    if p and p.get("mode") == "pre_entraine":
        L += ["## Profils d'apprenants (K-means)", "",
              f"⚠ Moins de {s['seuils']['min_seances']} séances : K-means n'a PAS été réentraîné. Le modèle de départ "
              f"(entraîné sur : **{p['entraine_sur']}**) classe ces séances ; résultats indicatifs.", ""]
    elif p:
        best = next((c for c in p["silhouette"] if c["k"] == p["k"]), {"silhouette": float("nan")})
        stab = [x for x in (p.get("ari_stabilite") or []) if x is not None]
        L += ["## Profils d'apprenants (K-means)", "",
              f"Niveau : **{'apprenants' if p.get('niveau') == 'apprenant' else 'séances'}** ({p.get('n_points')} points) ; "
              f"k = **{p['k']}** (silhouette {best['silhouette']:.3f}) — profils : {', '.join(p['noms'].values())}.", ""]
        if stab:
            L.append(("Stabilité bootstrap hors sac (ARI, 100 tirages) : " if p.get("version") == 2 else
                      "Stabilité (ARI sur 10 entraînements à 80 %) : ") + f"moyenne {np.mean(stab):.2f}, minimum {np.min(stab):.2f}.")
        if p.get("taille_groupes"):
            L.append("Taille des groupes : " + ", ".join(f"{k} {v}" for k, v in p["taille_groupes"].items()) + ".")
        if p.get("variables"):
            L.append(f"Variables ({len(p['variables'])}, plafonnées au 5e / 95e percentile) : " + ", ".join(p["variables"]) + ".")
        if p.get("ari_verite") is not None:
            L.append(f"Accord avec les types simulés (ARI) : {p['ari_verite']:.2f}.")
        if p.get("version") == 2:
            L += ["", f"**Version 2** : k = {p['k']} (règle : {p.get('k_auto')}) ; profils formés sur "
                      f"{p.get('n_confirmes')} apprenants d'au moins 3 séances ({p.get('forme_sur')}).", "",
                  "| k | silhouette | Davies-Bouldin | Calinski-Harabasz | stabilité | plus petit | admissible |",
                  "|---|---|---|---|---|---|---|"]
            L += [f"| {c['k']} | {c['silhouette']:.3f} | {c['davies_bouldin']:.2f} | {c['calinski_harabasz']:.1f} | "
                  f"{c['stabilite']:.2f} | {c['plus_petit']} | {'oui' if c.get('admissible') else 'non'} |"
                  for c in p["silhouette"]]
            L += ["", "| Profil | Preuve | Composition | Alerte |", "|---|---|---|---|"]
            for name, proof in (p.get("preuves") or {}).items():
                src = (p.get("sources") or {}).get(name, {})
                comp = ", ".join(f"{k} {v:.0%}" for k, v in (src.get("composition") or {}).items())
                L.append(f"| {name} | {proof} | {comp} | {src.get('alerte') or ''} |")
        q = p.get("quiz") or {}
        if "p_value" in q:
            L.append(f"Scores au quiz selon le profil : Kruskal-Wallis H = {q['H']:.1f}, p = {q['p_value']:.2g}.")
        if q.get("moyennes"):
            L += ["", ("| Profil | Score moyen au quiz | " + ("Apprenants avec quiz" if p.get("niveau") == "apprenant" else "Séances avec quiz") + " |"), "|---|---|---|"]
            L += [f"| {k} | {v['mean']:.2f} | {v['count']} |" for k, v in q["moyennes"].items()]
        L.append("")
    L += ["", "## Graphiques", ""] + [f"![{f}](figures/{f})" for f in figs]
    (MODELS_DIR / "report.md").write_text("\n".join(L), encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser(description="Entraîne le module d'engagement des apprenants.")
    ap.add_argument("--source", default="simulation", help="simulation | mysql | chemin d'un export CSV")
    ap.add_argument("--users", type=int, default=240, help="simulation : nombre d'apprenants")
    a = ap.parse_args()
    run(a.source, a.users)


if __name__ == "__main__":
    main()
