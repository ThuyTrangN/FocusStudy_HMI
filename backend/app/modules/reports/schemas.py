from uuid import UUID
from pydantic import NonNegativeInt, JsonValue
from ...core.contracts import Model

class Report(Model):
    session_id: UUID
    is_final: bool
    summary: dict[str, NonNegativeInt | None]
    quality: dict[str, JsonValue]
    event_totals: list[dict[str, JsonValue]]
    prompt_stats: dict[str, NonNegativeInt]
    feedback_counts: dict[str, NonNegativeInt]
    rating_stats: dict[str, JsonValue]
