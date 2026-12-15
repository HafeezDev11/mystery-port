"""SQLite storage and scoring for ranked manual investigations."""

import hashlib
import json
import re
import secrets
import sqlite3
import time
import unicodedata
from contextlib import contextmanager
from pathlib import Path

ORDER = "score DESC, elapsed_seconds ASC, completed_at ASC, investigation_id ASC"

SCHEMA = """
CREATE TABLE IF NOT EXISTS investigations (
    id TEXT PRIMARY KEY,
    token_hash TEXT NOT NULL UNIQUE,
    player_name TEXT NOT NULL,
    name_key TEXT NOT NULL,
    started_at INTEGER NOT NULL,
    hints_used INTEGER NOT NULL DEFAULT 0,
    incorrect_attempts INTEGER NOT NULL DEFAULT 0,
    completed_at INTEGER
);
CREATE TABLE IF NOT EXISTS hint_cache (
    investigation_id TEXT NOT NULL REFERENCES investigations(id),
    board_key TEXT NOT NULL,
    hint TEXT NOT NULL,
    PRIMARY KEY (investigation_id, board_key)
);
CREATE TABLE IF NOT EXISTS leaderboard (
    investigation_id TEXT PRIMARY KEY REFERENCES investigations(id),
    player_name TEXT NOT NULL,
    name_key TEXT NOT NULL,
    score INTEGER NOT NULL,
    elapsed_seconds INTEGER NOT NULL,
    hints_used INTEGER NOT NULL,
    incorrect_attempts INTEGER NOT NULL,
    completed_at INTEGER NOT NULL
);
"""


class InvalidToken(Exception):
    """The request does not authorize an existing ranked investigation."""


def validate_name(value):
    if not isinstance(value, str):
        raise ValueError("Enter your name.")
    if any(unicodedata.category(char) in {"Cc", "Cf", "Cs"} for char in value):
        raise ValueError("Player names cannot contain control or invisible formatting characters.")
    name = unicodedata.normalize("NFC", value.strip())
    if not name:
        raise ValueError("Enter your name.")
    if len(name) > 30:
        raise ValueError("Use at most 30 characters for your name.")
    key = " ".join(unicodedata.normalize("NFKC", name).casefold().split())
    return name, key


def now_ms():
    return time.time_ns() // 1_000_000


def elapsed_seconds(started, ended):
    return max(0, (ended - started) // 1000)


def calculate_score(elapsed, hints, attempts):
    return max(0, 1000 - elapsed // 10 - hints * 100 - attempts * 50)


def token_hash(token):
    if not isinstance(token, str) or not re.fullmatch(r"[0-9a-f]{64}", token):
        raise InvalidToken
    return hashlib.sha256(token.encode("ascii")).hexdigest()


class Leaderboard:
    def __init__(self, path):
        self.path = Path(path)

    @contextmanager
    def connection(self, *, write=False):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(self.path, timeout=1)
        try:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys = ON")
            db.executescript(SCHEMA)
            if write:
                # Serialize charges and finalization, including requests from other tabs.
                db.execute("BEGIN IMMEDIATE")
            with db:
                yield db
        finally:
            db.close()

    def start(self, name, key):
        investigation_id, token = secrets.token_hex(16), secrets.token_hex(32)
        with self.connection(write=True) as db:
            started = now_ms()
            db.execute(
                "INSERT INTO investigations (id, token_hash, player_name, name_key, started_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (investigation_id, token_hash(token), name, key, started),
            )
        return {"id": investigation_id, "token": token, "playerName": name,
                "startedAt": started, "serverNow": started}

    @staticmethod
    def investigation(db, token):
        row = db.execute("SELECT * FROM investigations WHERE token_hash = ?",
                         (token_hash(token),)).fetchone()
        if row is None:
            raise InvalidToken
        return row

    @staticmethod
    def stats(row, now):
        return {"startedAt": row["started_at"], "serverNow": now,
                "hintsUsed": row["hints_used"], "incorrectAttempts": row["incorrect_attempts"]}

    def check(self, token, status):
        with self.connection(write=True) as db:
            row = self.investigation(db, token)
            now = max(row["started_at"], now_ms())
            stats = self.stats(row, now)
            finished = row["completed_at"]
            if finished is None and status == "incorrect":
                db.execute("UPDATE investigations SET incorrect_attempts = incorrect_attempts + 1 "
                           "WHERE id = ?", (row["id"],))
                stats["incorrectAttempts"] += 1
            if status == "correct":
                finished = now if finished is None else finished
                elapsed = elapsed_seconds(row["started_at"], finished)
                score = calculate_score(elapsed, row["hints_used"], row["incorrect_attempts"])
                if row["completed_at"] is None:
                    db.execute("UPDATE investigations SET completed_at = ? WHERE id = ?",
                               (finished, row["id"]))
                    db.execute("""
                        INSERT INTO leaderboard VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """, (row["id"], row["player_name"], row["name_key"], score, elapsed,
                          row["hints_used"], row["incorrect_attempts"], finished))
                stats.update(completedAt=finished, elapsedSeconds=elapsed, score=score,
                             playerName=row["player_name"])
            return stats

    @staticmethod
    def cached_hint(db, row, key, now):
        if row["completed_at"] is not None:
            return {"status": "closed", "message": "Hints are unavailable after completion."}
        cached = db.execute(
            "SELECT hint FROM hint_cache WHERE investigation_id = ? AND board_key = ?",
            (row["id"], key),
        ).fetchone()
        if cached:
            return {**json.loads(cached["hint"]), "cached": True,
                    "ranked": Leaderboard.stats(row, now)}
        elapsed = elapsed_seconds(row["started_at"], now)
        if calculate_score(elapsed, row["hints_used"], row["incorrect_attempts"]) < 100:
            return {"status": "no_hint", "message": "A new hint requires at least 100 points."}
        return None

    def hint(self, token, payload, derive):
        key = json.dumps(payload, sort_keys=True, ensure_ascii=True, separators=(",", ":"))
        with self.connection() as db:
            row = self.investigation(db, token)
            existing = self.cached_hint(db, row, key, now_ms())
        if existing is not None:
            return existing
        # Solve outside the write transaction. Recheck eligibility and cache before charging.
        result = derive(payload)
        if result["status"] != "useful":
            return result
        with self.connection(write=True) as db:
            row = self.investigation(db, token)
            now = now_ms()
            existing = self.cached_hint(db, row, key, now)
            if existing is not None:
                return existing
            db.execute("INSERT INTO hint_cache VALUES (?, ?, ?)",
                       (row["id"], key, json.dumps(result)))
            db.execute("UPDATE investigations SET hints_used = hints_used + 1 WHERE id = ?",
                       (row["id"],))
            stats = self.stats(row, now)
            stats["hintsUsed"] += 1
            return {**result, "cached": False, "ranked": stats}

    def rankings(self, token=None):
        with self.connection() as db:
            key = self.investigation(db, token)["name_key"] if token is not None else None
            rows = db.execute(f"""
                WITH personal_bests AS (
                    SELECT *, ROW_NUMBER() OVER (PARTITION BY name_key ORDER BY {ORDER}) AS best
                    FROM leaderboard
                ), ranks AS (
                    SELECT *, ROW_NUMBER() OVER (ORDER BY {ORDER}) AS rank
                    FROM personal_bests WHERE best = 1
                )
                SELECT rank, player_name, score, elapsed_seconds, hints_used, incorrect_attempts,
                       (name_key = ?) AS current_player
                FROM ranks WHERE rank <= 20 OR name_key = ? ORDER BY rank
            """, (key, key)).fetchall()
        return [dict(row) for row in rows]