"""Suivi de la progression d'une analyse de cours.

Le backoffice génère un identifiant de tâche (`job_id`) et l'envoie avec le
fichier. Pendant l'analyse, chaque étape met à jour l'état de la tâche ;
le backoffice interroge régulièrement `GET /api/v1/courses/progress/{job_id}`
pour afficher où en est l'analyse et ce qu'il reste à faire.

L'état est gardé en mémoire (le service tourne dans un seul processus) et
nettoyé automatiquement au bout d'une heure.
"""

from __future__ import annotations

import threading
import time
from contextvars import ContextVar

# Étapes affichées dans le backoffice, avec la plage de pourcentage global
# qu'elles occupent. « upload » est mesurée côté navigateur (envoi du fichier).
STAGES: list[dict[str, object]] = [
    {"key": "upload", "label": "Envoi du fichier", "start": 0, "end": 10},
    {"key": "ocr", "label": "Lecture du document", "start": 10, "end": 60},
    {"key": "analysis", "label": "Analyse IA", "start": 60, "end": 90},
    {"key": "publish", "label": "Indexation et publication", "start": 90, "end": 100},
]
_STAGE_INDEX = {str(stage["key"]): index for index, stage in enumerate(STAGES)}

_TTL_SECONDS = 3600
_lock = threading.Lock()
_jobs: dict[str, dict[str, object]] = {}

# Tâche en cours dans le contexte d'exécution : permet à l'OCR (exécuté dans
# un thread) de signaler chaque page traitée sans changer ses signatures.
current_job: ContextVar[str | None] = ContextVar("current_analysis_job", default=None)


def _cleanup(now: float) -> None:
    expired = [job_id for job_id, job in _jobs.items()
               if now - float(job.get("updated_at", now)) > _TTL_SECONDS]
    for job_id in expired:
        _jobs.pop(job_id, None)


def start(job_id: str | None) -> None:
    if not job_id:
        return
    now = time.time()
    with _lock:
        _cleanup(now)
        _jobs[job_id] = {
            "job_id": job_id,
            "status": "RUNNING",
            "stage": "ocr",
            "stage_index": _STAGE_INDEX["ocr"],
            "percent": 10.0,
            "message": "Fichier reçu, lecture du document...",
            "page": 0,
            "pages": 0,
            "started_at": now,
            "updated_at": now,
            "error": None,
        }


def update(job_id: str | None, stage: str, fraction: float, message: str,
           page: int | None = None, pages: int | None = None) -> None:
    """Place la tâche dans `stage`, avancée de `fraction` (0-1) dans l'étape."""
    if not job_id or stage not in _STAGE_INDEX:
        return
    info = STAGES[_STAGE_INDEX[stage]]
    start_pct, end_pct = float(info["start"]), float(info["end"])  # type: ignore[arg-type]
    fraction = min(max(fraction, 0.0), 1.0)
    percent = round(start_pct + (end_pct - start_pct) * fraction, 1)
    with _lock:
        job = _jobs.get(job_id)
        if job is None:
            return
        # La progression ne recule jamais (évite une barre qui « saute » en arrière).
        job["percent"] = max(float(job.get("percent", 0.0)), percent)  # type: ignore[arg-type]
        job["stage"] = stage
        job["stage_index"] = _STAGE_INDEX[stage]
        job["message"] = message
        if page is not None:
            job["page"] = page
        if pages is not None:
            job["pages"] = pages
        job["updated_at"] = time.time()


def report_page(page: int, pages: int) -> None:
    """Appelé par l'OCR au début de chaque page (1..N) : avance l'étape
    « Lecture du document » en fonction du nombre de pages déjà traitées."""
    job_id = current_job.get()
    if not job_id or pages <= 0:
        return
    update(job_id, "ocr", (page - 1) / pages, f"Lecture de la page {page} sur {pages}...", page=page, pages=pages)


def finish(job_id: str | None) -> None:
    if not job_id:
        return
    with _lock:
        job = _jobs.get(job_id)
        if job is None:
            return
        job.update({
            "status": "COMPLETED",
            "stage": "publish",
            "stage_index": _STAGE_INDEX["publish"],
            "percent": 100.0,
            "message": "Analyse terminée.",
            "updated_at": time.time(),
        })


def fail(job_id: str | None, error: str) -> None:
    if not job_id:
        return
    with _lock:
        job = _jobs.get(job_id)
        if job is None:
            return
        job.update({"status": "FAILED", "message": "L'analyse a échoué.", "error": error,
                    "updated_at": time.time()})


def get(job_id: str) -> dict[str, object]:
    with _lock:
        job = _jobs.get(job_id)
        if job is None:
            return {"job_id": job_id, "status": "PENDING", "stage": "upload", "stage_index": 0,
                    "percent": 0.0, "message": "En attente du fichier...", "page": 0, "pages": 0,
                    "stages": STAGES, "elapsed_seconds": 0, "remaining_seconds": None}
        payload = dict(job)
    now = time.time()
    elapsed = max(now - float(payload.get("started_at", now)), 0.0)  # type: ignore[arg-type]
    percent = float(payload.get("percent", 0.0))  # type: ignore[arg-type]
    # Estimation du temps restant à partir du rythme observé depuis le début
    # de l'analyse côté serveur (à partir de 10 %, l'envoi étant terminé).
    remaining = None
    done_server = percent - 10.0
    if payload.get("status") == "RUNNING" and done_server >= 3.0 and elapsed >= 2.0:
        remaining = round(elapsed * (100.0 - percent) / done_server)
    payload.update({"stages": STAGES, "elapsed_seconds": round(elapsed), "remaining_seconds": remaining})
    return payload
