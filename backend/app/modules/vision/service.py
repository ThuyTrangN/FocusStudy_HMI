from datetime import datetime, timezone
from uuid import UUID
from .schemas import Branch, Head, ModelsStatus, Readiness, VisionSignal

def status() -> ModelsStatus:
    return ModelsStatus(head=Readiness(ready=False, reason="not_integrated"),
                        gaze=Readiness(ready=False, reason="not_integrated"))


class VisionFrameError(RuntimeError):
    """Detector could not establish face count; no signal exists for this frame."""


class VisionService:
    """Synchronous head-only pipeline borrowing an initialized adapter.

    No adapter creation/close, calibration, matching, or server integration.
    UUID objects and nonnegative Python ints are required to avoid coercing
    metadata. Input is original unmirrored RGB uint8 HxWx3.
    """
    gaze_readiness_reason = "not_integrated"

    def __init__(self, head_adapter):
        self._head_adapter = head_adapter

    def process_frame(self, rgb_frame, *, session_id, stream_id, frame_id,
                      state_version, captured_at_ms) -> VisionSignal:
        import numpy as np

        if (not isinstance(rgb_frame, np.ndarray) or rgb_frame.dtype != np.uint8
                or rgb_frame.ndim != 3 or rgb_frame.shape[2] != 3
                or min(rgb_frame.shape[:2]) == 0):
            raise ValueError("Expected nonempty RGB uint8 frame")
        if not isinstance(session_id, UUID) or not isinstance(stream_id, UUID):
            raise ValueError("session_id and stream_id must be UUID objects")
        if any(type(v) is not int or v < 0 for v in (frame_id, state_version, captured_at_ms)):
            raise ValueError("Frame metadata must be nonnegative integers")
        observation = self._head_adapter.observe(rgb_frame)
        count = observation.face_count
        if count is None:
            raise VisionFrameError("Detector face count unknown")
        if type(count) is not int or count < 0:
            raise VisionFrameError("Invalid detector face count")
        reason = "no_face" if count == 0 else "multiple_faces" if count > 1 else "model_error"
        head = observation.head.model_copy(deep=True)
        if count != 1:
            head = Head(valid=False, calibrated=False, reasons=[reason],
                        yaw_deg=None, pitch_deg=None, roll_deg=None)
        else:
            head.calibrated = False
            if head.valid and any(v is None for v in (head.yaw_deg, head.pitch_deg, head.roll_deg)):
                raise VisionFrameError("Valid Head is missing angles")
            if not head.valid:
                head.yaw_deg = head.pitch_deg = head.roll_deg = None
        return VisionSignal(session_id=session_id, stream_id=stream_id,
                            frame_id=frame_id, state_version=state_version,
                            captured_at_ms=captured_at_ms, processed_at=datetime.now(timezone.utc),
                            face_count=count, head=head,
                            gaze=Branch(valid=False, calibrated=False, reasons=[reason],
                                        yaw_deg=None, pitch_deg=None))
