from dataclasses import FrozenInstanceError
from types import SimpleNamespace as NS
import numpy as np
import pytest
from .test_head_adapter import adapter, rotation
from backend.app.modules.vision.frame_context import FaceContext


@pytest.mark.parametrize("count", [0, 1, 2])
def test_counts_and_same_detection(adapter, count):
    instance, native, _ = adapter
    native.detect.return_value = NS(face_landmarks=[[NS(x=.1,y=.2), NS(x=.8,y=.9)]] * count,
                                    facial_transformation_matrixes=[rotation()] * count)
    obs = instance.observe(np.zeros((100, 200, 3), np.uint8))
    assert obs.face_count == count
    assert obs.head.valid == (count == 1)
    assert native.detect.call_count == 1
    if count == 1:
        assert obs.face_context.bbox_xyxy == (20, 20, 160, 90)
        with pytest.raises(FrozenInstanceError):
            obs.face_context.bbox_xyxy = (0,0,1,1)
    else:
        assert obs.face_context is None


@pytest.mark.parametrize("points", [[NS(x=float('nan'),y=.2)], [NS(x=.2,y=.2)] * 2, [object()], []])
def test_missing_context_not_fabricated(adapter, points):
    instance, native, _ = adapter
    native.detect.return_value.face_landmarks = [points]
    obs = instance.observe(np.zeros((20, 20, 3), np.uint8))
    assert obs.face_count == 1 and obs.face_context is None
    assert obs.head.valid == bool(points)


def test_clipped_context(adapter):
    instance, native, _ = adapter
    native.detect.return_value.face_landmarks = [[NS(x=-.1,y=-.2), NS(x=1.2,y=1.1)]]
    obs = instance.observe(np.zeros((20,30,3),np.uint8))
    assert obs.face_context.bbox_xyxy == (0,0,30,20)


def test_unknown_and_closed(adapter):
    instance, native, _ = adapter
    native.detect.side_effect = RuntimeError('native')
    obs = instance.observe(np.zeros((20,20,3),np.uint8))
    assert obs.face_count is None and not obs.head.valid
    instance.close()
    with pytest.raises(RuntimeError):
        instance.observe(np.zeros((20,20,3),np.uint8))
    native.close.assert_called_once()


@pytest.mark.parametrize("box", [(0,0,0,1), (-1,0,1,1), (0.,0,1,1)])
def test_bad_geometry(box):
    with pytest.raises(ValueError):
        FaceContext(box)


def test_bounds():
    with pytest.raises(ValueError):
        FaceContext((0,0,11,10)).validate_bounds(10,10)


def test_adapter_through_service(adapter):
    from uuid import uuid4
    from backend.app.modules.vision.service import VisionService
    instance, native, _ = adapter
    native.detect.return_value.face_landmarks = [[NS(x=.1,y=.1), NS(x=.8,y=.9)]]
    signal = VisionService(instance).process_frame(np.zeros((20,30,3),np.uint8),
        session_id=uuid4(),stream_id=uuid4(),frame_id=0,state_version=0,captured_at_ms=0)
    assert signal.face_count == 1 and signal.head.valid
    assert not signal.gaze.valid
    native.detect.assert_called_once()
    native.close.assert_not_called()
