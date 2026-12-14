"""Convert calibrated gaze measurements into tri-state observations."""
from __future__ import annotations

from dataclasses import dataclass

from ..vision.schemas import Branch

DEFAULT_YAW_THRESHOLD_DEG = 20
DEFAULT_PITCH_THRESHOLD_DEG = 20


@dataclass(frozen=True)
class GazeBounds:
    left_yaw_deg: float
    right_yaw_deg: float
    down_pitch_deg: float
    up_pitch_deg: float


@dataclass(frozen=True)
class GazeBaseline:
    yaw_deg: float
    pitch_deg: float
    version: int
    bounds: GazeBounds | None = None


@dataclass(frozen=True)
class GazeObservation:
    departed: bool | None  # None means unknown/invalid, never "on task".
    reason: str
    yaw_delta_deg: float | None = None
    pitch_delta_deg: float | None = None
    looking_down: bool = False


def classify_gaze(yaw: float, pitch: float, baseline: GazeBaseline, *,
                  yaw_threshold: float = DEFAULT_YAW_THRESHOLD_DEG,
                  pitch_threshold: float = DEFAULT_PITCH_THRESHOLD_DEG) -> tuple[bool, bool]:
    """Return departure and its downward component using L2CS's negative down pitch."""
    bounds = baseline.bounds
    if bounds is None:
        dyaw = yaw - baseline.yaw_deg
        dpitch = pitch - baseline.pitch_deg
        return abs(dyaw) >= yaw_threshold or abs(dpitch) >= pitch_threshold, dpitch <= -pitch_threshold
    down = pitch < bounds.down_pitch_deg
    departed = down or pitch > bounds.up_pitch_deg or not bounds.left_yaw_deg <= yaw <= bounds.right_yaw_deg
    return departed, down


class GazeDetector:
    def __init__(self, *, yaw_threshold_deg: float, pitch_threshold_deg: float,
                 max_age_ms: int = 1000, consecutive_frames: int = 3):
        if yaw_threshold_deg <= 0 or pitch_threshold_deg <= 0 or max_age_ms <= 0:
            raise ValueError("thresholds and max_age_ms must be positive")
        if consecutive_frames < 1:
            raise ValueError("consecutive_frames must be positive")
        self.yaw_threshold_deg = yaw_threshold_deg
        self.pitch_threshold_deg = pitch_threshold_deg
        self.max_age_ms = max_age_ms
        self.consecutive_frames = consecutive_frames
        self._candidate: bool | None = None
        self._candidate_down = False
        self._baseline: GazeBaseline | None = None
        self._last_ms: int | None = None
        self._run = 0

    def reset(self) -> None:
        self._candidate, self._run = None, 0
        self._candidate_down = False
        self._baseline = None
        self._last_ms = None

    def update(self, gaze: Branch, baseline: GazeBaseline | None, *,
               now_ms: int, captured_at_ms: int) -> GazeObservation:
        if not gaze.valid:
            self.reset()
            return GazeObservation(None, "invalid_branch")
        if now_ms < captured_at_ms or now_ms - captured_at_ms > self.max_age_ms:
            self.reset()
            return GazeObservation(None, "stale")
        if baseline is None or not gaze.calibrated:
            self.reset()
            return GazeObservation(None, "uncalibrated")
        if gaze.yaw_deg is None or gaze.pitch_deg is None:
            self.reset()
            return GazeObservation(None, "missing_angle")

        if self._last_ms is not None and captured_at_ms <= self._last_ms:
            return GazeObservation(None, "stale")
        if baseline != self._baseline or (
                self._last_ms is not None and captured_at_ms - self._last_ms > self.max_age_ms):
            self.reset()
            self._baseline = baseline
        self._last_ms = captured_at_ms
        yaw, pitch = float(gaze.yaw_deg), float(gaze.pitch_deg)
        dyaw, dpitch = abs(yaw - baseline.yaw_deg), abs(pitch - baseline.pitch_deg)
        candidate, down = classify_gaze(
            yaw, pitch, baseline,
            yaw_threshold=self.yaw_threshold_deg, pitch_threshold=self.pitch_threshold_deg,
        )
        if (candidate, down) == (self._candidate, self._candidate_down):
            self._run += 1
        else:
            self._candidate, self._candidate_down, self._run = candidate, down, 1
        stable = candidate if self._run >= self.consecutive_frames else None
        return GazeObservation(stable, "verified" if stable is not None else "debouncing",
                               dyaw, dpitch, looking_down=stable is True and down)
