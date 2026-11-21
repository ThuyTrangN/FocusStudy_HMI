"""Seed a tiny, repeatable support fixture into an already migrated DB.

Run from repository root: python -m backend.scripts.seed_support
Uses FOCUSSTUDY_DB, defaulting to data/study.sqlite3. Only fixture rows are added.
"""
from datetime import datetime, timedelta, timezone
from uuid import uuid5, NAMESPACE_URL

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.config import Settings
from backend.app.core.database import open_engine
from backend.app.modules.support.models import FeedbackRow, PromptRow, RatingRow, SupportStateRow


def stable(name: str) -> str:
    return str(uuid5(NAMESPACE_URL, f"focusstudy-support-fixture:{name}"))


def seed() -> None:
    engine = open_engine(Settings.load().db)
    now = datetime.now(timezone.utc)
    sid, pid = stable("session"), stable("answered-prompt")
    with Session(engine) as db, db.begin():
        if db.get(SupportStateRow, sid) is None:
            db.add(SupportStateRow(session_id=sid, enabled=True, updated_at=now.isoformat()))
        prompt = db.get(PromptRow, pid)
        if prompt is None:
            prompt = PromptRow(
                id=pid, session_id=sid, kind="focus_nudge", reason="gaze_departure",
                message_key="support.focus.check_in",
                choices_json=["return_to_study", "taking_notes", "studying_elsewhere", "snooze", "take_break"],
                status="answered", eligible_at=(now - timedelta(minutes=5)).isoformat(),
                sent_at=(now - timedelta(minutes=5)).isoformat(), shown_at=(now - timedelta(minutes=5)).isoformat(),
                expires_at=(now + timedelta(minutes=25)).isoformat(), closed_at=now.isoformat(), policy_version="fixture-v1",
            )
            db.add(prompt)
            db.flush()
        if db.scalar(select(FeedbackRow).where(FeedbackRow.prompt_id == pid)) is None:
            db.add(FeedbackRow(id=stable("feedback"), prompt_id=pid, event_id=stable("event"),
                               choice="take_break", effects_json={"fixture": True, "session_action": "take_break"},
                               created_at=now.isoformat()))
        if db.scalar(select(RatingRow).where(RatingRow.prompt_id == pid)) is None:
            db.add(RatingRow(id=stable("rating"), prompt_id=pid, helpful=True,
                             created_at=now.isoformat(), updated_at=now.isoformat()))
    engine.dispose()
    print(f"Seeded support fixture: session={sid}, prompt={pid}")


if __name__ == "__main__":
    seed()
