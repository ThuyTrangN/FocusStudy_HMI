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
_runtime_identity = {}


def initialize(settings) -> tuple[VisionService | None, ModelsStatus]:
    """Keep head pose available when the optional gaze checkpoint fails."""
    global _service, _status, _head_adapter, _gaze_adapter, _runtime_identity
    close()
    head_path = settings.models / "face_landmarker.task"
    backend_model_path = Path("backend/models/face_landmarker.task")
    if (settings.models.resolve() == Path("models").resolve()
            and not head_path.is_file() and backend_model_path.is_file()):
        head_path = backend_model_path
    gaze_path = settings.models / "L2CSNet_gaze360.pkl"
    head = gaze = None
    head_reason = "asset_missing: " + str(head_path)
    if head_path.is_file():
        try:
            from .head_adapter import MediaPipeHeadAdapter
            head = MediaPipeHeadAdapter(head_path)
            head_reason = "ready"
        except Exception as exc:
            head_reason = "model_unavailable: " + str(exc)

    if not gaze_path.is_file():
        gaze_reason = "asset_missing: " + str(gaze_path)
    elif head is None:
        gaze_reason = "face_landmarker_unavailable"
    else:
        try:
            from .gaze_adapter import L2CSGazeAdapter
            gaze = L2CSGazeAdapter.from_l2cs(gaze_path, device="cpu")
            gaze_reason = "ready"
        except Exception as exc:
            gaze_reason = "model_unavailable: " + str(exc)

    if head is not None:
        from .gaze_adapter import L2CSVisionAdapter
        _head_adapter, _gaze_adapter = head, gaze
        _service = VisionService(L2CSVisionAdapter(head, gaze))
    _status = ModelsStatus(
        head=Readiness(ready=head is not None, reason=head_reason),
        gaze=Readiness(ready=gaze is not None, reason=gaze_reason),
    )
    import hashlib
    from importlib.metadata import version,PackageNotFoundError
    def package(name):
        try:return version(name)
        except PackageNotFoundError:return None
    def digest(path,ready):
        if not ready:return None
        value=hashlib.sha256()
        with path.open('rb') as file:
            for block in iter(lambda:file.read(1024*1024),b''):value.update(block)
        return value.hexdigest()
    _runtime_identity={'head':{'adapter':'mediapipe-face-landmarker','package_version':package('mediapipe'),'sha256':digest(head_path,head is not None)},
        'gaze':{'adapter':'l2cs','package_version':package('l2cs'),'torch_version':package('torch'),'sha256':digest(gaze_path,gaze is not None)}}
    return _service, _status


def close() -> None:
    global _service, _head_adapter, _gaze_adapter, _status
    try:
        if _head_adapter is not None:
            _head_adapter.close()
    finally:
        _service = _head_adapter = _gaze_adapter = None
        _status = ModelsStatus(
            head=Readiness(ready=False, reason="not_initialized"),
            gaze=Readiness(ready=False, reason="not_initialized"),
        )


def service_instance() -> VisionService | None:
    return _service


def status() -> ModelsStatus:
    return _status


def runtime_identity():
    import copy
    return copy.deepcopy(_runtime_identity)
