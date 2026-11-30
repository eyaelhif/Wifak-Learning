# -*- coding: utf-8 -*-
"""Instance Python de TEST pour EngagementControllerIntegrationTest (backend Spring).

    .venv\\Scripts\\python -m scripts.engagement_it_server            # port 8011
    .venv\\Scripts\\python -m scripts.engagement_it_server --port 8012

Pourquoi : le test d'intégration lit les profils V2 et, avec ENGAGEMENT_IT_TRAIN=1, lance « Recalculer », qui
REMPLACE les résultats du service visé. Lancé contre le service de la plateforme (port 8001), il dépendait des
résultats présents (V1 du 2 novembre -> « expected 2 but was 1 ») et les a écrasés par une simulation.

Cette instance :
  - travaille dans un dossier SÉPARÉ, propre à son port (data/engagement/it_instance_<port>, ignoré par git) : les résultats de la
    plateforme (models/engagement) ne sont ni lus ni modifiés ;
  - calcule les profils V2 sur le jeu de DÉMONSTRATION (data/engagement/demo), jamais sur MySQL, et les
    recalcule à chaque démarrage (état de départ connu, identique d'un lancement à l'autre) ;
  - sert uniquement les routes /api/v1/engagement/* (mêmes routes que l'application), sur 127.0.0.1.
"""
from __future__ import annotations

import argparse
import os
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "data" / "engagement" / "demo" / "demo_events.csv"


def instance_dir(port: int) -> Path:
    """Un dossier PAR PORT : relancer une instance ne vide jamais le dossier d'une autre instance en cours."""
    return ROOT / "data" / "engagement" / f"it_instance_{port}"


def prepare(port: int = 8011) -> dict:
    INSTANCE = instance_dir(port)
    if not DEMO.exists():
        raise SystemExit(f"Jeu de démonstration absent : {DEMO} (python -m app.engagement.demo_dataset generer)")
    if INSTANCE.exists():
        shutil.rmtree(INSTANCE)                       # état de départ connu à chaque lancement
    INSTANCE.mkdir(parents=True)
    os.chdir(INSTANCE)                                # models/engagement relatif : écrit ICI, pas dans le projet
    from app.engagement.train_engagement import run
    summary = run(str(DEMO))
    prof = summary.get("profils") or {}
    print(f"[instance de test] {INSTANCE}")
    print(f"[instance de test] profils V{prof.get('version')} : k = {prof.get('k')} {list((prof.get('noms') or {}).values())} ;"
          f" sources {summary.get('par_source')}")
    return summary


def main() -> None:
    ap = argparse.ArgumentParser(description="Instance Python de test pour les tests d'intégration Spring.")
    ap.add_argument("--port", type=int, default=8011)
    a = ap.parse_args()
    import sys
    sys.path.insert(0, str(ROOT))
    prepare(a.port)
    import uvicorn
    from fastapi import FastAPI
    from app.api.v1.routes import engagement
    app = FastAPI(title="Engagement - instance de test")
    app.include_router(engagement.router, prefix="/api/v1/engagement")
    print(f"[instance de test] http://127.0.0.1:{a.port}/api/v1/engagement  (Ctrl+C pour arrêter)")
    uvicorn.run(app, host="127.0.0.1", port=a.port)


if __name__ == "__main__":
    main()
