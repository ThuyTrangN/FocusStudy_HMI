"""Support persistence operations. Caller owns transaction and authorization."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..calibration import service as calibration_service
from ..sessions.models import SessionIntervalModel, StudySessionModel
from .models import FeedbackRow, PromptRow, RatingRow, SupportStateRow
from .policy import NOTES_DELAY, PROMPT_TTL_SECONDS, suppress_downward
from .repository import Repository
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


class PromptExpired(ValueError):
    """Persist the expiry transition even when the feedback is rejected."""


class SupportService:
    """Standalone DB-backed support operations; commit/rollback stays with caller."""
    def __init__(self, db: Session, *, cooldown: timedelta = timedelta(minutes=1),
                 ttl: timedelta = timedelta(seconds=PROMPT_TTL_SECONDS)):
        self.db, self.cooldown, self.ttl = db, cooldown, ttl
        self.repo = Repository(db)

    def _study(self, sid: UUID) -> StudySessionModel:
        study = self.db.get(StudySessionModel, str(sid), populate_existing=True)
        if study is None:
            raise LookupError("session not found")
        return study

    def _active_since(self, sid: UUID) -> datetime | None:
        study = self._study(sid)
        if study.status != "running":
            return None
        start = self.db.scalar(select(SessionIntervalModel.started_at).where(
            SessionIntervalModel.session_id == str(sid), SessionIntervalModel.kind == "active",
            SessionIntervalModel.ended_at.is_(None)))
        # Some legacy sessions have no timer intervals.
        return dt(start or study.started_at) or datetime.min.replace(tzinfo=timezone.utc)

    def state(self, sid: UUID) -> SupportStateRow:
        row = self.db.get(SupportStateRow, str(sid))
        if row is None:
            row = SupportStateRow(session_id=str(sid), enabled=True, updated_at=utcnow())
            self.db.add(row)
            self.db.flush()
        return row

    def toggle(self, sid: UUID, enabled: bool) -> SupportStateRow:
        self.repo.lock()
        self.expire_due(sid)
        row = self.state(sid)
        row.enabled, row.updated_at = enabled, utcnow()
        from ..reports.audit import delay
        delay(self.db,sid,'disabled',row.updated_at,enabled=not enabled)
        if not enabled:
            for prompt in self.db.scalars(select(PromptRow).where(
                PromptRow.session_id == str(sid), PromptRow.status.in_(["pending", "shown"])
            )):
                prompt.status, prompt.closed_at = "cancelled", iso(utcnow())
        self.db.flush()
        return row

    def create_prompt(self, sid: UUID, *, reason: str, message_key: str,
                      choices: list[str], kind: str = "nudge", now: datetime | None = None, observation_ids=None) -> PromptRow | None:
        # Read the live calibration before taking the DB writer lock, just as
        # the calibration pipeline does. No SQLite writer waits for its lock.
        from ..reports.audit import decision
        now = now or utcnow()
        policy={"cooldown_ms":int(self.cooldown.total_seconds()*1000),"prompt_ttl_ms":int(self.ttl.total_seconds()*1000),"notes_delay_ms":int(NOTES_DELAY.total_seconds()*1000)}
        def blocked(why):
            self.repo.lock()
            decision(self.db,sid,'blocked',why,observation_ids,now,trigger=reason,policy=policy)
            self.db.flush()
            return None
        version = self._study(sid).state_version
        if calibration_service.is_collecting(sid, version):
            return blocked("calibrating")
        # Guard direct callers as well as the realtime coordinator.
        if reason in ("head_turned", "looking_down") and calibration_service.head_baseline(sid) is None:
            return blocked("uncalibrated")
        if reason == "gaze_away" and calibration_service.gaze_baseline(sid) is None:
            return blocked("uncalibrated")
        gaze_down = reason == "gaze_away" and calibration_service.gaze_is_down(sid)
        self.repo.lock()
        study = self._study(sid)
        if study.status != "running" or study.state_version != version or study.calibration_hold:
            return blocked("session_not_running")
        now = now or utcnow()
        self.expire_due(sid, now)
        support = self.state(sid)
        if not support.enabled:
            return blocked("disabled")
        if dt(support.cooldown_until) and dt(support.cooldown_until)>now:
            return blocked('cooldown')
        if dt(support.snooze_until) and dt(support.snooze_until)>now:
            return blocked('snooze')
        if suppress_downward(study.condition, dt(support.downward_until), now, reason, gaze_down):
            return blocked("taking_notes")
        if reason == "gaze_away" and dt(support.outside_until) and dt(support.outside_until) > now:
            return blocked("studying_elsewhere")
        existing = self.db.scalar(select(PromptRow).where(
            PromptRow.session_id == str(sid), PromptRow.status.in_(["pending", "shown"])
        ))
        if existing:
            return blocked("open_prompt")
        row = PromptRow(session_id=str(sid), kind=kind, reason=reason, message_key=message_key,
                        choices_json=choices, status="pending", eligible_at=iso(now),
                        sent_at=iso(now), expires_at=iso(now + self.ttl), policy_version="2")
        self.db.add(row)
        self.db.flush()
        decision(self.db,sid,'sent',reason,observation_ids,now,prompt_id=row.id,trigger=reason,policy=policy)
        return row

    def acknowledge_shown(self, sid: UUID, pid: UUID, client_at: datetime,
                          now: datetime | None = None) -> PromptRow:
        self.repo.lock()
        now = now or utcnow()
        row = self._prompt(sid, pid)
        if row.status in ("pending", "shown") and dt(row.expires_at) <= now:
            row.status, row.closed_at = "expired", row.expires_at
        elif row.status in ("pending", "shown"):
            since = self._active_since(sid)
            if since is None or dt(row.eligible_at) < since:
                row.status, row.closed_at = "cancelled", iso(now)
        if row.status == "pending":
            row.status, row.sent_at, row.shown_at = "shown", row.sent_at or iso(now), iso(now)
            row.shown_client_at = iso(client_at)
            state = self.state(sid)
            state.cooldown_until = now + self.cooldown
            state.updated_at = now
            from ..reports.audit import delay
            delay(self.db,sid,'cooldown',now,state.cooldown_until,prompt_id=row.id)
        self.db.flush()
        return row

    def feedback(self, sid: UUID, pid: UUID, choice: Choice, event_id: UUID,
                 *, condition: str | None = None, now: datetime | None = None) -> tuple[FeedbackRow, bool]:
        self.repo.lock()
        now = now or utcnow()
        prompt = self._prompt(sid, pid)
        old = self.db.scalar(select(FeedbackRow).where(FeedbackRow.prompt_id == prompt.id))
        if old:
            if choice != old.choice:
                raise ValueError("Lời nhắc đã có phản hồi khác.")
            self.repo.reserve(sid, event_id, action="feedback", pid=str(pid), choice=choice)
            return old, True
        study = self._study(sid)
        since = self._active_since(sid)
        if since is None or dt(prompt.eligible_at) < since or prompt.status in ("cancelled", "expired"):
            raise ValueError("Phiên hoặc lời nhắc không còn hoạt động.")
        if condition is not None and condition != study.condition:
            raise ValueError("Điều kiện thử nghiệm không khớp với phiên.")
        if choice not in prompt.choices_json:
            raise ValueError("Phản hồi không thuộc các lựa chọn của lời nhắc.")
        if dt(prompt.expires_at) <= now:
            prompt.status, prompt.closed_at = "expired", prompt.expires_at
            self.db.flush()
            raise PromptExpired("Lời nhắc đã hết hạn.")
        if prompt.status != "shown":
            raise ValueError("Cần xác nhận lời nhắc đã hiện trước khi phản hồi.")
        self.repo.reserve(sid, event_id, action="feedback", pid=str(pid), choice=choice)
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
        elif choice == "taking_notes" and study.condition == "B":
            support.downward_until = now + NOTES_DELAY
            effects["downward_suppressed_until"] = iso(support.downward_until)
        from ..reports.audit import delay
        if choice=='take_break':delay(self.db,sid,'cooldown',now,support.cooldown_until,prompt_id=prompt.id)
        elif choice in ('snooze','studying_elsewhere'):
            delay(self.db,sid,'studying_elsewhere' if choice=='snooze' else 'snooze',now,enabled=False)
            delay(self.db,sid,choice,now,support.snooze_until,prompt_id=prompt.id)
        elif choice=='taking_notes' and study.condition=='B':delay(self.db,sid,'taking_notes',now,support.downward_until,scope='downward',prompt_id=prompt.id)
        support.updated_at = now
        prompt.status, prompt.closed_at = "answered", iso(now)
        row = FeedbackRow(prompt_id=prompt.id, event_id=str(event_id), choice=choice,
                          effects_json=effects, created_at=iso(now))
        self.db.add(row)
        self.db.flush()
        return row, False

    def rate(self, sid: UUID, pid: UUID, helpful: bool, now: datetime | None = None) -> RatingRow:
        self.repo.lock()
        now = now or utcnow()
        prompt = self._prompt(sid, pid)
        if prompt.shown_at is None:
            raise ValueError("Cần xác nhận lời nhắc đã hiện trước khi đánh giá.")
        row = self.db.scalar(select(RatingRow).where(RatingRow.prompt_id == prompt.id))
        if row is not None and row.helpful == helpful:
            return row
        if self._study(sid).status in ("completed", "cancelled"):
            raise ValueError("Phiên đã kết thúc.")
        if row is None:
            row = RatingRow(prompt_id=prompt.id, helpful=helpful, created_at=iso(now), updated_at=iso(now))
            self.db.add(row)
        else:
            row.history_json = [*(row.history_json or []), [row.updated_at, row.helpful]]
            row.helpful, row.updated_at = helpful, iso(now)
        self.db.flush()
        return row

    def prompts(self, sid: UUID, *, limit: int = 20, now: datetime | None = None) -> list[PromptRow]:
        if not 1 <= limit <= 100:
            raise ValueError("limit must be between 1 and 100")
        self.expire_due(sid, now or utcnow())
        return list(self.db.scalars(select(PromptRow).where(
            PromptRow.session_id == str(sid)
        ).order_by(PromptRow.eligible_at.desc(), PromptRow.id.desc()).limit(limit)))

    def expire_due(self, sid: UUID, now: datetime | None = None) -> int:
        self.repo.lock()
        now = now or utcnow()
        rows = list(self.db.scalars(select(PromptRow).where(
            PromptRow.session_id == str(sid), PromptRow.status.in_(["pending", "shown"])
        )))
        if not rows:
            return 0
        since = self._active_since(sid)
        changed = 0
        for row in rows:
            if dt(row.expires_at) <= now:
                row.status, row.closed_at = "expired", row.expires_at
                changed += 1
            elif since is None or dt(row.eligible_at) < since:
                row.status, row.closed_at = "cancelled", iso(now)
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
