"""Support persistence operations. Caller owns transaction and authorization."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..calibration import service as calibration_service
from .models import FeedbackRow, PromptRow, RatingRow, SupportStateRow, new_id
from .schemas import Choice


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def iso(value: datetime | None) -> str | None:
    return value.astimezone(timezone.utc).isoformat() if value else None


def dt(value: str | datetime | None) -> datetime | None:
    result = datetime.fromisoformat(value) if isinstance(value, str) else value
    if result is not None and result.tzinfo is None:
        result = result.replace(tzinfo=timezone.utc)
    return result


class SupportService:
    """Standalone DB-backed support operations; commit/rollback stays with caller."""
    def __init__(self, db: Session, *, cooldown: timedelta = timedelta(minutes=1), ttl: timedelta = timedelta(seconds=15)):
        self.db, self.cooldown, self.ttl = db, cooldown, ttl

    def state(self, sid: UUID) -> SupportStateRow:
        row = self.db.get(SupportStateRow, str(sid))
        if row is None:
            row = SupportStateRow(session_id=str(sid), enabled=True, updated_at=utcnow())
            self.db.add(row)
            self.db.flush()
        return row

    def toggle(self, sid: UUID, enabled: bool) -> SupportStateRow:
        row = self.state(sid)
        row.enabled, row.updated_at = enabled, utcnow()
        if not enabled:
            for prompt in self.db.scalars(select(PromptRow).where(
                PromptRow.session_id == str(sid), PromptRow.status.in_(["pending", "shown"])
            )):
                prompt.status, prompt.closed_at = "cancelled", iso(utcnow())
        self.db.flush()
        return row

    def create_prompt(self, sid: UUID, *, reason: str, message_key: str,
                      choices: list[str], kind: str = "nudge", now: datetime | None = None) -> PromptRow | None:
        now = now or utcnow()
        self.expire_due(sid, now)
        support = self.state(sid)
        if not support.enabled:
            return None
        if any(dt(x) and dt(x) > now for x in (support.cooldown_until, support.snooze_until)):
            return None
        # The current stream can emit a head reason from raw angles. Require
        # calibration here before turning an angle-based event into a prompt.
        if reason in ("head_turned", "looking_down") and calibration_service.head_baseline(sid) is None:
            return None
        if reason == "gaze_away" and calibration_service.gaze_baseline(sid) is None:
            return None
        downward_until = dt(support.downward_until)
        if downward_until and downward_until > now:
            if reason == "looking_down" or (reason == "gaze_away" and calibration_service.gaze_is_down(sid)):
                return None
        if reason == "gaze_away" and dt(support.outside_until) and dt(support.outside_until) > now:
            return None
        existing = self.db.scalar(select(PromptRow).where(
            PromptRow.session_id == str(sid), PromptRow.status.in_(["pending", "shown"])
        ))
        if existing:
            return None
        row = PromptRow(session_id=str(sid), kind=kind, reason=reason, message_key=message_key,
                        choices_json=choices, status="pending", eligible_at=iso(now),
                        expires_at=iso(now + self.ttl), policy_version="1")
        self.db.add(row)
        self.db.flush()
        return row

    def acknowledge_shown(self, sid: UUID, pid: UUID, client_at: datetime,
                          now: datetime | None = None) -> PromptRow:
        now = now or utcnow()
        row = self._prompt(sid, pid)
        if row.status == "pending" and dt(row.expires_at) > now:
            row.status, row.sent_at, row.shown_at = "shown", iso(now), iso(now)
            row.shown_client_at = iso(client_at)
            state = self.state(sid)
            state.cooldown_until = now + self.cooldown
            state.updated_at = now
        elif row.status == "pending":
            row.status, row.closed_at = "expired", iso(now)
        self.db.flush()
        return row

    def feedback(self, sid: UUID, pid: UUID, choice: Choice, event_id: UUID,
                 *, condition: str = "A", now: datetime | None = None) -> tuple[FeedbackRow, bool]:
        now = now or utcnow()
        prompt = self._prompt(sid, pid)
        old = self.db.scalar(select(FeedbackRow).where(FeedbackRow.prompt_id == prompt.id))
        if old:
            return old, True
        if dt(prompt.expires_at) <= now:
            prompt.status, prompt.closed_at = "expired", iso(now)
            self.db.flush()
            raise ValueError("prompt has expired")
        if prompt.status != "shown":
            raise ValueError("prompt must be acknowledged as shown before feedback")
        effects: dict = {"choice": choice}
        support = self.state(sid)
        if choice == "take_break":
            support.cooldown_until = now + self.cooldown
            effects.update({"session_action": "take_break", "cooldown_until": iso(support.cooldown_until),
                            "close_camera": True})
        elif choice == "snooze":
            support.snooze_until = now + timedelta(minutes=3)
            effects["snooze_until"] = iso(support.snooze_until)
        elif choice == "studying_elsewhere":
            support.snooze_until = now + timedelta(minutes=5)
            effects.update({"snooze_until": iso(support.snooze_until), "close_camera": True})
        elif choice == "taking_notes" and condition == "B":
            support.downward_until = now + timedelta(minutes=3)
            effects["downward_suppressed_until"] = iso(support.downward_until)
        support.updated_at = now
        prompt.status, prompt.closed_at = "answered", iso(now)
        row = FeedbackRow(prompt_id=prompt.id, event_id=str(event_id), choice=choice,
                          effects_json=effects, created_at=iso(now))
        self.db.add(row)
        self.db.flush()
        return row, False

    def rate(self, sid: UUID, pid: UUID, helpful: bool, now: datetime | None = None) -> RatingRow:
        now = now or utcnow()
        prompt = self._prompt(sid, pid)
        if prompt.shown_at is None:
            raise ValueError("prompt must be shown before it can be rated")
        row = self.db.scalar(select(RatingRow).where(RatingRow.prompt_id == prompt.id))
        if row is None:
            row = RatingRow(prompt_id=prompt.id, helpful=helpful, created_at=iso(now), updated_at=iso(now))
            self.db.add(row)
        else:
            row.helpful, row.updated_at = helpful, iso(now)
        self.db.flush()
        return row

    def prompts(self, sid: UUID, *, limit: int = 20, now: datetime | None = None) -> list[PromptRow]:
        if not 1 <= limit <= 100:
            raise ValueError("limit must be between 1 and 100")
        self.expire_due(sid, now or utcnow())
        return list(self.db.scalars(select(PromptRow).where(
            PromptRow.session_id == str(sid)
        ).order_by(PromptRow.eligible_at.desc()).limit(limit)))

    def expire_due(self, sid: UUID, now: datetime | None = None) -> int:
        now = now or utcnow()
        rows = self.db.scalars(select(PromptRow).where(
            PromptRow.session_id == str(sid), PromptRow.status.in_(["pending", "shown"])
        ))
        changed = 0
        for row in rows:
            if dt(row.expires_at) <= now:
                row.status, row.closed_at = "expired", iso(now)
                changed += 1
        if changed:
            self.db.flush()
        return changed

    def _prompt(self, sid: UUID, pid: UUID) -> PromptRow:
        row = self.db.scalar(select(PromptRow).where(
            PromptRow.id == str(pid), PromptRow.session_id == str(sid)))
        if row is None:
            raise LookupError("prompt not found")
        return row
