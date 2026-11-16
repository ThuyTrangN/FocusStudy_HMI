"""FocusStudy Realtime Stream Coordinator.

Orchestrates frame validation, sequencing, discard of late frames,
and coordinates inference pipeline with Vision, Calibration, and Support interfaces.
"""

from datetime import datetime, timezone
from uuid import UUID

from .schemas import Frame, Signal
from ..modules.vision import service as vision_service
from ..modules.vision.schemas import Branch, Head, VisionSignal


class StreamCoordinator:
    """Coordinates processing pipeline for a single WebSocket video stream."""

    def __init__(self, session_id: UUID, stream_id: UUID):
        self.session_id = session_id
        self.stream_id = stream_id
        self.last_frame_id: int = -1
        self.last_captured_at_ms: int = -1

    async def process_frame(
        self,
        frame: Frame,
        current_state_version: int | None = None,
    ) -> Signal | None:
        """Process incoming client video frame. Discards stale or out-of-order frames."""
        # 1. Monotonic frame ID verification (drop duplicate or delayed frames)
        if frame.frame_id <= self.last_frame_id:
            return None

        # 2. Monotonic timestamp verification
        if frame.captured_at_ms < self.last_captured_at_ms:
            return None

        # Update monotonic tracking
        self.last_frame_id = frame.frame_id
        self.last_captured_at_ms = frame.captured_at_ms

        now = datetime.now(timezone.utc)
        models_status = vision_service.status()

        # Build signal reflecting current module integration state
        # In this milestone, models are not yet integrated (ready=False)
        head_branch = Head(
            valid=False,
            calibrated=False,
            reasons=["uncalibrated"] if not models_status.head.ready else [],
            yaw_deg=None,
            pitch_deg=None,
            roll_deg=None,
        )

        gaze_branch = Branch(
            valid=False,
            calibrated=False,
            reasons=["uncalibrated"] if not models_status.gaze.ready else [],
            yaw_deg=None,
            pitch_deg=None,
        )

        signal_payload = VisionSignal(
            session_id=self.session_id,
            stream_id=self.stream_id,
            frame_id=frame.frame_id,
            state_version=frame.state_version,
            captured_at_ms=frame.captured_at_ms,
            processed_at=now,
            face_count=0,
            head=head_branch,
            gaze=gaze_branch,
        )

        return Signal(type="signal", payload=signal_payload)
