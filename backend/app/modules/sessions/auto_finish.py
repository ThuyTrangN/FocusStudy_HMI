"""Complete elapsed running sessions at their exact accumulated active-time deadline."""
import asyncio
import logging
from datetime import datetime, timedelta, timezone
from uuid import UUID
from sqlalchemy import select
from sqlalchemy.orm import Session
from .models import StudySessionModel
from .repository import Repository
from .session_rules import compute_durations
from ...core.timezones import ensure_utc


def finish_due(db, session, now=None):
    if session.status != 'running':
        return False
    now = now or datetime.now(timezone.utc)
    repo = Repository(db)
    from ..calibration import timing
    timing.expire(db,session,now)
    intervals = repo.get_intervals(session.id)
    current = next((i for i in intervals if i.kind == 'active' and i.ended_at is None), None)
    if current is None:
        return False
    previous, _, _ = compute_durations([i for i in intervals if i is not current], now)
    deadline = ensure_utc(current.started_at) + timedelta(milliseconds=max(0, session.planned_duration_ms - previous))
    if now < deadline:
        return False
    current.ended_at = deadline
    session.end_reason = 'time_limit'
    session.status = 'completed'
    session.ended_at = deadline
    session.state_version += 1
    session.break_duration_ms = None
    session.break_ends_at = None
    from . import camera_history
    camera_history.close(db, session.id, 'finish', now=deadline)
    from ..reports.audit import close_session
    close_session(db,session.id,deadline)
    db.flush()
    return True


def sweep(engine):
    with Session(engine) as db:
        Repository(db).begin_write()
        completed = []
        for session in db.scalars(select(StudySessionModel).where(StudySessionModel.status == 'running')):
            if finish_due(db, session):
                completed.append(UUID(session.id))
        db.commit()
    from ..calibration import service
    for sid in completed:
        service.invalidate_stream(sid)


async def watch(engine):
    while True:
        try:
            await asyncio.to_thread(sweep, engine)
        except Exception:
            logging.getLogger(__name__).exception('Automatic session completion failed; retrying')
        await asyncio.sleep(1)
