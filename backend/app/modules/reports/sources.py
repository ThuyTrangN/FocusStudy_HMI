"""Read-only integration boundary. No synthetic production records.

Partner providers must read the same db transaction, filter session_id, and
return records visible at as_of. None means not integrated; [] means available
but empty. Register a provider via app.dependency_overrides[get_sources].
"""
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Protocol
from uuid import UUID, uuid5, NAMESPACE_URL
from sqlalchemy import select
from sqlalchemy.orm import Session
from .schemas import TimelineItem
from ..behavior.models import ObservationEventRow
from ..support.models import FeedbackRow, PromptRow, RatingRow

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


class DatabaseSources:
    """Read support history from the shared database for reports and CSV."""
    @staticmethod
    def _time(value):
        if value is None:
            return None
        result = datetime.fromisoformat(value) if isinstance(value, str) else value
        return result.replace(tzinfo=timezone.utc) if result.tzinfo is None else result

    def load(self, db: Session, session_id: UUID, as_of: datetime) -> SourceData:
        observed_rows = db.scalars(select(ObservationEventRow).where(
            ObservationEventRow.session_id == str(session_id),
            ObservationEventRow.started_at <= as_of).order_by(
            ObservationEventRow.started_at, ObservationEventRow.id))
        events = []
        for row in observed_rows:
            start = row.started_at.replace(tzinfo=timezone.utc) if row.started_at.tzinfo is None else row.started_at
            end = row.ended_at
            if end is not None and end.tzinfo is None:
                end = end.replace(tzinfo=timezone.utc)
            events.append(TimelineItem(
                id=UUID(row.id), type=row.event_type, source=row.source,
                start=start, end=end if end is None or end <= as_of else as_of,
                quality=row.quality_json, calibration_version=row.calibration_version,
                category="observation", source_end_open=end is None,
            ))
        prompts = list(db.scalars(select(PromptRow).where(
            PromptRow.session_id == str(session_id)).order_by(PromptRow.eligible_at)))
        records = []
        for prompt in prompts:
            eligible = self._time(prompt.eligible_at)
            if eligible is None or eligible > as_of:
                continue
            sent, shown = self._time(prompt.sent_at), self._time(prompt.shown_at)
            closed = self._time(prompt.closed_at)
            status = prompt.status
            if closed and closed > as_of:
                status = "shown" if shown and shown <= as_of else "pending"
            feedback = db.scalar(select(FeedbackRow).where(FeedbackRow.prompt_id == prompt.id))
            rating = db.scalar(select(RatingRow).where(RatingRow.prompt_id == prompt.id))
            feedback_time = self._time(feedback.created_at) if feedback else None
            records.append(PromptRecord(
                id=prompt.id, status=status, eligible_at=eligible,
                sent_at=sent if sent and sent <= as_of else None,
                shown_at=shown if shown and shown <= as_of else None,
                feedback=feedback.choice if feedback and feedback_time and feedback_time <= as_of else None,
                helpful=rating.helpful if rating and self._time(rating.created_at) <= as_of else None,
            ))
            if sent and sent <= as_of:
                visible_shown = shown if shown and shown <= as_of else None
                prompt_time = visible_shown or sent
                events.append(TimelineItem(
                    id=UUID(prompt.id), type="support_prompt_shown" if visible_shown else "support_prompt_sent",
                    source="support", start=prompt_time, end=prompt_time, quality={"reason": prompt.reason},
                    calibration_version=None, category="system"))
            if feedback and feedback_time and feedback_time <= as_of:
                events.append(TimelineItem(
                    id=uuid5(NAMESPACE_URL, "support-feedback:" + feedback.id),
                    type="support_feedback_" + feedback.choice, source="support",
                    start=feedback_time, end=feedback_time, quality=None,
                    calibration_version=None, category="system"))
        from ..behavior import runtime_state
        cov = runtime_state.get_coverage(session_id, as_of=as_of)
        coverage = (
            Coverage(
                head=cov.head_ranges, gaze=cov.gaze_ranges,
                head_valid=cov.head_valid, head_total=cov.head_total,
                gaze_valid=cov.gaze_valid, gaze_total=cov.gaze_total,
            )
            if cov is not None else None
        )
        return SourceData(events=events, coverage=coverage, prompts=records)

def get_sources() -> ReportSources:
    return DatabaseSources()
