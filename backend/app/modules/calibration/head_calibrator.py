from statistics import median
from typing import Protocol
from uuid import uuid4

from ..vision.schemas import VisionSignal
from .schemas import CalibrationResult

class Calibrator(Protocol):
    """Evaluate head samples against this run's targets and quality rules."""
    def finish(self, samples: list[VisionSignal]) -> CalibrationResult: ...


class HeadCalibrator:
    """Estimate the neutral head pose from stable, single-face frames."""

    def __init__(self, min_samples: int = 5, version: int = 1):
        self.min_samples = min_samples
        self.version = version

    def finish(self, samples: list[VisionSignal]) -> CalibrationResult:
        heads = [s.head for s in samples if s.face_count == 1 and s.head.valid
                 and s.head.yaw_deg is not None and s.head.pitch_deg is not None]
        reasons = []
        quality = {"valid_samples": len(heads)}
        baseline = None
        if len(heads) < self.min_samples:
            reasons.append("insufficient_samples")
        else:
            yaw = [head.yaw_deg for head in heads]
            pitch = [head.pitch_deg for head in heads]
            roll = [head.roll_deg for head in heads if head.roll_deg is not None]
            quality.update(yaw_span_deg=max(yaw) - min(yaw),
                           pitch_span_deg=max(pitch) - min(pitch))
            if roll:
                quality["roll_span_deg"] = max(roll) - min(roll)
            if (quality["yaw_span_deg"] > 10 or quality["pitch_span_deg"] > 10
                    or quality.get("roll_span_deg", 0) > 12):
                reasons.append("head_unstable")
            else:
                baseline = {"yaw_deg": median(yaw), "pitch_deg": median(pitch)}
        return CalibrationResult(
            id=uuid4(), branch="head", status="failed" if reasons else "valid",
            baseline=baseline, quality=quality, reasons=reasons, version=self.version,
        )
