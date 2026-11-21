"""Robust gaze baseline calibration, independent of the session service."""
from __future__ import annotations

from statistics import median
from uuid import uuid4

from ..vision.schemas import VisionSignal
from .schemas import CalibrationResult


class GazeCalibrator:
    def __init__(self, *, min_samples: int = 20, min_targets: int = 3, version: int = 1):
        if min_samples < 1 or min_targets < 1:
            raise ValueError("sample and target requirements must be positive")
        self.min_samples, self.min_targets, self.version = min_samples, min_targets, version

    def finish(self, samples: list[VisionSignal], target_ids: list[str] | None = None) -> CalibrationResult:
        valid = [s for s in samples if s.gaze.valid and s.gaze.yaw_deg is not None
                 and s.gaze.pitch_deg is not None and s.face_count == 1]
        # Keep target labels beside samples in the calibration service; VisionSignal
        # intentionally remains a vision-only contract.
        labels = target_ids or []
        if labels and len(labels) != len(samples):
            raise ValueError("target_ids must align one-to-one with samples")
        targets = {labels[i] for i, sample in enumerate(samples)
                   if labels and sample.gaze.valid and sample.face_count == 1
                   and sample.gaze.yaw_deg is not None and sample.gaze.pitch_deg is not None}
        reasons: list[str] = []
        if len(valid) < self.min_samples:
            reasons.append("insufficient_samples")
        if len(targets) < self.min_targets:
            reasons.append("insufficient_targets")

        yaw = [float(s.gaze.yaw_deg) for s in valid]
        pitch = [float(s.gaze.pitch_deg) for s in valid]
        baseline = None
        quality = {"valid_samples": len(valid), "target_count": len(targets)}
        if valid:
            yaw_med, pitch_med = median(yaw), median(pitch)
            baseline = {"yaw_deg": yaw_med, "pitch_deg": pitch_med}
            quality.update({
                "yaw_mad_deg": median(abs(v - yaw_med) for v in yaw),
                "pitch_mad_deg": median(abs(v - pitch_med) for v in pitch),
            })
        success = not reasons
        return CalibrationResult(
            id=uuid4(), branch="gaze", status="valid" if success else "failed",
            baseline=baseline if success else None, quality=quality,
            reasons=reasons, version=self.version,
        )
