from datetime import datetime, timezone

from backend.app.modules.behavior.gaze_detector import GazeBaseline, GazeBounds, GazeDetector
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


def test_gaze_uses_calibrated_edges_and_identifies_only_negative_pitch_as_down():
    detector = GazeDetector(yaw_threshold_deg=20, pitch_threshold_deg=20, consecutive_frames=1)
    baseline = GazeBaseline(1, -2, 1, GazeBounds(-9, 15, -14, 12))
    inside = detector.update(branch(yaw=9, pitch=-14), baseline, now_ms=0, captured_at_ms=0)
    down = detector.update(branch(pitch=-15), baseline, now_ms=1, captured_at_ms=1)
    side = detector.update(branch(yaw=16), baseline, now_ms=2, captured_at_ms=2)
    up = detector.update(branch(pitch=13), baseline, now_ms=3, captured_at_ms=3)
    assert (inside.departed, down.departed, side.departed, up.departed) == (False, True, True, True)
    assert [item.looking_down for item in (inside, down, side, up)] == [False, True, False, False]


def test_prompt_deduplicator_requires_quiet_reset_after_prompt():
    dedup = PromptDeduplicator(cooldown_ms=60_000, quiet_reset_ms=10_000)
    away = fuse(True, None)
    quiet = fuse(False, False)
    assert dedup.allow(away, 1_000)
    assert not dedup.allow(away, 50_000)
    assert not dedup.allow(quiet, 51_000)
    assert not dedup.allow(quiet, 62_000)
    assert dedup.allow(away, 63_000)


def test_duplicates_and_gaps_cannot_complete_debounce():
    detector = GazeDetector(yaw_threshold_deg=20, pitch_threshold_deg=20,
                            max_age_ms=1000, consecutive_frames=2)
    baseline = GazeBaseline(0, 0, 1)
    def feed(t):
        return detector.update(branch(pitch=-25), baseline, now_ms=t, captured_at_ms=t)
    assert feed(10).departed is None
    assert feed(10).reason == "stale"
    assert feed(1011).departed is None
    assert feed(2011).looking_down


def test_quiet_reset_does_not_end_cooldown_or_repeat_a_continuous_episode():
    gate = PromptDeduplicator(cooldown_ms=60000, quiet_reset_ms=10000)
    assert gate.allow(fuse(True, True), 0)
    assert not gate.allow(fuse(False, False), 1)
    assert not gate.allow(fuse(False, False), 10001)
    assert not gate.allow(fuse(True, None), 20000)
    assert gate.allow(fuse(True, None), 60000)
    assert not gate.allow(fuse(True, True), 130000)
