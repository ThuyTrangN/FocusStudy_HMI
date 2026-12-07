"""Record head/gaze angles from the real webcam without saving any images.

From repository root:
  python -m backend.demos.vision_webcam_record --camera 0 --seconds 45

In the preview, press: 0=center, 1=left, 2=right, 3=up, 4=down; q/Esc quits.
The CSV contains only timestamps, labels, validity, face count and model angles.
"""
from __future__ import annotations

import argparse
import csv
import math
import statistics
import time
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import cv2

from backend.app.core.config import Settings
from backend.app.modules.vision import service as vision_service


LABELS = {ord("0"): "center", ord("1"): "left", ord("2"): "right",
          ord("3"): "up", ord("4"): "down"}
FIELDS = ["captured_at_utc", "frame_id", "label", "face_count",
          "head_valid", "head_yaw_deg", "head_pitch_deg", "head_roll_deg", "head_reasons",
          "gaze_valid", "gaze_yaw_deg", "gaze_pitch_deg", "gaze_reasons"]


def median(values: list[float]) -> float | None:
    return statistics.median(values) if values else None


def main() -> int:
    parser = argparse.ArgumentParser(description="Record L2CS + FaceLandmarker webcam measurements")
    parser.add_argument("--camera", type=int, default=0)
    parser.add_argument("--seconds", type=float, default=45)
    parser.add_argument("--csv", type=Path)
    args = parser.parse_args()
    if args.seconds <= 0:
        parser.error("--seconds must be positive")

    output = args.csv or Path("data") / f"vision_webcam_{datetime.now():%Y%m%d_%H%M%S}.csv"
    output.parent.mkdir(parents=True, exist_ok=True)
    runner, status = vision_service.initialize(Settings.load())
    print("Model status:", status.model_dump())
    if runner is None:
        raise SystemExit("Both models must be ready. Check models/ and backend/models/ assets.")

    capture = cv2.VideoCapture(args.camera, cv2.CAP_DSHOW)
    if not capture.isOpened():
        capture.release()
        vision_service.close()
        raise SystemExit(f"Could not open webcam {args.camera}; close apps using it or try --camera 1")

    session_id, stream_id = uuid4(), uuid4()
    current_label = "unlabeled"
    frame_id = 0
    started = time.monotonic()
    valid_counts = {"head": 0, "gaze": 0}
    grouped: dict[str, dict[str, list[float]]] = {}
    try:
        with output.open("w", newline="", encoding="utf-8-sig") as file:
            writer = csv.DictWriter(file, fieldnames=FIELDS)
            writer.writeheader()
            while time.monotonic() - started < args.seconds:
                ok, bgr = capture.read()
                if not ok or bgr is None:
                    print("Webcam returned no frame; stopping.")
                    break
                rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
                result = runner.process_frame_with_context(
                    rgb, session_id=session_id, stream_id=stream_id, frame_id=frame_id,
                    state_version=0, captured_at_ms=int(time.time() * 1000))
                signal, context = result.signal, result.face_context
                frame_id += 1
                if signal.head.valid:
                    valid_counts["head"] += 1
                if signal.gaze.valid:
                    valid_counts["gaze"] += 1
                if signal.face_count == 1 and signal.head.valid and signal.gaze.valid:
                    bucket = grouped.setdefault(current_label, {"head_yaw": [], "head_pitch": [], "gaze_yaw": [], "gaze_pitch": []})
                    for key, value in (("head_yaw", signal.head.yaw_deg), ("head_pitch", signal.head.pitch_deg),
                                       ("gaze_yaw", signal.gaze.yaw_deg), ("gaze_pitch", signal.gaze.pitch_deg)):
                        if value is not None and math.isfinite(value):
                            bucket[key].append(float(value))
                writer.writerow({
                    "captured_at_utc": datetime.now(timezone.utc).isoformat(),
                    "frame_id": signal.frame_id, "label": current_label,
                    "face_count": signal.face_count,
                    "head_valid": signal.head.valid, "head_yaw_deg": signal.head.yaw_deg,
                    "head_pitch_deg": signal.head.pitch_deg, "head_roll_deg": signal.head.roll_deg,
                    "head_reasons": ";".join(signal.head.reasons),
                    "gaze_valid": signal.gaze.valid, "gaze_yaw_deg": signal.gaze.yaw_deg,
                    "gaze_pitch_deg": signal.gaze.pitch_deg, "gaze_reasons": ";".join(signal.gaze.reasons),
                })
                file.flush()
                display = bgr.copy()
                # Draw the exact FaceLandmarker crop used by L2CS (RGB analysis,
                # BGR preview). This makes same-face processing visible.
                if context is not None:
                    x1, y1, x2, y2 = context.bbox_xyxy
                    cv2.rectangle(display, (x1, y1), (x2, y2), (50, 220, 50), 2)
                    if signal.gaze.valid and signal.gaze.yaw_deg is not None and signal.gaze.pitch_deg is not None:
                        cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
                        length = max(40, min(x2 - x1, y2 - y1) // 2)
                        yaw, pitch = math.radians(signal.gaze.yaw_deg), math.radians(signal.gaze.pitch_deg)
                        # This screen mapping follows the labeled webcam check:
                        # negative gaze yaw was left, positive yaw was right.
                        tip = (int(round(cx + length * math.sin(yaw) * math.cos(pitch))),
                               int(round(cy - length * math.sin(pitch))))
                        cv2.arrowedLine(display, (cx, cy), tip, (0, 0, 255), 3,
                                        cv2.LINE_AA, tipLength=0.22)
                label = f"{current_label} | faces={signal.face_count}"
                cv2.putText(display, label, (12, 28), cv2.FONT_HERSHEY_SIMPLEX, .65, (0, 255, 255), 2)
                cv2.putText(display, f"Head Y/P/R: {signal.head.yaw_deg} / {signal.head.pitch_deg} / {signal.head.roll_deg}",
                            (12, 56), cv2.FONT_HERSHEY_SIMPLEX, .52, (0, 255, 0), 1)
                cv2.putText(display, f"Gaze Y/P: {signal.gaze.yaw_deg} / {signal.gaze.pitch_deg}",
                            (12, 80), cv2.FONT_HERSHEY_SIMPLEX, .52, (0, 180, 255), 1)
                cv2.putText(display, "0 center | 1 left | 2 right | 3 up | 4 down | q quit",
                            (12, display.shape[0] - 14), cv2.FONT_HERSHEY_SIMPLEX, .48, (255, 255, 255), 1)
                cv2.imshow("FocusStudy - labeled head/gaze capture", display)
                key = cv2.waitKey(1) & 0xFF
                if key in LABELS:
                    current_label = LABELS[key]
                    print("Recording label:", current_label)
                elif key in (ord("q"), 27):
                    break
    finally:
        capture.release()
        cv2.destroyAllWindows()
        vision_service.close()

    print(f"Saved {frame_id} measurement rows to {output}")
    print("Valid frame rates:", {k: round(v / max(frame_id, 1), 3) for k, v in valid_counts.items()})
    print("Per-label medians (valid frames only):")
    for label, values in grouped.items():
        print(label, {key: round(value, 2) if value is not None else None
                      for key, value in ((name, median(items)) for name, items in values.items())})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
