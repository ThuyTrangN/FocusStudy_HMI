from typing import Literal
from uuid import UUID
from pydantic import NonNegativeInt
from ..core.contracts import Event, Model, UTC
from ..core.errors import Error
from ..modules.vision.schemas import VisionSignal
from ..modules.calibration.schemas import Progress
from ..modules.sessions.schemas import SessionSnapshot
from ..modules.behavior.schemas import BehaviorEvent
from ..modules.support.schemas import Prompt

class Frame(Model):
    type: Literal["frame"]
    frame_id: NonNegativeInt
    captured_at_ms: NonNegativeInt
    state_version: NonNegativeInt
    image_base64: str
    cid: UUID | None = None
    target_id: str | None = None

class Heartbeat(Model):
    type: Literal["heartbeat"]
    sequence: NonNegativeInt

class Visibility(Event):
    type: Literal["visibility_change"]
    hidden: bool

class Camera(Event):
    type: Literal["camera_status"]
    status: Literal["off","requesting","on","denied","error"]
    reason: str | None

class Hello(Model):
    type: Literal["hello"]
    protocol_version: str
    stream_id: UUID
    limits: dict[str, int]
    server_time: UTC

class StreamError(Model):
    type: Literal["error"]
    error: Error

class Signal(Model):
    type: Literal["signal"]
    payload: VisionSignal

class CalibrationProgress(Model):
    type: Literal["calibration_progress"]
    payload: Progress

class EventMessage(Model):
    type: Literal["event"]
    payload: BehaviorEvent

class PromptMessage(Model):
    type: Literal["prompt"]
    payload: Prompt

class Snapshot(Model):
    type: Literal["session_snapshot"]
    payload: SessionSnapshot

ClientMessage = Frame | Heartbeat | Visibility | Camera
ServerMessage = Hello | StreamError | Signal | CalibrationProgress | EventMessage | PromptMessage | Snapshot
