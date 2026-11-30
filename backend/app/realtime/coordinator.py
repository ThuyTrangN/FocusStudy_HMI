"""Validate and process ordered realtime camera frames through VisionService."""
from __future__ import annotations

import asyncio
import base64
import binascii
from uuid import UUID

from .schemas import Frame, Signal
from ..modules.vision import service as vision_service


class StreamCoordinator:
    """Coordinates sequencing and inference for one WebSocket video stream."""
    def __init__(self, session_id: UUID, stream_id: UUID):
        self.session_id, self.stream_id = session_id, stream_id
        self.last_frame_id = -1
        self.last_captured_at_ms = -1

    async def process_frame(self, frame: Frame,
                            current_state_version: int | None = None) -> Signal | None:
        if frame.frame_id <= self.last_frame_id or frame.captured_at_ms < self.last_captured_at_ms:
            return None
        if current_state_version is not None and frame.state_version != current_state_version:
            return None
        self.last_frame_id, self.last_captured_at_ms = frame.frame_id, frame.captured_at_ms

        runner = vision_service.service_instance()
        if runner is None:
            return None
        try:
            import cv2
            import numpy as np
            encoded = base64.b64decode(frame.image_base64, validate=True)
            if not encoded or len(encoded) > 5_000_000:
                return None
            bgr = cv2.imdecode(np.frombuffer(encoded, dtype=np.uint8), cv2.IMREAD_COLOR)
            if bgr is None:
                return None
            rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        except (ImportError, ValueError, binascii.Error):
            return None

        payload = await asyncio.to_thread(
            runner.process_frame, rgb,
            session_id=self.session_id, stream_id=self.stream_id,
            frame_id=frame.frame_id, state_version=frame.state_version,
            captured_at_ms=frame.captured_at_ms,
        )
        return Signal(type="signal", payload=payload)
