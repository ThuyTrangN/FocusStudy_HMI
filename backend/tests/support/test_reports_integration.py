"""HTTP + WS acceptance with real auth, migrations, timers and synthetic model outputs."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.main import app
from backend.app.modules.auth.models import UserModel
from backend.app.modules.calibration import repository, service as calibration
from backend.app.modules.sessions.models import StudySessionModel, SessionIntervalModel
from backend.app.modules.support.models import FeedbackRow, RatingRow
from backend.app.modules.support.report_sources import SupportSources
from backend.app.modules.support.service import SupportService, dt
from backend.app.modules.vision.schemas import VisionSignal, Branch, Head
from backend.app.realtime import coordinator


def now():
    return datetime.now(timezone.utc)


def cmd(version):
    return dict(event_id=str(uuid4()), client_at=now().isoformat(), expected_state_version=version)


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("FOCUSSTUDY_DB", str(tmp_path / "support.sqlite3"))
    monkeypatch.setenv("FOCUSSTUDY_DOCS", str(tmp_path / "docs"))
    monkeypatch.setenv("FOCUSSTUDY_MODELS", str(tmp_path / "models"))
    monkeypatch.setenv("FOCUSSTUDY_ALLOWED_ORIGINS", "http://localhost:8082")
    command.upgrade(Config("backend/alembic.ini"), "head")
    with TestClient(app, base_url="http://testserver/api/v1/") as c:
        login(c, "learner")
        yield c
    repository._runtime_engine((tmp_path / "support.sqlite3").resolve()).dispose()
    repository._runtime_engine.cache_clear()


def login(c, name):
    data = dict(email=name + "@example.test", password="password123")
    assert c.post("auth/register", json=dict(data, name=name)).status_code == 201
    response = c.post("auth/login", json=data)
    c.headers["X-CSRF-Token"] = response.json()["csrf_token"]


def start(c, condition="A", eid=None):
    res = c.post("sessions", json=dict(goal="Test", activity_mode="reading",
                 planned_duration_ms=1200000, condition=condition, evaluation_id=eid))
    assert res.status_code == 201, res.text
    url = "sessions/" + res.json()["id"]
    assert c.post(url + "/start", json=cmd(0)).status_code == 200
    return url


def issue(url):
    with Session(app.state.engine) as db:
        row = SupportService(db).create_prompt(UUID(url.split("/")[-1]), reason="no_face",
                message_key="camera_no_face", choices=["taking_notes", "take_break", "snooze"])
        pid = row.id
        db.commit()
    return url + "/prompts/" + pid


def ack(c, path):
    body = dict(event_id=str(uuid4()), client_at=now().isoformat())
    first = c.post(path + "/shown", json=body).json()
    assert first["status"] == "shown"
    assert c.post(path + "/shown", json=body).json() == first
    return first


def test_normal_then_ab_reports_and_admin(client):
    c = client
    regular = start(c)
    empty = c.get(regular + "/report").json()
    assert empty["summary"]["observed_ms"] is None
    assert empty["response_rate"] is None and empty["prompt_stats"]["shown"] == 0
    path = issue(regular)
    pending = c.get(regular + "/report").json()["prompt_stats"]
    assert pending["sent"] == 1 and pending["shown"] == 0
    assert c.put(path + "/rating", json={"helpful": True}).status_code == 409
    assert c.post(path + "/feedback", json=dict(choice="take_break", event_id=str(uuid4()))).status_code == 409
    ack(c, path)
    assert c.post(regular + "/finish", json=cmd(1)).status_code == 200
    unanswered = c.get(regular + "/report").json()
    assert unanswered["response_rate"] == 0 and unanswered["prompt_stats"]["shown"] == 1
    assert unanswered["rating_stats"]["rated"] == 0
    eid = c.post("evaluations", json=dict(participant_code="SUPPORT", order="A_FIRST",
            document_codes=["D1", "D2"], consent=True, consent_version="participation-demo-v1")).json()["id"]
    paths = []
    for condition in ("A", "B"):
        url = start(c, condition, eid)
        paths.append(url)
        p = issue(url)
        assert c.post(url + "/prompts/" + path.split("/")[-1] + "/shown",
                      json=dict(event_id=str(uuid4()), client_at=now().isoformat())).status_code == 404
        ack(c, p)
        body = dict(event_id=str(uuid4()), choice="taking_notes")
        first = c.post(p + "/feedback", json=body).json()
        again = c.post(p + "/feedback", json=body).json()
        assert not first["duplicate"] and again["duplicate"]
        assert again["effects"] == first["effects"]
        assert (first["support_state"]["downward_until"] is not None) == (condition == "B")
        assert c.post(p + "/feedback", json=dict(body, choice="take_break")).status_code == 409
        for _ in range(2):
            assert c.put(p + "/rating", json={"helpful": condition == "B"}).status_code == 200
        assert c.post(url + "/finish", json=cmd(1)).status_code == 200
        survey = dict(questionnaire_version="session-pilot-v1",
                      answers=dict(annoyance=1, helpfulness=None, control=4, self_reported_focus=3))
        assert c.put(url + "/survey", json=survey, headers={"If-Match": '"none"'}).status_code == 200
    for i, url in enumerate(paths):
        report = c.get(url + "/report").json()
        assert report["rating_stats"]["rated"] == 1 and report["rating_stats"]["helpful"] == i
        assert report["feedback_counts"] == {"taking_notes": 1}
        assert report["prompt_stats"]["answered"] == report["prompt_stats"]["shown"] == 1
        assert report["response_rate"] == 1
        assert "prompt_stats,shown,1" in c.get(url + "/export.csv").text
    assert c.get(regular + "/report").json()["feedback_counts"] == {}
    admin = "admin/evaluations/" + eid
    assert c.get(admin).status_code == 403
    login(c, "other")
    assert c.get(regular + "/report").status_code == 404
    assert c.put(path + "/rating", json={"helpful": True}).status_code == 404
    with Session(app.state.engine) as db:
        db.scalar(select(UserModel).where(UserModel.name == "other")).role = "admin"
        db.commit()
    detail = c.get(admin).json()
    assert detail["pair_complete"] and [s["condition"] for s in detail["sessions"]] == ["A", "B"]
    assert [s["id"] for s in detail["sessions"]] == [p.split("/")[-1] for p in paths]


def test_parallel_break_retry_and_rating_snapshot(client, monkeypatch):
    c = client
    url = start(c)
    path = issue(url)
    shown = ack(c, path)
    body = dict(event_id=str(uuid4()), choice="take_break")
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(lambda _: c.post(path + "/feedback", json=body).json(), range(2)))
    assert sorted(r["duplicate"] for r in responses) == [False, True]
    assert all(r["snapshot"]["state_version"] == 2 and r["snapshot"]["status"] == "break" for r in responses)
    assert c.put(path + "/rating", json={"helpful": False}).status_code == 200
    cutoff = now()
    monkeypatch.setattr("backend.app.modules.support.service.utcnow",lambda:cutoff+timedelta(microseconds=1))
    assert c.put(path + "/rating", json={"helpful": True}).status_code == 200
    sid = UUID(url.split("/")[-1])
    with Session(app.state.engine) as db:
        assert db.query(FeedbackRow).count() == db.query(RatingRow).count() == 1
        assert db.query(SessionIntervalModel).filter_by(kind="break").count() == 1
        source = SupportSources()
        assert source.load(db, sid, cutoff).prompts[0].helpful is False
        pending = source.load(db, sid, dt(shown["eligible_at"])).prompts[0]
        assert pending.status == "pending" and pending.feedback is None and pending.helpful is None
    report = c.get(url + "/report").json()
    assert report["rating_stats"]["helpful"] == 1 and report["feedback_counts"] == {"take_break": 1}


def test_websocket_screen_calibration_to_report(client, monkeypatch):
    c = client
    url = start(c)
    sid = UUID(url.split("/")[-1])
    clock = SimpleNamespace(ms=int(now().timestamp() * 1000) - 70000)
    clock.time = lambda: clock.ms / 1000
    with Session(app.state.engine) as db:
        start_at = datetime.fromtimestamp(clock.time(), timezone.utc)
        db.get(StudySessionModel, str(sid)).started_at = start_at
        db.scalar(select(SessionIntervalModel)).started_at = start_at
        db.commit()
    monkeypatch.setattr(coordinator, "time", clock)
    monkeypatch.setattr(calibration, "time", clock)
    # Timer intervals and synthetic camera frames must share the same clock.
    # Otherwise finish writes a real-time active interval after all test frames.
    from backend.app.modules.calibration import timing
    class CalibrationClock(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime.fromtimestamp(clock.time(), timezone.utc).astimezone(tz)
    monkeypatch.setattr(timing, "datetime", CalibrationClock)
    monkeypatch.setattr(calibration, "_now", lambda: CalibrationClock.now(timezone.utc))
    monkeypatch.setattr(coordinator.StreamCoordinator, "_decode_rgb", staticmethod(lambda _: None))
    angles = [0, 0, 0]

    def process(_, **fields):
        return VisionSignal(**fields, processed_at=now(), face_count=1,
            head=Head(valid=True, calibrated=False, reasons=[], yaw_deg=angles[2], pitch_deg=0, roll_deg=0),
            gaze=Branch(valid=True, calibrated=False, reasons=[], yaw_deg=angles[0], pitch_deg=angles[1]))

    monkeypatch.setattr(coordinator.vision_service, "service_instance", lambda: SimpleNamespace(process_frame=process))
    with c.websocket_connect("/api/v1/" + url + "/stream", headers={"origin": "http://localhost:8082"}) as ws:
        assert ws.receive_json()["type"] == "hello"
        ws.send_json({"type": "camera_status", "status": "on"})

        def frame(step=1000):
            clock.ms += step
            ws.send_json(dict(type="frame", frame_id=clock.ms, captured_at_ms=clock.ms,
                              state_version=1, image_base64="AA=="))
            msg = ws.receive_json()
            assert msg["type"] == "signal", msg
            return msg["payload"]

        # Keep the initial active interval nonzero. Equal timestamps make the
        # database's UUID tie-breaker reorder it with the calibration interval.
        clock.ms += 10
        run = c.post(url + "/calibrations", json=dict(cmd(1), branch="gaze", profile="screen")).json()
        base = url + "/calibrations/" + run["id"]
        for label, values in zip(run["steps"], [(0, 0), (-12, 0), (12, 0), (0, 12), (0, -12), (6, 6)], strict=True):
            angles[:2] = values
            assert c.post(base + "/target", json=dict(event_id=str(uuid4()), target_id=label)).status_code == 200
            for _ in range(5):
                frame(1500)
        assert c.post(base + "/finish", json=dict(event_id=str(uuid4()))).json()["status"] == "valid"
        angles[:] = [0, 0, 0]
        assert frame()["gaze"]["calibrated"]
        frame()
        response = c.get(url + "/report")
        assert response.status_code == 200, response.text
        observed = response.json()
        assert observed["quality"]["gaze"]["observed_ms"] == 1000
        assert observed["event_totals"] == [] and observed["prompt_stats"]["shown"] == 0
        angles[2] = 16
        assert frame()["gaze"]["reasons"] == ["outside_verified_posture"]
        angles[:] = [0, -17, 0]
        frame(3000)
        for _ in range(8):
            frame()
        ws.send_json({"type": "heartbeat", "sequence": 42})
        message = ws.receive_json()
        assert message["type"] == "prompt" and message["payload"]["reason"] == "gaze_away"
        assert ws.receive_json()["type"] == "heartbeat_ack"
        p = url + "/prompts/" + message["payload"]["id"]
        ack(c, p)
        assert c.post(p + "/feedback", json=dict(event_id=str(uuid4()), choice="taking_notes")).status_code == 201
        assert c.put(p + "/rating", json=dict(helpful=True)).status_code == 200
    report = c.get(url + "/report").json()
    assert report["quality"]["gaze"]["observed_ms"] == 9000
    assert report["quality"]["head"]["observed_ms"] == 10000
    assert report["summary"]["observed_ms"] == 10000
    assert report["event_totals"][0]["type"] == "gaze_away"
    assert report["prompt_stats"]["shown"] == report["prompt_stats"]["answered"] == 1
    assert report["rating_stats"]["helpful"] == 1


def test_receipt_conflict_expiry_and_toggle_retry(client, monkeypatch):
    from backend.app.modules.support import service
    c = client
    url = start(c)
    path = issue(url)
    posted = ack(c, path)
    monkeypatch.setattr(service, "utcnow", lambda: dt(posted["expires_at"]))
    assert c.post(path + "/feedback", json=dict(choice="take_break", event_id=str(uuid4()))).status_code == 409
    assert c.get(url + "/prompts").json()["items"][0]["status"] == "expired"
    first = dict(cmd(1), enabled=False)
    assert not c.put(url + "/support", json=first).json()["support"]["enabled"]
    assert c.put(url + "/support", json=dict(first, enabled=True)).status_code == 409
    assert c.put(url + "/support", json=dict(cmd(1), enabled=True)).json()["support"]["enabled"]
    assert c.put(url + "/support", json=first).json()["support"]["enabled"]


def test_upgrade_legacy_support_and_downgrade(tmp_path, monkeypatch):
    import sqlite3
    path = tmp_path / "legacy.sqlite3"
    monkeypatch.setenv("FOCUSSTUDY_DB", str(path))
    cfg = Config("backend/alembic.ini")
    command.upgrade(cfg, "20261206_01")
    uid, sid, pid, rid = (str(uuid4()) for _ in range(4))
    with sqlite3.connect(path) as db:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("INSERT INTO users(id,email_normalized,name,password_hash,created_at) "
                   "VALUES (?, 'old@test.invalid','old','test','2026-10-01')", (uid,))
        db.execute("INSERT INTO study_sessions(id,owner_id,goal,planned_duration_ms,activity_mode,"
                   "condition,status,created_at,started_at,ended_at) VALUES "
                   "(?,?,'test',10000,'reading','A','completed','2026-10-01','2026-10-01','2026-10-02')",
                   (sid, uid))
        db.execute("INSERT INTO prompts(id,session_id,kind,reason,message_key,choices_json,status,"
                   "eligible_at,shown_at,expires_at,policy_version) VALUES "
                   "(?,?,'nudge','no_face','no_face','[]','expired','2026-10-01','2026-10-01','2026-10-02','1')",
                   (pid, sid))
        db.execute("INSERT INTO ratings(id,prompt_id,helpful,created_at,updated_at) "
                   "VALUES (?,?,1,'2026-10-01','2026-10-01')", (rid, pid))
    for target in ("head", "20261206_01", "head"):
        (command.upgrade if target == "head" else command.downgrade)(cfg, target)
        with sqlite3.connect(path) as db:
            assert db.execute("SELECT prompt_id,helpful FROM ratings").fetchall() == [(pid, 1)]
            assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",)
            assert db.execute("PRAGMA foreign_key_check").fetchall() == []
    from backend.app.core.database import open_engine
    engine = open_engine(path)
    with Session(engine) as db:
        data = SupportSources().load(db, UUID(sid), now())
        assert data.coverage is None and data.prompts[0].helpful is True
    engine.dispose()


def test_old_prompt_cannot_trigger_a_break_after_resume(client):
    url = start(client)
    p = issue(url)
    ack(client, p)
    assert client.post(url + "/pause", json=cmd(1)).status_code == 200
    assert client.post(url + "/resume", json=cmd(2)).status_code == 200
    body = dict(event_id=str(uuid4()), choice="take_break")
    assert client.post(p + "/feedback", json=body).status_code == 409
    assert client.get(url).json()["state_version"] == 3
    stats = client.get(url + "/report").json()["prompt_stats"]
    assert stats["status_cancelled"] == 1 and stats["shown"] == 1 and stats["answered"] == 0
    assert client.get(url + "/prompts").json()["items"][0]["status"] == "cancelled"


def test_merged_main_terminal_guards_preserve_support_receipts(client):
    url = start(client)
    prompt = issue(url)
    body = dict(cmd(1), enabled=False)
    assert client.put(url + "/support", json=body).status_code == 200
    assert client.put(url + "/support", json=body).status_code == 200
    assert client.post(url + "/finish", json=cmd(1)).status_code == 200
    rejected = client.put(url + "/support", json=dict(cmd(2), enabled=True))
    assert rejected.status_code == 409
    assert rejected.json()["error"]["code"] == "SESSION_TERMINATED"
    shown = client.post(prompt + "/shown", json=dict(event_id=str(uuid4()), client_at=now().isoformat()))
    assert shown.status_code == 409
    assert shown.json()["error"]["code"] == "SESSION_TERMINATED"


def test_away_reminder_saved_in_report_and_retry_is_idempotent(client):
    url = start(client)
    body = dict(event_id=str(uuid4()), client_at=now().isoformat())
    response = client.post(url + "/away-reminders", json=body)
    assert response.status_code == 201, response.text
    assert response.json()["reason"] == "tab_away"
    assert response.json()["status"] == "shown"
    assert client.post(url + "/away-reminders", json=body).json() == response.json()
    report = client.get(url + "/report").json()
    assert report["prompt_stats"]["shown"] == 1
    assert client.post(url + "/away-reminders", json=dict(event_id=str(uuid4()), client_at=now().isoformat())).status_code == 409
    login(client, "another-learner")
    assert client.post(url + "/away-reminders", json=body).status_code == 404


def test_away_reminder_rejects_paused_or_disabled_session(client):
    url = start(client)
    assert client.put(url + "/support", json=dict(cmd(1), enabled=False)).status_code == 200
    body = dict(event_id=str(uuid4()), client_at=now().isoformat())
    assert client.post(url + "/away-reminders", json=body).status_code == 409
    assert client.post(url + "/pause", json=cmd(1)).status_code == 200
    assert client.post(url + "/away-reminders", json=body).status_code == 409
