"""SQLite review store; one JSON document per review, no target code execution."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from dataclasses import asdict
from pathlib import Path
from typing import Iterator

from change_guard.domain.errors import NotFound
from change_guard.domain.records import Review


class SQLiteReviewStore:
    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        try:
            yield connection
            connection.commit()
        finally:
            connection.close()

    def init(self) -> None:
        with self._connection() as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS reviews (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    repo_path TEXT NOT NULL,
                    risk TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    payload TEXT NOT NULL
                )
            """)
            connection.execute("CREATE INDEX IF NOT EXISTS reviews_created ON reviews(created_at DESC)")

    def save(self, review: Review) -> None:
        payload = json.dumps(asdict(review), ensure_ascii=False)
        with self._connection() as connection:
            connection.execute(
                "INSERT OR REPLACE INTO reviews(id, title, repo_path, risk, created_at, payload) VALUES(?,?,?,?,?,?)",
                (review.id, review.title, review.repo_path, review.risk, review.created_at, payload),
            )

    def get(self, review_id: str) -> dict | None:
        with self._connection() as connection:
            row = connection.execute("SELECT payload FROM reviews WHERE id=?", (review_id,)).fetchone()
        return json.loads(row["payload"]) if row else None

    def list(self) -> list[dict]:
        with self._connection() as connection:
            rows = connection.execute(
                "SELECT payload FROM reviews ORDER BY created_at DESC LIMIT 60").fetchall()
        return [json.loads(row["payload"]) for row in rows]

    def set_check(self, review_id: str, index: int, done: bool) -> bool:
        review = self.get(review_id)
        if not review:
            raise NotFound("评审不存在")
        checklist = review.get("checklist", [])
        if index < 0 or index >= len(checklist):
            return False
        checklist[index]["done"] = bool(done)
        review["checklist"] = checklist
        payload = json.dumps(review, ensure_ascii=False)
        with self._connection() as connection:
            connection.execute("UPDATE reviews SET payload=? WHERE id=?", (payload, review_id))
        return True

    def stats(self) -> dict:
        with self._connection() as connection:
            total = int(connection.execute("SELECT COUNT(*) FROM reviews").fetchone()[0])
            high = int(connection.execute("SELECT COUNT(*) FROM reviews WHERE risk='high'").fetchone()[0])
        return {"reviews": total, "high": high}
