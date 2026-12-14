"""Read-only handoff to Reports. The Reports repository checks ownership first."""
from datetime import datetime
from uuid import UUID, uuid5, NAMESPACE_URL

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..behavior.models import ObservationEventRow
from ..behavior import runtime_state
from ..calibration.models import CalibrationRunRow
from ..reports.schemas import TimelineItem
from ..reports.sources import Coverage, PromptRecord, SourceData
from ..sessions.models import SessionIntervalModel, StudySessionModel
from .models import FeedbackRow, PromptRow, RatingRow
from .service import dt


def _visible(stamp, start, cutoff):
    value = dt(stamp)
    return value if value is not None and start <= value <= cutoff else None


def _rating_at(row, start, cutoff):
    if row:
        for stamp, helpful in [(row.updated_at, row.helpful), *reversed(row.history_json or [])]:
            at = _visible(stamp, start, cutoff)
            if at:
                return at, helpful
    return None, None


def _event(pid, kind, at, **quality):
    return TimelineItem(id=uuid5(NAMESPACE_URL, f"support:{pid}:{kind}"),
                        type=kind, source="support", category="system", start=at, end=at,
                        quality={"prompt_id": pid, **quality}, calibration_version=None)


def _prompts(db, sid, start, cutoff, final, events):
    active = [(dt(a), dt(b)) for a, b in db.execute(select(
        SessionIntervalModel.started_at, SessionIntervalModel.ended_at
    ).where(SessionIntervalModel.session_id == sid, SessionIntervalModel.kind == "active"))]
    rows = db.execute(select(PromptRow, FeedbackRow, RatingRow)
                      .outerjoin(FeedbackRow, FeedbackRow.prompt_id == PromptRow.id)
                      .outerjoin(RatingRow, RatingRow.prompt_id == PromptRow.id)
                      .where(PromptRow.session_id == sid)
                      .order_by(PromptRow.eligible_at, PromptRow.id))
    records = []
    for p, feedback, rating in rows:
        eligible = _visible(p.eligible_at, start, cutoff)
        if eligible is None:
            continue
        bounds = next(((a, b) for a, b in active if a <= eligible and (b is None or eligible <= b)), None)
        if active and bounds is None:
            continue
        interval_end = bounds[1] if bounds else None
        limit = min(cutoff, interval_end) if interval_end else cutoff
        sent = _visible(p.sent_at, eligible, limit)
        shown = _visible(p.shown_at, sent or eligible, limit)
        answered = _visible(feedback.created_at, shown, limit) if shown and feedback else None
        # Users can rate a shown reminder during a break.
        rated, helpful = _rating_at(rating, shown, cutoff) if shown else (None, None)
        if answered:
            status = "answered"
        elif p.status == "cancelled" and _visible(p.closed_at, eligible, cutoff):
            status = "cancelled"
        elif dt(p.expires_at) <= limit:
            status = "expired"
        elif final or (interval_end and interval_end <= cutoff):
            status = "cancelled"
        else:
            status = "shown" if shown else "pending"
        records.append(PromptRecord(
            id=p.id, status=status, eligible_at=eligible, sent_at=sent, shown_at=shown,
            feedback=feedback.choice if answered else None, helpful=helpful))
        if sent:
            events.append(_event(p.id, "support_prompt_sent", sent, reason=p.reason))
        if shown:
            events.append(_event(p.id, "support_prompt_shown", shown, reason=p.reason))
        if answered:
            events.append(_event(p.id, "support_feedback_" + feedback.choice, answered))
        if rated:
            events.append(_event(p.id, "support_rating", rated, helpful=helpful))
    return records


class SupportSources:
    def load(self, db: Session, session_id: UUID, as_of: datetime) -> SourceData:
        sid = str(session_id)
        study = db.get(StudySessionModel, sid)
        if study is None or study.started_at is None:
            return SourceData(events=[], prompts=[])
        start, end = dt(study.started_at), dt(study.ended_at)
        cutoff = min(dt(as_of), end) if end else dt(as_of)
        observed = runtime_state.get_coverage(session_id, as_of=cutoff, db=db)
        cov = Coverage(
            head=observed.head_ranges, gaze=observed.gaze_ranges,
            head_valid=observed.head_valid, head_total=observed.head_total,
            gaze_valid=observed.gaze_valid, gaze_total=observed.gaze_total,
        ) if observed is not None else None
        events = []
        observations = db.scalars(select(ObservationEventRow).where(
            ObservationEventRow.session_id == sid,
            ObservationEventRow.started_at >= start,
            ObservationEventRow.started_at <= cutoff))
        for row in observations:
            stop = dt(row.ended_at)
            if cov is not None and row.source in ("head", "gaze"):
                # A measured event cannot outlast its contiguous verified range.
                verified_end = next((b for a, b in getattr(cov, row.source)
                                     if a <= dt(row.started_at) < b), None)
                if verified_end is None:
                    continue
                stop = min(stop or cutoff, verified_end)
            events.append(TimelineItem(
                id=UUID(row.id), type=row.event_type, source=row.source,
                start=dt(row.started_at), end=stop if stop and stop <= cutoff else None,
                quality=row.quality_json, calibration_version=row.calibration_version,
                category="observation", source_end_open=stop is None or stop > cutoff))
        prompts = _prompts(db, sid, start, cutoff, end is not None and end <= cutoff, events)
        runs = db.execute(select(CalibrationRunRow.started_at, CalibrationRunRow.ended_at).where(
            CalibrationRunRow.session_id == sid, CalibrationRunRow.ended_at <= cutoff))
        return SourceData(events=events, prompts=prompts,
                          coverage=cov,
                          calibration_ranges=[(dt(a), dt(b)) for a, b in runs])


def get_support_sources():
    return SupportSources()
