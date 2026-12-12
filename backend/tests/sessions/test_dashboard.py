"""Tests for GET /api/v1/sessions/dashboard."""

from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from backend.app.core.database import Base, open_engine
from backend.app.main import app


@pytest.fixture
def dash_ctx(tmp_path, monkeypatch):
    db_file = tmp_path / "dash.sqlite3"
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
            json={"email": "dash@example.com", "name": "Dash", "password": "pass1234"},
        )
        login_res = client.post(
            "/api/v1/auth/login",
            json={"email": "dash@example.com", "password": "pass1234"},
        )
        client.headers.update({"X-CSRF-Token": login_res.json()["csrf_token"]})
        user_id = login_res.json()["user"]["id"]
        yield client, db_file, user_id


def _insert_session(db_file, user_id, *, goal, status, created_at, started_at=None, ended_at=None, intervals=()):
    sid = str(uuid4())
    with open_engine(db_file).begin() as conn:
        conn.execute(
            text(
                "INSERT INTO study_sessions "
                "(id, owner_id, goal, planned_duration_ms, activity_mode, condition, status, state_version, config_version, model_versions_json, started_at, ended_at, created_at) "
                "VALUES (:id, :uid, :goal, 1500000, 'reading', 'A', :status, 1, '1.0', '{}', :started, :ended, :created)"
            ),
            {
                "id": sid,
                "uid": user_id,
                "goal": goal,
                "status": status,
                "started": started_at.isoformat() if started_at else None,
                "ended": ended_at.isoformat() if ended_at else None,
                "created": created_at.isoformat(),
            },
        )
        for kind, s, e in intervals:
            conn.execute(
                text(
                    "INSERT INTO session_intervals (id, session_id, kind, started_at, ended_at) "
                    "VALUES (:iid, :sid, :kind, :s, :e)"
                ),
                {
                    "iid": str(uuid4()),
                    "sid": sid,
                    "kind": kind,
                    "s": s.isoformat(),
                    "e": e.isoformat() if e else None,
                },
            )
    return sid


def test_dashboard_requires_auth(dash_ctx):
    with TestClient(app) as anon:
        assert anon.get("/api/v1/sessions/dashboard").status_code == 401


def test_dashboard_today_week_daily_and_midnight_split(dash_ctx):
    """Intervals spanning local midnight are split cleanly between yesterday and today."""
    client, db_file, user_id = dash_ctx

    # Reference as_of = 2026-12-10T03:00:00Z == 2026-12-10 10:00+07:00 (Thursday)
    # In Asia/Ho_Chi_Minh (+07:00), midnight of 2026-12-10 is 2026-12-09T17:00:00Z.
    # An active interval from 16:40Z to 17:30Z gives:
    # - 20 min (1,200,000 ms) on 2026-12-09 (+07:00)
    # - 30 min (1,800,000 ms) on 2026-12-10 (+07:00)
    iv_start = datetime(2026, 12, 9, 16, 40, tzinfo=timezone.utc)
    iv_end = datetime(2026, 12, 9, 17, 30, tzinfo=timezone.utc)
    _insert_session(
        db_file,
        user_id,
        goal="Midnight Split",
        status="completed",
        created_at=iv_start - timedelta(minutes=5),
        started_at=iv_start,
        ended_at=iv_end,
        intervals=[("active", iv_start, iv_end)],
    )

    # Another session earlier this week (Monday 2026-12-07 04:00Z = 11:00+07): 10m active + 5m paused
    mon_start = datetime(2026, 12, 7, 4, 0, tzinfo=timezone.utc)
    mon_pause = datetime(2026, 12, 7, 4, 10, tzinfo=timezone.utc)
    mon_end = datetime(2026, 12, 7, 4, 15, tzinfo=timezone.utc)
    _insert_session(
        db_file,
        user_id,
        goal="Monday Study",
        status="completed",
        created_at=mon_start,
        started_at=mon_start,
        ended_at=mon_end,
        intervals=[
            ("active", mon_start, mon_pause),
            ("paused", mon_pause, mon_end),
        ],
    )

    # Unstarted ready session created 2 hours before as_of: must contribute 0 active_ms (not page-open time)
    ready_created = datetime(2026, 12, 10, 1, 0, tzinfo=timezone.utc)
    ready_sid = _insert_session(
        db_file,
        user_id,
        goal="Resumable Ready",
        status="ready",
        created_at=ready_created,
    )

    as_of = "2026-12-10T03:00:00Z"
    res = client.get(
        "/api/v1/sessions/dashboard",
        params={"tz": "Asia/Ho_Chi_Minh", "days": 7, "as_of": as_of},
    )
    assert res.status_code == 200
    d = res.json()

    assert d["timezone"] == "Asia/Ho_Chi_Minh"
    assert d["local_date"] == "2026-12-10"
    assert d["week_start"] == "2026-12-07"
    assert d["week_end"] == "2026-12-13"

    # Today (2026-12-10 +07): 30 min = 1,800,000 ms (ready session adds 0)
    assert d["today_active_ms"] == 1_800_000
    assert d["today"]["session_count"] == 2  # Midnight Split overlapped + Resumable Ready created today
    assert d["today"]["completed_count"] == 1

    # Week (2026-12-07..10): 10m + 20m + 30m = 60m = 3,600,000 ms
    assert d["week_active_ms"] == 3_600_000
    assert d["this_week"]["paused_ms"] == 300_000
    assert d["this_week"]["completed_count"] == 2

    # Daily stats (7 days ending 2026-12-10)
    assert len(d["daily_stats"]) == 7
    by_day = {row["date"]: row for row in d["daily_stats"]}
    assert by_day["2026-12-07"]["active_ms"] == 600_000
    assert by_day["2026-12-09"]["active_ms"] == 1_200_000
    assert by_day["2026-12-10"]["active_ms"] == 1_800_000

    # Counts & recent & resumable
    assert d["total_sessions"] == 3
    assert d["counts_by_status"]["completed"] == 2
    assert d["counts_by_status"]["ready"] == 1
    assert d["resumable_session"]["id"] == ready_sid
    assert len(d["recent_sessions"]) == 3
    assert d["recent_sessions"][0]["id"] == ready_sid

    # In UTC, 16:40Z..17:30Z on 2026-12-09 is entirely inside 2026-12-09 (0 ms on 2026-12-10 UTC)
    res_utc = client.get(
        "/api/v1/sessions/dashboard",
        params={"tz": "UTC", "days": 7, "as_of": as_of},
    )
    assert res_utc.status_code == 200
    assert res_utc.json()["today_active_ms"] == 0


def test_dashboard_owner_isolation_and_resumable_clears_after_finish(dash_ctx):
    """Dashboard isolates data per owner and clears resumable_session after finish."""
    client, _, _ = dash_ctx

    s = client.post(
        "/api/v1/sessions",
        json={"goal": "My Session", "planned_duration_ms": 600000, "activity_mode": "reading", "condition": "A"},
    ).json()
    sid = s["id"]
    client.post(
        f"/api/v1/sessions/{sid}/start",
        json={"event_id": str(uuid4()), "expected_state_version": 0, "client_at": datetime.now(timezone.utc).isoformat()},
    )

    d1 = client.get("/api/v1/sessions/dashboard").json()
    assert d1["resumable_session"]["id"] == sid

    # Other user sees empty dashboard
    with TestClient(app) as other:
        other.post("/api/v1/auth/register", json={"email": "other_dash@example.com", "name": "Other", "password": "pass1234"})
        other.post("/api/v1/auth/login", json={"email": "other_dash@example.com", "password": "pass1234"})
        d_other = other.get("/api/v1/sessions/dashboard").json()
        assert d_other["total_sessions"] == 0
        assert d_other["resumable_session"] is None

    # Finish session -> no longer resumable
    client.post(
        f"/api/v1/sessions/{sid}/finish",
        json={"event_id": str(uuid4()), "expected_state_version": 1, "client_at": datetime.now(timezone.utc).isoformat()},
    )
    d2 = client.get("/api/v1/sessions/dashboard").json()
    assert d2["resumable_session"] is None
    assert d2["counts_by_status"]["completed"] == 1
