from typing import Protocol
from ..vision.schemas import VisionSignal
from .schemas import CalibrationResult

class Calibrator(Protocol):
    """Evaluate head samples against this run's targets and quality rules."""
    def finish(self, samples: list[VisionSignal]) -> CalibrationResult: ...
