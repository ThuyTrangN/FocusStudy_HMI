from uuid import UUID
from ...core.contracts import Page
from ..behavior.schemas import BehaviorEvent
from .schemas import Report
from ...core.errors import unavailable


def report(sid: UUID) -> Report:
    raise unavailable("reports.report")


def events(sid: UUID, cursor: str | None, limit: int, type: str | None) -> Page[BehaviorEvent]:
    raise unavailable("reports.events")


def export_csv(sid: UUID) -> bytes:
    raise unavailable("reports.export_csv")
