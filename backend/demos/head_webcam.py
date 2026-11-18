"""Run from repository root: python -m backend.demos.head_webcam. Press q to exit."""
import argparse
from pathlib import Path
import sys

from backend.app.modules.vision.head_adapter import (
    HeadAdapterInitializationError, MediaPipeHeadAdapter,
)
from backend.app.modules.vision.schemas import Head


def render_display(bgr, head: Head):
    """Build a fresh preview plus opaque panel; never draw on inference input.

    Preview fits within 800x600. Text wraps using measured glyph widths, and
    panel height follows measured text heights/baselines, even on small feeds.
    Each line is drawn once, avoiding the former double stroke on the image.
    """
    import cv2
    import numpy as np

    panel_width, padding = 420, 18
    font = cv2.FONT_HERSHEY_SIMPLEX
    white, muted = (235, 235, 235), (180, 185, 195)
    status_color = (120, 230, 130) if head.valid else (100, 130, 255)
    rows = [("HEAD POSE", white, 0.65)]
    for label, value in (("Yaw", head.yaw_deg), ("Pitch", head.pitch_deg),
                         ("Roll", head.roll_deg)):
        value_text = f"{value:+.1f} deg" if head.valid and value is not None else "--"
        rows.append((f"{label}: {value_text}", white, 0.75))
    rows += [
        ("", muted, 0.55), ("STATUS", white, 0.65),
        ("RAW / UNCALIBRATED" if head.valid else "INVALID", status_color, 0.55),
        ("Reasons: " + ", ".join(head.reasons), status_color, 0.55),
        ("Unmirrored feed | up to 2 detected faces", muted, 0.5),
        ("Not a guarantee that every face is detected.", muted, 0.5),
        ("", muted, 0.55), ("MANUAL DIRECTION CHECK", white, 0.65),
        ("Use your own left/right, not the viewer's.", muted, 0.5),
        ("Turn head left / right -> watch YAW", white, 0.55),
        ("Look up / down -> watch PITCH", white, 0.55),
        ("Tilt ear to left / right shoulder -> ROLL", white, 0.55),
        ("Return to neutral between movements.", muted, 0.5),
        ("Note each change (+/-) from neutral.", muted, 0.5),
        ("Physical signs remain unverified.", (100, 210, 255), 0.5),
        ("", muted, 0.55), ("CONTROLS", white, 0.65),
        ("Focus this window; press q to quit.", white, 0.55),
    ]
    # Wrap by actual pixel width rather than assuming character counts.
    lines = []
    for text, color, scale in rows:
        wrapped, current = [], ""
        for word in text.split():
            candidate = f"{current} {word}".strip()
            if current and cv2.getTextSize(candidate, font, scale, 1)[0][0] > panel_width - 2 * padding:
                wrapped.append(current)
                current = word
            else:
                current = candidate
        wrapped.append(current)
        for line in wrapped:
            (_, height), baseline = cv2.getTextSize(line or "Ag", font, scale, 1)
            lines.append((line, color, scale, height, baseline))
    panel_height = 2 * padding + sum(h + base + 10 for _, _, _, h, base in lines)
    height, width = bgr.shape[:2]
    ratio = min(1.0, 800 / width, 600 / height)
    preview = cv2.resize(bgr, (max(1, round(width * ratio)), max(1, round(height * ratio))))
    ph, pw = preview.shape[:2]
    canvas = np.full((max(ph, panel_height), pw + panel_width, 3), (24, 27, 32), np.uint8)
    canvas[:ph, :pw] = preview
    y = padding
    for text, color, scale, height, baseline in lines:
        y += height
        if text:
            cv2.putText(canvas, text, (pw + padding, y), font, scale, color, 1, cv2.LINE_AA)
        y += baseline + 10
    return canvas


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--camera", type=int, default=0)
    parser.add_argument("--model", type=Path, default=(
        Path(__file__).resolve().parents[1] / "models" / "face_landmarker.task"))
    args = parser.parse_args()
    import cv2

    camera = None
    try:
        with MediaPipeHeadAdapter(args.model) as adapter:
            camera = cv2.VideoCapture(args.camera)
            if not camera.isOpened():
                raise RuntimeError("Cannot open webcam; check camera index and permissions")
            while True:
                ok, bgr = camera.read()
                if not ok:
                    raise RuntimeError("Webcam frame read failed")
                head = adapter.predict(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
                cv2.imshow("FocusStudy Head Adapter", render_display(bgr, head))
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break
        return 0
    except (HeadAdapterInitializationError, RuntimeError, cv2.error) as exc:
        print(f"Head demo error: {exc}", file=sys.stderr)
        return 1
    finally:
        if camera is not None:
            camera.release()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    raise SystemExit(main())
