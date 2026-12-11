from uuid import UUID
from typing import Literal
from pydantic import PositiveInt, NonNegativeInt
from ...core.contracts import Command, UTC, Model

Activity = Literal["reading", "exercise", "watching"]
Condition = Literal["A", "B"]
Status = Literal["ready", "running", "paused", "break", "completed", "cancelled"]
SessionSortBy = Literal[
    "created_at",
    "started_at",
    "ended_at",
    "planned_duration_ms",
    "active_ms",
    "goal",
    "status",
]
SortOrder = Literal["asc", "desc"]
DateField = Literal["created_at", "started_at", "ended_at"]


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
    created_at: UTC
    started_at: UTC | None = None
    ended_at: UTC | None = None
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
