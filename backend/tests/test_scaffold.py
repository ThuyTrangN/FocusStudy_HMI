import re
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from backend.app.main import app
from backend.app.core.database import Base, open_engine, get_db

EXPECTED = """
POST /auth/register
POST /auth/login
POST /auth/logout
GET /auth/me
GET /auth/csrf
POST /sessions
GET /sessions
GET /sessions/{sid}
POST /sessions/{sid}/start
POST /sessions/{sid}/pause
POST /sessions/{sid}/break
POST /sessions/{sid}/resume
POST /sessions/{sid}/finish
POST /sessions/{sid}/cancel
DELETE /sessions/{sid}
DELETE /users/me/study-data
PUT /sessions/{sid}/document
POST /documents
GET /documents
GET /documents/{did}
GET /documents/{did}/file
DELETE /documents/{did}
POST /sessions/{sid}/calibrations
GET /sessions/{sid}/calibrations/current
POST /sessions/{sid}/calibrations/{cid}/target
POST /sessions/{sid}/calibrations/{cid}/finish
POST /sessions/{sid}/calibrations/{cid}/cancel
PUT /sessions/{sid}/support
GET /sessions/{sid}/support
GET /sessions/{sid}/prompts
POST /sessions/{sid}/prompts/{pid}/shown
POST /sessions/{sid}/prompts/{pid}/feedback
PUT /sessions/{sid}/prompts/{pid}/rating
GET /sessions/{sid}/report
GET /sessions/{sid}/events
GET /sessions/{sid}/export.csv
POST /sessions/{sid}/interactions
POST /sessions/{sid}/annotations
PUT /sessions/{sid}/survey
POST /evaluations
GET /evaluations
GET /evaluations/{eid}
GET /evaluations/{eid}/survey
GET /sessions/{sid}/survey
PUT /evaluations/{eid}/survey
GET /models/status
GET /health
"""

# Modules currently implemented by Huy
IMPLEMENTED_PREFIXES = ("/auth", "/sessions", "/users/me/study-data", "/documents", "/evaluations")


@pytest.fixture
def client(tmp_path, monkeypatch):
    db_file = tmp_path / "db.sqlite3"
    monkeypatch.setenv("FOCUSSTUDY_DB", str(db_file))
    monkeypatch.setenv("FOCUSSTUDY_DOCS", str(tmp_path / "docs"))
    monkeypatch.setenv("FOCUSSTUDY_MODELS", str(tmp_path / "absent"))
    monkeypatch.setenv("FOCUSSTUDY_ALLOWED_ORIGINS", "http://localhost:8082")

    engine = open_engine(db_file)
    Base.metadata.create_all(engine)
    engine.dispose()

    with TestClient(app) as test_client:
        yield test_client


def test_startup_and_contracts(client):
    assert client.get("/docs").status_code == 200
    assert client.get("/api/v1/health").json() == {"status": "ok"}
    branch = {"ready": False, "reason": "not_integrated"}
    assert client.get("/api/v1/models/status").json() == {"head": branch, "gaze": branch}
    paths = client.get("/openapi.json").json()["paths"]
    for line in EXPECTED.strip().splitlines():
        method, path = line.split()
        spec = paths["/api/v1" + path][method.lower()]
        if path not in ("/health", "/models/status") and not (path.startswith("/evaluations") or path.endswith(("/annotations", "/interactions", "/survey"))):
            assert "501" in spec["responses"]


def test_db_dependency(client):
    from starlette.requests import Request

    dependency = get_db(Request({"type": "http", "app": app}))
    with next(dependency) as session:
        assert session.scalar(text("PRAGMA foreign_keys")) == 1
    dependency.close()


def test_stubs_for_pending_modules(client):
    """Remaining partner modules (Trang, Linh, Kha) continue to return 501 NOT_IMPLEMENTED."""
    # Register and log in so require_identity passes to reach the 501 stub
    client.post(
        "/api/v1/auth/register",
        json={"email": "scaffold@example.org", "name": "Scaffold", "password": "password123"},
    )
    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": "scaffold@example.org", "password": "password123"},
    )
    csrf_token = login_res.json()["csrf_token"]
    headers = {"X-CSRF-Token": csrf_token}

    for line in EXPECTED.strip().splitlines():
        method, path = line.split()
        if path in ("/health", "/models/status"):
            continue
        # Skip endpoints implemented in Core/Auth/Sessions
        if not any(segment in path for segment in ("/calibrations", "/support", "/prompts")):
            continue

        url = "/api/v1" + re.sub(r"{\w+}", str(uuid4()), path)

        if path == "/documents" and method == "POST":
            files = {"file": ("test.pdf", b"%PDF-1.4 mock content", "application/pdf")}
            response = client.request(method, url, files=files, headers=headers)
        else:
            # Provide schema-compliant bodies for endpoints with strict Pydantic extra="forbid"
            body = None
            if method in ("POST", "PUT", "PATCH"):
                if path == "/evaluations":
                    body = {"participant_code": "P01", "order": "A_FIRST", "document_codes": ["DOC1"]}
                elif path == "/evaluations/{eid}/survey":
                    body = {"questionnaire_version": "1.0", "sus_answers": [1, 2, 3], "comments": None}
                elif path == "/sessions/{sid}/interactions":
                    body = {"batch_id": str(uuid4()), "items": []}
                elif path == "/sessions/{sid}/annotations":
                    body = {"event_id": str(uuid4()), "label": "test", "start_ms": 0, "end_ms": 100, "scope": "s"}
                elif path == "/sessions/{sid}/survey":
                    body = {"questionnaire_version": "1.0", "answers": {}}
                elif path == "/sessions/{sid}/calibrations":
                    body = {"branch": "head", "event_id": str(uuid4()), "expected_state_version": 0, "client_at": "2026-11-16T00:00:00Z"}
                elif path == "/sessions/{sid}/calibrations/{cid}/target":
                    body = {"event_id": str(uuid4()), "target_id": "T1"}
                elif path in ("/sessions/{sid}/calibrations/{cid}/finish", "/sessions/{sid}/calibrations/{cid}/cancel"):
                    body = {"event_id": str(uuid4())}
                elif path == "/sessions/{sid}/support":
                    body = {"enabled": True, "event_id": str(uuid4()), "expected_state_version": 0, "client_at": "2026-11-16T00:00:00Z"}
                elif path == "/sessions/{sid}/prompts/{pid}/shown":
                    body = {"event_id": str(uuid4()), "client_at": "2026-11-16T00:00:00Z"}
                elif path == "/sessions/{sid}/prompts/{pid}/feedback":
                    body = {"event_id": str(uuid4()), "choice": "return_to_study"}
                elif path == "/sessions/{sid}/prompts/{pid}/rating":
                    body = {"helpful": True}
                else:
                    body = {}

            response = client.request(method, url, json=body, headers=headers)

        assert response.status_code == 501, (line, response.text)
        error = response.json()["error"]
        assert error["code"] == "NOT_IMPLEMENTED"
        assert UUID(error["request_id"])
        assert isinstance(error["details"], dict)
        assert error["message"]
