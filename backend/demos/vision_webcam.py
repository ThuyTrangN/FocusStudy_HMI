"""Local head-only VisionSignal demo; no server, uploads or persistence."""
import argparse
from pathlib import Path
import sys
import time
from uuid import uuid4
from .head_webcam import render_display
from backend.app.modules.vision.head_adapter import MediaPipeHeadAdapter, HeadAdapterInitializationError
from backend.app.modules.vision.service import VisionService, VisionFrameError
from backend.app.modules.vision.schemas import Head


def render_signal(bgr, signal, error=None):
    import cv2
    import numpy as np
    head = signal.head if signal is not None else Head(
        valid=False, calibrated=False, reasons=["model_error"],
        yaw_deg=None, pitch_deg=None, roll_deg=None)
    preview = render_display(bgr, head)
    rows = ["LOCAL DEMO / synthetic IDs / state_version=0",
            "Gaze unavailable: not_integrated (head-only)",
            f"face_count={signal.face_count if signal else 'unknown'} | Head valid={head.valid}",
            f"Head calibrated={head.calibrated}",
            f"frame_id={signal.frame_id}" if signal else "No VisionSignal for this frame",
            "Error: " + error if error else "Reasons: " + ", ".join(head.reasons)]
    footer = np.full((len(rows) * 30 + 20, preview.shape[1], 3), 24, np.uint8)
    for i, text in enumerate(rows):
        cv2.putText(footer, text, (12, 28 + i * 30), cv2.FONT_HERSHEY_SIMPLEX,
                    0.55, (235, 235, 235), 1, cv2.LINE_AA)
    return np.vstack((preview, footer))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--head-only", action="store_true", required=True)
    parser.add_argument("--camera", type=int, default=0)
    parser.add_argument("--model", type=Path, default=Path(__file__).resolve().parents[1] / "models" / "face_landmarker.task")
    args = parser.parse_args(argv)
    import cv2
    camera = None
    try:
        with MediaPipeHeadAdapter(args.model) as adapter:
            service = VisionService(adapter)
            camera = cv2.VideoCapture(args.camera)
            if not camera.isOpened():
                raise RuntimeError("Cannot open webcam")
            session_id, stream_id, frame_id = uuid4(), uuid4(), 0
            while True:
                ok, bgr = camera.read()
                if not ok:
                    raise RuntimeError("Webcam frame read failed")
                signal, error = None, None
                try:
                    signal = service.process_frame(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB),
                        session_id=session_id, stream_id=stream_id, frame_id=frame_id,
                        state_version=0, captured_at_ms=time.time_ns() // 1_000_000)
                except VisionFrameError as exc:
                    error = str(exc)
                frame_id += 1
                cv2.imshow("FocusStudy Vision / head-only", render_signal(bgr, signal, error))
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break
        return 0
    except (HeadAdapterInitializationError, RuntimeError, ValueError, cv2.error) as exc:
        print(f"Vision demo error: {exc}", file=sys.stderr)
        return 1
    finally:
        try:
            if camera is not None:
                camera.release()
        finally:
            cv2.destroyAllWindows()


if __name__ == "__main__":
    raise SystemExit(main())
