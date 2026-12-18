"""Schema step 49 (``app/migrations/m049_assistant_server_tokens.py``): ``api_tokens.from_server``.

A database at step 48 keeps its tokens, each with ``from_server = 0``; the step is safe to run twice."""
from __future__ import annotations

from app import db, migrations
from app.migrations import m049_assistant_server_tokens as m049
from conftest import insert_users

NOW = "2026-12-18T10:00:00.000000Z"


def test_step_49_follows_step_48():
    step = migrations.steps()[48]
    assert step.version == 49 and step.name == "m049_assistant_server_tokens" and step.atomic


def test_a_step_48_database_keeps_its_tokens(tmp_path):
    conn = db.connect(tmp_path / "kidney.db")
    assert db.migrate(conn, migrations.steps()[:48]) == list(range(1, 49))
    insert_users(conn, [(1, "admin")])
    conn.execute("""INSERT INTO api_tokens (user_id, name, token_hash, prefix, scopes, created_at, expires_at)
                    VALUES (1, 'Open WebUI', ?, 'kha_abcdefgh', 'assistant:read', ?, ?)""", ("0" * 64, NOW, NOW))
    conn.commit()
    assert db.migrate(conn) == list(range(49, db.SCHEMA_VERSION + 1))
    m049.migrate(conn)  # again: nothing changes
    assert [tuple(r) for r in conn.execute("SELECT name, from_server FROM api_tokens")] == [("Open WebUI", 0)]
