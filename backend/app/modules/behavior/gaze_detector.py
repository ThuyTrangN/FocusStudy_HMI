"""Convert calibrated gaze measurements into tri-state observations."""
from __future__ import annotations

from dataclasses import dataclass

from ..vision.schemas import Branch


@dataclass(frozen=True)
class GazeBaseline:
    yaw_deg: float
    pitch_deg: float
    version: int


@dataclass(frozen=True)
class GazeObservation:
    departed: bool | None  # None means unknown/invalid, never "on task".
    reason: str
    yaw_delta_deg: float | None = None
    pitch_delta_deg: float | None = None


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
        self._run = 0

    def reset(self) -> None:
        self._candidate, self._run = None, 0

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

        dyaw = abs(float(gaze.yaw_deg) - baseline.yaw_deg)
        dpitch = abs(float(gaze.pitch_deg) - baseline.pitch_deg)
        candidate = dyaw >= self.yaw_threshold_deg or dpitch >= self.pitch_threshold_deg
        if candidate == self._candidate:
            self._run += 1
        else:
            self._candidate, self._run = candidate, 1
        stable = candidate if self._run >= self.consecutive_frames else None
        return GazeObservation(stable, "verified" if stable is not None else "debouncing", dyaw, dpitch)
