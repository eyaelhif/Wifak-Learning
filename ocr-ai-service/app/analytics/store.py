# -*- coding: utf-8 -*-
"""Journal des réponses des apprenants — base SQLite locale (module standard, aucune
dépendance, aucune donnée envoyée à l'extérieur).

Une ligne = une réponse d'un apprenant à une question. Elle garde la traçabilité de
la question (cours, phrase source, page, concept, type, difficulté a priori) pour que
les analyses (maîtrise, concepts faibles, difficulté empirique) n'aient pas besoin de
relire les fichiers de quiz.

Emplacement par défaut : storage/analytics/answers.sqlite
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB = ROOT / "storage" / "analytics" / "answers.sqlite"

SCHEMA = """
CREATE TABLE IF NOT EXISTS answers (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id       TEXT NOT NULL,
    course_id     TEXT,
    question_id   TEXT NOT NULL,
    sentence_id   TEXT,
    page          TEXT,
    concept       TEXT,
    knowledge_type TEXT,
    difficulty    TEXT,          -- difficulté a priori de la question au moment de la réponse
    correct       INTEGER NOT NULL,
    response_ms   INTEGER,
    answered_at   TEXT NOT NULL  -- ISO 8601, UTC
);
CREATE INDEX IF NOT EXISTS ix_answers_user ON answers(user_id);
CREATE INDEX IF NOT EXISTS ix_answers_question ON answers(question_id);
"""
FIELDS = ["user_id", "course_id", "question_id", "sentence_id", "page", "concept", "knowledge_type",
          "difficulty", "correct", "response_ms", "answered_at"]


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class AnswerStore:
    def __init__(self, path: str | Path = DEFAULT_DB):
        self.path = Path(path)
        if str(path) != ":memory:":
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)

    def record(self, user_id: str, question: dict, correct: bool, *, response_ms: int | None = None,
               answered_at: str | None = None) -> int:
        """Enregistre une réponse. `question` = une question du quiz (Phase 8), ou au minimum
        {question_id, concept, knowledge_type, difficulty, course_id, sentence_id, page}."""
        row = {
            "user_id": str(user_id), "course_id": question.get("course_id"),
            "question_id": question["question_id"], "sentence_id": question.get("sentence_id"),
            "page": None if question.get("page") is None else str(question.get("page")),
            "concept": question.get("concept") or "", "knowledge_type": question.get("knowledge_type"),
            "difficulty": question.get("difficulty"), "correct": int(bool(correct)),
            "response_ms": response_ms, "answered_at": answered_at or now_iso(),
        }
        cur = self.conn.execute(f"INSERT INTO answers ({', '.join(FIELDS)}) VALUES ({', '.join('?' * len(FIELDS))})",
                                [row[f] for f in FIELDS])
        self.conn.commit()
        return int(cur.lastrowid)

    def answers(self, user_id: str | None = None, course_id: str | None = None) -> list[dict]:
        q, args = "SELECT * FROM answers WHERE 1=1", []
        if user_id is not None:
            q += " AND user_id = ?"
            args.append(str(user_id))
        if course_id is not None:
            q += " AND course_id = ?"
            args.append(course_id)
        return [dict(r) for r in self.conn.execute(q + " ORDER BY answered_at, id", args)]

    def question_stats(self, course_id: str | None = None) -> dict[str, dict]:
        """Par question : nombre de réponses, de bonnes réponses, d'apprenants distincts."""
        q = ("SELECT question_id, COUNT(*) n, SUM(correct) c, COUNT(DISTINCT user_id) u, MAX(difficulty) d "
             "FROM answers" + (" WHERE course_id = ?" if course_id else "") + " GROUP BY question_id")
        rows = self.conn.execute(q, [course_id] if course_id else [])
        return {r["question_id"]: {"n": r["n"], "correct": r["c"] or 0, "users": r["u"], "prior": r["d"]}
                for r in rows}

    def users(self) -> list[str]:
        return [r[0] for r in self.conn.execute("SELECT DISTINCT user_id FROM answers ORDER BY user_id")]
