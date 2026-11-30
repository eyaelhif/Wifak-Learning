# -*- coding: utf-8 -*-
"""Engagement V2 de bout en bout : entraînement (train_engagement.run) -> fichiers de résultats -> routes FastAPI.

Données : le jeu de démonstration (data/engagement/demo). Pour les cas « données réelles », une partie de ses
apprenants est RÉÉTIQUETÉE comme réelle (identifiant < 900001, séance sans préfixe) : c'est un test du
traitement des sources, pas une donnée d'employé.
"""
import json
import shutil
from pathlib import Path

import pandas as pd
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.engagement import common, profiles_v2 as P

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "data" / "engagement" / "demo" / "demo_events.csv"
pytestmark = pytest.mark.skipif(not DEMO.exists(), reason="jeu de démonstration absent")


@pytest.fixture()
def workdir(tmp_path, monkeypatch):
    """Dossier de travail isolé : models/engagement est écrit ici, jamais dans le projet."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / "data").mkdir()
    return tmp_path


def _events(path: Path, real_users: int = 0, keep_users: int | None = None, drop_total_slides: bool = False) -> Path:
    ev = pd.read_csv(DEMO)
    users = sorted(ev["user_id"].unique())
    if keep_users is not None:
        ev = ev[ev["user_id"].isin(users[:keep_users])]
    for i, u in enumerate(users[:real_users]):               # réétiquetés « réels » (test)
        m = ev["user_id"] == u
        ev.loc[m, "session_id"] = ev.loc[m, "session_id"].str.replace("demo-", "s-", regex=False)
        ev.loc[m, "user_id"] = 10_000 + i                     # plage qui était prise pour de la simulation
    if drop_total_slides:
        ev["meta"] = ev["meta"].str.replace(r'"total_slides": \d+', '"x": 0', regex=True)
    out = path / "events.csv"
    ev.to_csv(out, index=False)
    return out


def _run(csv: Path) -> dict:
    from app.engagement.train_engagement import run
    return run(str(csv))


def _results(name: str):
    return json.loads((common.RESULTS_DIR / name).read_text(encoding="utf-8"))


def _client() -> TestClient:
    from app.api.v1.routes import engagement
    engagement._read.cache_clear()
    app = FastAPI()
    app.include_router(engagement.router, prefix="/engagement")
    return TestClient(app)


def test_demo_only_is_never_presented_as_real(workdir):
    s = _run(_events(workdir))
    assert s["donnees_reelles"] is False
    assert set(s["par_source"]) == {"demonstration"} and s["par_source"]["demonstration"]["apprenants"] == 40
    learners = _results("learners.json")
    assert len(learners) == 40 and {l["source"] for l in learners} == {"demonstration"}
    prof = _results("profiles.json")
    assert prof["version"] == 2 and set(prof["preuves"]) == set(prof["noms"].values())
    # chaque apprenant du fichier a bien le profil que donne le modèle enregistré
    import joblib
    bundle = joblib.load(common.MODELS_DIR / "profiles.joblib")
    assert bundle["version"] == 2 and bundle["names"] == {int(k): v for k, v in prof["noms"].items()}


def test_relabelled_learners_are_counted_as_real_even_with_ids_near_10000(workdir):
    s = _run(_events(workdir, real_users=5))
    assert s["donnees_reelles"] is True and s["par_source"]["reel"]["apprenants"] == 5
    real = [l for l in _results("learners.json") if l["source"] == "reel"]
    assert len(real) == 5 and all(10_000 <= l["user_id"] < 10_005 for l in real)


def test_statuses_provisional_and_trajectory(workdir):
    _run(_events(workdir))
    learners = _results("learners.json")
    for l in learners:
        assert l["statut"] in ("confirme", "provisoire", "ambigu") and 0 <= l["confiance"] <= 1
        if l["n_seances"] < P.MIN_SESSIONS:
            assert l["statut"] == "provisoire" and l["trajectoire"]["points"] == []
        else:
            assert len(l["trajectoire"]["points"]) == l["n_seances"] - P.WINDOW + 1
    assert any(l["statut"] == "provisoire" for l in learners)


def test_missing_course_length_does_not_break_coverage(workdir):
    s = _run(_events(workdir, drop_total_slides=True))
    assert s["profils"]["mode"] == "entraine"
    assert len(_results("learners.json")) == 40


def test_too_few_learners_falls_back_to_previous_model_or_nothing(workdir):
    s = _run(_events(workdir, keep_users=5))                     # 5 apprenants, > 30 séances ? sinon < 30
    assert s["profils"] is None or s["profils"]["mode"] in ("pre_entraine",)
    _run(_events(workdir))                                        # modèle complet enregistré
    s2 = _run(_events(workdir, keep_users=5))
    assert s2["profils"]["mode"] == "pre_entraine"                # le modèle précédent classe ces apprenants
    assert len(_results("learners.json")) == 5


def test_api_routes(workdir):
    client = _client()
    assert client.get("/engagement/profiles").json()["apprenants"] == []          # aucun calcul : vide, pas d'erreur
    assert client.get("/engagement/users/900001/profil").status_code == 404
    _run(_events(workdir, real_users=2))
    client = _client()
    body = client.get("/engagement/profiles").json()
    assert body["version"] == 2 and len(body["apprenants"]) == 40
    assert body["donnees_reelles"] is True and body["par_source"]["reel"]["apprenants"] == 2
    one = client.get(f"/engagement/users/{body['apprenants'][0]['user_id']}/profil").json()
    assert one["profil"] == body["apprenants"][0]["profil"] and one["preuve"]
    assert client.get("/engagement/users/123456/profil").status_code == 404
    summary = client.get("/engagement/summary").json()
    assert summary["par_source"] == body["par_source"]


def test_fit_refuses_too_few_learners():
    sf = pd.DataFrame([{"session_id": f"s{u}-{i}", "user_id": u, "course_id": 1,
                        "start": pd.Timestamp("2026-10-01") + pd.Timedelta(days=i), "duree_min": 10.0,
                        "part_survol": 0.1, "ratio_median": 0.0, "part_hors_page": 0.0, "part_inactif": 0.0,
                        "taux_retour": 0.0, "score_quiz": 0.5, "max_diapo": 5, "total_slides": 10}
                       for u in range(3) for i in range(12)])
    with pytest.raises(P.NotEnoughLearners):
        P.fit(sf)


def test_source_markers_only():
    assert P.source_of(10_042, "abc") == "reel"
    assert P.source_of(10_042, "sim-10042-1") == "simulation"
    assert P.source_of(900_002, "x") == "demonstration"


def test_failed_recompute_keeps_previous_results(workdir):
    """« Recalculer » qui échoue (ex. base inaccessible) : les derniers résultats restent affichables."""
    _run(_events(workdir))
    before = _results("profiles.json")
    with pytest.raises(Exception):
        _run(workdir / "absent.csv")
    assert _results("profiles.json") == before and _results("metadata.json")["donnees_reelles"] is False


def test_summary_readable_during_first_computation(workdir):
    from app.api.v1.routes import engagement
    client = _client()
    assert client.get("/engagement/summary").status_code == 404           # jamais calculé, rien en cours
    engagement._state["running"] = True
    try:
        body = client.get("/engagement/summary").json()
        assert body["entrainement_en_cours"] is True and body["aucun_resultat"] is True
    finally:
        engagement._state["running"] = False


def test_v1_results_are_reported_explicitly(workdir, monkeypatch):
    """Résultats calculés par la V1 (cas du 2 novembre) : version 1, aucun apprenant, et un message clair."""
    from app.engagement import train_engagement
    monkeypatch.setattr(train_engagement, "PROFILES_V2", False)
    _run(_events(workdir))
    body = _client().get("/engagement/profiles").json()
    assert body["version"] == 1 and body["apprenants"] == [] and "V1" in body["message"]
    monkeypatch.setattr(train_engagement, "PROFILES_V2", True)
    _run(_events(workdir))
    body = _client().get("/engagement/profiles").json()
    assert body["version"] == 2 and len(body["apprenants"]) == 40 and body["message"] is None


def test_evaluation_with_too_few_real_learners_reports_instead_of_crashing(workdir, monkeypatch):
    """Cas réel du 3 novembre : export de 4 apprenants -> « insuffisant », pas de métrique, pas de plantage."""
    from app.engagement import evaluate_profiles as E
    csv = _events(workdir, real_users=4, keep_users=4)           # 4 apprenants réétiquetés « réels » (test)
    monkeypatch.setattr(E, "DEMO_EVENTS", DEMO)
    monkeypatch.setattr(E, "DEMO_TRUTH", DEMO.parent / "demo_truth.csv")
    monkeypatch.setattr(E, "N_BOOT", 3)
    demo = E.session_table(E.from_csv(str(DEMO)))
    srcs = {"demonstration": (demo, None)}
    sf = E.session_table(E.from_csv(str(csv)))
    with pytest.raises(P.NotEnoughLearners):
        P.fit(sf)
    out = E.too_few_real(P, {}, sf, srcs, "4 apprenant(s)")
    assert out["statut"] == "insuffisant" and out["n_apprenants"] == 4
    assert "silhouette" not in json.dumps(out) and "ari" not in out
    assert set(out["ecart_medianes"]["demonstration"]) == set(P.FEATURES)
    assert len(out["classement_indicatif_modele_demonstration"]) == 4 and "INDICATIF" in out["avertissement"]
