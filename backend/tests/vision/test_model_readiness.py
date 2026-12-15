from types import SimpleNamespace
from uuid import uuid4

import pytest

np = pytest.importorskip("numpy")

from backend.app.modules.vision import gaze_adapter, head_adapter, service
from backend.app.modules.vision.schemas import Head


@pytest.mark.parametrize("checkpoint_exists", [False, True])
def test_head_inference_survives_missing_or_failed_gaze_checkpoint(tmp_path, monkeypatch, checkpoint_exists):
    (tmp_path / "face_landmarker.task").touch()
    if checkpoint_exists:
        (tmp_path / "L2CSNet_gaze360.pkl").touch()
    observed = []
    closed = []

    def observe(frame):
        observed.append(frame)
        return SimpleNamespace(
            head=Head(valid=True, calibrated=False, yaw_deg=1, pitch_deg=2,
                      roll_deg=0, reasons=["uncalibrated"]),
            face_count=1, face_context=None,
        )

    def fail_checkpoint(*args, **kwargs):
        raise RuntimeError("bad checkpoint")

    monkeypatch.setattr(head_adapter, "MediaPipeHeadAdapter",
                        lambda _: SimpleNamespace(observe=observe, close=lambda: closed.append(True)))
    monkeypatch.setattr(gaze_adapter.L2CSGazeAdapter, "from_l2cs", fail_checkpoint)
    try:
        vision, status = service.initialize(SimpleNamespace(models=tmp_path))
        assert status.head.ready and not status.gaze.ready
        assert status.gaze.reason.startswith("model_unavailable" if checkpoint_exists else "asset_missing")
        signal = vision.process_frame(
            np.zeros((4, 4, 3), dtype=np.uint8), session_id=uuid4(), stream_id=uuid4(),
            frame_id=1, state_version=1, captured_at_ms=1,
        )
        assert len(observed) == 1 and signal.head.valid
        assert not signal.gaze.valid
        assert signal.gaze.reasons == ["model_error"]
    finally:
        service.close()
    assert closed == [True]


def _eye_landmarks(ratio: float):
    points = [SimpleNamespace(x=0.0, y=0.0) for _ in range(400)]
    for left, right, upper, lower in ((33, 133, 159, 145), (362, 263, 386, 374)):
        points[left] = SimpleNamespace(x=0.0, y=0.5)
        points[right] = SimpleNamespace(x=1.0, y=0.5)
        points[upper] = SimpleNamespace(x=0.5, y=0.0)
        points[lower] = SimpleNamespace(x=0.5, y=ratio)
    return points


def test_eyes_visible_accepts_open_eyes():
    assert head_adapter.MediaPipeHeadAdapter._eyes_visible(_eye_landmarks(0.20)) is True
    assert head_adapter.MediaPipeHeadAdapter._eyes_visible(
        _eye_landmarks(head_adapter.MIN_EYE_OPENNESS_RATIO)
    ) is True


def test_eyes_visible_rejects_closed_eyes_and_marks_gaze_unavailable(tmp_path):
    assert head_adapter.MediaPipeHeadAdapter._eyes_visible(_eye_landmarks(0.08)) is False
    checkpoint = tmp_path / "L2CSNet_gaze360.pkl"
    checkpoint.touch()
    adapter = gaze_adapter.L2CSGazeAdapter(
        predictor=SimpleNamespace(predict=lambda _: (_ for _ in ()).throw(AssertionError("should not run"))),
        checkpoint=checkpoint,
    )
    obs = SimpleNamespace(
        face_count=1,
        face_context=SimpleNamespace(bbox_xyxy=(0, 0, 4, 4)),
        eyes_visible=head_adapter.MediaPipeHeadAdapter._eyes_visible(_eye_landmarks(0.08)),
    )
    branch = adapter.predict(np.zeros((4, 4, 3), dtype=np.uint8), obs)
    assert not branch.valid
    assert branch.reasons == ["eyes_unavailable"]
