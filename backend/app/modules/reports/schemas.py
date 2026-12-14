from uuid import UUID
from typing import Literal
from pydantic import NonNegativeInt, JsonValue, Field
from ...core.contracts import Model, UTC, Page
from ..behavior.schemas import BehaviorEvent

class TimelineItem(BehaviorEvent):
    source_end_open: bool = False
    category: Literal["observation", "system"] = "observation"
    calibration_versions: dict[str, int | None] | None = None

class LinkedDocument(Model):
    document_id: UUID
    filename: str
    linked_at: UTC

class TimelinePage(Page[TimelineItem]):
    as_of: UTC
    state_version: NonNegativeInt

class CameraInterval(Model):
    id: UUID
    stream_id: UUID
    started_at: UTC
    ended_at: UTC | None
    counted_until: UTC
    duration_ms: NonNegativeInt
    metadata: dict[str, JsonValue] | None = None
    provenance: dict[str, JsonValue] | None = None
    support_history: dict[str, JsonValue] | None = None
    observation_details: dict[str, JsonValue] | None = None
    end_reason: str | None

class CameraHistory(Model):
    status: Literal["complete", "partial", "unknown"]
    used: bool | None
    total_on_ms: NonNegativeInt | None
    intervals: list[CameraInterval]
    timeout_seconds: int

class Report(Model):
    camera: CameraHistory | None = None
    session_id: UUID
    metadata: dict[str, JsonValue] | None = None
    provenance: dict[str, JsonValue] | None = None
    support_history: dict[str, JsonValue] | None = None
    observation_details: dict[str, JsonValue] | None = None
    end_reason: str | None = None
    state_version: NonNegativeInt = 0
    linked_documents: list[LinkedDocument] = Field(default_factory=list)
    documents_scope: Literal["currently_linked"] = "currently_linked"
    documents_queried_at: UTC | None = None
    goal: str
    status: str
    created_at: UTC | None = None
    started_at: UTC | None = None
    ended_at: UTC | None = None
    as_of: UTC
    is_final: bool
    summary: dict[str, NonNegativeInt | None]
    quality: dict[str, JsonValue]
    event_totals: list[dict[str, JsonValue]]
    prompt_stats: dict[str, NonNegativeInt]
    feedback_counts: dict[str, NonNegativeInt]
    rating_stats: dict[str, JsonValue]
    availability: dict[str, Literal["available", "not_integrated"]]
    response_rate: float | None = None
    warnings: list[str] = Field(default_factory=list)
