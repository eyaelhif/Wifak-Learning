# -*- coding: utf-8 -*-
"""Profils V2 : agrégation pondérée, statut provisoire / ambigu, noms à seuils, sources, choix de k."""
import numpy as np
import pandas as pd

from app.engagement import profiles_v2 as P


def _session(user, i, duree, survol=0.0, hors=0.0, inactif=0.0, sid_prefix="", course=1, max_diapo=9, total=10):
    return {"session_id": f"{sid_prefix}{user}-{i}", "user_id": user, "course_id": course,
            "start": pd.Timestamp("2026-10-01") + pd.Timedelta(days=2 * i), "duree_min": duree,
            "part_survol": survol, "ratio_median": 0.0, "part_hors_page": hors, "part_inactif": inactif,
            "taux_retour": 0.05, "score_quiz": 0.7, "max_diapo": max_diapo, "total_slides": total}


def test_learner_mean_is_weighted_by_session_duration():
    sf = pd.DataFrame([_session(1, 0, 60, survol=0.0), _session(1, 1, 2, survol=1.0)])
    row = P.learner_table(sf).iloc[0]
    assert abs(row["part_survol"] - 2 / 62) < 1e-9          # la séance de 2 min pèse peu


def test_coverage_and_regularity():
    sf = pd.DataFrame([_session(1, i, 30, max_diapo=4) for i in range(4)])   # 5 diapositives sur 10, 4 séances / 6 j
    row = P.learner_table(sf).iloc[0]
    assert abs(row["couverture"] - 0.5) < 1e-9
    assert row["seances_par_semaine"] == 4.0                  # durée < 1 semaine : comptée comme 1 semaine


def test_names_follow_absolute_thresholds_with_proof():
    means = pd.Series({f: 0.1 for f in P.FEATURES})
    base = {"part_survol": 0.05, "ratio_median": 0.0, "part_hors_page": 0.05, "part_inactif": 0.05,
            "couverture": 0.9, "taux_retour": 0.05, "seances_par_semaine": 2.0}
    name, proof = P.name_profile(pd.Series({**base, "part_survol": 0.45}), means)
    assert name == "Lecture superficielle" and "45%" in proof
    assert P.name_profile(pd.Series(base), means)[0] == "Actif"
    assert P.name_profile(pd.Series({**base, "ratio_median": 0.8}), means)[0] == "Actif · lecture approfondie"
    assert P.name_profile(pd.Series({**base, "part_hors_page": 0.15}), means)[0] == "Profil intermédiaire"
    mixed = P.name_profile(pd.Series({**base, "part_survol": 0.5, "part_inactif": 0.3}), means)[0]
    assert "Lecture superficielle" in mixed and "Peu actif" in mixed
    assert "progression faible" in P.name_profile(pd.Series({**base, "couverture": 0.2}), means)[1]


def test_same_names_are_disambiguated_by_secondary_trait():
    centres = pd.DataFrame([{"couverture": 0.3, "seances_par_semaine": 2.0},
                            {"couverture": 0.9, "seances_par_semaine": 2.0}])
    names = P._unique({0: "Attention dispersée", 1: "Attention dispersée"}, centres)
    assert names[0] == "Attention dispersée · progression faible"
    assert names[1] == "Attention dispersée · bonne progression"


def _two_behaviours(n=20, prefix=""):
    rows = []
    for u in range(n):
        survol = 0.6 if u % 2 else 0.02
        for i in range(4):
            rows.append(_session(100 + u, i, 20 + i, survol=survol + 0.01 * (i % 2), sid_prefix=prefix))
    return pd.DataFrame(rows)


def test_fit_finds_two_clear_groups_and_marks_short_histories_provisional():
    sf = _two_behaviours()
    sf = pd.concat([sf, pd.DataFrame([_session(999, 0, 20, survol=0.6)])], ignore_index=True)
    b = P.fit(sf, n_boot_k=10)
    pts = P.assign_points(b, sf).set_index("user_id")
    assert b["k"] == 2
    assert pts.loc[999, "statut"] == "provisoire"
    assert pts.loc[101, "profil"] == "Lecture superficielle" and pts.loc[100, "profil"] != "Lecture superficielle"
    assert pts.loc[101, "code"] == "SUPERFICIEL" and pts.loc[100, "code"] != "SUPERFICIEL"


def test_point_between_two_centres_is_ambiguous():
    sf = _two_behaviours()
    b = P.fit(sf, n_boot_k=10)
    mid = pd.DataFrame([_session(555, i, 20, survol=0.31) for i in range(4)])
    pts = P.assign_points(b, mid)
    assert pts.iloc[0]["statut"] == "ambigu"


def test_profile_made_of_a_minority_source_is_flagged():
    pts = pd.DataFrame({"profil": ["A"] * 4 + ["B"] * 40,
                        "source": ["reel"] * 4 + ["demonstration"] * 40})
    rep = P.source_report(pts)
    assert rep["A"]["artefact_probable"] and not rep["B"]["artefact_probable"]


def test_source_detection():
    assert P.source_of(900_005, "demo-900005-1") == "demonstration"
    assert P.source_of(10_042, "sim-10042-1") == "simulation"
    assert P.source_of(7, "a1b2") == "reel"


def test_trajectory_needs_three_sessions():
    sf = _two_behaviours()
    b = P.fit(sf, n_boot_k=10)
    t = P.trajectory(b, sf, 101)
    assert len(t["points"]) == 2 and t["tendance"] in ("stable", "en évolution")
    assert P.trajectory(b, sf[sf.session_id == "101-0"], 101)["points"] == []


def test_reproducible_with_same_seed():
    sf = _two_behaviours()
    a, b = P.fit(sf, seed=3, n_boot_k=10), P.fit(sf, seed=3, n_boot_k=10)
    assert np.array_equal(a["kmeans"].labels_, b["kmeans"].labels_) and a["names"] == b["names"]


def _members(rows):
    base = {"part_survol": 0.02, "ratio_median": 0.0, "part_hors_page": 0.02, "part_inactif": 0.02,
            "couverture": 0.9, "taux_retour": 0.05, "seances_par_semaine": 2.0}
    return pd.DataFrame([{**base, **r} for r in rows])


def test_name_must_hold_for_the_majority_of_members():
    means = pd.Series({f: 0.1 for f in P.FEATURES})
    # 6 attentifs sur 10 : « Actif », avec la part dans la preuve
    m = _members([{}] * 6 + [{"part_hors_page": 0.4}] * 4)
    name, proof = P.name_cluster(m, means)
    assert name == "Actif" and "60%" in proof
    # 5 attentifs, 3 distraits, 2 inactifs : la médiane semble attentive, mais aucun comportement n'est majoritaire ;
    # la tendance (actif 50 %, nettement devant 30 %) est indiquée dans le nom
    m = _members([{}] * 5 + [{"part_hors_page": 0.4}] * 3 + [{"part_inactif": 0.4}] * 2)
    assert P.name_cluster(m, means)[0] == "Profil mixte · tendance actif"
    # 8 survoleurs sur 10
    m = _members([{"part_survol": 0.5}] * 8 + [{}] * 2)
    name, proof = P.name_cluster(m, means)
    assert name == "Lecture superficielle" and "80%" in proof


def test_mixed_profile_without_clear_tendency_keeps_plain_name():
    means = pd.Series({f: 0.1 for f in P.FEATURES})
    # 4 attentifs, 4 distraits, 2 inactifs : égalité en tête, pas de tendance affichée
    m = _members([{}] * 4 + [{"part_hors_page": 0.4}] * 4 + [{"part_inactif": 0.4}] * 2)
    name, proof = P.name_cluster(m, means)
    assert name == "Profil mixte" and "attention dispersée 40%" in proof


def test_profile_codes_are_stable_for_new_and_old_names():
    cases = {"Lecture superficielle": "SUPERFICIEL", "Attention dispersée · progression faible": "DISPERSE",
             "Peu actif": "PEU_ACTIF", "Actif": "ACTIF", "Actif · bonne progression": "ACTIF",
             "Actif · lecture approfondie": "ACTIF_APPROFONDI", "Profil mixte": "MIXTE",
             "Profil mixte · tendance peu actif": "MIXTE", "Lecture superficielle · Attention dispersée": "SUPERFICIEL",
             "Survoleur": "SUPERFICIEL", "Distrait (autres onglets)": "DISPERSE", "Inactif devant l'écran": "PEU_ACTIF",
             "Lecteur attentif": "ACTIF", "Lecteur approfondi": "ACTIF_APPROFONDI", "Révision": "INCONNU", "": "INCONNU"}
    for name, code in cases.items():
        assert P.profile_code(name) == code, name
