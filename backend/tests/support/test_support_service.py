from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import pytest
from sqlalchemy.orm import Session

from backend.app.core.database import Base, open_engine
from backend.app.modules.auth.models import UserModel
from backend.app.modules.calibration import service as calibration_service
from backend.app.modules.documents.models import DocumentRecord  # register the document FK target
from backend.app.modules.evaluation.models import EvaluationRecord  # register the session FK target
from backend.app.modules.sessions.models import StudySessionModel
from backend.app.modules.support.service import SupportService, dt


@pytest.fixture
def support_db(tmp_path):
    engine = open_engine(tmp_path / "support.sqlite3")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        user = UserModel(email_normalized="test@example.test", name="Test", password_hash="hash")
        db.add(user); db.flush()
        study = StudySessionModel(id=str(uuid4()), owner_id=user.id, goal="Study",
                                  planned_duration_ms=60000, activity_mode="reading",
                                  condition="A", status="running", state_version=0)
        db.add(study); db.commit()
        yield db, study.id
    engine.dispose()


@pytest.mark.parametrize(("condition", "suppressed"), [("A", False), ("B", True)])
def test_shown_ack_feedback_cooldown_and_ab_adaptation(support_db, condition, suppressed, monkeypatch):
    db, sid = support_db
    now = datetime.now(timezone.utc)
    service = SupportService(db)
    sid_uuid = UUID(sid)
    db.get(StudySessionModel, sid).condition = condition
    db.commit()
    monkeypatch.setattr(calibration_service, "head_baseline", lambda _: (0.0, 0.0))
    prompt = service.create_prompt(sid_uuid,
                                   reason="looking_down", message_key="looking_down",
                                   choices=["taking_notes"], now=now)
    assert prompt is not None
    service.acknowledge_shown(sid_uuid, UUID(prompt.id),
                              now, now=now + timedelta(seconds=1))
    row, duplicate = service.feedback(
        sid_uuid, UUID(prompt.id),
        "taking_notes", uuid4(), condition=condition, now=now + timedelta(seconds=2))
    assert duplicate is False
    assert ("downward_suppressed_until" in row.effects_json) is suppressed
    state = service.state(sid_uuid)
    assert state.cooldown_until is not None
    assert service.create_prompt(sid_uuid, reason="head_turned",
                                 message_key="head_turned", choices=["return_to_study"],
                                 now=now + timedelta(seconds=30)) is None


def test_prompt_expiry_and_support_toggle_cancel_open_prompt(support_db, monkeypatch):
    db, sid_text = support_db
    sid = __import__("uuid").UUID(sid_text)
    now = datetime.now(timezone.utc)
    service = SupportService(db)
    prompt = service.create_prompt(sid, reason="no_face", message_key="camera_no_face",
                                   choices=["return_to_study"], now=now)
    assert prompt is not None
    assert service.expire_due(sid, now + timedelta(seconds=16)) == 1
    assert prompt.status == "expired"
    monkeypatch.setattr(calibration_service, "head_baseline", lambda _: (0.0, 0.0))
    second = service.create_prompt(sid, reason="head_turned", message_key="head_turned",
                                   choices=["return_to_study"], now=now + timedelta(seconds=17))
    assert second is not None
    service.toggle(sid, False)
    assert second.status == "cancelled"


@pytest.mark.parametrize(
    ("reason", "baseline_accessor", "baseline"),
    [
        ("head_turned", "head_baseline", (0.0, 0.0)),
        ("looking_down", "head_baseline", (0.0, 0.0)),
        ("gaze_away", "gaze_baseline", (0.0, 0.0, 1)),
    ],
)
def test_angle_prompt_requires_matching_calibration(support_db, reason, baseline_accessor, baseline, monkeypatch):
    db, sid_text = support_db
    sid = UUID(sid_text)
    service = SupportService(db)
    prompt = dict(reason=reason, message_key=reason, choices=["return_to_study"])

    assert service.create_prompt(sid, **prompt) is None
    assert service.prompts(sid) == []
    monkeypatch.setattr(calibration_service, baseline_accessor, lambda session_id: baseline if session_id == sid else None)
    assert service.create_prompt(sid, **prompt) is not None


@pytest.mark.parametrize(
    ("condition", "looking_down", "elapsed", "allowed"),
    [("A", True, 70, True), ("B", True, 70, False), ("B", False, 70, True), ("B", True, 183, True)],
)
def test_taking_notes_only_suppresses_downward_gaze_in_b(support_db, monkeypatch, condition,
                                                          looking_down, elapsed, allowed):
    db, sid_text = support_db
    db.get(StudySessionModel, sid_text).condition = condition
    db.commit()
    sid = UUID(sid_text)
    now = datetime.now(timezone.utc)
    service = SupportService(db)
    monkeypatch.setattr(calibration_service, "head_baseline", lambda _: (0.0, 0.0))
    monkeypatch.setattr(calibration_service, "gaze_baseline", lambda _: (0.0, 0.0, 1))
    monkeypatch.setattr(calibration_service, "gaze_is_down", lambda _: looking_down)
    first = service.create_prompt(sid, reason="looking_down", message_key="looking_down",
                                  choices=["taking_notes"], now=now)
    service.acknowledge_shown(sid, UUID(first.id), now, now=now + timedelta(seconds=1))
    service.feedback(sid, UUID(first.id), "taking_notes", uuid4(), condition=condition,
                     now=now + timedelta(seconds=2))
    gaze = service.create_prompt(sid, reason="gaze_away", message_key="gaze_away",
                                 choices=["return_to_study"], now=now + timedelta(seconds=elapsed))
    assert (gaze is not None) is allowed


@pytest.mark.parametrize("condition,reason,seconds,allowed", [
    ("A", "looking_down", 60, True),
    ("A", "gaze_away", 60, True),
    ("B", "looking_down", 179.999, False),
    ("B", "gaze_away", 179.999, False),
    ("B", "head_turned", 60, True),
    ("B", "looking_down", 180, True),
    ("B", "gaze_away", 180, True),
])
def test_notes_boundary_from_first_feedback(support_db, monkeypatch, condition, reason, seconds, allowed):
    db, key = support_db
    db.get(StudySessionModel, key).condition = condition
    db.commit()
    service = SupportService(db)
    sid = UUID(key)
    monkeypatch.setattr(calibration_service, "head_baseline", lambda _: (0, 0))
    monkeypatch.setattr(calibration_service, "gaze_baseline", lambda _: (0, 0, 1))
    monkeypatch.setattr(calibration_service, "gaze_is_down", lambda _: True)
    t = datetime.now(timezone.utc)
    p = service.create_prompt(sid, reason="no_face", message_key="camera_no_face",
                              choices=["taking_notes"], now=t)
    pid = UUID(p.id)
    service.acknowledge_shown(sid, pid, t, now=t)
    event = uuid4()
    t += timedelta(seconds=1)
    service.feedback(sid, pid, "taking_notes", event, now=t)
    _, duplicate = service.feedback(sid, pid, "taking_notes", event, now=t + timedelta(seconds=25))
    assert duplicate
    followup = service.create_prompt(sid, reason=reason, message_key=reason,
                                     choices=["snooze"], now=t + timedelta(seconds=seconds))
    assert (followup is not None) is allowed


@pytest.mark.parametrize("choice,delay", [("snooze", 180), ("studying_elsewhere", 300)])
def test_snooze_and_repeat_ack_do_not_extend_deadlines(support_db, choice, delay):
    db, key = support_db
    service, sid = SupportService(db), UUID(key)
    t = datetime.now(timezone.utc)
    request = dict(reason="no_face", message_key="camera_no_face", choices=[choice])
    p = service.create_prompt(sid, **request, now=t)
    pid = UUID(p.id)
    service.acknowledge_shown(sid, pid, t, now=t)
    service.acknowledge_shown(sid, pid, t, now=t + timedelta(seconds=4))
    assert dt(service.state(sid).cooldown_until) == t + timedelta(minutes=1)
    with pytest.raises(ValueError):
        service.feedback(sid, pid, "taking_notes", uuid4(), now=t + timedelta(seconds=5))
    service.feedback(sid, pid, choice, uuid4(), now=t + timedelta(seconds=6))
    assert service.create_prompt(sid, **request, now=t + timedelta(seconds=delay + 5)) is None
    assert service.create_prompt(sid, **request, now=t + timedelta(seconds=delay + 6)) is not None
