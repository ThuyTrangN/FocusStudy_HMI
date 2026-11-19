from unittest.mock import Mock
import numpy as np
import pytest
from backend.demos import vision_webcam as demo
from backend.app.modules.vision.service import VisionFrameError


@pytest.mark.parametrize("failure", [None, 'detector', 'read', 'camera', 'init'])
def test_demo_cleanup_and_rgb(monkeypatch, failure):
    import cv2
    frame=np.zeros((20,30,3),np.uint8); frame[:,:,0]=100
    camera=Mock(); camera.isOpened.return_value=failure!='camera'
    camera.read.return_value=(failure!='read',frame)
    owner=Mock(); adapter=Mock(); owner.__enter__=Mock(return_value=adapter); owner.__exit__=Mock(return_value=False)
    factory=Mock(return_value=owner)
    if failure=='init':factory.side_effect=demo.HeadAdapterInitializationError('missing model')
    service=Mock()
    if failure=='detector':service.process_frame.side_effect=VisionFrameError('unknown')
    service_factory=Mock(return_value=service)
    monkeypatch.setattr(demo,'MediaPipeHeadAdapter',factory)
    monkeypatch.setattr(demo,'VisionService',service_factory)
    monkeypatch.setattr(cv2,'VideoCapture',Mock(return_value=camera))
    monkeypatch.setattr(cv2,'imshow',Mock())
    monkeypatch.setattr(cv2,'waitKey',Mock(return_value=ord('q')))
    destroy=Mock(); monkeypatch.setattr(cv2,'destroyAllWindows',destroy)
    render=Mock(return_value=frame);monkeypatch.setattr(demo,'render_signal',render)
    assert demo.main(['--head-only','--camera','2']) == (1 if failure in {'read','camera','init'} else 0)
    destroy.assert_called_once()
    if failure!='init':
        camera.release.assert_called_once();owner.__exit__.assert_called_once()
    if failure in {None,'detector'}:
        service.process_frame.assert_called_once()
        rgb=service.process_frame.call_args.args[0]
        assert rgb[0,0].tolist()==[0,0,100]
        if failure=='detector':assert render.call_args.args[1] is None


def test_cli_requires_head_only():
    with pytest.raises(SystemExit):demo.main([])


def test_error_display_clears_angles(monkeypatch):
    import cv2
    text=[]
    monkeypatch.setattr(cv2,'putText',lambda image,label,*args: text.append(label))
    result=demo.render_signal(np.zeros((20,30,3),np.uint8),None,'unknown')
    assert result.ndim==3
    assert any('face_count=unknown' in t for t in text)
    assert 'Yaw: --' in text
    assert any('Gaze unavailable' in t for t in text)
