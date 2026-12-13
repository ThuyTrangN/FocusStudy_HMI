"""API, ownership, lifecycle, cascade and migration tests on temporary data only."""
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.tests.sessions.test_multi_doc import ctx
from backend.app.core.database import open_engine
from backend.app.modules.auth.models import UserModel
from backend.app.modules.documents.models import DocumentRecord
from backend.app.modules.sessions.models import StudySessionModel, SessionDocumentModel


def linked(ctx):
    client, _, upload, create = ctx
    sid = create()["id"]
    did = upload(pages=3)
    assert client.put(f"/api/v1/sessions/{sid}/documents/{did}").status_code == 200
    return client, sid, did, f"/api/v1/sessions/{sid}/documents/{did}/position"


def save(client, url, page=2, zoom=125):
    return client.put(url, json={"page_number": page, "zoom": zoom})


def count(client):
    with client.app.state.engine.connect() as conn:
        return conn.scalar(text("SELECT count(*) FROM session_document_positions"))


def transition(client, sid, action):
    snapshot = client.get(f"/api/v1/sessions/{sid}").json()
    response = client.post(f"/api/v1/sessions/{sid}/{action}", json={
        "event_id": str(uuid4()), "expected_state_version": snapshot["state_version"],
        "client_at": datetime.now(timezone.utc).isoformat(),
    })
    assert response.status_code == 200, response.text


def test_default_is_not_persisted(ctx):
    client, sid, did, url = linked(ctx)
    response = client.get(url)
    assert response.status_code == 200
    assert response.json() == {
        "session_id": sid, "document_id": did, "page_number": 1,
        "zoom": 100, "updated_at": None,
    }
    assert response.headers["cache-control"] == "private, no-store"
    assert count(client) == 0


def test_upsert_and_identical_retry(ctx):
    client, sid, did, url = linked(ctx)
    before = client.get(f"/api/v1/sessions/{sid}").json()
    first = save(client, url)
    assert first.status_code == 200, first.text
    assert first.headers["cache-control"] == "private, no-store"
    body = first.json()
    assert body["updated_at"].endswith("Z")
    assert client.get(url).json() == body
    assert save(client, url).json() == body
    changed = save(client, url, page=3, zoom=400).json()
    assert changed["page_number"] == 3 and changed["zoom"] == 400
    assert changed["updated_at"] >= body["updated_at"]
    assert count(client) == 1
    after = client.get(f"/api/v1/sessions/{sid}").json()
    assert after["state_version"] == before["state_version"]
    assert after["document_id"] == before["document_id"]


@pytest.mark.parametrize("body", [
    {"page_number": 0, "zoom": 100}, {"page_number": 4, "zoom": 100},
    {"page_number": 1, "zoom": 24}, {"page_number": 1, "zoom": 401},
    {"page_number": True, "zoom": 100}, {"page_number": "1", "zoom": 100},
    {"page_number": 1.5, "zoom": 100}, {"page_number": 1, "zoom": 100.5},
    {"page_number": 1, "zoom": True}, {"page_number": 1, "zoom": "100"},
    {"page_number": 1}, {"page_number": 1, "zoom": None},
    {"page_number": 1, "zoom": 100, "owner_id": str(uuid4())},
    {"page_number": 1, "zoom": 100, "updated_at": "2026-01-01T00:00:00Z"},
])
def test_invalid_values_do_not_mutate(ctx, body):
    client, _, _, url = linked(ctx)
    initial = save(client, url).json()
    response = client.put(url, json=body)
    assert response.status_code == 422, response.text
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
    assert client.get(url).json() == initial


@pytest.mark.parametrize("zoom", [25, 100, 400])
def test_boundaries(ctx, zoom):
    client, _, _, url = linked(ctx)
    assert save(client, url, page=1, zoom=zoom).status_code == 200


@pytest.mark.parametrize("state", ["ready", "running", "paused", "break"])
def test_open_states_allow_write(ctx, state):
    client, sid, _, url = linked(ctx)
    if state != "ready":
        transition(client, sid, "start")
        if state != "running":
            transition(client, sid, "pause" if state == "paused" else "break")
    assert save(client, url).status_code == 200


@pytest.mark.parametrize("action", ["finish", "cancel"])
def test_terminal_read_only(ctx, action):
    client, sid, _, url = linked(ctx)
    initial = save(client, url).json()
    if action == "finish":
        transition(client, sid, "start")
    transition(client, sid, action)
    result = save(client, url, page=3)
    assert result.status_code == 409
    assert result.json()["error"]["code"] == "SESSION_TERMINATED"
    assert client.get(url).json() == initial


def test_terminal_default_still_readable(ctx):
    client, sid, _, url = linked(ctx)
    transition(client, sid, "cancel")
    assert client.get(url).json()["updated_at"] is None
    assert save(client, url).status_code == 409
    assert count(client) == 0


def test_unlinked_and_nonexistent_resources(ctx):
    client, sid, did, url = linked(ctx)
    assert client.delete(f"/api/v1/sessions/{sid}/documents/{did}").status_code == 200
    for address in [url, url.replace(sid, str(uuid4())), url.replace(did, str(uuid4()))]:
        assert client.get(address).status_code == 404
        assert save(client, address).status_code == 404
    assert count(client) == 0


def test_both_owners_checked_even_if_link_corrupted(ctx):
    client, sid, did, url = linked(ctx)
    assert save(client, url).status_code == 200
    new = client.post("/api/v1/auth/register", json={
        "email": "other@example.com", "name": "Other", "password": "pass1234",
    })
    assert new.status_code == 201
    other_id = new.json()["id"]
    # Simulate inconsistent legacy link: same session, foreign-owner document.
    with client.app.state.engine.begin() as conn:
        conn.execute(text("UPDATE documents SET owner_id=:uid WHERE id=:did"), {"uid": other_id, "did": did})
    assert client.get(url).status_code == 404
    assert save(client, url).status_code == 404
    # Other user owns the PDF, but not the session.
    login = client.post("/api/v1/auth/login", json={"email": "other@example.com", "password": "pass1234"})
    client.headers["X-CSRF-Token"] = login.json()["csrf_token"]
    assert client.get(url).status_code == 404
    assert save(client, url).status_code == 404


def test_auth_and_csrf(ctx):
    client, _, _, url = linked(ctx)
    client.headers.pop("X-CSRF-Token")
    assert save(client, url).status_code == 403
    assert count(client) == 0
    client.cookies.clear()
    assert client.get(url).status_code == 401
    assert save(client, url).status_code == 401


def test_unlink_cleans_and_relink_starts_default(ctx):
    client, sid, did, url = linked(ctx)
    save(client, url)
    assert client.delete(f"/api/v1/sessions/{sid}/documents/{did}").status_code == 200
    assert count(client) == 0
    assert client.get(f"/api/v1/documents/{did}").status_code == 200
    client.put(f"/api/v1/sessions/{sid}/documents/{did}")
    assert client.get(url).json()["updated_at"] is None


def test_same_pdf_two_sessions_isolated_and_library_delete_cascades(ctx):
    client, sid, did, url = linked(ctx)
    original = save(client, url).json()
    transition(client, sid, "cancel")
    sid2 = ctx[3]("Second")["id"]
    client.put(f"/api/v1/sessions/{sid2}/documents/{did}")
    url2 = f"/api/v1/sessions/{sid2}/documents/{did}/position"
    assert client.get(url2).json()["updated_at"] is None
    save(client, url2, page=3, zoom=150)
    assert client.get(url).json() == original
    assert count(client) == 2
    assert client.delete(f"/api/v1/documents/{did}").status_code == 204
    assert count(client) == 0
    assert client.get(url).status_code == client.get(url2).status_code == 404
    assert client.get(f"/api/v1/sessions/{sid}").json()["status"] == "cancelled"


@pytest.mark.parametrize("all_data", [False, True])
def test_session_cleanup(ctx, all_data):
    client, sid, did, url = linked(ctx)
    save(client, url)
    endpoint = "/api/v1/users/me/study-data" if all_data else f"/api/v1/sessions/{sid}"
    assert client.delete(endpoint).status_code == 204
    assert count(client) == 0
    assert client.get(f"/api/v1/documents/{did}").status_code == 200


def test_migration_preserves_existing_data_and_cascades(tmp_path, monkeypatch):
    db_path = tmp_path / "upgrade.sqlite3"
    monkeypatch.setenv("FOCUSSTUDY_DB", str(db_path))
    monkeypatch.setenv("FOCUSSTUDY_DOCS", str(tmp_path / "docs"))
    monkeypatch.setenv("FOCUSSTUDY_MODELS", str(tmp_path / "models"))
    config = Config(str(Path(__file__).resolve().parents[2] / "alembic.ini"))
    assert ScriptDirectory.from_config(config).get_heads() == ["20261213_01"]
    command.upgrade(config, "20261206_01")
    engine = open_engine(db_path)
    uid, sid, did = [str(uuid4()) for _ in range(3)]
    with Session(engine) as db:
        db.add(UserModel(id=uid, email_normalized="legacy@example.com", name="Legacy", password_hash="fixture"))
        db.flush()
        db.add(DocumentRecord(id=did, owner_id=uid, filename="legacy.pdf", storage_key="fixture",
                              file_size=10, sha256="a" * 64, page_count=3,
                              created_at="2026-01-01T00:00:00Z"))
        # Insert legacy columns explicitly: the current ORM has newer fields.
        db.execute(text("""INSERT INTO study_sessions
            (id, owner_id, document_id, goal, planned_duration_ms, activity_mode,
             condition, status, state_version, config_version, model_versions_json, created_at)
            VALUES (:sid, :uid, :did, 'Keep', 60000, 'reading', 'A', 'ready', 0,
                    '1.0', '{}', :now)"""),
            {"sid": sid, "uid": uid, "did": did, "now": datetime.now(timezone.utc)})
        db.flush()
        db.add(SessionDocumentModel(session_id=sid, document_id=did))
        db.commit()
    command.upgrade(config, "head")
    with engine.begin() as conn:
        assert conn.scalar(text("SELECT goal FROM study_sessions WHERE id=:sid"), {"sid": sid}) == "Keep"
        assert conn.execute(text("SELECT break_duration_ms, break_ends_at FROM study_sessions WHERE id=:sid"), {"sid": sid}).one() == (None, None)
        assert conn.scalar(text("SELECT camera_history_started_at FROM study_sessions WHERE id=:sid"), {"sid": sid}) is None
        assert conn.scalar(text("SELECT count(*) FROM session_documents")) == 1
        assert conn.scalar(text("SELECT count(*) FROM session_document_positions")) == 0
        conn.execute(text("INSERT INTO session_document_positions VALUES (:sid,:did,2,125,:now)"),
                     {"sid": sid, "did": did, "now": datetime.now(timezone.utc)})
        conn.execute(text("DELETE FROM session_documents WHERE session_id=:sid"), {"sid": sid})
        assert conn.scalar(text("SELECT count(*) FROM session_document_positions")) == 0
        assert not conn.execute(text("PRAGMA foreign_key_check")).all()
    command.downgrade(config, "20261206_01")
    command.upgrade(config, "head")
    with engine.connect() as conn:
        assert conn.scalar(text("SELECT count(*) FROM documents")) == 1
        assert conn.scalar(text("SELECT count(*) FROM study_sessions")) == 1
    engine.dispose()
