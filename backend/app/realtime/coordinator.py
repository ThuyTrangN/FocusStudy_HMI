"""Realtime frame validation, shared-frame inference and support prompting."""
from __future__ import annotations

import base64
import binascii
import time
from threading import Lock
from datetime import datetime, timezone
from uuid import UUID, uuid4

from sqlalchemy.orm import Session

from .schemas import Frame, Signal
from ..modules.vision import service as vision_service
from ..modules.vision.schemas import Branch, Head, VisionSignal


_model_gate = Lock()


class StreamCoordinator:
    """Coordinates one stream; images are decoded in memory and never persisted."""
    MAX_IMAGE_BYTES = 5_000_000

    def __init__(self, session_id: UUID, stream_id: UUID, engine=None):
        self.session_id, self.stream_id, self.engine = session_id, stream_id, engine
        self.last_frame_id = -1
        self.last_captured_at_ms = -1
        self._last_state_version = -1
        self._condition: str | None = None
        self._activity_mode = "reading"
        self._candidate: str | None = None
        self._candidate_since_ms: int | None = None
        self._episode_prompted: str | None = None
        self._no_face_since_ms: int | None = None
        self._outgoing: list[dict] = []
        self._stream_active = True
        self._generation = 0
        self.valid_context = lambda frame: True

    def _reset_runtime_state(self, end_ms: int) -> None:
        self._candidate = self._candidate_since_ms = self._no_face_since_ms = None
        self._episode_prompted = None
        self._close_observation(end_ms)
        detector = getattr(self, "_gaze_detector", None)
        if detector:
            detector.reset()

    def set_stream_active(self, active: bool) -> None:
        if self._stream_active != active:
            self._stream_active = active
            self._generation += 1
            self._outgoing.clear()
            self._reset_runtime_state(int(time.time() * 1000))
            from ..modules.calibration import service as calibration_service
            calibration_service.invalidate_stream(self.session_id)

    async def process_frame(self, frame: Frame, current_state_version: int | None = None) -> Signal | None:
        if not self._stream_active:
            return None
        if current_state_version is not None and frame.state_version != current_state_version:
            self._reset_runtime_state(frame.captured_at_ms)
            return None
        if frame.state_version < self._last_state_version:
            return None
        if self._last_state_version >= 0 and frame.state_version > self._last_state_version:
            self._reset_runtime_state(frame.captured_at_ms)
        self._last_state_version = frame.state_version
        if frame.frame_id <= self.last_frame_id or frame.captured_at_ms < self.last_captured_at_ms:
            return None
        if self.last_captured_at_ms >= 0 and frame.captured_at_ms - self.last_captured_at_ms > 2_000:
            self._reset_runtime_state(self.last_captured_at_ms)
        self.last_frame_id, self.last_captured_at_ms = frame.frame_id, frame.captured_at_ms
        generation = self._generation
        if not self.valid_context(frame):
            return None
        signal = await self._infer(frame)
        # No await between this guard and the synchronous side effects. The
        # receiver can invalidate the generation while inference runs in a thread.
        if (generation != self._generation or not self._stream_active
                or frame.state_version < self._last_state_version
                or not self.valid_context(frame)):
            return None
        if not 0 <= int(time.time() * 1000) - frame.captured_at_ms <= 2000:
            signal = self._invalid(frame, ["stale"])
        from ..modules.calibration import service as calibration_service
        from ..modules.behavior import runtime_state
        calibration_service.record_frame(self.session_id, signal)
        signal = calibration_service.apply_calibration(self.session_id, signal)
        runtime_state.record_signal(self.session_id, signal)
        self._update_support(signal)
        return Signal(type="signal", payload=signal)

    def drain_messages(self) -> list[dict]:
        messages, self._outgoing = self._outgoing, []
        return messages

    async def _infer(self, frame: Frame) -> VisionSignal:
        import asyncio
        try:
            if abs(int(time.time() * 1000) - frame.captured_at_ms) > 2_000:
                return self._invalid(frame, ["stale"])
            rgb = await asyncio.to_thread(self._decode_rgb, frame.image_base64)
            service = vision_service.service_instance()
            if service is None:
                return self._invalid(frame, ["model_error"])
            signal = await asyncio.to_thread(
                self._run_model, service, frame, rgb,
                session_id=self.session_id, stream_id=self.stream_id,
                frame_id=frame.frame_id, state_version=frame.state_version,
                captured_at_ms=frame.captured_at_ms,
            )
            return signal
        except (ValueError, binascii.Error, OSError):
            return self._invalid(frame, ["model_error"])
        except Exception:
            # A camera stream must survive an occasional bad image/model frame.
            return self._invalid(frame, ["model_error"])

    def _run_model(self, service, frame, rgb, **context):
        # Cancellation cannot interrupt a native model call. A non-blocking gate
        # prevents reconnects from queuing more native work behind that call.
        if not _model_gate.acquire(blocking=False):
            return self._invalid(frame, ["stale"])
        try:
            return service.process_frame(rgb, **context)
        finally:
            _model_gate.release()

    @classmethod
    def _decode_rgb(cls, encoded: str):
        import cv2
        import numpy as np
        raw = base64.b64decode(encoded, validate=True)
        if not raw or len(raw) > cls.MAX_IMAGE_BYTES:
            raise ValueError("Image payload is empty or too large")
        image = cv2.imdecode(np.frombuffer(raw, dtype=np.uint8), cv2.IMREAD_COLOR)
        if image is None or image.size == 0:
            raise ValueError("Invalid image payload")
        return cv2.cvtColor(image, cv2.COLOR_BGR2RGB)

    def _invalid(self, frame: Frame, reasons: list[str]) -> VisionSignal:
        now = datetime.now(timezone.utc)
        return VisionSignal(
            session_id=self.session_id, stream_id=self.stream_id,
            frame_id=frame.frame_id, state_version=frame.state_version,
            captured_at_ms=frame.captured_at_ms, processed_at=now, face_count=0,
            head=Head(valid=False, calibrated=False, reasons=reasons,
                      yaw_deg=None, pitch_deg=None, roll_deg=None),
            gaze=Branch(valid=False, calibrated=False, reasons=reasons,
                        yaw_deg=None, pitch_deg=None),
        )

    def _update_support(self, signal: VisionSignal) -> None:
        if self.engine is None:
            return
        # Prompt only after continuous, fresh observations. Invalid/model-error
        # frames reset continuity and can never be interpreted as distraction.
        from ..modules.calibration import service as calibration_service
        from ..modules.behavior.fusion import fuse
        now_ms = signal.captured_at_ms
        reason = None
        if signal.face_count == 0 and "no_face" in signal.head.reasons:
            reason = "no_face"
        else:
            head_reason = None
            head_departed = None
            if signal.head.valid and signal.head.calibrated and signal.head.yaw_deg is not None and signal.head.pitch_deg is not None:
                head_baseline = calibration_service.head_baseline(self.session_id)
                if head_baseline:
                    yaw_delta = abs(float(signal.head.yaw_deg) - head_baseline[0])
                    pitch_delta = float(signal.head.pitch_deg) - head_baseline[1]
                    head_reason = "head_turned" if yaw_delta >= 25 else (
                        "looking_down" if pitch_delta >= 20 else None)
                head_departed = (head_reason is not None) if head_baseline else None
            # Gaze is only meaningful after the center calibration. Fusion keeps
            # a valid eye/head disagreement from becoming a false prompt.
            gaze_departed = None
            if signal.gaze.valid and signal.gaze.calibrated:
                from ..modules.behavior.gaze_detector import GazeBaseline, GazeDetector
                from ..modules.behavior.fusion import fuse
                baseline_values = calibration_service.gaze_baseline(self.session_id)
                if baseline_values:
                    baseline = GazeBaseline(*baseline_values)
                    detector = getattr(self, "_gaze_detector", None)
                    if detector is None:
                        detector = self._gaze_detector = GazeDetector(
                            yaw_threshold_deg=20, pitch_threshold_deg=20,
                            max_age_ms=2_000, consecutive_frames=1)
                    observation = detector.update(signal.gaze, baseline,
                                                  now_ms=int(time.time() * 1000),
                                                  captured_at_ms=signal.captured_at_ms)
                    gaze_departed = observation.departed
            else:
                from ..modules.behavior.fusion import fuse
            # A neutral calibrated head posture is the prerequisite for the
            # eye-region rule, not a competing signal. When head is neutral,
            # fuse gaze against unknown; otherwise fuse two actual departures.
            fused = fuse(None if head_departed is False else head_departed,
                         gaze_departed)
            if fused.status != "conflict" and fused.departed is True:
                reason = head_reason or "gaze_away"
        if reason is None:
            self._no_face_since_ms = None
            self._candidate, self._candidate_since_ms = None, None
            self._episode_prompted = None
            self._close_observation(now_ms)
            return
        if reason != self._candidate:
            self._close_observation(now_ms)
            self._candidate, self._candidate_since_ms = reason, now_ms
            self._episode_prompted = None
        required_ms = {"no_face": 10_000, "head_turned": 8_000,
                       "looking_down": 15_000 if self._activity_mode != "exercise" else 25_000,
                       "gaze_away": 8_000}[reason]
        if now_ms - (self._candidate_since_ms or now_ms) < required_ms:
            return
        self._record_observation(reason, self._candidate_since_ms or now_ms, now_ms, signal)
        if self._episode_prompted != reason and self._persist_prompt(reason):
            self._episode_prompted = reason

    def _record_observation(self, reason: str, start_ms: int, end_ms: int,
                            signal: VisionSignal) -> None:
        from ..modules.behavior.models import ObservationEventRow
        event_types = {
            "no_face": ("no_face", "camera"),
            "head_turned": ("head_turned", "head"),
            "looking_down": ("looking_down", "head"),
            "gaze_away": ("gaze_away", "gaze"),
        }
        event_type, source = event_types[reason]
        now = datetime.fromtimestamp(end_ms / 1000, tz=timezone.utc)
        start = datetime.fromtimestamp(start_ms / 1000, tz=timezone.utc)
        version = None
        if reason == "gaze_away":
            from ..modules.calibration import service as calibration_service
            baseline = calibration_service.gaze_baseline(self.session_id)
            version = baseline[2] if baseline else None
        quality = {"face_count": signal.face_count,
                   "head_valid": signal.head.valid, "gaze_valid": signal.gaze.valid}
        with Session(self.engine) as db:
            if getattr(self, "_event_id", None) and getattr(self, "_event_reason", None) == reason:
                row = db.get(ObservationEventRow, self._event_id)
                if row:
                    row.quality_json = quality
                    db.commit()
                    return
            row = ObservationEventRow(
                id=str(uuid4()), session_id=str(self.session_id), event_type=event_type,
                source=source, started_at=start, ended_at=None, quality_json=quality,
                calibration_version=version)
            db.add(row)
            db.commit()
            self._event_id, self._event_reason = row.id, reason

    def _close_observation(self, end_ms: int) -> None:
        event_id = getattr(self, "_event_id", None)
        if not event_id or self.engine is None:
            return
        from ..modules.behavior.models import ObservationEventRow
        with Session(self.engine) as db:
            row = db.get(ObservationEventRow, event_id)
            if row:
                row.ended_at = datetime.fromtimestamp(
                    max(end_ms, int(row.started_at.timestamp() * 1000)) / 1000,
                    tz=timezone.utc)
                db.commit()
        self._event_id = self._event_reason = None

    def _persist_prompt(self, reason: str) -> bool:
        from ..modules.sessions.models import StudySessionModel
        from ..modules.support.service import SupportService
        message_keys = {
            "no_face": "camera_no_face", "head_turned": "head_turned",
            "looking_down": "looking_down", "gaze_away": "gaze_away",
        }
        try:
            with Session(self.engine) as db:
                session = db.get(StudySessionModel, str(self.session_id))
                if session is None or session.status != "running":
                    return
                self._condition, self._activity_mode = session.condition, session.activity_mode
                service = SupportService(db)
                prompt = service.create_prompt(
                    self.session_id, reason=reason, message_key=message_keys[reason],
                    choices=["return_to_study", "taking_notes", "studying_elsewhere", "snooze", "take_break"],
                    kind="camera_status" if reason == "no_face" else "nudge",
                    observation_ids=[self._event_id] if getattr(self,"_event_id",None) else [],
                )
                if prompt is None:
                    db.commit()
                    return False
                db.commit()
                self._outgoing.append({
                    "type": "prompt", "payload": {
                        "id": prompt.id, "status": prompt.status, "reason": prompt.reason,
                        "kind": prompt.kind, "message_key": prompt.message_key,
                        "choices": prompt.choices_json, "eligible_at": prompt.eligible_at,
                        "sent_at": prompt.sent_at, "shown_at": prompt.shown_at,
                        "expires_at": prompt.expires_at,
                    },
                })
                return True
        except Exception:
            # For example, a local database that has not yet run the support
            # migration. Keep inference online; expose the migration error in logs.
            import logging
            logging.getLogger(__name__).exception("Could not persist support prompt")
