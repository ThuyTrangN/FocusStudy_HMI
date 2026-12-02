"""Shared-frame vision service for head pose and L2CS gaze."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID

from .schemas import Branch, Head, ModelsStatus, Readiness, VisionSignal


class VisionFrameError(RuntimeError):
    """The frame or its identity metadata is invalid for inference."""


@dataclass(frozen=True)
class VisionFrameResult:
    signal: VisionSignal
    face_context: object | None


class VisionService:
    """Run FaceLandmarker once and L2CS on that observation's face crop."""
    def __init__(self, combined_adapter):
        self._combined = combined_adapter

    def process_frame(self, rgb_frame, *, session_id: UUID, stream_id: UUID,
                      frame_id: int, state_version: int, captured_at_ms: int) -> VisionSignal:
        return self.process_frame_with_context(
            rgb_frame, session_id=session_id, stream_id=stream_id, frame_id=frame_id,
            state_version=state_version, captured_at_ms=captured_at_ms,
        ).signal

    def process_frame_with_context(self, rgb_frame, *, session_id: UUID, stream_id: UUID,
                                   frame_id: int, state_version: int,
                                   captured_at_ms: int) -> VisionFrameResult:
        try:
            import numpy as np
        except ImportError as exc:
            raise RuntimeError("Install backend/requirements-vision.txt") from exc
        if (not isinstance(rgb_frame, np.ndarray) or rgb_frame.dtype != np.uint8
                or rgb_frame.ndim != 3 or rgb_frame.shape[2] != 3
                or min(rgb_frame.shape[:2]) <= 0):
            raise ValueError("Expected non-empty RGB uint8 frame (H,W,3)")
        if not isinstance(session_id, UUID) or not isinstance(stream_id, UUID):
            raise ValueError("session_id and stream_id must be UUID objects")
        if any(type(x) is not int or x < 0 for x in (frame_id, state_version, captured_at_ms)):
            raise ValueError("frame_id/state_version/captured_at_ms must be nonnegative integers")

        combined = self._combined.process_frame(np.ascontiguousarray(rgb_frame))
        if combined.face_count is None:
            raise VisionFrameError("FaceLandmarker could not establish face count")
        reason = "no_face" if combined.face_count == 0 else (
            "multiple_faces" if combined.face_count > 1 else None)
        head, gaze = combined.head, combined.gaze
        if reason:
            head = Head(valid=False, calibrated=False, reasons=[reason],
                        yaw_deg=None, pitch_deg=None, roll_deg=None)
            gaze = Branch(valid=False, calibrated=False, reasons=[reason],
                          yaw_deg=None, pitch_deg=None)
        signal = VisionSignal(
            session_id=session_id, stream_id=stream_id, frame_id=frame_id,
            state_version=state_version, captured_at_ms=captured_at_ms,
            processed_at=datetime.now(timezone.utc), face_count=combined.face_count,
            head=head, gaze=gaze,
        )
        return VisionFrameResult(signal=signal, face_context=combined.face_context)


_status = ModelsStatus(
    head=Readiness(ready=False, reason="not_initialized"),
    gaze=Readiness(ready=False, reason="not_initialized"),
)
_service: VisionService | None = None
_head_adapter = None
_gaze_adapter = None


def initialize(settings) -> tuple[VisionService | None, ModelsStatus]:
    """Load the paired model pipeline only when both local assets are present."""
    global _service, _status, _head_adapter, _gaze_adapter
    _service = _head_adapter = _gaze_adapter = None
    head_path = settings.models / "face_landmarker.task"
    backend_model_path = Path("backend/models/face_landmarker.task")
    if not head_path.is_file() and backend_model_path.is_file():
        head_path = backend_model_path
    gaze_path = settings.models / "L2CSNet_gaze360.pkl"
    if not head_path.is_file() or not gaze_path.is_file():
        head_reason = "asset_missing: " + str(head_path) if not head_path.is_file() else "paired_pipeline_unavailable"
        gaze_reason = "asset_missing: " + str(gaze_path) if not gaze_path.is_file() else "paired_pipeline_unavailable"
        _status = ModelsStatus(
            head=Readiness(ready=False, reason=head_reason),
            gaze=Readiness(ready=False, reason=gaze_reason),
        )
        return None, _status

    head = gaze = None
    try:
        from .head_adapter import MediaPipeHeadAdapter
        from .gaze_adapter import L2CSGazeAdapter, L2CSVisionAdapter
        head = MediaPipeHeadAdapter(head_path)
        gaze = L2CSGazeAdapter.from_l2cs(gaze_path, device="cpu")
        _head_adapter, _gaze_adapter = head, gaze
        _service = VisionService(L2CSVisionAdapter(head, gaze))
        head_reason = gaze_reason = "ready"
    except Exception as exc:
        if head is not None:
            try:
                head.close()
            except Exception:
                pass
        _head_adapter = _gaze_adapter = _service = None
        head_reason = gaze_reason = "model_unavailable: " + str(exc)
    _status = ModelsStatus(
        head=Readiness(ready=_service is not None, reason=head_reason),
        gaze=Readiness(ready=_service is not None, reason=gaze_reason),
    )
    return _service, _status


def close() -> None:
    global _service, _head_adapter, _gaze_adapter
    if _head_adapter is not None:
        try:
            _head_adapter.close()
        finally:
            _service = _head_adapter = _gaze_adapter = None
        return
    _service = _head_adapter = _gaze_adapter = None


def service_instance() -> VisionService | None:
    return _service


def status() -> ModelsStatus:
    return _status
