from datetime import datetime, timedelta, timezone
from typing import Protocol
from pydantic import JsonValue
from ..behavior.schemas import BehaviorEvent
from ..sessions.schemas import SessionSnapshot
from .schemas import Choice, PolicyDecision

PROMPT_TTL_SECONDS = 15
NOTES_DELAY = timedelta(minutes=3)


def suppress_downward(condition, until, now, reason, gaze_down=False):
    return (condition == "B" and until is not None and until > now
            and (reason in ("looking_down", "gaze_down") or (reason == "gaze_away" and gaze_down)))

class Policy(Protocol):
    def evaluate(self, context: SessionSnapshot, events: list[BehaviorEvent], now_ms: int) -> PolicyDecision: ...
    def apply_feedback(self, context: SessionSnapshot, choice: Choice, now_ms: int) -> dict[str, JsonValue]: ...


class DefaultPolicy:
    """Deterministic A/B policy; callers persist the result and enforce ownership."""
    def __init__(self, *, cooldown_ms: int = 60_000, prompt_ttl_ms: int = PROMPT_TTL_SECONDS * 1000):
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
        if context.support.snooze_until and context.support.snooze_until > now:
            return PolicyDecision(action="wait", reason="snooze", event_ids=[], suppressed=True, cooldown_active=False)
        if not events:
            return PolicyDecision(action="wait", reason="no_behavior_events", event_ids=[], suppressed=False, cooldown_active=False)
        events = [e for e in events if not suppress_downward(
            context.condition, context.support.downward_until, now, e.type,
            (e.quality or {}).get("looking_down") is True)]
        if not events:
            return PolicyDecision(action="wait", reason="taking_notes", event_ids=[], suppressed=True, cooldown_active=False)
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
            return {"downward_suppressed_until": (now + NOTES_DELAY).isoformat()}
        return {"session_status": context.status, "acknowledged": True}
