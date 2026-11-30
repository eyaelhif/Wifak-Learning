# -*- coding: utf-8 -*-
"""Chargement des événements bruts (une ligne = un événement), quelle que soit la source :

  - mysql      : table `learning_events` remplie par le TrackingController Spring ;
                 adresse dans .env : ENGAGEMENT_DB_URL=mysql://utilisateur:motdepasse@localhost:3306/base
                 (nécessite `pip install pymysql`) ;
  - csv        : un export de la table (mêmes colonnes) ;
  - simulation : apprenants simulés (app.engagement.simulate).

Colonnes produites : user_id, course_id, session_id, event_type, slide_index, ts (datetime), meta (dict).
"""
from __future__ import annotations

import os
from urllib.parse import unquote, urlparse

import pandas as pd

from app.engagement.common import EVENT_TYPES, parse_meta

COLUMNS = ["user_id", "course_id", "session_id", "event_type", "slide_index", "ts", "meta"]


def normalize(df: pd.DataFrame) -> pd.DataFrame:
    """Types propres, événements inconnus retirés, tri par séance puis par temps."""
    missing = [c for c in COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"colonnes manquantes : {missing}")
    df = df[COLUMNS].copy()
    df = df[df["event_type"].isin(EVENT_TYPES)]
    df["ts"] = pd.to_datetime(df["ts"])
    df["user_id"] = df["user_id"].astype("int64")
    df["course_id"] = df["course_id"].astype("int64")
    df["session_id"] = df["session_id"].astype(str)
    df["slide_index"] = pd.to_numeric(df["slide_index"], errors="coerce").astype("Int64")
    df["meta"] = df["meta"].map(parse_meta)
    return df.sort_values(["session_id", "ts"], kind="stable").reset_index(drop=True)


def from_csv(path: str) -> pd.DataFrame:
    return normalize(pd.read_csv(path))


def from_mysql(url: str | None = None) -> pd.DataFrame:
    """Lit `learning_events` avec pymysql (pas besoin de SQLAlchemy)."""
    url = url or os.getenv("ENGAGEMENT_DB_URL") or _url_from_settings()
    if not url:
        raise SystemExit("Adresse de la base absente : ajoute dans ocr-ai-service/.env une ligne\n"
                         "ENGAGEMENT_DB_URL=mysql://root:@localhost:3306/NOM_DE_TA_BASE")
    try:
        import pymysql
    except ImportError as e:
        raise SystemExit("Module pymysql absent : .venv\\Scripts\\pip install pymysql") from e
    u = urlparse(url.replace("mysql+pymysql://", "mysql://"))
    conn = pymysql.connect(host=u.hostname or "localhost", port=u.port or 3306, user=unquote(u.username or "root"),
                           password=unquote(u.password or ""), database=u.path.lstrip("/"), charset="utf8mb4")
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT user_id, course_id, session_id, event_type, slide_index, ts, meta "
                        "FROM learning_events ORDER BY session_id, ts")
            rows = cur.fetchall()
    finally:
        conn.close()
    return normalize(pd.DataFrame(list(rows), columns=COLUMNS))


def _url_from_settings() -> str | None:
    """`engagement_db_url` de app/core/config.py (lu dans .env : ENGAGEMENT_DB_URL=...)."""
    try:
        from app.core.config import settings
        return getattr(settings, "engagement_db_url", None)
    except Exception:  # noqa: BLE001
        return None


def load(source: str, **kw):
    """Renvoie (events, truth, now). `truth` n'existe que pour la simulation ; `now` est la date de
    référence (aujourd'hui pour les vraies données, fin de la simulation sinon)."""
    if source == "simulation":
        from app.engagement.simulate import simulate
        events, truth = simulate(**kw)
        return normalize(events), truth, truth["now"]
    if source == "mysql":
        return from_mysql(), None, pd.Timestamp.now()
    return from_csv(source), None, pd.Timestamp.now()
