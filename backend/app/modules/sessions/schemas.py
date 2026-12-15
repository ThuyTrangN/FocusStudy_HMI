from uuid import UUID
from typing import Literal
from pydantic import PositiveInt, NonNegativeInt, Field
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


class BreakCommand(Command):
    # Existing clients may omit the duration. 1 minute to 24 hours.
    duration_ms: int = Field(default=300000, ge=60000, le=86400000, strict=True)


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
    calibration_active: bool = False
    active_ms: NonNegativeInt
    paused_ms: NonNegativeInt
    break_ms: NonNegativeInt
    created_at: UTC
    started_at: UTC | None = None
    ended_at: UTC | None = None
    break_duration_ms: NonNegativeInt | None = None
    break_ends_at: UTC | None = None
    break_remaining_ms: NonNegativeInt | None = None
    break_expired: bool = False
    server_time: UTC
    support: SupportState


class NumberedSessionPage(Model):
    total_active_ms: NonNegativeInt = 0
    items: list[SessionSnapshot]
    page: PositiveInt
    limit: PositiveInt
    total_items: NonNegativeInt
    total_pages: NonNegativeInt
    as_of: UTC
    has_previous: bool
    has_next: bool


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


class DailyStudyStat(Model):
    """Daily aggregated study metrics in the resolved statistics timezone."""
    date: str
    active_ms: NonNegativeInt
    paused_ms: NonNegativeInt
    break_ms: NonNegativeInt
    session_count: NonNegativeInt
    completed_count: NonNegativeInt


class PeriodSummary(Model):
    """Aggregated study metrics for a period (today / this week)."""
    active_ms: NonNegativeInt
    paused_ms: NonNegativeInt
    break_ms: NonNegativeInt
    session_count: NonNegativeInt
    completed_count: NonNegativeInt


class DashboardResponse(Model):
    """Dashboard summary with today/week durations, daily breakdown, counts, recent & resumable sessions."""
    timezone: str
    as_of: UTC
    local_date: str
    week_start: str
    week_end: str
    today_active_ms: NonNegativeInt
    week_active_ms: NonNegativeInt
    rolling_7d_active_ms: NonNegativeInt
    today: PeriodSummary
    this_week: PeriodSummary
    daily_stats: list[DailyStudyStat]
    total_sessions: NonNegativeInt
    counts_by_status: dict[str, NonNegativeInt]
    total_active_ms: NonNegativeInt
    recent_sessions: list[SessionSnapshot]
    resumable_session: SessionSnapshot | None = None
    resumable_sessions: list[SessionSnapshot]

class ReadingPositionUpdate(Model):
    # Strict integers: do not silently truncate floats or accept bool/string.
    page_number: int = Field(ge=1, strict=True)
    zoom: int = Field(ge=25, le=400, strict=True)


class ReadingPosition(ReadingPositionUpdate):
    session_id: UUID
    document_id: UUID
    # None means default, never persisted; server time is used for saved values.
    updated_at: UTC | None
