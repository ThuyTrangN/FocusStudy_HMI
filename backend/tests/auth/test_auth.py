"""Tests for FocusStudy Authentication and CSRF.

Covers user registration, password verification, cookie issuance,
session revocation, CSRF headers, and identity resolution.
"""

from uuid import uuid4
import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.core.database import Base, open_engine


@pytest.fixture
def client(tmp_path, monkeypatch):
    """Fixture providing isolated database and test client."""
    db_file = tmp_path / "test_auth.sqlite3"
    docs_dir = tmp_path / "docs"
    monkeypatch.setenv("FOCUSSTUDY_DB", str(db_file))
    monkeypatch.setenv("FOCUSSTUDY_DOCS", str(docs_dir))
    monkeypatch.setenv("FOCUSSTUDY_MODELS", str(tmp_path / "models"))
    monkeypatch.setenv("FOCUSSTUDY_ALLOWED_ORIGINS", "http://localhost:8082")

    engine = open_engine(db_file)
    Base.metadata.create_all(engine)
    engine.dispose()

    with TestClient(app) as test_client:
        yield test_client


def test_register_success(client: TestClient):
    """Register a new user successfully."""
    payload = {"email": "huy@example.com", "name": "Huy Nguyen", "password": "securepassword123"}
    resp = client.post("/api/v1/auth/register", json=payload)
    assert resp.status_code == 201
    data = resp.json()
    assert data["email"] == "huy@example.com"
    assert data["name"] == "Huy Nguyen"
    assert "id" in data


def test_register_duplicate_email(client: TestClient):
    """Duplicate email registration returns 409 Conflict."""
    payload = {"email": "dup@example.com", "name": "User One", "password": "password123"}
    resp1 = client.post("/api/v1/auth/register", json=payload)
    assert resp1.status_code == 201

    resp2 = client.post("/api/v1/auth/register", json=payload)
    assert resp2.status_code == 409
    assert resp2.json()["error"]["code"] == "EMAIL_EXISTS"


def test_register_invalid_inputs(client: TestClient):
    """Validation errors return 422 with issue details."""
    # Invalid email
    resp1 = client.post(
        "/api/v1/auth/register",
        json={"email": "invalidemail", "name": "Test", "password": "pass"},
    )
    assert resp1.status_code == 422

    # Short password
    resp2 = client.post(
        "/api/v1/auth/register",
        json={"email": "valid@example.com", "name": "Test", "password": "12"},
    )
    assert resp2.status_code == 422


def test_login_success(client: TestClient):
    """Successful login sets auth_session cookie and returns csrf_token."""
    client.post(
        "/api/v1/auth/register",
        json={"email": "login@example.com", "name": "Login User", "password": "mysecretpassword"},
    )

    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "login@example.com", "password": "mysecretpassword"},
    )
    assert login_resp.status_code == 200
    data = login_resp.json()
    assert "csrf_token" in data
    assert data["user"]["email"] == "login@example.com"
    assert "auth_session" in login_resp.cookies


def test_login_invalid_credentials(client: TestClient):
    """Wrong password or non-existent user returns 401 Unauthorized."""
    # Non-existent user
    resp1 = client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@example.com", "password": "somepassword"},
    )
    assert resp1.status_code == 401
    assert resp1.json()["error"]["code"] == "UNAUTHORIZED"

    # Wrong password
    client.post(
        "/api/v1/auth/register",
        json={"email": "real@example.com", "name": "Real User", "password": "correctpassword"},
    )
    resp2 = client.post(
        "/api/v1/auth/login",
        json={"email": "real@example.com", "password": "wrongpassword"},
    )
    assert resp2.status_code == 401


def test_profile_and_csrf_endpoints(client: TestClient):
    """GET /auth/me and GET /auth/csrf retrieve authenticated state."""
    client.post(
        "/api/v1/auth/register",
        json={"email": "profile@example.com", "name": "Profile User", "password": "pass1234"},
    )
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "profile@example.com", "password": "pass1234"},
    )
    csrf_token = login_resp.json()["csrf_token"]

    # Profile endpoint
    me_resp = client.get("/api/v1/auth/me")
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == "profile@example.com"

    # CSRF endpoint
    csrf_resp = client.get("/api/v1/auth/csrf")
    assert csrf_resp.status_code == 200
    assert csrf_resp.json()["csrf_token"] == csrf_token


def test_csrf_protection_on_mutating_requests(client: TestClient):
    """State-changing requests without matching X-CSRF-Token header are rejected with 403."""
    client.post(
        "/api/v1/auth/register",
        json={"email": "csrf@example.com", "name": "CSRF User", "password": "pass1234"},
    )
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "csrf@example.com", "password": "pass1234"},
    )
    csrf_token = login_resp.json()["csrf_token"]

    # Logout without CSRF header fails
    fail_logout = client.post("/api/v1/auth/logout")
    assert fail_logout.status_code == 403
    assert fail_logout.json()["error"]["code"] == "FORBIDDEN"

    # Logout with incorrect CSRF header fails
    fail_logout2 = client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": "badtoken"})
    assert fail_logout2.status_code == 403

    # Logout with correct CSRF header succeeds
    ok_logout = client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf_token})
    assert ok_logout.status_code == 204

    # Subsequent /auth/me returns 401 because session is revoked
    subsequent_me = client.get("/api/v1/auth/me")
    assert subsequent_me.status_code == 401

