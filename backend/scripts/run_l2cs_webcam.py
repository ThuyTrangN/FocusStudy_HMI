"""Standalone real-webcam L2CS demo; no session/auth/realtime integration required.

Example from repository root:
  python -m backend.scripts.run_l2cs_webcam --checkpoint models/L2CSNet_gaze360.pkl
Press q or Esc in the preview window to exit.
"""
from __future__ import annotations

import argparse
import math
import time
from dataclasses import dataclass
from pathlib import Path

import cv2

from backend.app.modules.vision.gaze_adapter import L2CSGazeAdapter


@dataclass(frozen=True)
class WebcamFaceContext:
    face_count: int
    matched: bool
    box_xyxy: tuple[int, int, int, int]


def main() -> int:
    parser = argparse.ArgumentParser(description="Run L2CS gaze estimation on a webcam")
    parser.add_argument("--checkpoint", type=Path, default=Path("models/L2CSNet_gaze360.pkl"))
    parser.add_argument("--camera", type=int, default=0, help="OpenCV camera index")
    parser.add_argument("--device", default="cpu", help="cpu or cuda:0")
    parser.add_argument("--width", type=int, default=640)
    parser.add_argument("--height", type=int, default=480)
    args = parser.parse_args()

    if not args.checkpoint.is_file():
        parser.error(f"Checkpoint not found: {args.checkpoint}. Download L2CSNet_gaze360.pkl and place it there.")

    adapter = L2CSGazeAdapter.from_l2cs(args.checkpoint, args.device)
    cascade_path = Path(cv2.data.haarcascades) / "haarcascade_frontalface_default.xml"
    face_detector = cv2.CascadeClassifier(str(cascade_path))
    if face_detector.empty():
        raise RuntimeError(f"Could not load OpenCV face detector: {cascade_path}")

    # DirectShow is the more reliable backend for Windows webcams.
    cap = cv2.VideoCapture(args.camera, cv2.CAP_DSHOW if hasattr(cv2, "CAP_DSHOW") else 0)
    if not cap.isOpened():
        raise RuntimeError(f"Could not open camera index {args.camera}; close other apps using the camera or try --camera 1")
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, args.width)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, args.height)

    started = time.perf_counter()
    frames = 0
    yaw = pitch = None
    face_box = None
    try:
        while True:
            ok, frame = cap.read()
            if not ok or frame is None:
                raise RuntimeError("Camera opened but did not return a frame")

            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            boxes = face_detector.detectMultiScale(
                gray, scaleFactor=1.1, minNeighbors=5, minSize=(70, 70)
            )
            face_box = None
            if len(boxes) == 1:
                x, y, w, h = (int(v) for v in boxes[0])
                # Give L2CS a small margin around the Haar face rectangle.
                margin_x, margin_y = int(w * 0.12), int(h * 0.12)
                face_box = (x - margin_x, y - margin_y, x + w + margin_x, y + h + margin_y)
                result = adapter.predict(frame, WebcamFaceContext(1, True, face_box))
                if result.valid:
                    yaw, pitch = result.yaw_deg, result.pitch_deg
                else:
                    yaw = pitch = None
            else:
                result = None
                yaw = pitch = None

            frames += 1
            elapsed = max(time.perf_counter() - started, 1e-6)
            fps = frames / elapsed
            if face_box:
                x1, y1, x2, y2 = face_box
                cv2.rectangle(frame, (x1, y1), (x2, y2), (50, 210, 50), 2)
                if yaw is not None and pitch is not None:
                    # L2CS convention: positive yaw points toward negative X;
                    # positive pitch maps upward in image coordinates here.
                    # Verify these signs against the actual camera/model setup.
                    cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
                    length = max(45, min((x2 - x1), (y2 - y1)) // 2)
                    yaw_rad, pitch_rad = math.radians(yaw), math.radians(pitch)
                    dx = -length * math.sin(yaw_rad) * math.cos(pitch_rad)
                    dy = -length * math.sin(pitch_rad)
                    tip = (int(round(cx + dx)), int(round(cy + dy)))
                    cv2.arrowedLine(frame, (cx, cy), tip, (0, 0, 255), 3,
                                    cv2.LINE_AA, tipLength=0.22)
            if len(boxes) == 0:
                label = "No face detected"
            elif len(boxes) > 1:
                label = f"Multiple faces ({len(boxes)}) - gaze invalid"
            elif yaw is None:
                label = "L2CS inference invalid"
            else:
                label = f"Yaw: {yaw:+.1f} deg   Pitch: {pitch:+.1f} deg"
            cv2.putText(frame, label, (16, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (30, 230, 250), 2)
            cv2.putText(frame, f"FPS: {fps:.1f} | camera {args.camera} | q/Esc to quit",
                        (16, 58), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (30, 230, 250), 1)
            cv2.imshow("FocusStudy - L2CS webcam", frame)
            key = cv2.waitKey(1) & 0xFF
            if key in (ord("q"), 27):
                break
    finally:
        cap.release()
        cv2.destroyAllWindows()
    print(f"Stopped webcam demo. Frames: {frames}; average FPS: {frames / max(time.perf_counter() - started, 1e-6):.1f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
