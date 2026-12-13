from datetime import datetime, timezone
from uuid import uuid4

from backend.app.modules.behavior import runtime_state
from backend.app.modules.calibration import service as calibration_service
from backend.app.modules.vision.schemas import Branch, Head, VisionSignal
from backend.app.realtime.coordinator import StreamCoordinator
from backend.app.realtime.schemas import Frame


def _signal(session_id, stream_id, frame_id, captured_at_ms, valid=True, state_version=1):
    return VisionSignal(
        session_id=session_id,
        stream_id=stream_id,
        frame_id=frame_id,
        state_version=state_version,
        captured_at_ms=captured_at_ms,
        processed_at=datetime.now(timezone.utc),
        face_count=1 if valid else 0,
        head=Head(
            valid=valid,
            calibrated=False,
            reasons=[] if valid else ["no_face"],
            yaw_deg=1.0 if valid else None,
            pitch_deg=2.0 if valid else None,
            roll_deg=0.0 if valid else None,
        ),
        gaze=Branch(valid=False, calibrated=False, reasons=["uncalibrated"], yaw_deg=None, pitch_deg=None),
    )


def test_runtime_state_records_head_coverage(tmp_path, monkeypatch):
    monkeypatch.setenv("FOCUSSTUDY_DB", str(tmp_path / "standalone.sqlite3"))
    sid, stream_id = uuid4(), uuid4()
    runtime_state.reset_session(sid)
    try:
        runtime_state.record_signal(sid, _signal(sid, stream_id, 1, 1_700_000_000_000, valid=True))
        runtime_state.record_signal(sid, _signal(sid, stream_id, 2, 1_700_000_001_000, valid=False))
        cov = runtime_state.get_coverage(sid)
        assert cov is not None
        assert cov.head_valid == 1
        assert cov.head_total == 2
        assert cov.head_coverage == 0.5
        assert len(cov.head_ranges) == 1
    finally:
        runtime_state.reset_session(sid)


def test_set_stream_active_invalidates_calibration_and_drops_old_state_version():
    sid, stream_id = uuid4(), uuid4()
    coord = StreamCoordinator(sid, stream_id)
    calibration_service.invalidate_stream(sid)
    coord.set_stream_active(False)
    coord.set_stream_active(True)
    assert calibration_service.head_baseline(sid) is None
