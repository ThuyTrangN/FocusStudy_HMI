from datetime import datetime, timezone

from backend.app.modules.behavior.gaze_detector import GazeBaseline, GazeDetector
from backend.app.modules.behavior.fusion import PromptDeduplicator, fuse
from backend.app.modules.vision.schemas import Branch


def branch(*, valid=True, calibrated=True, yaw=0.0, pitch=0.0, reason=None):
    return Branch(valid=valid, calibrated=calibrated,
                  reasons=[reason] if reason else [], yaw_deg=yaw, pitch_deg=pitch)


def test_gaze_detector_requires_calibration_and_sustained_valid_frames():
    detector = GazeDetector(yaw_threshold_deg=18, pitch_threshold_deg=18,
                            consecutive_frames=3)
    baseline = GazeBaseline(0, 0, 1)
    invalid = detector.update(branch(valid=False, calibrated=False, yaw=None, pitch=None,
                                      reason="eyes_unavailable"), baseline,
                              now_ms=1000, captured_at_ms=1000)
    assert invalid.departed is None
    uncalibrated = detector.update(branch(calibrated=False, yaw=40), None,
                                   now_ms=2000, captured_at_ms=2000)
    assert uncalibrated.departed is None
    results = [detector.update(branch(yaw=30), baseline, now_ms=t, captured_at_ms=t)
               for t in (3000, 4000, 5000)]
    assert [item.departed for item in results] == [None, None, True]


def test_fusion_suppresses_invalid_and_conflicting_branches():
    assert fuse(None, None).departed is None
    assert fuse(None, None).emit_prompt is False
    conflict = fuse(True, False)
    assert conflict.status == "conflict"
    assert conflict.emit_prompt is False
    assert fuse(True, None).status == "head_only"
    assert fuse(None, True).emit_prompt is True


def test_prompt_deduplicator_requires_quiet_reset_after_prompt():
    dedup = PromptDeduplicator(cooldown_ms=60_000, quiet_reset_ms=10_000)
    away = fuse(True, None)
    quiet = fuse(False, False)
    assert dedup.allow(away, 1_000)
    assert not dedup.allow(away, 50_000)
    assert not dedup.allow(quiet, 51_000)
    assert not dedup.allow(quiet, 62_000)
    assert dedup.allow(away, 63_000)
