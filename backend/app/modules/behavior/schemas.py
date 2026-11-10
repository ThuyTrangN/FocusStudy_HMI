from uuid import UUID
from pydantic import NonNegativeInt, JsonValue
from ...core.contracts import UTC, Model

class BehaviorEvent(Model):
    id: UUID
    type: str
    source: str
    start: UTC
    end: UTC | None
    quality: dict[str, JsonValue] | None
    calibration_version: NonNegativeInt | None
