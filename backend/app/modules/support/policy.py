from typing import Protocol
from pydantic import JsonValue
from ..behavior.schemas import BehaviorEvent
from ..sessions.schemas import SessionSnapshot
from .schemas import Choice, PolicyDecision

class Policy(Protocol):
    def evaluate(self, context: SessionSnapshot, events: list[BehaviorEvent], now_ms: int) -> PolicyDecision: ...
    def apply_feedback(self, context: SessionSnapshot, choice: Choice, now_ms: int) -> dict[str, JsonValue]: ...
