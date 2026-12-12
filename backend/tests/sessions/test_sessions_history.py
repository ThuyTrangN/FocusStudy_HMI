"""Tests for session history search, filtering, sorting, timezone date bounds, and stable pagination."""

from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from backend.app.core.database import Base, open_engine
from backend.app.main import app


@pytest.fixture
def history_ctx(tmp_path, monkeypatch):
    """Create authenticated client and seed multiple sessions with distinct timestamps and durations."""
    db_file = tmp_path / "history.sqlite3"
    monkeypatch.setenv("FOCUSSTUDY_DB", str(db_file))
    monkeypatch.setenv("FOCUSSTUDY_DOCS", str(tmp_path / "docs"))
    monkeypatch.setenv("FOCUSSTUDY_MODELS", str(tmp_path / "models"))
    monkeypatch.setenv("FOCUSSTUDY_ALLOWED_ORIGINS", "http://localhost:8082")

    engine = open_engine(db_file)
    Base.metadata.create_all(engine)
    engine.dispose()

    with TestClient(app) as client:
        client.post(
            "/api/v1/auth/register",
            json={"email": "hist@example.com", "name": "Hist", "password": "pass1234"},
        )
        login_res = client.post(
            "/api/v1/auth/login",
            json={"email": "hist@example.com", "password": "pass1234"},
        )
        client.headers.update({"X-CSRF-Token": login_res.json()["csrf_token"]})
        user_id = login_res.json()["user"]["id"]

        # Seed 5 sessions directly with controlled timestamps and active intervals
        # Using UTC timestamps around a UTC+7 midnight boundary (2026-12-08 18:00Z == 2026-12-09 01:00+07:00)
        specs = [
            ("Math Algebra", 1800000, "completed", datetime(2026, 12, 8, 10, 0, tzinfo=timezone.utc), 600),
            ("Biology Cell", 1200000, "completed", datetime(2026, 12, 8, 18, 0, tzinfo=timezone.utc), 1200),
            ("Math Geometry", 900000, "cancelled", datetime(2026, 12, 8, 18, 0, tzinfo=timezone.utc), 300),
            ("Physics Optics", 2400000, "completed", datetime(2026, 12, 9, 8, 0, tzinfo=timezone.utc), 1800),
            ("Reading Draft", 600000, "ready", datetime(2026, 12, 9, 9, 0, tzinfo=timezone.utc), 0),
        ]

        sids = []
        with open_engine(db_file).begin() as conn:
            for goal, planned, status, created, active_sec in specs:
                sid = str(uuid4())
                sids.append(sid)
                started = created + timedelta(minutes=1) if status != "ready" else None
                ended = started + timedelta(seconds=active_sec) if status in ("completed", "cancelled") else None
                conn.execute(
                    text(
                        "INSERT INTO study_sessions "
                        "(id, owner_id, goal, planned_duration_ms, activity_mode, condition, status, state_version, config_version, model_versions_json, started_at, ended_at, created_at) "
                        "VALUES (:id, :uid, :goal, :planned, 'reading', 'A', :status, 1, '1.0', '{}', :started, :ended, :created)"
                    ),
                    {
                        "id": sid,
                        "uid": user_id,
                        "goal": goal,
                        "planned": planned,
                        "status": status,
                        "started": started.isoformat() if started else None,
                        "ended": ended.isoformat() if ended else None,
                        "created": created.isoformat(),
                    },
                )
                if active_sec > 0 and started is not None and ended is not None:
                    conn.execute(
                        text(
                            "INSERT INTO session_intervals (id, session_id, kind, started_at, ended_at) "
                            "VALUES (:iid, :sid, 'active', :s, :e)"
                        ),
                        {"iid": str(uuid4()), "sid": sid, "s": started.isoformat(), "e": ended.isoformat()},
                    )

        yield client, sids


def test_search_and_goal_filter(history_ctx):
    """q and goal filter case-insensitively and escape LIKE wildcards."""
    client, _ = history_ctx
    r_math = client.get("/api/v1/sessions", params={"q": "math"})
    assert r_math.status_code == 200
    assert {x["goal"] for x in r_math.json()["items"]} == {"Math Algebra", "Math Geometry"}

    r_goal = client.get("/api/v1/sessions", params={"goal": "Biology"})
    assert r_goal.status_code == 200
    assert [x["goal"] for x in r_goal.json()["items"]] == ["Biology Cell"]

    # Literal '%' must not act as wildcard matching all goals
    r_pct = client.get("/api/v1/sessions", params={"q": "%"})
    assert r_pct.status_code == 200
    assert r_pct.json()["items"] == []


def test_multi_status_filter(history_ctx):
    """status accepts single or multiple values."""
    client, _ = history_ctx
    r_single = client.get("/api/v1/sessions", params={"status": "ready"})
    assert len(r_single.json()["items"]) == 1

    r_multi = client.get("/api/v1/sessions", params=[("status", "cancelled"), ("status", "ready")])
    assert {x["status"] for x in r_multi.json()["items"]} == {"cancelled", "ready"}


def test_date_filter_respects_unified_timezone(history_ctx):
    """2026-12-08 18:00Z falls on 2026-12-09 in Asia/Ho_Chi_Minh (+07:00), but 2026-12-08 in UTC."""
    client, _ = history_ctx

    # In Asia/Ho_Chi_Minh: 2026-12-08 only has "Math Algebra" (10:00Z = 17:00+07)
    vn_dec08 = client.get(
        "/api/v1/sessions",
        params={"date_from": "2026-12-08", "date_to": "2026-12-08", "tz": "Asia/Ho_Chi_Minh"},
    )
    assert vn_dec08.status_code == 200
    assert [x["goal"] for x in vn_dec08.json()["items"]] == ["Math Algebra"]

    # In UTC: 2026-12-08 has 3 sessions (10:00Z and two at 18:00Z)
    utc_dec08 = client.get(
        "/api/v1/sessions",
        params={"date_from": "2026-12-08", "date_to": "2026-12-08", "tz": "UTC"},
    )
    assert utc_dec08.status_code == 200
    assert len(utc_dec08.json()["items"]) == 3

    # Inverted range -> 422
    bad = client.get("/api/v1/sessions", params={"date_from": "2026-12-10", "date_to": "2026-12-08"})
    assert bad.status_code == 422


def test_sorting_and_stable_tiebreaking_pagination(history_ctx):
    """Cursor pagination never skips or duplicates tied timestamps and rejects mismatched filters."""
    client, _ = history_ctx

    # Page through all 5 items with limit=2 (two items share exact same created_at 18:00Z)
    collected = []
    cursor = None
    while True:
        params = {"limit": 2, "sort_by": "created_at", "sort_order": "desc"}
        if cursor:
            params["cursor"] = cursor
        res = client.get("/api/v1/sessions", params=params)
        assert res.status_code == 200
        page = res.json()
        collected.extend(page["items"])
        cursor = page["next_cursor"]
        if not cursor:
            break

    assert len(collected) == 5
    assert len({item["id"] for item in collected}) == 5

    # Sort by active_ms desc -> Physics (1800s), Biology (1200s), Algebra (600s), Geometry (300s), Ready (0s)
    r_active = client.get("/api/v1/sessions", params={"sort_by": "active_ms", "sort_order": "desc"})
    assert [x["goal"] for x in r_active.json()["items"]] == [
        "Physics Optics",
        "Biology Cell",
        "Math Algebra",
        "Math Geometry",
        "Reading Draft",
    ]

    # Sort by started_at asc -> NULL (Reading Draft) placed at the end
    r_started = client.get("/api/v1/sessions", params={"sort_by": "started_at", "sort_order": "asc"})
    assert r_started.json()["items"][-1]["goal"] == "Reading Draft"

    # Using page-1 cursor with changed filter returns 422 INVALID_CURSOR
    p1 = client.get("/api/v1/sessions", params={"limit": 2}).json()
    bad_cursor = client.get("/api/v1/sessions", params={"limit": 2, "q": "Math", "cursor": p1["next_cursor"]})
    assert bad_cursor.status_code == 422
    assert bad_cursor.json()["error"]["code"] == "INVALID_CURSOR"
