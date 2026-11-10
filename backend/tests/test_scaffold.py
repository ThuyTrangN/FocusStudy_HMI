import re
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from starlette.websockets import WebSocketDisconnect

from backend.app.main import app
from backend.app.core.database import get_db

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
GET /evaluations/{eid}
PUT /evaluations/{eid}/survey
GET /models/status
GET /health
"""

@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("FOCUSSTUDY_DB", str(tmp_path / "db.sqlite3"))
    monkeypatch.setenv("FOCUSSTUDY_DOCS", str(tmp_path / "docs"))
    monkeypatch.setenv("FOCUSSTUDY_MODELS", str(tmp_path / "absent"))
    with TestClient(app) as client:
        yield client

def test_startup_and_contracts(client):
    assert client.get("/docs").status_code == 200
    assert client.get("/api/v1/health").json() == {"status": "ok"}
    branch = {"ready": False, "reason": "not_integrated"}
    assert client.get("/api/v1/models/status").json() == {"head": branch, "gaze": branch}
    paths = client.get("/openapi.json").json()["paths"]
    for line in EXPECTED.strip().splitlines():
        method, path = line.split()
        spec = paths["/api/v1" + path][method.lower()]
        if path not in ("/health", "/models/status"):
            assert "501" in spec["responses"]

def test_db_dependency(client):
    from starlette.requests import Request
    dependency = get_db(Request({"type": "http", "app": app}))
    with next(dependency) as session:
        assert session.scalar(text("PRAGMA foreign_keys")) == 1
    dependency.close()

def test_stubs(client):
    for line in EXPECTED.strip().splitlines():
        method, path = line.split()
        if path in ("/health", "/models/status"):
            continue
        body = {"email": "demo@example.org", "password": "test"}
        if path.endswith("/register"):
            body["name"] = "Demo"
        url = "/api/v1" + re.sub(r"{\w+}", str(uuid4()), path)
        response = client.request(method, url, json=body)
        assert response.status_code == 501, (line, response.text)
        error = response.json()["error"]
        assert error["code"] == "NOT_IMPLEMENTED"
        assert UUID(error["request_id"])
        assert isinstance(error["details"], dict)
        assert error["message"]

def test_ws_stub(client):
    with client.websocket_connect(f"/api/v1/sessions/{uuid4()}/stream",
                                  headers={"origin": "http://localhost:8082"}) as socket:
        assert socket.receive_json()["error"]["code"] == "NOT_IMPLEMENTED"
        with pytest.raises(WebSocketDisconnect) as closed:
            socket.receive_json()
        assert closed.value.code == 1000
