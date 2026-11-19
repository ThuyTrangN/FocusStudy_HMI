"""Local interactive Head Calibration demo; no server or persistent session."""
import argparse
from collections import deque
import json
from datetime import datetime, timezone
from pathlib import Path
import sys
import time
from uuid import uuid4

from backend.app.modules.calibration.head_calibration import (
    CalibrationInputError, CalibrationStateError, HeadCalibrationSession,
    HeadCalibrationState as State, RecalibrationMode as Mode,
)
from backend.app.modules.vision.head_adapter import (
    HeadAdapterInitializationError, MediaPipeHeadAdapter,
)
from backend.app.modules.vision.service import VisionFrameError, VisionService


class DemoCalibration:
    """Local key/lifecycle coordinator. All statistics remain in the core.

    setup_token is a user's assertion, never inferred from head movement.
    F is explicit confirmation of unchanged session/stream/setup/version.
    """

    def __init__(self, core=None):
        self.core = core if core is not None else HeadCalibrationSession()
        self.binding = dict(session_id=uuid4(), stream_id=uuid4(),
                            setup_token=str(uuid4()), state_version=0)
        self.started_ms = None
        self._reset_diagnostics()
        self.message = "B: begin. Sit naturally and face the screen."
        self.camera_available = True

    def _reset_diagnostics(self):
        self.finished_ms = None
        self.accepted_total = 0
        self.peak_buffered = 0
        self.last_window_count = 0
        self.last_window_span_ms = 0
        self.buffer_clear_events = 0
        self.no_signal_updates = 0
        self.last_sample_accepted = None
        self.last_rejected_head = None
        self._accepted_times = deque(maxlen=self.core.config.max_buffer_samples)
        self._last_update_ms = None
        self.finalize_attempted = False
        self.quality_readiness = None

    def collection_elapsed_ms(self, now_ms):
        if self.started_ms is None:
            return 0
        end = self.finished_ms if self.finished_ms is not None else now_ms
        return max(0, end - self.started_ms)

    def _finish(self, now_ms):
        if self.started_ms is not None and self.finished_ms is None:
            self.finished_ms = now_ms

    def update(self, signal, *, now_ms, now_utc=None):
        self._last_update_ms = now_ms
        was_collecting = self.core.state == State.COLLECTING
        if self.core.tick(now_ms=now_ms):
            self._finish(now_ms)
            self.message = "FAILED: timeout before quality readiness. Inspect counters; B retry."
        self.last_sample_accepted = None
        if signal is None:
            if was_collecting:
                self.no_signal_updates += 1
            return None
        if self.core.state == State.COLLECTING:
            before = self.core.buffered_samples
            accepted = self.core.add_sample(signal, now_ms=now_ms)
            self.last_sample_accepted = accepted
            after = self.core.buffered_samples
            if accepted:
                self.accepted_total += 1
                self._accepted_times.append(now_ms)
            # Mirror only the core's observed buffer length, never its gates.
            # This trace is diagnostic; it is not used to finalize or apply.
            if after < min(before + int(accepted), self.core.config.max_buffer_samples):
                self.buffer_clear_events += 1
            while len(self._accepted_times) > after:
                self._accepted_times.popleft()
            if after:
                self.last_window_count = after
                self.last_window_span_ms = self._accepted_times[-1] - self._accepted_times[0]
            self.peak_buffered = max(self.peak_buffered, after)
            if not accepted:
                self.last_rejected_head = dict(valid=signal.head.valid,
                    calibrated=signal.head.calibrated, reasons=list(signal.head.reasons),
                    face_count=signal.face_count,
                    angles=[signal.head.yaw_deg, signal.head.pitch_deg, signal.head.roll_deg])
            if self.core.state == State.COLLECTING:
                self.quality_readiness = self.core.check_readiness(now_ms=now_ms)
                if accepted and self.quality_readiness.ready and not self.finalize_attempted:
                    self._finalize(now_ms=now_ms, now_utc=(now_utc if now_utc is not None
                                                         else datetime.now(timezone.utc)))
            if self.core.state != State.COLLECTING:
                self._finish(now_ms)
        return self.core.apply_calibration(signal, setup_token=self.binding['setup_token'])

    def _finalize(self, *, now_ms, now_utc):
        if self.finalize_attempted:
            return
        self.finalize_attempted = True
        baseline = self.core.finalize_calibration(now_ms=now_ms, now_utc=now_utc)
        self._finish(now_ms)
        self.message = ("SUCCESS: baseline active; raw angles remain unchanged." if baseline
                        else f"FAILED: {self.core.last_reason}. B retry; F confirms same setup.")

    def diagnostics(self, signal, *, now_ms, error=None):
        return dict(state=self.core.state.value,
            collection_age_ms=self.collection_elapsed_ms(now_ms),
            timeout_ms=self.core.config.timeout_ms, accepted_total=self.accepted_total,
            buffered=self.core.buffered_samples, peak_buffered=self.peak_buffered,
            last_window_count=self.last_window_count, last_window_span_ms=self.last_window_span_ms,
            buffer_clear_events=self.buffer_clear_events, rejected=self.core.rejection_counts,
            last_reason=self.core.last_reason, no_signal_updates=self.no_signal_updates,
            quality_readiness=self.quality_readiness.reason if self.quality_readiness else None,
            finalize_attempted=self.finalize_attempted,
            last_sample_accepted=self.last_sample_accepted, last_rejected_head=self.last_rejected_head,
            frame_id=signal.frame_id if signal else None,
            captured_at_ms=signal.captured_at_ms if signal else None,
            session_matches=signal.session_id == self.binding['session_id'] if signal else None,
            stream_matches=signal.stream_id == self.binding['stream_id'] if signal else None,
            state_version=signal.state_version if signal else None, frame_error=error)

    def camera_lost(self):
        self.core.invalidate("camera_read_failed")
        self.camera_available = False
        self._finish(self._last_update_ms)
        self.message = "Camera read failed: no measurement. Baseline invalidated."

    def camera_reopened(self):
        # A read discontinuity starts a new local stream, requiring fresh B.
        self.core.invalidate("stream_changed")
        self.binding['stream_id'] = uuid4()
        self.camera_available = True
        self.message = "Camera frames returned. B: calibrate the new stream."

    def setup_changed(self):
        self.core.invalidate("setup_changed")
        self.binding['setup_token'] = str(uuid4())
        self.started_ms = None

    def handle_key(self, key, *, now_ms, now_utc):
        if key < 0:
            return False
        key = chr(key & 0xff).lower()
        if key == 'q':
            return True
        try:
            if key in ('b', 'r', 'n'):
                if not self.camera_available:
                    raise CalibrationStateError("Camera unavailable; cannot begin")
                if key == 'b' and self.core.state in (State.VALID, State.COLLECTING):
                    raise CalibrationStateError("Use R for same setup or N for setup changed")
                if key == 'n':
                    self.setup_changed()
                mode = Mode.SAME_SETUP_RECALIBRATION if key == 'r' else Mode.SETUP_CHANGED
                self.core.begin_calibration(**self.binding, now_ms=now_ms, mode=mode)
                self.started_ms = now_ms
                self._reset_diagnostics()
                self.message = "Sit naturally, face screen, hold still. Quality gates auto-finalize."
            elif key == 's':
                if self.finalize_attempted:
                    self.message = "Already finalized this run; no duplicate attempt. B/R/N for a new run."
                else:
                    if self.core.state != State.COLLECTING:
                        raise CalibrationStateError("Debug finalize requires collecting state")
                    if self.core.tick(now_ms=now_ms):
                        self._finish(now_ms)
                        self.message = "FAILED: timeout before quality readiness. B retry."
                        return False
                    self.quality_readiness = self.core.check_readiness(now_ms=now_ms)
                    if self.quality_readiness.ready:
                        self._finalize(now_ms=now_ms, now_utc=now_utc)
                    else:
                        self.message = f"Not ready: {self.quality_readiness.reason}; keep collecting."
            elif key == 'c':
                self.core.cancel()
                self._finish(now_ms)
                self.message = "CANCELLED. F only if the previous setup is unchanged."
            elif key == 'f':
                restored = self.core.restore_fallback(**self.binding)
                self.message = ("Fallback restored: you confirmed the SAME setup." if restored
                                else "No eligible fallback. B: start fresh.")
            elif key == 'x':
                self.core.reset()
                self.started_ms = None
                self._reset_diagnostics()
                self.message = "RESET: baseline and fallback removed. B: begin."
        except (CalibrationStateError, CalibrationInputError) as exc:
            self.message = f"Control rejected: {exc}"
        return False


def _angles(values):
    return " / ".join("--" if v is None else f"{v:+.1f}" for v in values)


def panel_lines(controller, signal, result, *, now_ms, error=None):
    """Strings derived only from current signal, internal result and core state."""
    core, baseline = controller.core, controller.core.baseline
    elapsed = controller.collection_elapsed_ms(now_ms)
    collecting = core.state == State.COLLECTING
    head = signal.head if signal is not None else None
    rows = [
        "HEAD CALIBRATION / LOCAL DEMO / synthetic IDs",
        "Head pose is NOT gaze or attention.",
        "RAW HEAD (yaw / pitch / roll, degrees)",
        _angles((head.yaw_deg, head.pitch_deg, head.roll_deg)) if head else "-- / -- / --",
        f"Head valid: {head.valid if head else 'unavailable'} | faces: {signal.face_count if signal else 'unknown'}",
        "Raw reasons: " + (', '.join(head.reasons) if head else 'no current signal'),
        "CALIBRATION",
        f"State: {core.state.value}",
        f"Warmup left: {max(0, core.config.warmup_ms - elapsed) if collecting else 0} ms",
        f"Eligible buffered: {core.buffered_samples} / {core.config.min_samples} minimum",
        f"Rejected attempts: {sum(core.rejection_counts.values())}",
        f"Accepted total: {controller.accepted_total} | peak buffered: {controller.peak_buffered}",
        f"Candidate window: {controller.last_window_count} samples / {controller.last_window_span_ms} ms (last nonempty)",
        "Quality readiness: " + ("baseline active" if baseline else controller.quality_readiness.reason if controller.quality_readiness else "waiting for samples"),
        "Reject breakdown: " + (', '.join(f'{k}={v}' for k, v in core.rejection_counts.items()) or '--'),
        f"Buffer clear events: {controller.buffer_clear_events} | no signal: {controller.no_signal_updates}",
        f"Collection age: {elapsed / 1000:.1f}s | required sample span: {core.config.min_span_ms / 1000:.1f}s",
        f"Timeout left: {max(0, core.config.timeout_ms - elapsed) / 1000:.1f}s" if collecting else "Timeout: inactive",
        "Last core reason: " + (core.last_reason or '--'),
        "Baseline yaw / pitch / roll:",
        _angles((baseline.yaw_deg, baseline.pitch_deg, baseline.roll_deg)) if baseline else "-- (inactive; fallback never auto-applied)",
        f"Baseline generation: {baseline.version if baseline else '--'}",
        (f"Quality PASS: {baseline.quality.inliers} inliers / {baseline.quality.span_ms} ms" if baseline
         else "Quality: pending or unavailable; S runs core checks"),
    ]
    if baseline:
        rows += ["MAD: " + _angles(baseline.quality.mad_deg),
                 "p90: " + _angles(baseline.quality.p90_abs_deg),
                 "Half drift: " + _angles(baseline.quality.half_shift_deg)]
    rows += [
        "RELATIVE HEAD (yaw / pitch / roll, degrees)",
        _angles(result.relative_deg) if result and result.relative_deg is not None else "-- / -- / --",
        f"Calibration eligible now: {result.calibrated if result else False}",
        "Relative reasons: " + (', '.join(result.reasons) or '--' if result else 'no current signal'),
        "Gaze unavailable / not integrated",
        controller.message,
    ]
    if error:
        rows.append("Frame error: " + error)
    rows += ["B begin | C cancel | X reset | Q quit",
             "R recalibrate SAME setup (baseline suspended)",
             "N setup changed: discard baseline and begin",
             "F CONFIRMS unchanged setup; restore eligible fallback",
             "AUTO finalize only after ALL core quality gates pass.",
             "S: optional readiness check (keeps collecting if not ready)."]
    return rows


def render_display(bgr, controller, signal, result, *, now_ms, error=None):
    """Original unmirrored preview plus measured/wrapped side panel."""
    import cv2
    import numpy as np

    font, scale, thickness = cv2.FONT_HERSHEY_SIMPLEX, 0.45, 1
    panel_width, padding, step = 570, 14, 20
    lines = []
    for text in panel_lines(controller, signal, result, now_ms=now_ms, error=error):
        current = ''
        for word in text.split():
            candidate = (current + ' ' + word).strip()
            if current and cv2.getTextSize(candidate, font, scale, thickness)[0][0] > panel_width - 2 * padding:
                lines.append(current)
                current = word
            else:
                current = candidate
        lines.append(current)
    h, w = bgr.shape[:2]
    ratio = min(1.0, 640 / w, 480 / h)
    preview = cv2.resize(bgr, (max(1, round(w * ratio)), max(1, round(h * ratio))))
    ph, pw = preview.shape[:2]
    canvas = np.full((max(ph, len(lines) * step + 2 * padding), pw + panel_width, 3), 24, np.uint8)
    canvas[:ph, :pw] = preview
    for i, line in enumerate(lines):
        cv2.putText(canvas, line, (pw + padding, padding + 16 + i * step),
                    font, scale, (230, 235, 235), thickness, cv2.LINE_AA)
    return canvas


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--camera', type=int, default=0)
    parser.add_argument('--model', type=Path, default=Path(__file__).resolve().parents[1] / 'models' / 'face_landmarker.task')
    parser.add_argument('--diagnostics', action='store_true', help='Print aggregate collection diagnostics to stdout once per second; no images')
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    import cv2
    import numpy as np

    controller = DemoCalibration()
    camera = None
    try:
        with MediaPipeHeadAdapter(args.model) as adapter:
            service = VisionService(adapter)
            camera = cv2.VideoCapture(args.camera)
            if not camera.isOpened():
                raise RuntimeError('Cannot open webcam; check --camera and permissions')
            frame_id, previous_shape = 0, None
            last_log_ms = None
            while True:
                ok, bgr = camera.read()
                signal, error = None, None  # never reuse the previous result
                frame_available = bool(ok and bgr is not None and bgr.size)
                if frame_available:
                    if not controller.camera_available:
                        controller.camera_reopened()
                        frame_id, previous_shape = 0, None
                    if previous_shape is not None and bgr.shape != previous_shape:
                        controller.setup_changed()
                        controller.message = 'Frame dimensions changed. Baseline invalidated; B to begin.'
                    previous_shape = bgr.shape
                    try:
                        signal = service.process_frame(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB),
                            session_id=controller.binding['session_id'], stream_id=controller.binding['stream_id'],
                            state_version=controller.binding['state_version'], frame_id=frame_id,
                            captured_at_ms=time.time_ns() // 1_000_000)
                    except VisionFrameError as exc:
                        error = str(exc)
                    frame_id += 1
                else:
                    bgr = np.zeros((480, 640, 3), np.uint8)
                    error = 'Camera read failed. Blank preview; no current measurement.'
                now_ms = time.monotonic_ns() // 1_000_000
                result = controller.update(signal, now_ms=now_ms, now_utc=datetime.now(timezone.utc))
                if not frame_available:
                    controller.camera_lost()
                if args.diagnostics and (last_log_ms is None or now_ms - last_log_ms >= 1000):
                    print(json.dumps(controller.diagnostics(signal, now_ms=now_ms, error=error)), flush=True)
                    last_log_ms = now_ms
                cv2.imshow('FocusStudy Head Calibration', render_display(
                    bgr, controller, signal, result, now_ms=now_ms, error=error))
                key = cv2.waitKey(20)
                if controller.handle_key(key, now_ms=time.monotonic_ns() // 1_000_000,
                                         now_utc=datetime.now(timezone.utc)):
                    break
        return 0
    except (HeadAdapterInitializationError, RuntimeError, ValueError, cv2.error) as exc:
        print(f'Head calibration demo error: {exc}', file=sys.stderr)
        return 1
    finally:
        try:
            if camera is not None:
                camera.release()
        finally:
            cv2.destroyAllWindows()


if __name__ == '__main__':
    raise SystemExit(main())
