"""Read-only integration boundary. No synthetic production records.

Partner providers must read the same db transaction, filter session_id, and
return records visible at as_of. None means not integrated; [] means available
but empty. Register a provider via app.dependency_overrides[get_sources].
"""
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID
from sqlalchemy.orm import Session
from .schemas import TimelineItem

@dataclass
class Coverage:
    # UTC ranges already validated by the producer's bucket/max-gap policy.
    head: list[tuple[datetime, datetime]]
    gaze: list[tuple[datetime, datetime]]
    head_valid: int = 0
    head_total: int = 0
    gaze_valid: int = 0
    gaze_total: int = 0

@dataclass
class PromptRecord:
    id: str
    status: str
    eligible_at: datetime
    sent_at: datetime | None = None
    shown_at: datetime | None = None
    feedback: str | None = None
    helpful: bool | None = None

@dataclass
class SourceData:
    events: list[TimelineItem] | None = None
    coverage: Coverage | None = None
    calibration_ranges: list[tuple[datetime, datetime]] | None = None
    prompts: list[PromptRecord] | None = None

class ReportSources(Protocol):
    def load(self, db: Session, session_id: UUID, as_of: datetime) -> SourceData: ...

class PendingSources:
    def load(self, db, session_id, as_of):
        return SourceData()

def get_sources() -> ReportSources:
    return PendingSources()
