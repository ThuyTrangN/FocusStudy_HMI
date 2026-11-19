from datetime import datetime, timezone
from unittest.mock import Mock
from uuid import uuid4
import numpy as np
import pytest
from backend.app.modules.vision.frame_context import HeadObservation
from backend.app.modules.vision.schemas import Head
from backend.app.modules.vision.service import VisionService, VisionFrameError, status


def metadata():
    return dict(session_id=uuid4(), stream_id=uuid4(), frame_id=17, state_version=3, captured_at_ms=123)


@pytest.mark.parametrize("count,valid,reason", [(0,False,'no_face'), (1,True,'model_error'),
    (1,False,'model_error'), (2,False,'multiple_faces'), (None,False,None)])
def test_policy(count,valid,reason):
    head = Head(valid=valid,calibrated=False,reasons=['uncalibrated'] if valid else ['model_error'],
                yaw_deg=1 if valid else None,pitch_deg=2 if valid else None,roll_deg=3 if valid else None)
    adapter = Mock()
    adapter.observe.return_value = HeadObservation(head,count,None)
    service = VisionService(adapter)
    frame = np.zeros((10,10,3),np.uint8)
    meta = metadata()
    before = datetime.now(timezone.utc)
    if count is None:
        with pytest.raises(VisionFrameError): service.process_frame(frame,**meta)
    else:
        signal = service.process_frame(frame,**meta)
        for k,v in meta.items(): assert getattr(signal,k) == v
        assert before <= signal.processed_at <= datetime.now(timezone.utc)
        assert signal.face_count == count
        assert signal.head.valid == valid
        assert not signal.head.calibrated and not signal.gaze.valid and not signal.gaze.calibrated
        assert signal.gaze.reasons == [reason]
        assert signal.gaze.yaw_deg is signal.gaze.pitch_deg is None
        if count != 1: assert signal.head.reasons == [reason]
        if not valid: assert signal.head.yaw_deg is signal.head.pitch_deg is signal.head.roll_deg is None
    adapter.observe.assert_called_once_with(frame)
    adapter.close.assert_not_called()
    assert service.gaze_readiness_reason == 'not_integrated'
    assert not status().head.ready


@pytest.mark.parametrize("field,value", [('frame_id',-1),('state_version',True),('captured_at_ms',1.5),('session_id','bad')])
def test_bad_metadata_before_inference(field,value):
    a=Mock(); meta=metadata(); meta[field]=value
    with pytest.raises(ValueError): VisionService(a).process_frame(np.zeros((2,2,3),np.uint8),**meta)
    a.observe.assert_not_called()


def test_bad_frame_and_unexpected_error():
    a=Mock(); service=VisionService(a)
    with pytest.raises(ValueError): service.process_frame(None,**metadata())
    a.observe.assert_not_called()
    a.observe.side_effect=LookupError('unexpected')
    with pytest.raises(LookupError):service.process_frame(np.zeros((2,2,3),np.uint8),**metadata())
