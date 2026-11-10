from uuid import UUID
from typing import Literal
from pydantic import JsonValue
from ...core.contracts import Command, Event, UTC, Model

from ..sessions.schemas import SessionSnapshot, SupportState

Choice = Literal["return_to_study","taking_notes","studying_elsewhere","snooze","take_break"]

class Toggle(Command):
    enabled: bool

class Shown(Event):
    client_at: UTC

class Feedback(Event):
    choice: Choice

class Rating(Model):
    helpful: bool

class PolicyDecision(Model):
    action: Literal["notify","wait","ignore"]
    reason: str
    event_ids: list[UUID]
    suppressed: bool
    cooldown_active: bool

class Prompt(Model):
    id: UUID
    status: Literal["pending","shown","answered","expired","cancelled"]
    reason: str
    kind: str
    message_key: str
    choices: list[Choice]
    eligible_at: UTC
    sent_at: UTC | None
    shown_at: UTC | None
    expires_at: UTC

class FeedbackResult(Model):
    choice: Choice
    effects: dict[str, JsonValue]
    snapshot: SessionSnapshot
    support_state: SupportState
    duplicate: bool
