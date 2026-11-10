from datetime import timezone
from typing import Annotated, Generic, TypeVar
from uuid import UUID

from pydantic import AfterValidator, AwareDatetime, BaseModel, ConfigDict, NonNegativeInt

UTC = Annotated[AwareDatetime, AfterValidator(lambda value: value.astimezone(timezone.utc))]
T = TypeVar("T")

class Model(BaseModel):
    model_config = ConfigDict(extra="forbid")

class Page(Model, Generic[T]):
    items: list[T]
    next_cursor: str | None

class Event(Model):
    event_id: UUID

class Command(Event):
    expected_state_version: NonNegativeInt
    client_at: UTC
    reason: str | None = None
