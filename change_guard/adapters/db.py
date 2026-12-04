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
            connection.execute("""
                CREATE TABLE IF NOT EXISTS ai_config (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    base_url TEXT NOT NULL,
                    model TEXT NOT NULL,
                    key_ciphertext TEXT NOT NULL,
                    key_last4 TEXT NOT NULL,
                    version INTEGER NOT NULL,
                    updated_at TEXT NOT NULL
                )
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS ai_tasks (
                    id TEXT PRIMARY KEY,
                    review_id TEXT NOT NULL,
                    status TEXT NOT NULL,
                    base_url TEXT NOT NULL,
                    model TEXT NOT NULL,
                    key_ciphertext TEXT NOT NULL,
                    key_last4 TEXT NOT NULL,
                    config_version INTEGER NOT NULL,
                    config_fingerprint TEXT NOT NULL,
                    scope_json TEXT NOT NULL,
                    budget_calls INTEGER NOT NULL,
                    calls_used INTEGER NOT NULL DEFAULT 0,
                    max_attempts INTEGER NOT NULL,
                    attempts INTEGER NOT NULL DEFAULT 0,
                    lease_owner TEXT,
                    lease_expires TEXT,
                    cancel_requested INTEGER NOT NULL DEFAULT 0,
                    result_json TEXT,
                    error TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
            """)
            connection.execute("CREATE INDEX IF NOT EXISTS ai_tasks_review ON ai_tasks(review_id, created_at DESC)")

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

    @staticmethod
    def _public_task(row: sqlite3.Row | None) -> dict | None:
        if row is None:
            return None
        data = dict(row)
        data.pop("key_ciphertext", None)
        data["cancel_requested"] = bool(data.get("cancel_requested"))
        data["result"] = json.loads(data.pop("result_json")) if data.get("result_json") else None
        data["scope"] = json.loads(data.pop("scope_json"))
        return data

    def get_ai_config(self, *, with_secret: bool = False) -> dict | None:
        with self._connection() as connection:
            row = connection.execute("SELECT * FROM ai_config WHERE id=1").fetchone()
        if row is None:
            return None
        data = dict(row)
        if not with_secret:
            data.pop("key_ciphertext", None)
        return data

    def save_ai_config(self, base_url: str, model: str, key_ciphertext: str, key_last4: str,
                       version: int, now: str) -> dict:
        with self._connection() as connection:
            connection.execute("""
                INSERT INTO ai_config(id, base_url, model, key_ciphertext, key_last4, version, updated_at)
                VALUES(1, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    base_url=excluded.base_url, model=excluded.model,
                    key_ciphertext=excluded.key_ciphertext, key_last4=excluded.key_last4,
                    version=excluded.version, updated_at=excluded.updated_at
            """, (base_url, model, key_ciphertext, key_last4, version, now))
        return self.get_ai_config() or {}

    def create_ai_task(self, fields: dict) -> dict:
        columns = [
            "id", "review_id", "status", "base_url", "model", "key_ciphertext", "key_last4",
            "config_version", "config_fingerprint", "scope_json", "budget_calls", "calls_used",
            "max_attempts", "attempts", "lease_owner", "lease_expires", "cancel_requested",
            "result_json", "error", "created_at", "updated_at",
        ]
        with self._connection() as connection:
            connection.execute(
                f"INSERT INTO ai_tasks({','.join(columns)}) VALUES({','.join('?' for _ in columns)})",
                tuple(fields.get(column) for column in columns),
            )
        return self.get_ai_task(fields["id"]) or {}

    def get_ai_task(self, task_id: str) -> dict | None:
        with self._connection() as connection:
            row = connection.execute("SELECT * FROM ai_tasks WHERE id=?", (task_id,)).fetchone()
        return self._public_task(row)

    def get_ai_task_secret(self, task_id: str) -> dict | None:
        with self._connection() as connection:
            row = connection.execute("SELECT * FROM ai_tasks WHERE id=?", (task_id,)).fetchone()
        if row is None:
            return None
        data = dict(row)
        data["result"] = json.loads(data.pop("result_json")) if data.get("result_json") else None
        data["scope"] = json.loads(data.pop("scope_json"))
        data["cancel_requested"] = bool(data.get("cancel_requested"))
        return data

    def list_ai_tasks(self, review_id: str, limit: int = 6) -> list[dict]:
        with self._connection() as connection:
            rows = connection.execute(
                "SELECT * FROM ai_tasks WHERE review_id=? ORDER BY created_at DESC LIMIT ?",
                (review_id, limit),
            ).fetchall()
        return [self._public_task(row) for row in rows]

    def confirm_ai_task(self, task_id: str, config_version: int, fingerprint: str, now: str) -> bool:
        with self._connection() as connection:
            result = connection.execute("""
                UPDATE ai_tasks SET status='queued', updated_at=?
                WHERE id=? AND status='awaiting_confirmation'
                  AND config_version=? AND config_fingerprint=?
            """, (now, task_id, config_version, fingerprint))
        return result.rowcount == 1

    def claim_ai_task(self, task_id: str, owner: str, now: str, lease_until: str) -> bool:
        with self._connection() as connection:
            result = connection.execute("""
                UPDATE ai_tasks
                SET status='running', attempts=attempts+1, lease_owner=?, lease_expires=?,
                    cancel_requested=0, updated_at=?
                WHERE id=? AND status IN ('queued', 'interrupted')
                  AND attempts < max_attempts
                  AND (lease_expires IS NULL OR lease_expires <= ?)
            """, (owner, lease_until, now, task_id, now))
        return result.rowcount == 1

    def reserve_ai_call(self, task_id: str, owner: str, now: str, lease_until: str) -> bool:
        with self._connection() as connection:
            result = connection.execute("""
                UPDATE ai_tasks
                SET calls_used=calls_used+1, lease_expires=?, updated_at=?
                WHERE id=? AND lease_owner=? AND status='running'
                  AND cancel_requested=0 AND calls_used < budget_calls
            """, (lease_until, now, task_id, owner))
        return result.rowcount == 1

    def renew_ai_lease(self, task_id: str, owner: str, now: str, lease_until: str) -> bool:
        with self._connection() as connection:
            result = connection.execute("""
                UPDATE ai_tasks SET lease_expires=?, updated_at=?
                WHERE id=? AND lease_owner=? AND status='running' AND cancel_requested=0
            """, (lease_until, now, task_id, owner))
        return result.rowcount == 1

    def finish_ai_task(self, task_id: str, owner: str, status: str, result: dict | None,
                       error: str | None, now: str) -> bool:
        with self._connection() as connection:
            result_row = connection.execute("""
                UPDATE ai_tasks
                SET status=?, result_json=?, error=?, lease_owner=NULL, lease_expires=NULL, updated_at=?
                WHERE id=? AND lease_owner=? AND status='running'
            """, (status, json.dumps(result, ensure_ascii=False) if result is not None else None,
                  error, now, task_id, owner))
        return result_row.rowcount == 1

    def cancel_ai_task(self, task_id: str, now: str) -> str | None:
        with self._connection() as connection:
            running = connection.execute("""
                UPDATE ai_tasks SET cancel_requested=1, updated_at=?
                WHERE id=? AND status='running'
            """, (now, task_id))
            if running.rowcount == 0:
                connection.execute("""
                    UPDATE ai_tasks SET status='cancelled', cancel_requested=1, updated_at=?
                    WHERE id=? AND status IN ('awaiting_confirmation', 'queued', 'interrupted')
                """, (now, task_id))
            row = connection.execute("SELECT status FROM ai_tasks WHERE id=?", (task_id,)).fetchone()
        return row["status"] if row else None

    def resume_ai_task(self, task_id: str, now: str) -> bool:
        with self._connection() as connection:
            result = connection.execute("""
                UPDATE ai_tasks
                SET status='queued', cancel_requested=0, error=NULL, result_json=NULL,
                    lease_owner=NULL, lease_expires=NULL, updated_at=?
                WHERE id=? AND status IN ('failed', 'cancelled', 'interrupted')
                  AND attempts < max_attempts AND calls_used < budget_calls
            """, (now, task_id))
        return result.rowcount == 1

    def recover_stale_ai_tasks(self, now: str) -> int:
        with self._connection() as connection:
            result = connection.execute("""
                UPDATE ai_tasks
                SET status='interrupted', lease_owner=NULL, lease_expires=NULL, updated_at=?
                WHERE status='running' AND lease_expires IS NOT NULL AND lease_expires <= ?
            """, (now, now))
        return result.rowcount
