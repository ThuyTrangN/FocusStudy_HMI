from uuid import UUID
from typing import Literal
from pydantic import PositiveInt, NonNegativeInt, JsonValue
from ...core.contracts import Command, Event, Model

BranchName = Literal["head", "gaze"]

class Begin(Command):
    branch: BranchName

class Target(Event):
    target_id: str

class CalibrationResult(Model):
    id: UUID
    branch: BranchName
    status: Literal["not_started","collecting","valid","failed","invalidated","cancelled"]
    baseline: dict[str, JsonValue] | None
    quality: dict[str, JsonValue] | None
    reasons: list[str]
    version: NonNegativeInt

class Progress(Model):
    cid: UUID
    branch: BranchName
    target: str | None
    samples: NonNegativeInt
    required: PositiveInt
    quality: dict[str, JsonValue] | None

class Run(Model):
    id: UUID
    status: Literal["collecting"]
    steps: list[str]

class Current(Model):
    head: CalibrationResult | None
    gaze: CalibrationResult | None
