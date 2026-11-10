from uuid import UUID
from ...core.contracts import Event
from .schemas import Begin, Run, Current, Target, Progress, CalibrationResult
from ...core.errors import unavailable


def begin(sid: UUID, body: Begin) -> Run:
    raise unavailable("calibration.begin")


def current(sid: UUID) -> Current:
    raise unavailable("calibration.current")


def target(sid: UUID, cid: UUID, body: Target) -> Progress:
    raise unavailable("calibration.target")


def finish(sid: UUID, cid: UUID, body: Event) -> CalibrationResult:
    raise unavailable("calibration.finish")


def cancel(sid: UUID, cid: UUID, body: Event) -> CalibrationResult:
    raise unavailable("calibration.cancel")
