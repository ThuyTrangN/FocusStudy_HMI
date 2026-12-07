from uuid import UUID
from typing import Literal
from pydantic import PositiveInt, NonNegativeInt, JsonValue
from ...core.contracts import Command, Event, Model

BranchName = Literal["head", "gaze"]
Profile = Literal["center", "screen"]


# Positions are fractions of the same viewport used to show every target.
SCREEN_TARGETS = {
    "center": (0.50, 0.50),
    "left": (0.05, 0.50),
    "right": (0.95, 0.50),
    "up": (0.50, 0.05),
    "down": (0.50, 0.95),
    "verify": (0.725, 0.275),
}

class Begin(Command):
    branch: BranchName
    profile: Profile = "center"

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
    positions: dict[str, tuple[float, float]]

class Current(Model):
    head: CalibrationResult | None
    gaze: CalibrationResult | None
