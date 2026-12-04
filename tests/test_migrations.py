from __future__ import annotations

import sqlite3

from alembic import command

from change_guard.adapters.db import SQLiteReviewStore


def test_old_database_is_stamped_then_upgraded_and_can_round_trip(tmp_path):
    db = tmp_path / "legacy.db"
    with sqlite3.connect(db) as connection:
        connection.executescript("""
            CREATE TABLE reviews (
                id TEXT PRIMARY KEY, title TEXT NOT NULL, repo_path TEXT NOT NULL,
                risk TEXT NOT NULL, created_at TEXT NOT NULL, payload TEXT NOT NULL
            );
            CREATE INDEX reviews_created ON reviews(created_at DESC);
            CREATE TABLE ai_config (
                id INTEGER PRIMARY KEY CHECK (id = 1), base_url TEXT NOT NULL,
                model TEXT NOT NULL, key_ciphertext TEXT NOT NULL, key_last4 TEXT NOT NULL,
                version INTEGER NOT NULL, updated_at TEXT NOT NULL
            );
            CREATE TABLE ai_tasks (
                id TEXT PRIMARY KEY, review_id TEXT NOT NULL, status TEXT NOT NULL,
                base_url TEXT NOT NULL, model TEXT NOT NULL, key_ciphertext TEXT NOT NULL,
                key_last4 TEXT NOT NULL, config_version INTEGER NOT NULL,
                config_fingerprint TEXT NOT NULL, scope_json TEXT NOT NULL,
                budget_calls INTEGER NOT NULL, calls_used INTEGER NOT NULL DEFAULT 0,
                max_attempts INTEGER NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
                lease_owner TEXT, lease_expires TEXT,
                cancel_requested INTEGER NOT NULL DEFAULT 0, result_json TEXT, error TEXT,
                created_at TEXT NOT NULL, updated_at TEXT NOT NULL
            );
            CREATE INDEX ai_tasks_review ON ai_tasks(review_id, created_at DESC);
            INSERT INTO reviews VALUES ('rev_old', '旧卷宗', '/tmp/repo', 'low',
                                        '2026-12-01T00:00:00+00:00',
                                        '{"id":"rev_old","title":"旧卷宗"}');
        """)
    store = SQLiteReviewStore(db)
    store.init()
    assert store.get("rev_old")["title"] == "旧卷宗"
    assert store.get_preferences()["display_name"]
    with sqlite3.connect(db) as connection:
        columns = {row[1] for row in connection.execute("PRAGMA table_info(ai_tasks)")}
    assert "checkpoint_json" in columns

    config = store._alembic_config()
    command.downgrade(config, "base")
    with sqlite3.connect(db) as connection:
        names = {row[0] for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
    assert "reviews" not in names
    command.upgrade(config, "head")
    assert store.get_preferences()["display_name"]
