from datetime import datetime, timedelta, timezone
from typing import Protocol
from pydantic import JsonValue
from ..behavior.schemas import BehaviorEvent
from ..sessions.schemas import SessionSnapshot
from .schemas import Choice, PolicyDecision

class Policy(Protocol):
    def evaluate(self, context: SessionSnapshot, events: list[BehaviorEvent], now_ms: int) -> PolicyDecision: ...
    def apply_feedback(self, context: SessionSnapshot, choice: Choice, now_ms: int) -> dict[str, JsonValue]: ...


class DefaultPolicy:
    """Deterministic A/B policy; callers persist the result and enforce ownership."""
    def __init__(self, *, cooldown_ms: int = 60_000, prompt_ttl_ms: int = 30_000):
        if cooldown_ms < 0 or prompt_ttl_ms <= 0:
            raise ValueError("invalid policy durations")
        self.cooldown_ms, self.prompt_ttl_ms = cooldown_ms, prompt_ttl_ms

    def evaluate(self, context: SessionSnapshot, events: list[BehaviorEvent], now_ms: int) -> PolicyDecision:
        if not context.support.enabled:
            return PolicyDecision(action="ignore", reason="disabled", event_ids=[], suppressed=True, cooldown_active=False)
        if context.status not in ("running",):
            return PolicyDecision(action="ignore", reason="session_not_running", event_ids=[], suppressed=True, cooldown_active=False)
        now = datetime.fromtimestamp(now_ms / 1000, tz=timezone.utc)
        until = context.support.cooldown_until
        if until is not None and until > now:
            return PolicyDecision(action="wait", reason="cooldown", event_ids=[], suppressed=True, cooldown_active=True)
        if not events:
            return PolicyDecision(action="wait", reason="no_behavior_events", event_ids=[], suppressed=False, cooldown_active=False)
        return PolicyDecision(action="notify", reason="verified_behavior_event",
                              event_ids=[event.id for event in events], suppressed=False, cooldown_active=False)

    def apply_feedback(self, context: SessionSnapshot, choice: Choice, now_ms: int) -> dict[str, JsonValue]:
        now = datetime.fromtimestamp(now_ms / 1000, tz=timezone.utc)
        if choice == "take_break":
            return {"session_status": "break", "cooldown_until": (now + timedelta(milliseconds=self.cooldown_ms)).isoformat(), "close_camera": True}
        if choice == "snooze":
            return {"snooze_until": (now + timedelta(minutes=3)).isoformat()}
        if choice == "studying_elsewhere":
            return {"snooze_until": (now + timedelta(minutes=5)).isoformat(), "close_camera": True}
        if choice == "taking_notes" and context.condition == "B":
            return {"downward_suppressed_until": (now + timedelta(minutes=3)).isoformat()}
        return {"session_status": context.status, "acknowledged": True}
