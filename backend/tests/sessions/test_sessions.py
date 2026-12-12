"""Tests for FocusStudy Sessions Module.

Covers session lifecycle state transitions, timer intervals, concurrency state versions,
command deduplication (idempotency), document attachment, and study data cleanup.
"""

from datetime import datetime, timezone
from uuid import uuid4
import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.core.database import Base, open_engine


@pytest.fixture
def auth_client(tmp_path, monkeypatch):
    """Fixture providing initialized database and authenticated TestClient."""
    db_file = tmp_path / "test_sessions.sqlite3"
    docs_dir = tmp_path / "docs"
    monkeypatch.setenv("FOCUSSTUDY_DB", str(db_file))
    monkeypatch.setenv("FOCUSSTUDY_DOCS", str(docs_dir))
    monkeypatch.setenv("FOCUSSTUDY_MODELS", str(tmp_path / "models"))
    monkeypatch.setenv("FOCUSSTUDY_ALLOWED_ORIGINS", "http://localhost:8082")

    engine = open_engine(db_file)
    Base.metadata.create_all(engine)
    engine.dispose()

    with TestClient(app) as client:
        # Register and log in test user
        client.post(
            "/api/v1/auth/register",
            json={"email": "session_user@example.com", "name": "Session Tester", "password": "pass1234"},
        )
        login_res = client.post(
            "/api/v1/auth/login",
            json={"email": "session_user@example.com", "password": "pass1234"},
        )
        csrf_token = login_res.json()["csrf_token"]
        client.headers.update({"X-CSRF-Token": csrf_token})
        yield client


def test_create_and_snapshot_session(auth_client: TestClient):
    """Create session and fetch detail snapshot."""
    body = {
        "goal": "Read Chapter 1",
        "planned_duration_ms": 1500000,
        "activity_mode": "reading",
        "condition": "B",
    }
    resp = auth_client.post("/api/v1/sessions", json=body)
    assert resp.status_code == 201
    data = resp.json()

    assert data["goal"] == "Read Chapter 1"
    assert data["status"] == "ready"
    assert data["state_version"] == 0
    assert data["support"]["enabled"] is True
    sid = data["id"]

    # Detail snapshot
    snap_resp = auth_client.get(f"/api/v1/sessions/{sid}")
    assert snap_resp.status_code == 200
    snap_data = snap_resp.json()
    assert snap_data["id"] == sid
    assert snap_data["active_ms"] == 0


def test_single_open_session_constraint(auth_client: TestClient):
    """Attempting to create a second active session returns 409 Conflict."""
    body = {
        "goal": "Session 1",
        "planned_duration_ms": 1000000,
        "activity_mode": "watching",
        "condition": "A",
    }
    resp1 = auth_client.post("/api/v1/sessions", json=body)
    assert resp1.status_code == 201

    resp2 = auth_client.post("/api/v1/sessions", json=body)
    assert resp2.status_code == 409
    assert resp2.json()["error"]["code"] == "ACTIVE_SESSION_EXISTS"


def test_list_sessions_and_filter(auth_client: TestClient):
    """Listing sessions supports status filtering and pagination."""
    # Create session 1
    resp1 = auth_client.post(
        "/api/v1/sessions",
        json={"goal": "Session 1", "planned_duration_ms": 1000000, "activity_mode": "reading", "condition": "A"},
    )
    sid1 = resp1.json()["id"]

    # Cancel session 1 to allow creating session 2
    cmd = {
        "event_id": str(uuid4()),
        "expected_state_version": 0,
        "client_at": datetime.now(timezone.utc).isoformat(),
    }
    auth_client.post(f"/api/v1/sessions/{sid1}/cancel", json=cmd)

    # Create session 2
    auth_client.post(
        "/api/v1/sessions",
        json={"goal": "Session 2", "planned_duration_ms": 2000000, "activity_mode": "exercise", "condition": "B"},
    )

    list_resp = auth_client.get("/api/v1/sessions")
    assert list_resp.status_code == 200
    items = list_resp.json()["items"]
    assert len(items) == 2

    filter_resp = auth_client.get("/api/v1/sessions?status=ready")
    assert filter_resp.status_code == 200
    ready_items = filter_resp.json()["items"]
    assert len(ready_items) == 1
    assert ready_items[0]["status"] == "ready"


def test_session_lifecycle_flow(auth_client: TestClient):
    """Test start -> pause -> resume -> break -> resume -> finish state transitions."""
    resp = auth_client.post(
        "/api/v1/sessions",
        json={"goal": "Lifecycle test", "planned_duration_ms": 1800000, "activity_mode": "reading", "condition": "B"},
    )
    sid = resp.json()["id"]
    version = 0

    # 1. Start session (ready -> running)
    cmd_start = {
        "event_id": str(uuid4()),
        "expected_state_version": version,
        "client_at": datetime.now(timezone.utc).isoformat(),
    }
    start_res = auth_client.post(f"/api/v1/sessions/{sid}/start", json=cmd_start)
    assert start_res.status_code == 200
    assert start_res.json()["status"] == "running"
    assert start_res.json()["state_version"] == 1
    version = 1

    # 2. Pause session (running -> paused)
    cmd_pause = {
        "event_id": str(uuid4()),
        "expected_state_version": version,
        "client_at": datetime.now(timezone.utc).isoformat(),
    }
    pause_res = auth_client.post(f"/api/v1/sessions/{sid}/pause", json=cmd_pause)
    assert pause_res.status_code == 200
    assert pause_res.json()["status"] == "paused"
    assert pause_res.json()["state_version"] == 2
    version = 2

    # 3. Resume session (paused -> running)
    cmd_resume = {
        "event_id": str(uuid4()),
        "expected_state_version": version,
        "client_at": datetime.now(timezone.utc).isoformat(),
    }
    res_res = auth_client.post(f"/api/v1/sessions/{sid}/resume", json=cmd_resume)
    assert res_res.status_code == 200
    assert res_res.json()["status"] == "running"
    version = 3

    # 4. Break session (running -> break)
    cmd_break = {
        "event_id": str(uuid4()),
        "expected_state_version": version,
        "client_at": datetime.now(timezone.utc).isoformat(),
    }
    break_res = auth_client.post(f"/api/v1/sessions/{sid}/break", json=cmd_break)
    assert break_res.status_code == 200
    assert break_res.json()["status"] == "break"
    version = 4

    # 5. Finish session (break -> completed)
    cmd_finish = {
        "event_id": str(uuid4()),
        "expected_state_version": version,
        "client_at": datetime.now(timezone.utc).isoformat(),
    }
    finish_res = auth_client.post(f"/api/v1/sessions/{sid}/finish", json=cmd_finish)
    assert finish_res.status_code == 200
    assert finish_res.json()["status"] == "completed"
    assert finish_res.json()["state_version"] == 5


def test_command_idempotency_and_version_mismatch(auth_client: TestClient):
    """Command deduplication returns cached result; version mismatch returns 409."""
    resp = auth_client.post(
        "/api/v1/sessions",
        json={"goal": "Idempotency test", "planned_duration_ms": 1200000, "activity_mode": "watching", "condition": "A"},
    )
    sid = resp.json()["id"]

    event_id = str(uuid4())
    client_time = datetime.now(timezone.utc).isoformat()
    cmd = {"event_id": event_id, "expected_state_version": 0, "client_at": client_time}

    # First execution succeeds
    res1 = auth_client.post(f"/api/v1/sessions/{sid}/start", json=cmd)
    assert res1.status_code == 200
    snap1 = res1.json()

    # Re-sending identical command returns idempotent cached snapshot
    res2 = auth_client.post(f"/api/v1/sessions/{sid}/start", json=cmd)
    assert res2.status_code == 200
    snap2 = res2.json()
    assert snap1["state_version"] == snap2["state_version"]

    # Re-sending same event_id with altered payload triggers 409 Conflict
    altered_cmd = {"event_id": event_id, "expected_state_version": 0, "client_at": client_time, "reason": "different"}
    res_conflict = auth_client.post(f"/api/v1/sessions/{sid}/start", json=altered_cmd)
    assert res_conflict.status_code == 409
    assert res_conflict.json()["error"]["code"] == "COMMAND_PAYLOAD_MISMATCH"

    # Sending command with stale version triggers 409 VERSION_MISMATCH
    stale_cmd = {"event_id": str(uuid4()), "expected_state_version": 0, "client_at": client_time}
    res_stale = auth_client.post(f"/api/v1/sessions/{sid}/pause", json=stale_cmd)
    assert res_stale.status_code == 409
    assert res_stale.json()["error"]["code"] == "VERSION_MISMATCH"


def test_attach_document_and_delete_session(auth_client: TestClient):
    """Attaching document updates snapshot version; delete cascades session records."""
    resp = auth_client.post(
        "/api/v1/sessions",
        json={"goal": "Document test", "planned_duration_ms": 900000, "activity_mode": "reading", "condition": "A"},
    )
    sid = resp.json()["id"]

    from io import BytesIO
    from pypdf import PdfWriter
    w = PdfWriter(); w.add_blank_page(width=100, height=100); buf = BytesIO(); w.write(buf)
    up = auth_client.post("/api/v1/documents", files={"file": ("t.pdf", buf.getvalue(), "application/pdf")})
    assert up.status_code == 201, up.text

    doc_id = up.json()["id"]
    doc_cmd = {
        "event_id": str(uuid4()),
        "expected_state_version": 0,
        "client_at": datetime.now(timezone.utc).isoformat(),
        "document_id": doc_id,
    }
    attach_res = auth_client.put(f"/api/v1/sessions/{sid}/document", json=doc_cmd)
    assert attach_res.status_code == 200
    assert attach_res.json()["document_id"] == doc_id
    assert attach_res.json()["state_version"] == 1

    # Delete session
    del_res = auth_client.delete(f"/api/v1/sessions/{sid}")
    assert del_res.status_code == 204

    # Subsequent GET returns 404
    get_res = auth_client.get(f"/api/v1/sessions/{sid}")
    assert get_res.status_code == 404

    bad = dict(doc_cmd, event_id=str(uuid4()), expected_state_version=1, document_id=str(uuid4()))
    assert auth_client.put(f"/api/v1/sessions/{sid}/document", json=bad).status_code == 404


def test_delete_study_data(auth_client: TestClient):
    """DELETE /users/me/study-data clears all sessions for user."""
    auth_client.post(
        "/api/v1/sessions",
        json={"goal": "Data cleanup test", "planned_duration_ms": 600000, "activity_mode": "exercise", "condition": "A"},
    )
    del_data_res = auth_client.delete("/api/v1/users/me/study-data")
    assert del_data_res.status_code == 204

    # List should now be empty
    list_res = auth_client.get("/api/v1/sessions")
    assert list_res.status_code == 200
    assert len(list_res.json()["items"]) == 0


def test_snapshot_includes_created_started_ended_timestamps(auth_client: TestClient):
    """SessionSnapshot and Report expose created_at, started_at, and ended_at."""
    create_res = auth_client.post(
        "/api/v1/sessions",
        json={"goal": "Timestamp check", "planned_duration_ms": 600000, "activity_mode": "reading", "condition": "A"},
    )
    assert create_res.status_code == 201
    created = create_res.json()
    assert created["created_at"] is not None
    assert created["started_at"] is None
    assert created["ended_at"] is None

    sid = created["id"]
    start_res = auth_client.post(
        f"/api/v1/sessions/{sid}/start",
        json={"event_id": str(uuid4()), "expected_state_version": 0, "client_at": datetime.now(timezone.utc).isoformat()},
    )
    started = start_res.json()
    assert started["started_at"] is not None
    assert started["ended_at"] is None

    finish_res = auth_client.post(
        f"/api/v1/sessions/{sid}/finish",
        json={"event_id": str(uuid4()), "expected_state_version": 1, "client_at": datetime.now(timezone.utc).isoformat()},
    )
    finished = finish_res.json()
    assert finished["created_at"] == created["created_at"]
    assert finished["started_at"] is not None
    assert finished["ended_at"] is not None

    report_res = auth_client.get(f"/api/v1/sessions/{sid}/report")
    assert report_res.status_code == 200
    report = report_res.json()
    assert report["created_at"] is not None
    assert report["started_at"] is not None
    assert report["ended_at"] is not None


def test_terminated_session_lifecycle_and_owner_permissions(auth_client: TestClient):
    """Terminated sessions block reopening/support toggle; other users receive 404."""
    create_res = auth_client.post(
        "/api/v1/sessions",
        json={"goal": "Lifecycle guard", "planned_duration_ms": 600000, "activity_mode": "reading", "condition": "B"},
    )
    sid = create_res.json()["id"]
    auth_client.post(
        f"/api/v1/sessions/{sid}/cancel",
        json={"event_id": str(uuid4()), "expected_state_version": 0, "client_at": datetime.now(timezone.utc).isoformat()},
    )

    # Cannot resume, start, or finish a cancelled session
    for action in ("start", "resume", "finish", "pause", "break"):
        r = auth_client.post(
            f"/api/v1/sessions/{sid}/{action}",
            json={"event_id": str(uuid4()), "expected_state_version": 1, "client_at": datetime.now(timezone.utc).isoformat()},
        )
        assert r.status_code == 409

    # Cannot toggle support on a terminated session
    sup = auth_client.put(
        f"/api/v1/sessions/{sid}/support",
        json={"enabled": False, "event_id": str(uuid4()), "expected_state_version": 1, "client_at": datetime.now(timezone.utc).isoformat()},
    )
    assert sup.status_code == 409
    assert sup.json()["error"]["code"] == "SESSION_TERMINATED"

    # Register & log in as a second user -> cannot access first user's session
    with TestClient(app) as other:
        other.post("/api/v1/auth/register", json={"email": "other_guard@example.com", "name": "Other", "password": "pass1234"})
        login = other.post("/api/v1/auth/login", json={"email": "other_guard@example.com", "password": "pass1234"})
        other.headers.update({"X-CSRF-Token": login.json()["csrf_token"]})
        assert other.get(f"/api/v1/sessions/{sid}").status_code == 404
        assert other.get(f"/api/v1/sessions/{sid}/documents").status_code == 404
        assert other.delete(f"/api/v1/sessions/{sid}").status_code == 404


