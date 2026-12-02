from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import pytest
from sqlalchemy.orm import Session

from backend.app.core.database import Base, open_engine
from backend.app.modules.auth.models import UserModel
from backend.app.modules.documents.models import DocumentRecord  # register the document FK target
from backend.app.modules.evaluation.models import EvaluationRecord  # register the session FK target
from backend.app.modules.sessions.models import StudySessionModel
from backend.app.modules.support.service import SupportService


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
def test_shown_ack_feedback_cooldown_and_ab_adaptation(support_db, condition, suppressed):
    db, sid = support_db
    now = datetime.now(timezone.utc)
    service = SupportService(db)
    sid_uuid = UUID(sid)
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


def test_prompt_expiry_and_support_toggle_cancel_open_prompt(support_db):
    db, sid_text = support_db
    sid = __import__("uuid").UUID(sid_text)
    now = datetime.now(timezone.utc)
    service = SupportService(db)
    prompt = service.create_prompt(sid, reason="no_face", message_key="camera_no_face",
                                   choices=["return_to_study"], now=now)
    assert prompt is not None
    assert service.expire_due(sid, now + timedelta(seconds=16)) == 1
    assert prompt.status == "expired"
    second = service.create_prompt(sid, reason="head_turned", message_key="head_turned",
                                   choices=["return_to_study"], now=now + timedelta(seconds=17))
    assert second is not None
    service.toggle(sid, False)
    assert second.status == "cancelled"
