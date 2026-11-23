from uuid import UUID
from typing import Literal
from pydantic import NonNegativeInt, JsonValue, Field
from ...core.contracts import Model, UTC
from ..behavior.schemas import BehaviorEvent

class TimelineItem(BehaviorEvent):
    category: Literal["observation", "system"] = "observation"
    calibration_versions: dict[str, int | None] | None = None

class Report(Model):
    session_id: UUID
    goal: str
    status: str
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
