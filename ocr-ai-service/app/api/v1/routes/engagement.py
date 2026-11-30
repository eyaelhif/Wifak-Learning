# -*- coding: utf-8 -*-
"""Routes de l'engagement des apprenants (résultats calculés par app.engagement.train_engagement).

Les pages ne recalculent rien : elles lisent les résultats déjà calculés (models/engagement/results),
ce qui garde les réponses instantanées. POST /engagement/train relance le calcul en arrière-plan.

  GET  /engagement/summary                         métadonnées + scores des modèles
  GET  /engagement/sessions/{session_id}/attention P(distrait) diapositive par diapositive d'une séance
  GET  /engagement/users/{user_id}                 séances d'un apprenant (profil, concentration)
  GET  /engagement/users/{user_id}/profil          profil V2 d'un apprenant (statut, confiance, trajectoire)
  GET  /engagement/profiles                        profils V2 : preuves, composition par source, apprenants
  GET  /engagement/courses                         cours qui ont des séances (pour la liste de choix)
  GET  /engagement/courses/{course_id}             carte des diapositives + répartition des profils
  GET  /engagement/courses/{course_id}/sessions    séances du cours (concentration, décrochage, profil)
  POST /engagement/train?source=mysql|simulation   relance l'entraînement (arrière-plan)
  GET  /engagement/authenticity?course_id=…&niveau=…   indice d'authenticité des formations terminées
  GET  /engagement/authenticity/evaluation              évaluation de la méthode sur simulation
  POST /engagement/authenticity/train?source=mysql      recalcule l'indice (arrière-plan)
"""
from __future__ import annotations

import json
import threading
from functools import lru_cache

from fastapi import APIRouter, HTTPException, Query

from app.engagement.common import RESULTS_DIR

router = APIRouter()
_lock = threading.Lock()
_state = {"running": False, "last_error": None}
_auth_state = {"running": False, "last_error": None}


@lru_cache(maxsize=16)
def _read(name: str, mtime: float):
    return json.loads((RESULTS_DIR / name).read_text(encoding="utf-8"))


def _load(name: str):
    path = RESULTS_DIR / name
    if not path.exists():
        raise HTTPException(status_code=404, detail="Pas encore de résultats : lance l'entraînement "
                                                    "(python -m app.engagement.train_engagement).")
    return _read(name, path.stat().st_mtime)      # relu automatiquement quand le fichier change


@router.get("/summary")
def summary() -> dict:
    state = {"entrainement_en_cours": _state["running"], "derniere_erreur": _state["last_error"]}
    if not (RESULTS_DIR / "metadata.json").exists() and (_state["running"] or _state["last_error"]):
        # premier calcul en cours (ou échoué) : pas encore de résultats, mais l'état doit rester lisible
        return {**state, "aucun_resultat": True}
    return {**_load("metadata.json"), **state}


@router.get("/sessions/{session_id}/attention")
def session_attention(session_id: str) -> dict:
    slides = _load("attention_slides.json").get(session_id)
    if slides is None:
        raise HTTPException(status_code=404, detail="Séance inconnue (ou calculée avant le dernier entraînement).")
    info = next((s for s in _load("sessions.json") if s["session_id"] == session_id), {})
    return {"session": info, "diapositives": slides}


@router.get("/users/{user_id}")
def user_sessions(user_id: int, course_id: int | None = None) -> dict:
    rows = [s for s in _load("sessions.json")
            if s["user_id"] == user_id and (course_id is None or s["course_id"] == course_id)]
    rows.sort(key=lambda s: s.get("start") or "", reverse=True)
    return {"seances": rows}


@router.get("/users/{user_id}/profil")
def user_profile(user_id: int) -> dict:
    row = next((r for r in _safe("learners.json", []) if r["user_id"] == user_id), None)
    if row is None:
        raise HTTPException(status_code=404, detail="Pas de profil pour cet apprenant (aucune séance analysée).")
    prof = _safe("profiles.json", {})
    return {**row, "preuve": (prof.get("preuves") or {}).get(row["profil"]),
            "alerte_source": ((prof.get("sources") or {}).get(row["profil"]) or {}).get("alerte")}


@router.get("/profiles")
def profiles_overview() -> dict:
    """Profils V2 : nom, preuve, effectif, composition par source et alerte ; liste des apprenants."""
    prof = _safe("profiles.json", {})
    learners = _safe("learners.json", [])
    meta = _safe("metadata.json", {})
    return {"version": prof.get("version", 1), "k": prof.get("k"), "mode": prof.get("mode"),
            "preuves": prof.get("preuves", {}), "sources": prof.get("sources", {}),
            "codes": prof.get("codes", {}),
            "statuts": prof.get("statuts", {}), "apprenants": learners,
            # séparation des données : le back-office affiche « En attente de données réelles » si False
            "par_source": meta.get("par_source", {}), "donnees_reelles": bool(meta.get("donnees_reelles", False)),
            "raison": meta.get("profils_raison"),
            # contrat explicite : des résultats V1 (calculés avant la V2) n'ont pas de profils par apprenant
            "message": None if prof.get("version", 1) == 2 else (
                "Résultats calculés avec l'ancienne version des profils (V1) : relancer « Recalculer » pour obtenir "
                "les profils V2 par apprenant." if prof else "Aucun profil calculé pour l'instant.")}


@router.get("/courses")
def courses() -> list:
    by_course: dict[int, dict] = {}
    for s in _safe("sessions.json"):
        c = by_course.setdefault(s["course_id"], {"course_id": s["course_id"], "n_seances": 0, "apprenants": set()})
        c["n_seances"] += 1
        c["apprenants"].add(s["user_id"])
    rows = [{"course_id": c["course_id"], "n_seances": c["n_seances"], "n_apprenants": len(c["apprenants"])}
            for c in by_course.values()]
    return sorted(rows, key=lambda r: -r["n_seances"])


@router.get("/courses/{course_id}/sessions")
def course_sessions(course_id: int, limit: int = 500) -> list:
    rows = [s for s in _safe("sessions.json") if s["course_id"] == course_id]
    rows.sort(key=lambda s: s.get("start") or "", reverse=True)
    return rows[:limit]


@router.get("/courses/{course_id}")
def course(course_id: int) -> dict:
    slides = [s for s in _safe("course_slides.json") if s["course_id"] == course_id]
    prof = _safe("profiles.json", {})
    return {"diapositives": sorted(slides, key=lambda s: s["slide_index"]),
            "profils": (prof.get("repartition_par_cours") or {}).get(str(course_id), {}),
            "centres_profils": prof.get("centres", {})}


@router.post("/train")
def train(source: str = Query("mysql", pattern="^(mysql|simulation)$")) -> dict:
    """Relance le calcul de l'engagement (attention, profils) en arrière-plan."""
    if _state["running"]:
        return {"statut": "déjà en cours"}

    def job():
        with _lock:
            _state["running"], _state["last_error"] = True, None
            try:
                from app.engagement.train_engagement import run
                run(source)
            except BaseException as e:  # noqa: BLE001  (SystemExit compris : message lisible)
                _state["last_error"] = str(e)
            finally:
                _state["running"] = False
    threading.Thread(target=job, daemon=True).start()
    return {"statut": "démarré", "source": source}


@router.get("/authenticity")
def authenticity(course_id: int | None = None, niveau: str | None = Query(None, description="fiable | a_verifier | douteux"),
                 limit: int = 200) -> dict:
    """Indice d'authenticité (0-100) de chaque formation terminée, avec son niveau et ses raisons."""
    path = RESULTS_DIR / "authenticity.json"
    if not path.exists():
        raise HTTPException(status_code=404, detail="Indice d'authenticité pas encore calculé "
                                                    "(python -m app.engagement.train_authenticity --source mysql).")
    data = _read("authenticity.json", path.stat().st_mtime)
    rows = [r for r in data.get("formations", [])
            if (course_id is None or r["course_id"] == course_id) and (niveau is None or r["niveau"] == niveau)]
    return {**{k: v for k, v in data.items() if k != "formations"}, "formations": rows[:limit],
            "calcul_en_cours": _auth_state["running"], "derniere_erreur": _auth_state["last_error"]}


@router.get("/authenticity/evaluation")
def authenticity_evaluation() -> dict:
    """Évaluation de la méthode sur simulation (vérité connue) : PR AUC, rappel, précision, rappel par façon de bâcler."""
    path = RESULTS_DIR / "authenticity_eval.json"
    if not path.exists():
        raise HTTPException(status_code=404, detail="Évaluation pas encore faite (run_authenticity.bat).")
    return _read("authenticity_eval.json", path.stat().st_mtime)


@router.post("/authenticity/train")
def authenticity_train(source: str = Query("mysql", pattern="^(mysql|simulation)$")) -> dict:
    """Recalcule l'indice des vraies formations avec le modèle retenu sur simulation (authenticity.joblib)."""
    if _auth_state["running"]:
        return {"statut": "déjà en cours"}

    def job():
        _auth_state["running"], _auth_state["last_error"] = True, None
        try:
            from app.engagement.train_authenticity import score_real
            score_real(source)
        except BaseException as e:  # noqa: BLE001
            _auth_state["last_error"] = str(e)
        finally:
            _auth_state["running"] = False
    threading.Thread(target=job, daemon=True).start()
    return {"statut": "démarré", "source": source}


def _safe(name: str, default=None):
    try:
        return _load(name)
    except HTTPException:
        return [] if default is None else default
