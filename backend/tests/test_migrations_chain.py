"""Tests for coordinated Alembic migration chain across all modules."""

import sqlite3
from uuid import uuid4

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory


EXPECTED_TABLES = {
    "alembic_version",
    "users",
    "auth_sessions",
    "documents",
    "evaluations",
    "study_sessions",
    "session_documents",
    "session_intervals",
    "commands",
    "support_states",
    "prompts",
    "feedbacks",
    "ratings",
    "behavior_events",
    "calibration_runs",
    "session_surveys",
    "evaluation_surveys",
    "session_survey_revisions",
    "evaluation_survey_revisions",
    "interaction_batches",
    "interaction_items",
    "annotations",
}


def test_single_alembic_head_and_full_upgrade(tmp_path, monkeypatch):
    db_file = tmp_path / "full_chain.sqlite3"
    monkeypatch.setenv("FOCUSSTUDY_DB", str(db_file))
    monkeypatch.setenv("FOCUSSTUDY_DOCS", str(tmp_path / "docs"))
    monkeypatch.setenv("FOCUSSTUDY_MODELS", str(tmp_path / "models"))

    config = Config("backend/alembic.ini")
    script = ScriptDirectory.from_config(config)
    heads = script.get_heads()
    assert len(heads) == 1
    assert heads[0] == "20261212_01"

    command.upgrade(config, "head")

    with sqlite3.connect(db_file) as conn:
        tables = {
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        assert EXPECTED_TABLES.issubset(tables)
        assert conn.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []


def test_upgrade_from_20261206_01_preserves_data_and_downgrade_cleanly(tmp_path, monkeypatch):
    db_file = tmp_path / "incremental.sqlite3"
    monkeypatch.setenv("FOCUSSTUDY_DB", str(db_file))
    monkeypatch.setenv("FOCUSSTUDY_DOCS", str(tmp_path / "docs"))
    monkeypatch.setenv("FOCUSSTUDY_MODELS", str(tmp_path / "models"))

    config = Config("backend/alembic.ini")
    command.upgrade(config, "20261206_01")

    uid = str(uuid4())
    sid = str(uuid4())
    with sqlite3.connect(db_file) as conn:
        conn.execute(
            "INSERT INTO users(id, email_normalized, name, password_hash, role, created_at) "
            "VALUES (?, 'mig@test.invalid', 'Mig', 'hash', 'user', '2026-12-06T00:00:00Z')",
            (uid,),
        )
        conn.execute(
            "INSERT INTO study_sessions(id, owner_id, goal, planned_duration_ms, activity_mode, condition, status, state_version, config_version, model_versions_json, created_at) "
            "VALUES (?, ?, 'Keep', 600000, 'reading', 'A', 'ready', 0, '1.0', '{}', '2026-12-06T00:00:00Z')",
            (sid, uid),
        )
        conn.commit()

    command.upgrade(config, "head")
    with sqlite3.connect(db_file) as conn:
        indexes = {
            r[0]
            for r in conn.execute("SELECT name FROM sqlite_master WHERE type='index'").fetchall()
        }
        assert "ix_study_sessions_owner_status_created" in indexes
        assert "ix_study_sessions_owner_started" in indexes
        assert "ix_session_intervals_session_kind_start" in indexes
        assert conn.execute("SELECT goal FROM study_sessions WHERE id = ?", (sid,)).fetchone() == ("Keep",)
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []

    command.downgrade(config, "20261206_01")
    with sqlite3.connect(db_file) as conn:
        indexes = {
            r[0]
            for r in conn.execute("SELECT name FROM sqlite_master WHERE type='index'").fetchall()
        }
        assert "ix_study_sessions_owner_status_created" not in indexes
        assert conn.execute("SELECT goal FROM study_sessions WHERE id = ?", (sid,)).fetchone() == ("Keep",)
