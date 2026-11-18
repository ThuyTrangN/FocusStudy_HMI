"""Exercise the demo loop without accessing a physical webcam or opening a GUI."""
import sys
from unittest.mock import Mock

import numpy as np
import pytest

from backend.demos import head_webcam
from backend.app.modules.vision.schemas import Head


@pytest.mark.parametrize("reason", [None, "no_face", "multiple_faces", "model_error"])
def test_demo_overlays_and_quits(monkeypatch, reason):
    import cv2

    frame = np.zeros((240, 640, 3), np.uint8)
    camera = Mock()
    camera.read.return_value = (True, frame)
    adapter = Mock()
    adapter.predict.return_value = Head(valid=reason is None, calibrated=False,
        reasons=[reason] if reason else ["uncalibrated"],
        yaw_deg=None if reason else 10, pitch_deg=None if reason else 20,
        roll_deg=None if reason else 30)
    context = Mock()
    context.__enter__ = Mock(return_value=adapter)
    context.__exit__ = Mock(return_value=False)
    monkeypatch.setattr(head_webcam, "MediaPipeHeadAdapter", Mock(return_value=context))
    monkeypatch.setattr(sys, "argv", ["head_webcam"])
    monkeypatch.setattr(cv2, "VideoCapture", Mock(return_value=camera))
    show, put, destroy = Mock(), Mock(), Mock()
    monkeypatch.setattr(cv2, "imshow", show)
    monkeypatch.setattr(cv2, "putText", put)
    monkeypatch.setattr(cv2, "destroyAllWindows", destroy)
    monkeypatch.setattr(cv2, "waitKey", Mock(return_value=ord("q")))
    assert head_webcam.main() == 0
    labels = [call.args[1] for call in put.call_args_list]
    assert len(labels) == len(set(labels)), "Each visible line must be drawn once"
    if reason:
        assert any(reason in label for label in labels)
    else:
        for name in ["Yaw:", "Pitch:", "Roll:"]:
            assert any(name in label for label in labels)
    adapter.predict.assert_called_once()
    show.assert_called_once()
    camera.release.assert_called_once()
    destroy.assert_called_once()
    context.__exit__.assert_called_once()


@pytest.mark.parametrize("size", [(320, 240), (640, 480), (1280, 720), (1920, 1080)])
@pytest.mark.parametrize("valid", [True, False])
def test_panel_text_fits_without_overlap(monkeypatch, size, valid):
    import cv2

    width, height = size
    frame = np.full((height, width, 3), 75, np.uint8)
    original = frame.copy()
    head = Head(valid=valid, calibrated=False,
                reasons=["uncalibrated"] if valid else ["multiple_faces", "model_error"],
                yaw_deg=12 if valid else None, pitch_deg=-23 if valid else None,
                roll_deg=34 if valid else None)
    draw = cv2.putText
    calls = []

    def capture(image, text, origin, font, scale, color, thickness, line_type):
        calls.append((text, origin, cv2.getTextSize(text, font, scale, thickness)))
        return draw(image, text, origin, font, scale, color, thickness, line_type)

    monkeypatch.setattr(cv2, "putText", capture)
    display = head_webcam.render_display(frame, head)
    np.testing.assert_array_equal(frame, original)  # No persistent or inference-frame annotation.
    preview_width = display.shape[1] - 420
    previous_bottom = -1
    for text, (x, y), ((text_width, text_height), baseline) in calls:
        assert x >= preview_width + 18
        assert x + text_width < display.shape[1]
        assert y - text_height > previous_bottom
        assert y + baseline < display.shape[0]
        previous_bottom = y + baseline
    labels = [call[0] for call in calls]
    assert len(labels) == len(set(labels))
    assert "STATUS" in labels and "MANUAL DIRECTION CHECK" in labels
    assert any("YAW" in label for label in labels)
    assert any("PITCH" in label for label in labels)
    assert any("ROLL" in label for label in labels)
    assert display.shape[1] <= 1220
    assert display.shape[0] <= 720
    if valid:
        assert "Yaw: +12.0 deg" in labels
    else:
        assert "Yaw: --" in labels


@pytest.mark.parametrize("failure", ["open", "read"])
def test_camera_failures_cleanup(monkeypatch, failure):
    import cv2

    camera = Mock()
    camera.isOpened.return_value = failure != "open"
    camera.read.return_value = (False, None)
    context = Mock()
    context.__enter__ = Mock(return_value=Mock())
    context.__exit__ = Mock(return_value=False)
    monkeypatch.setattr(head_webcam, "MediaPipeHeadAdapter", Mock(return_value=context))
    monkeypatch.setattr(sys, "argv", ["head_webcam"])
    monkeypatch.setattr(cv2, "VideoCapture", Mock(return_value=camera))
    destroy = Mock()
    monkeypatch.setattr(cv2, "destroyAllWindows", destroy)
    assert head_webcam.main() == 1
    camera.release.assert_called_once()
    destroy.assert_called_once()
    context.__exit__.assert_called_once()
