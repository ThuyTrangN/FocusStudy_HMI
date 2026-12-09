from uuid import UUID
from typing import Literal
from pydantic import PositiveInt, NonNegativeInt, Field
from ...core.contracts import Command, UTC, Model

Activity = Literal["reading", "exercise", "watching"]
Condition = Literal["A", "B"]
Status = Literal["ready", "running", "paused", "break", "completed", "cancelled"]


class CreateSession(Model):
    goal: str
    planned_duration_ms: PositiveInt
    activity_mode: Activity
    condition: Condition
    document_id: UUID | None = None
    evaluation_id: UUID | None = None


class Capabilities(Model):
    head: bool
    gaze: bool


class SupportState(Model):
    enabled: bool
    capabilities: Capabilities
    cooldown_until: UTC | None = None
    snooze_until: UTC | None = None
    downward_until: UTC | None = None
    outside_until: UTC | None = None


class SessionSnapshot(CreateSession):
    id: UUID
    status: Status
    state_version: NonNegativeInt
    active_ms: NonNegativeInt
    paused_ms: NonNegativeInt
    break_ms: NonNegativeInt
    server_time: UTC
    support: SupportState


class DocumentCommand(Command):
    document_id: UUID | None


class SessionDocumentItem(Model):
    """A PDF linked to a session."""
    document_id: UUID
    linked_at: UTC


class SessionDocumentList(Model):
    """Response for GET /sessions/{sid}/documents."""
    items: list[SessionDocumentItem]
    active_document_id: UUID | None
    state_version: NonNegativeInt


class ReadingPositionUpdate(Model):
    # Strict integers: do not silently truncate floats or accept bool/string.
    page_number: int = Field(ge=1, strict=True)
    zoom: int = Field(ge=25, le=400, strict=True)


class ReadingPosition(ReadingPositionUpdate):
    session_id: UUID
    document_id: UUID
    # None means default, never persisted; server time is used for saved values.
    updated_at: UTC | None
