"""Tests for multi-document session linking, admin role, and library-delete hooks.

Covers:
- session_documents junction: add, list, remove, select active doc, duplicate link idempotency
- Completed/cancelled sessions block mutation
- Library delete: detach_document removes links, clears active doc, bumps version
- Usage count endpoint
- Admin role in /auth/me, require_admin dependency
"""

from datetime import datetime, timezone
from io import BytesIO
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfWriter
from sqlalchemy import text

from backend.app.main import app
from backend.app.core.database import Base, open_engine


def _pdf_bytes(pages: int = 1):
    """Generate a valid PDF with variable page count to guarantee unique SHA-256 digests."""
    w = PdfWriter()
    for _ in range(pages):
        w.add_blank_page(width=100, height=100)
    buf = BytesIO()
    w.write(buf)
    return buf.getvalue()


@pytest.fixture
def ctx(tmp_path, monkeypatch):
    """Fixture providing DB, authenticated client, CSRF headers, and helper functions."""
    db_file = tmp_path / "test_multi.sqlite3"
    docs_dir = tmp_path / "docs"
    monkeypatch.setenv("FOCUSSTUDY_DB", str(db_file))
    monkeypatch.setenv("FOCUSSTUDY_DOCS", str(docs_dir))
    monkeypatch.setenv("FOCUSSTUDY_MODELS", str(tmp_path / "models"))
    monkeypatch.setenv("FOCUSSTUDY_ALLOWED_ORIGINS", "http://localhost:8082")

    engine = open_engine(db_file)
    Base.metadata.create_all(engine)
    engine.dispose()

    with TestClient(app) as client:
        # Register and log in
        client.post(
            "/api/v1/auth/register",
            json={"email": "multi@example.com", "name": "Multi", "password": "pass1234"},
        )
        login_res = client.post(
            "/api/v1/auth/login",
            json={"email": "multi@example.com", "password": "pass1234"},
        )
        csrf = login_res.json()["csrf_token"]
        client.headers.update({"X-CSRF-Token": csrf})

        def upload_pdf(filename="doc.pdf", pages: int = 1):
            return client.post(
                "/api/v1/documents",
                files={"file": (filename, _pdf_bytes(pages=pages), "application/pdf")},
            ).json()["id"]

        def create_session(goal="Test"):
            return client.post(
                "/api/v1/sessions",
                json={
                    "goal": goal,
                    "planned_duration_ms": 600000,
                    "activity_mode": "reading",
                    "condition": "A",
                },
            ).json()

        yield client, engine, upload_pdf, create_session


# ---------------------------------------------------------------------------
# Multi-document linking
# ---------------------------------------------------------------------------

def test_add_list_remove_documents(ctx):
    """Add two PDFs to a session, list them, remove one, verify."""
    client, engine, upload_pdf, create_session = ctx

    sid = create_session()["id"]
    did1 = upload_pdf("a.pdf", pages=1)
    did2 = upload_pdf("b.pdf", pages=2)

    # Link two documents
    r1 = client.put(f"/api/v1/sessions/{sid}/documents/{did1}")
    assert r1.status_code == 200
    assert len(r1.json()["items"]) == 1

    r2 = client.put(f"/api/v1/sessions/{sid}/documents/{did2}")
    assert r2.status_code == 200
    items = r2.json()["items"]
    assert len(items) == 2
    linked_ids = {it["document_id"] for it in items}
    assert did1 in linked_ids and did2 in linked_ids

    # List documents
    list_res = client.get(f"/api/v1/sessions/{sid}/documents")
    assert list_res.status_code == 200
    assert len(list_res.json()["items"]) == 2

    # Remove one
    rm = client.delete(f"/api/v1/sessions/{sid}/documents/{did1}")
    assert rm.status_code == 200
    assert len(rm.json()["items"]) == 1
    assert rm.json()["items"][0]["document_id"] == did2


def test_duplicate_link_is_idempotent(ctx):
    """Adding the same PDF twice does not create a duplicate row."""
    client, _, upload_pdf, create_session = ctx
    sid = create_session()["id"]
    did = upload_pdf()

    r1 = client.put(f"/api/v1/sessions/{sid}/documents/{did}")
    v1 = r1.json()["state_version"]

    r2 = client.put(f"/api/v1/sessions/{sid}/documents/{did}")
    v2 = r2.json()["state_version"]
    # Version should not have changed
    assert v2 == v1
    assert len(r2.json()["items"]) == 1


def test_select_active_document(ctx):
    """Select which linked PDF is currently being read."""
    client, _, upload_pdf, create_session = ctx
    sid = create_session()["id"]
    did1 = upload_pdf("x.pdf", pages=1)
    did2 = upload_pdf("y.pdf", pages=2)

    # Link both
    client.put(f"/api/v1/sessions/{sid}/documents/{did1}")
    client.put(f"/api/v1/sessions/{sid}/documents/{did2}")

    # Select did2 as active
    sel = client.put(f"/api/v1/sessions/{sid}/active-document/{did2}")
    assert sel.status_code == 200
    assert sel.json()["active_document_id"] == did2

    # Selecting an unlinked document returns 404
    fake_did = str(uuid4())
    sel_bad = client.put(f"/api/v1/sessions/{sid}/active-document/{fake_did}")
    assert sel_bad.status_code == 404


def test_terminated_session_blocks_mutation(ctx):
    """Completed/cancelled sessions reject add/remove/select operations with 409."""
    client, _, upload_pdf, create_session = ctx
    sess = create_session()
    sid = sess["id"]
    did = upload_pdf()
    client.put(f"/api/v1/sessions/{sid}/documents/{did}")

    # Cancel the session
    cancel_cmd = {
        "event_id": str(uuid4()),
        "expected_state_version": sess["state_version"] + 1,  # bumped by linking
        "client_at": datetime.now(timezone.utc).isoformat(),
    }
    cancel_res = client.post(f"/api/v1/sessions/{sid}/cancel", json=cancel_cmd)
    assert cancel_res.status_code == 200

    # All mutation endpoints should fail
    assert client.put(f"/api/v1/sessions/{sid}/documents/{did}").status_code == 409
    assert client.delete(f"/api/v1/sessions/{sid}/documents/{did}").status_code == 409
    assert client.put(f"/api/v1/sessions/{sid}/active-document/{did}").status_code == 409

    # But listing still works (read-only)
    assert client.get(f"/api/v1/sessions/{sid}/documents").status_code == 200


def test_same_pdf_two_sessions(ctx):
    """One PDF can be linked to two different sessions of the same owner."""
    client, _, upload_pdf, create_session = ctx

    sess1 = create_session("S1")
    sid1 = sess1["id"]
    did = upload_pdf()
    client.put(f"/api/v1/sessions/{sid1}/documents/{did}")

    # Cancel first to allow creating second session
    cancel_cmd = {
        "event_id": str(uuid4()),
        "expected_state_version": sess1["state_version"] + 1,
        "client_at": datetime.now(timezone.utc).isoformat(),
    }
    client.post(f"/api/v1/sessions/{sid1}/cancel", json=cancel_cmd)

    sess2 = create_session("S2")
    sid2 = sess2["id"]
    r = client.put(f"/api/v1/sessions/{sid2}/documents/{did}")
    assert r.status_code == 200
    assert len(r.json()["items"]) == 1


# ---------------------------------------------------------------------------
# Library delete hooks
# ---------------------------------------------------------------------------

def test_library_delete_detaches_from_all_sessions(ctx):
    """Deleting a document from the library removes it from all linked sessions."""
    client, engine, upload_pdf, create_session = ctx

    sess = create_session()
    sid = sess["id"]
    did = upload_pdf()

    # Link and select active
    client.put(f"/api/v1/sessions/{sid}/documents/{did}")
    client.put(f"/api/v1/sessions/{sid}/active-document/{did}")

    # Confirm active doc is set
    snap = client.get(f"/api/v1/sessions/{sid}").json()
    assert snap["document_id"] == did
    old_version = snap["state_version"]

    # Delete from library
    del_res = client.delete(f"/api/v1/documents/{did}")
    assert del_res.status_code == 204

    # Session should have no active doc and version bumped
    snap2 = client.get(f"/api/v1/sessions/{sid}").json()
    assert snap2["document_id"] is None
    assert snap2["state_version"] > old_version

    # Junction links should be gone
    docs = client.get(f"/api/v1/sessions/{sid}/documents").json()
    assert len(docs["items"]) == 0


def test_usage_count_endpoint(ctx):
    """GET /documents/{did}/usage returns the count of linked sessions."""
    client, _, upload_pdf, create_session = ctx
    sid = create_session()["id"]
    did = upload_pdf()

    # Before linking
    r0 = client.get(f"/api/v1/documents/{did}/usage")
    assert r0.status_code == 200
    assert r0.json()["session_count"] == 0

    # After linking
    client.put(f"/api/v1/sessions/{sid}/documents/{did}")
    r1 = client.get(f"/api/v1/documents/{did}/usage")
    assert r1.json()["session_count"] == 1


# ---------------------------------------------------------------------------
# Admin role
# ---------------------------------------------------------------------------

def test_auth_me_returns_role(ctx):
    """GET /auth/me includes the user role field."""
    client, *_ = ctx
    me = client.get("/api/v1/auth/me")
    assert me.status_code == 200
    data = me.json()
    assert data["role"] == "user"


def test_require_admin_blocks_regular_user(ctx):
    """A non-admin user gets 403 on admin-protected endpoints (future use by Trang).

    We test the dependency directly by importing and calling it.
    """
    from backend.app.core.dependencies import require_admin
    from backend.app.modules.auth.models import UserModel

    # Simulate a regular user
    fake_user = UserModel(
        id=str(uuid4()),
        email_normalized="user@test.com",
        name="Regular",
        password_hash="x",
        role="user",
    )
    with pytest.raises(Exception) as exc_info:
        require_admin(user=fake_user)
    assert exc_info.value.status_code == 403  # type: ignore

    # Simulate admin
    admin_user = UserModel(
        id=str(uuid4()),
        email_normalized="admin@test.com",
        name="Admin",
        password_hash="x",
        role="admin",
    )
    result = require_admin(user=admin_user)
    assert result.role == "admin"


def test_admin_grant_via_db(ctx):
    """Admin role can be granted via direct database update (trusted server mechanism)."""
    client, engine, *_ = ctx
    # Get current user id
    me = client.get("/api/v1/auth/me").json()
    user_id = me["id"]

    # Grant admin via raw SQL (server-side trusted mechanism)
    with engine.begin() as conn:
        conn.execute(text("UPDATE users SET role = 'admin' WHERE id = :uid"), {"uid": user_id})

    # Verify role change reflected in /auth/me
    me2 = client.get("/api/v1/auth/me").json()
    assert me2["role"] == "admin"


# ---------------------------------------------------------------------------
# Migration backfill
# ---------------------------------------------------------------------------

def test_legacy_document_id_backfilled(ctx):
    """When creating a session with document_id, it appears in both document_id and session_documents."""
    client, engine, upload_pdf, _ = ctx
    did = upload_pdf()

    # Create session with initial document_id (legacy path)
    resp = client.post(
        "/api/v1/sessions",
        json={
            "goal": "Backfill test",
            "planned_duration_ms": 600000,
            "activity_mode": "reading",
            "condition": "A",
            "document_id": did,
        },
    )
    assert resp.status_code == 201
    sid = resp.json()["id"]

    # Both legacy field and junction table should have the doc
    snap = client.get(f"/api/v1/sessions/{sid}").json()
    assert snap["document_id"] == did

    docs = client.get(f"/api/v1/sessions/{sid}/documents").json()
    assert len(docs["items"]) == 1
    assert docs["items"][0]["document_id"] == did



def test_library_delete_uses_current_links_and_preserves_other_data(ctx):
    client,engine,upload_pdf,create_session=ctx
    did=upload_pdf(); other=upload_pdf(pages=2)
    sids=[]
    for index,status in enumerate(('completed','cancelled','ready')):
        sid=create_session()['id']; sids.append(sid)
        client.put(f'/api/v1/sessions/{sid}/documents/{did}')
        client.put(f'/api/v1/sessions/{sid}/active-document/{did}')
        if index==0:
            client.put(f'/api/v1/sessions/{sid}/documents/{other}')
            assert client.get(f'/api/v1/documents/{did}/usage').json()['session_count']==1
        with engine.begin() as conn:
            conn.execute(text('update study_sessions set status=:status where id=:sid'),dict(status=status,sid=sid))
    with engine.begin() as conn:
        conn.execute(text("insert into session_surveys(session_id,payload,submitted_at) values (:sid,:payload,'2026-01-01')"),dict(sid=sids[0],payload='{"questionnaire_version":"v1","answers":{}}'))
        before=dict(conn.execute(text('select id,state_version from study_sessions')).all())
        survey_before=conn.execute(text('select * from session_surveys')).all()
        accounts=conn.execute(text('select count(*) from users')).scalar()
    assert client.delete(f'/api/v1/documents/{did}').status_code==204
    for sid in sids:
        snap=client.get(f'/api/v1/sessions/{sid}').json()
        assert snap['document_id'] is None and snap['state_version']==before[sid]+1
    with engine.connect() as conn:
        assert conn.execute(text('select count(*) from session_documents where document_id=:did'),{'did':did}).scalar()==0
        assert conn.execute(text('select count(*) from study_sessions')).scalar()==3
        assert conn.execute(text('select count(*) from users')).scalar()==accounts
        assert conn.execute(text('select * from session_surveys')).all()==survey_before
        assert not conn.execute(text('pragma foreign_key_check')).all()
    assert client.get(f'/api/v1/documents/{other}/file').status_code==200


def test_detach_one_session_keeps_file_and_other_session(ctx):
    c,engine,upload,create=ctx; did=upload(); a=create()['id']
    c.put(f'/api/v1/sessions/{a}/documents/{did}')
    with engine.begin() as conn:
        conn.execute(text("update study_sessions set status='completed' where id=:sid"),{'sid':a})
    b=create()['id']; c.put(f'/api/v1/sessions/{b}/documents/{did}')
    assert c.delete(f'/api/v1/sessions/{b}/documents/{did}').status_code==200
    assert c.get(f'/api/v1/documents/{did}/file').status_code==200
    assert c.get(f'/api/v1/sessions/{a}/documents').json()['items'][0]['document_id']==did
