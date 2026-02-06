"""
Metadata:
  File: utils/storage.py
  Purpose: SQLite persistence for sessions + char/ngram stats + lesson progress
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Dict, Optional
import logging


@dataclass(frozen=True)
class SessionRecord:
    ts_unix: int
    prompt_len: int
    typed_len: int
    elapsed_ms: int
    wpm: float
    accuracy: float
    errors: int
    lesson_id: str


@dataclass(frozen=True)
class CharStat:
    ch: str
    attempts: int
    errors: int
    total_latency_ms: int


@dataclass(frozen=True)
class NgramStat:
    gram: str
    n: int
    attempts: int
    errors: int
    total_latency_ms: int


@dataclass(frozen=True)
class LessonProgress:
    lesson_id: str
    best_wpm: float
    best_accuracy: float
    attempts: int
    last_ts_unix: int


class Storage:
    def __init__(self, db_path: Path, logger: logging.Logger) -> None:
        self._db_path = db_path
        self._logger = logger

    def _connect(self) -> sqlite3.Connection:
        con = sqlite3.connect(self._db_path)
        con.execute("PRAGMA journal_mode=WAL;")
        con.execute("PRAGMA synchronous=NORMAL;")
        return con

    def initialize(self) -> None:
        with self._connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                  id INTEGER PRIMARY KEY AUTOINCREMENT,
                  ts_unix INTEGER NOT NULL,
                  prompt_len INTEGER NOT NULL,
                  typed_len INTEGER NOT NULL,
                  elapsed_ms INTEGER NOT NULL,
                  wpm REAL NOT NULL,
                  accuracy REAL NOT NULL,
                  errors INTEGER NOT NULL,
                  lesson_id TEXT NOT NULL DEFAULT 'mixed'
                );

                CREATE TABLE IF NOT EXISTS char_stats (
                  ch TEXT PRIMARY KEY,
                  attempts INTEGER NOT NULL,
                  errors INTEGER NOT NULL,
                  total_latency_ms INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS ngram_stats (
                  gram TEXT PRIMARY KEY,
                  n INTEGER NOT NULL,
                  attempts INTEGER NOT NULL,
                  errors INTEGER NOT NULL,
                  total_latency_ms INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS lesson_progress (
                  lesson_id TEXT PRIMARY KEY,
                  best_wpm REAL NOT NULL,
                  best_accuracy REAL NOT NULL,
                  attempts INTEGER NOT NULL,
                  last_ts_unix INTEGER NOT NULL
                );
                """
            )
        self._logger.info("Storage initialized at %s", self._db_path)

    def reset_all(self) -> None:
        with self._connect() as con:
            con.executescript(
                """
                DELETE FROM sessions;
                DELETE FROM char_stats;
                DELETE FROM ngram_stats;
                DELETE FROM lesson_progress;
                """
            )
        # VACUUM cannot run inside a transaction; use autocommit.
        with sqlite3.connect(self._db_path, isolation_level=None) as con:
            con.execute("VACUUM;")
        self._logger.warning("All progress reset")

    def insert_session(self, rec: SessionRecord) -> None:
        with self._connect() as con:
            con.execute(
                """
                INSERT INTO sessions(ts_unix,prompt_len,typed_len,elapsed_ms,wpm,accuracy,errors,lesson_id)
                VALUES(?,?,?,?,?,?,?,?)
                """,
                (rec.ts_unix, rec.prompt_len, rec.typed_len, rec.elapsed_ms, rec.wpm, rec.accuracy, rec.errors, rec.lesson_id),
            )

    def upsert_char_stats(self, delta: Iterable[CharStat]) -> None:
        with self._connect() as con:
            for d in delta:
                con.execute(
                    """
                    INSERT INTO char_stats(ch, attempts, errors, total_latency_ms)
                    VALUES(?,?,?,?)
                    ON CONFLICT(ch) DO UPDATE SET
                      attempts = attempts + excluded.attempts,
                      errors = errors + excluded.errors,
                      total_latency_ms = total_latency_ms + excluded.total_latency_ms
                    """,
                    (d.ch, d.attempts, d.errors, d.total_latency_ms),
                )

    def upsert_ngram_stats(self, delta: Iterable[NgramStat]) -> None:
        with self._connect() as con:
            for d in delta:
                con.execute(
                    """
                    INSERT INTO ngram_stats(gram, n, attempts, errors, total_latency_ms)
                    VALUES(?,?,?,?,?)
                    ON CONFLICT(gram) DO UPDATE SET
                      attempts = attempts + excluded.attempts,
                      errors = errors + excluded.errors,
                      total_latency_ms = total_latency_ms + excluded.total_latency_ms
                    """,
                    (d.gram, d.n, d.attempts, d.errors, d.total_latency_ms),
                )

    def upsert_lesson_progress(self, lesson_id: str, wpm: float, accuracy: float, ts_unix: int) -> None:
        with self._connect() as con:
            existing = con.execute(
                "SELECT best_wpm, best_accuracy, attempts FROM lesson_progress WHERE lesson_id=?",
                (lesson_id,),
            ).fetchone()

            if existing is None:
                con.execute(
                    """
                    INSERT INTO lesson_progress(lesson_id,best_wpm,best_accuracy,attempts,last_ts_unix)
                    VALUES(?,?,?,?,?)
                    """,
                    (lesson_id, wpm, accuracy, 1, ts_unix),
                )
            else:
                best_wpm, best_acc, attempts = float(existing[0]), float(existing[1]), int(existing[2])
                con.execute(
                    """
                    UPDATE lesson_progress
                    SET best_wpm=?, best_accuracy=?, attempts=?, last_ts_unix=?
                    WHERE lesson_id=?
                    """,
                    (max(best_wpm, wpm), max(best_acc, accuracy), attempts + 1, ts_unix, lesson_id),
                )

    def get_summary(self) -> Dict[str, float]:
        with self._connect() as con:
            row = con.execute(
                """
                SELECT
                  COUNT(*) AS n,
                  AVG(wpm) AS avg_wpm,
                  AVG(accuracy) AS avg_acc,
                  SUM(errors) AS total_errors
                FROM sessions
                """
            ).fetchone()
        n = row[0] or 0
        return {
            "sessions": float(n),
            "avg_wpm": float(row[1] or 0.0),
            "avg_accuracy": float(row[2] or 0.0),
            "total_errors": float(row[3] or 0.0),
        }

    def get_char_stats(self) -> list[CharStat]:
        with self._connect() as con:
            rows = con.execute("SELECT ch, attempts, errors, total_latency_ms FROM char_stats").fetchall()
        return [CharStat(ch=r[0], attempts=r[1], errors=r[2], total_latency_ms=r[3]) for r in rows]

    def get_ngram_stats(self, n: Optional[int] = None) -> list[NgramStat]:
        with self._connect() as con:
            if n in (2, 3):
                rows = con.execute(
                    "SELECT gram, n, attempts, errors, total_latency_ms FROM ngram_stats WHERE n=?",
                    (n,),
                ).fetchall()
            else:
                rows = con.execute("SELECT gram, n, attempts, errors, total_latency_ms FROM ngram_stats").fetchall()
        return [NgramStat(gram=r[0], n=int(r[1]), attempts=r[2], errors=r[3], total_latency_ms=r[4]) for r in rows]

    def get_lesson_progress(self) -> list[LessonProgress]:
        with self._connect() as con:
            rows = con.execute(
                """
                SELECT lesson_id, best_wpm, best_accuracy, attempts, last_ts_unix
                FROM lesson_progress
                ORDER BY last_ts_unix DESC
                """
            ).fetchall()
        return [
            LessonProgress(lesson_id=r[0], best_wpm=float(r[1]), best_accuracy=float(r[2]), attempts=int(r[3]), last_ts_unix=int(r[4]))
            for r in rows
        ]

    def get_recent_sessions_for_lesson(self, lesson_id: str, limit: int) -> list[SessionRecord]:
        with self._connect() as con:
            rows = con.execute(
                """
                SELECT ts_unix,prompt_len,typed_len,elapsed_ms,wpm,accuracy,errors,lesson_id
                FROM sessions
                WHERE lesson_id=?
                ORDER BY ts_unix DESC
                LIMIT ?
                """,
                (lesson_id, limit),
            ).fetchall()
        return [SessionRecord(*r) for r in rows]
