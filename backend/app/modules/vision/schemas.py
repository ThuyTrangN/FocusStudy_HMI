from uuid import UUID
from typing import Literal
from pydantic import FiniteFloat, NonNegativeInt
from ...core.contracts import UTC, Model

class Branch(Model):
    valid: bool
    calibrated: bool
    reasons: list[Literal["no_face","multiple_faces","unmatched_face","eyes_unavailable","model_error","non_finite","stale","uncalibrated","outside_verified_posture"]]
    yaw_deg: FiniteFloat | None
    pitch_deg: FiniteFloat | None

class Head(Branch):
    roll_deg: FiniteFloat | None

class VisionSignal(Model):
    session_id: UUID
    stream_id: UUID
    frame_id: NonNegativeInt
    state_version: NonNegativeInt
    captured_at_ms: NonNegativeInt
    processed_at: UTC
    face_count: NonNegativeInt
    head: Head
    gaze: Branch

class Readiness(Model):
    ready: bool
    reason: str

class ModelsStatus(Model):
    head: Readiness
    gaze: Readiness
