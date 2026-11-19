"""Internal Head input boundary; no classifier, inference or lifecycle effects.

Caller owns authorization, serialization, clock origin, context_epoch and stale
result rejection. These builders do not synchronize threads or Realtime work.
Raw wire measurements keep their original meaning and are defensively copied.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta
import math
from typing import Literal
from uuid import UUID

from ..vision.schemas import Head, VisionSignal
from .head_calibration import HeadCalibrationSession


def _nonnegative(value: int, name: str) -> None:
    if type(value) is not int or value < 0:
        raise ValueError(f"{name} must be a nonnegative integer (not bool)")


def _metadata(session_id, stream_id, state_version, setup_token, context_epoch,
              observed_monotonic_ms, frame_id, captured_at_ms) -> None:
    if not isinstance(session_id, UUID) or not isinstance(stream_id, UUID):
        raise ValueError("Session and stream must be UUID objects")
    if not isinstance(setup_token, str) or not setup_token.strip():
        raise ValueError("setup_token must be nonempty")
    for name, value in (("state_version", state_version), ("context_epoch", context_epoch),
                        ("observed_monotonic_ms", observed_monotonic_ms)):
        _nonnegative(value, name)
    if frame_id is not None:
        _nonnegative(frame_id, "frame_id")
    if captured_at_ms is not None:
        _nonnegative(captured_at_ms, "captured_at_ms")
    if frame_id is None and captured_at_ms is not None:
        raise ValueError("Capture timestamp requires a known frame identity")


@dataclass(frozen=True)
class HeadBehaviorInput:
    """Internal snapshot. Frozen wrapper; raw is a consumer-owned Head copy."""
    session_id: UUID
    stream_id: UUID
    state_version: int
    context_epoch: int
    setup_token: str
    frame_id: int | None
    captured_at_ms: int | None
    processed_at: datetime | None
    observed_monotonic_ms: int
    availability: Literal["measurement", "no_signal", "discontinuity"]
    face_count: int | None
    raw: Head | None
    relative_deg: tuple[float, float, float] | None
    calibration_valid: bool
    baseline_id: UUID | None
    calibration_generation: int | None
    reasons: tuple[str, ...]


def make_head_input(raw_signal: VisionSignal, *, calibration: HeadCalibrationSession,
                    setup_token: str, context_epoch: int,
                    observed_monotonic_ms: int) -> HeadBehaviorInput:
    """Map one raw frame through existing apply exactly once, without learning.

    No begin/tick/finalize/invalidate/reset, ordering history or version rebind.
    Caller must serialize this apply + active-baseline snapshot with lifecycle
    updates. Epoch is propagated, not checked against an invented authority.
    """
    if not isinstance(raw_signal, VisionSignal):
        raise ValueError("Expected VisionSignal; use make_head_gap for missing signals")
    if not isinstance(calibration, HeadCalibrationSession):
        raise ValueError("Expected HeadCalibrationSession")
    _metadata(raw_signal.session_id, raw_signal.stream_id, raw_signal.state_version,
              setup_token, context_epoch, observed_monotonic_ms,
              raw_signal.frame_id, raw_signal.captured_at_ms)
    _nonnegative(raw_signal.frame_id, "frame_id")
    _nonnegative(raw_signal.captured_at_ms, "captured_at_ms")
    if type(raw_signal.face_count) is not int or raw_signal.face_count < 0:
        raise ValueError("Unknown face count requires make_head_gap, never zero substitution")
    stamp = raw_signal.processed_at
    if (not isinstance(stamp, datetime) or stamp.tzinfo is None
            or stamp.utcoffset() != timedelta(0)):
        raise ValueError("processed_at must be aware UTC")
    if not isinstance(raw_signal.head, Head):
        raise ValueError("Expected raw Head")
    values = (raw_signal.head.yaw_deg, raw_signal.head.pitch_deg, raw_signal.head.roll_deg)
    if any(v is not None and (type(v) not in (int, float) or not math.isfinite(v)) for v in values):
        raise ValueError("Raw Head angles must be finite numbers or None, without coercion")
    # Validate even mutated/model_construct Head values, without altering input.
    raw = Head.model_validate(raw_signal.head.model_dump())
    if type(raw_signal.head.valid) is not bool or type(raw_signal.head.calibrated) is not bool:
        raise ValueError("Head flags must be bool")
    if raw_signal.face_count != 1 and raw.valid:
        raise ValueError("A valid Head requires a single detected face")
    adjusted = calibration.apply_calibration(raw_signal, setup_token=setup_token)
    if type(adjusted.calibrated) is not bool:
        raise ValueError("Internal calibrated flag must be bool")
    baseline = calibration.baseline  # public active snapshot only; never fallback
    if adjusted.raw.model_dump() != raw.model_dump():
        raise ValueError("Calibration result does not preserve this invocation's raw Head")
    compatible = baseline is not None and (
        baseline.session_id, baseline.stream_id, baseline.setup_token, baseline.state_version
    ) == (raw_signal.session_id, raw_signal.stream_id, setup_token, raw_signal.state_version)
    if adjusted.calibrated:
        relative = adjusted.relative_deg
        if (not compatible or not raw.valid or raw.calibrated or raw_signal.face_count != 1
                or any(v is None for v in (raw.yaw_deg, raw.pitch_deg, raw.roll_deg))
                or not isinstance(relative, tuple) or len(relative) != 3
                or any(type(v) not in (int, float) or not math.isfinite(v) for v in relative)
                or adjusted.baseline_id != baseline.id
                or adjusted.calibration_version != baseline.version):
            raise ValueError("Inconsistent calibrated output or active-baseline provenance")
        reasons = tuple(adjusted.reasons)
    else:
        if adjusted.relative_deg is not None:
            raise ValueError("Unavailable calibration must not contain relative angles")
        relative = None
        reasons = tuple(dict.fromkeys((*raw.reasons, *adjusted.reasons)))
    return HeadBehaviorInput(
        session_id=raw_signal.session_id, stream_id=raw_signal.stream_id,
        state_version=raw_signal.state_version, context_epoch=context_epoch,
        setup_token=setup_token, frame_id=raw_signal.frame_id,
        captured_at_ms=raw_signal.captured_at_ms, processed_at=stamp,
        observed_monotonic_ms=observed_monotonic_ms, availability="measurement",
        face_count=raw_signal.face_count, raw=raw.model_copy(deep=True),
        relative_deg=relative, calibration_valid=adjusted.calibrated,
        baseline_id=baseline.id if compatible else None,
        calibration_generation=baseline.version if compatible else None, reasons=reasons)


def make_head_gap(*, session_id: UUID, stream_id: UUID, state_version: int,
                  setup_token: str, context_epoch: int, observed_monotonic_ms: int,
                  reason: str, frame_id: int | None = None,
                  captured_at_ms: int | None = None,
                  discontinuity: bool = False) -> HeadBehaviorInput:
    """Explicit absence/event snapshot; no Head, VisionSignal or baseline created."""
    _metadata(session_id, stream_id, state_version, setup_token, context_epoch,
              observed_monotonic_ms, frame_id, captured_at_ms)
    if not isinstance(reason, str) or not reason.strip():
        raise ValueError("Gap reason must be nonempty")
    if type(discontinuity) is not bool:
        raise ValueError("discontinuity must be bool")
    return HeadBehaviorInput(
        session_id=session_id, stream_id=stream_id, state_version=state_version,
        context_epoch=context_epoch, setup_token=setup_token, frame_id=frame_id,
        captured_at_ms=captured_at_ms, processed_at=None,
        observed_monotonic_ms=observed_monotonic_ms,
        availability="discontinuity" if discontinuity else "no_signal",
        face_count=None, raw=None, relative_deg=None, calibration_valid=False,
        baseline_id=None, calibration_generation=None, reasons=(reason,))
