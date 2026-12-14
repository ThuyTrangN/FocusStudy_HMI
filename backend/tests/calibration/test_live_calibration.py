from collections import OrderedDict
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy.orm import Session

from backend.app.core.database import open_engine
from backend.app.core.errors import ConflictError
from backend.app.modules.auth.models import UserModel
from backend.app.modules.calibration import repository, service
from backend.app.modules.calibration.schemas import Begin, Target
from backend.app.modules.sessions.models import StudySessionModel
from backend.app.modules.support.service import SupportService
from backend.app.modules.vision.schemas import Branch, Head, VisionSignal


@pytest.fixture
def calibration_db(tmp_path, monkeypatch):
    path = tmp_path / "calibration.sqlite3"
    monkeypatch.setenv("FOCUSSTUDY_DB", str(path))
    monkeypatch.setattr(service, "_runs", {})
    monkeypatch.setattr(service, "_streams", OrderedDict())
    clock = SimpleNamespace(ms=10_000)
    monkeypatch.setattr(service, "time", SimpleNamespace(time=lambda: clock.ms / 1000))
    command.upgrade(Config("backend/alembic.ini"), "head")
    engine = open_engine(path)
    sid = uuid4()
    with Session(engine) as db:
        user = UserModel(email_normalized="learner@example.test", name="Learner", password_hash="unused")
        db.add(user)
        db.flush()
        db.add(StudySessionModel(id=str(sid), owner_id=user.id, goal="Study",
                                 planned_duration_ms=60_000, activity_mode="reading",
                                 condition="B", status="running", state_version=1))
        db.commit()
    yield engine, sid, clock
    repository._runtime_engine(path.resolve()).dispose()
    repository._runtime_engine.cache_clear()
    engine.dispose()


def begin(sid, branch, profile="center"):
    return service.begin(sid, Begin(branch=branch, profile=profile, event_id=uuid4(),
                                     expected_state_version=1, client_at=datetime.now(timezone.utc)))


def select(sid, run, position):
    return service.target(sid, run.id, Target(event_id=uuid4(), target_id=position), 1)


def frame(sid, stream, clock, *, gaze=(0, 0), head=(0, 0), step=1500):
    clock.ms += step
    return VisionSignal(
        session_id=sid, stream_id=stream, frame_id=clock.ms, state_version=1,
        captured_at_ms=clock.ms, processed_at=datetime.now(timezone.utc), face_count=1,
        head=Head(valid=True, calibrated=False, reasons=["uncalibrated"],
                  yaw_deg=head[0], pitch_deg=head[1], roll_deg=0),
        gaze=Branch(valid=True, calibrated=False, reasons=["uncalibrated"],
                    yaw_deg=gaze[0], pitch_deg=gaze[1]),
    )


def collect_screen(sid, clock, verify=(6, 6)):
    stream = uuid4()
    run = begin(sid, "gaze", "screen")
    assert run.steps == ["center", "left", "right", "up", "down", "verify"]
    assert run.positions["verify"] == (0.725, 0.275)
    with pytest.raises(ConflictError):
        select(sid, run, "right")
    for target_id, angles in zip(run.steps, [(0, 0), (-12, 0), (12, 0), (0, 12), (0, -12), verify]):
        select(sid, run, target_id)
        for _ in range(service.REQUIRED):
            service.record_frame(sid, frame(sid, stream, clock, gaze=angles))
        assert select(sid, run, target_id).samples == service.REQUIRED
    return run, stream


def test_screen_baseline_persists_and_is_rechecked_on_a_new_stream(calibration_db):
    engine, sid, clock = calibration_db
    run, stream = collect_screen(sid, clock)
    with Session(engine) as db:
        result = service.finish(sid, run.id, db, 1)
        assert result.status == "valid"
        assert result.baseline["down_pitch_deg"] == -12
        assert result.quality["verify_pitch_error_deg"] == 0
        assert service.finish(sid, run.id, db, 1).id == run.id

    service._streams.clear()
    with Session(engine) as db:
        assert service.current(sid, db).gaze.id == run.id
    new_stream = uuid4()
    assert new_stream != stream
    for i in range(service.RECHECK_FRAMES):
        signal = service.apply_calibration(sid, frame(sid, new_stream, clock))
        assert signal.gaze.calibrated is (i + 1 == service.RECHECK_FRAMES)
    signal = service.apply_calibration(sid, frame(sid, new_stream, clock, gaze=(0, -15)))
    assert signal.gaze.calibrated
    assert service.gaze_is_down(sid)

    outside = service.apply_calibration(sid, frame(sid, new_stream, clock, head=(25, 0)))
    assert not outside.gaze.calibrated
    assert outside.gaze.reasons == ["outside_verified_posture"]
    tilted = frame(sid, new_stream, clock)
    tilted.head.roll_deg = 18
    assert service.apply_calibration(sid, tilted).gaze.reasons == ["outside_verified_posture"]


def test_failed_verification_preserves_previous_valid_baseline(calibration_db):
    engine, sid, clock = calibration_db
    first, _ = collect_screen(sid, clock)
    with Session(engine) as db:
        service.finish(sid, first.id, db, 1)
    failed, _ = collect_screen(sid, clock, verify=(-12, -12))
    with Session(engine) as db:
        result = service.finish(sid, failed.id, db, 1)
        assert result.status == "failed"
        assert result.reasons == ["verification_target_missed"]
        assert service.current(sid, db).gaze.id == first.id


def test_notes_suppress_current_downward_signal_without_suppressing_sideways_gaze(calibration_db):
    engine, sid, clock = calibration_db
    run, stream = collect_screen(sid, clock)
    now = datetime.now(timezone.utc)
    with Session(engine) as db:
        service.finish(sid, run.id, db, 1)
        support = SupportService(db)
        reminder = support.create_prompt(sid, reason="no_face", message_key="camera_no_face",
                                         choices=["taking_notes"], now=now)
        support.acknowledge_shown(sid, UUID(reminder.id), now, now=now + timedelta(seconds=1))
        support.feedback(sid, UUID(reminder.id), "taking_notes", uuid4(), condition="B",
                         now=now + timedelta(seconds=2))
        prompt = dict(reason="gaze_away", message_key="gaze_away", choices=["return_to_study"],
                      now=now + timedelta(seconds=70))
        service.apply_calibration(sid, frame(sid, stream, clock, gaze=(0, -15)))
        assert support.create_prompt(sid, **prompt) is None
        service.apply_calibration(sid, frame(sid, stream, clock, gaze=(16, 0)))
        assert support.create_prompt(sid, **prompt) is not None


def test_head_rejects_unstable_samples_and_support_uses_a_verified_head(calibration_db):
    engine, sid, clock = calibration_db
    stream = uuid4()
    for angles, expected in [([0, 2, 22, 1, -2], "failed"), ([2, 3, 2, 1, 2], "valid")]:
        run = begin(sid, "head")
        select(sid, run, "center")
        for yaw in angles:
            service.record_frame(sid, frame(sid, stream, clock, head=(yaw, 0)))
        with Session(engine) as db:
            result = service.finish(sid, run.id, db, 1)
            assert result.status == expected
            if expected == "failed":
                assert result.reasons == ["head_unstable"]
    signal = service.apply_calibration(sid, frame(sid, stream, clock, head=(30, 0)))
    assert signal.head.calibrated and service.head_baseline(sid) == (2, 0)
    with Session(engine) as db:
        assert SupportService(db).create_prompt(sid, reason="head_turned", message_key="head_turned",
                                                choices=["return_to_study"]) is not None


def test_camera_switch_rejects_collection_and_cancel_is_persisted(calibration_db):
    engine, sid, clock = calibration_db
    run = begin(sid, "head")
    select(sid, run, "center")
    service.record_frame(sid, frame(sid, uuid4(), clock))
    service.record_frame(sid, frame(sid, uuid4(), clock))
    with Session(engine) as db:
        with pytest.raises(ConflictError):
            service.finish(sid, run.id, db, 1)
        assert service.cancel(sid, run.id, db).status == "cancelled"
    with Session(engine) as db:
        assert service.cancel(sid, run.id, db).status == "cancelled"


def test_gaze_transition_frames_do_not_advance_until_stable(calibration_db):
    engine, sid, clock = calibration_db
    run = begin(sid, "gaze", "screen")
    stream = uuid4()
    select(sid, run, "center")
    # The initial transition/outlier must not poison all five collected frames.
    service.record_frame(sid, frame(sid, stream, clock, gaze=(35, 0)))
    for _ in range(4):
        service.record_frame(sid, frame(sid, stream, clock, gaze=(0, 0)))
    progress = select(sid, run, "center")
    assert progress.samples == 4
    assert progress.quality["stability_resets"] > 0
    with pytest.raises(ConflictError):
        select(sid, run, "left")
    service.record_frame(sid, frame(sid, stream, clock, gaze=(0, 0)))
    assert select(sid, run, "center").samples == 5
    service.record_frame(sid, frame(sid, stream, clock, gaze=(40, 0)))
    assert select(sid, run, "center").samples == 5  # complete window is frozen
    assert select(sid, run, "left").samples == 0


def test_gaze_settle_and_gap_require_fresh_consecutive_samples(calibration_db):
    engine, sid, clock = calibration_db
    run = begin(sid, "gaze", "screen")
    stream = uuid4()
    select(sid, run, "center")
    service.record_frame(sid, frame(sid, stream, clock, step=400))
    assert select(sid, run, "center").samples == 0
    for _ in range(3): service.record_frame(sid, frame(sid, stream, clock))
    assert select(sid, run, "center").samples == 3
    service.record_frame(sid, frame(sid, stream, clock, step=3000))
    assert select(sid, run, "center").samples == 1


def test_shared_coverage_cutoff_invalid_stream_gap_and_pause(calibration_db):
    from backend.app.modules.sessions.models import SessionIntervalModel
    from backend.app.modules.behavior import runtime_state as coverage
    engine, sid, clock = calibration_db
    stream = uuid4()
    def instant():
        return datetime.fromtimestamp(clock.ms / 1000, timezone.utc)

    with Session(engine) as db:
        study = db.get(StudySessionModel, str(sid))
        study.started_at = instant()
        active = SessionIntervalModel(session_id=str(sid), kind="active", started_at=instant())
        db.add(active)
        db.commit()

        def emit(step=500, gaze_valid=True):
            signal = frame(sid, stream, clock, step=step)
            signal.head.calibrated = True
            signal.gaze.calibrated = gaze_valid
            coverage.record_signal(sid, signal)
            coverage.record_signal(sid, signal)
            db.commit()

        emit()
        emit()
        cutoff = instant()
        emit(gaze_valid=False)
        emit()
        stream = uuid4()
        emit()
        emit(step=2001)
        emit()
        active.ended_at = instant()
        db.commit()
        emit()
        end = instant()
        early = coverage.get_coverage(sid, cutoff)
        assert early.head_total == early.gaze_valid == 2
        assert early.head_ranges == early.gaze_ranges == [(cutoff - timedelta(milliseconds=500), cutoff)]
        coverage.reset_session(sid)
        data = coverage.get_coverage(sid, end, db=db)
        assert data.head_total == data.head_valid == data.gaze_total == 7
        assert data.gaze_valid == 6
        assert sum((b - a for a, b in data.head_ranges), timedelta()) == timedelta(seconds=2)
        assert sum((b - a for a, b in data.gaze_ranges), timedelta()) == timedelta(seconds=1)
        assert coverage.get_coverage(uuid4(), end) is None


def test_failed_edge_diagnostics_are_persisted_without_accepting_bad_calibration(calibration_db):
    engine, sid, clock = calibration_db
    run, stream = collect_screen(sid, clock)
    # Simulate stable but insufficient movement toward the left edge.
    for sample in service._runs[(sid, run.id)].samples['left']:
        sample.gaze.yaw_deg = -2
    with Session(engine) as db:
        result = service.finish(sid, run.id, db, 1)
        assert result.status == 'failed' and result.baseline is None
        assert result.reasons == ['screen_edges_not_separated']
        assert result.quality['failed_edges'] == ['left']
        assert result.quality['edge_margins_deg']['left'] == 2
        saved = service.finish(sid, run.id, db, 1)
        assert saved.quality['target_medians_deg']['left']['yaw'] == -2
        assert saved.quality['min_edge_margin_deg'] == 5
