"""Local demo tests: real core/service, fake detector/camera, no hardware."""
from contextlib import contextmanager
from itertools import count
from pathlib import Path
from unittest.mock import Mock

import numpy as np
import pytest

from backend.demos import head_calibration_webcam as demo
from backend.app.modules.calibration.head_calibration import (
    HeadCalibrationState as State,
)
from backend.app.modules.vision.frame_context import HeadObservation
from backend.app.modules.vision.service import VisionFrameError
from .test_head_calibration import signal, UTC


def raw(controller, i=0, angles=(5,9,-2)):
    return signal(i,angles,session_id=controller.binding['session_id'],
                  stream_id=controller.binding['stream_id'],state_version=0)


def key(c, text, now):
    return c.handle_key(ord(text),now_ms=now,now_utc=UTC)


def ready():
    c=demo.DemoCalibration()
    key(c,'b',0)
    for i in range(31):c.update(raw(c,i),now_ms=1000+i*100)
    key(c,'s',4000)
    assert c.core.state==State.VALID
    return c


def test_cli_and_default_thresholds():
    args=demo.parse_args(['--camera','2','--model','local.task'])
    assert args.camera==2 and args.model==Path('local.task')
    assert demo.parse_args([]).model.name=='face_landmarker.task'
    with pytest.raises(SystemExit):demo.parse_args(['--camera','invalid'])
    assert demo.DemoCalibration().core.config.min_samples==30
    assert demo.DemoCalibration().core.config.min_span_ms==3000


def test_controls_raw_integrity_and_actual_result():
    c=ready();before=raw(c,40,(5,16,-2));snapshot=before.model_dump_json()
    result=c.update(before,now_ms=4100)
    assert result.relative_deg==(0,7,0)
    assert before.model_dump_json()==snapshot and not before.head.calibrated
    key(c,'B',4200) # valid baseline cannot be silently discarded by B
    assert 'Control rejected' in c.message and c.core.state==State.VALID
    key(c,'x',4300)
    assert c.core.state==State.NOT_STARTED and c.core.baseline is None
    key(c,'b',4400);key(c,'c',4500)
    assert c.core.state==State.CANCELLED
    assert key(c,'Q',4600)


def test_same_setup_fallback_requires_key_confirmation():
    c=ready();old=c.core.baseline
    key(c,'r',5000)
    assert c.core.baseline is None
    assert not c.update(raw(c,100),now_ms=5100).calibrated
    key(c,'c',5200)
    assert c.core.baseline is None
    key(c,'f',5300)
    assert c.core.baseline is old and 'confirmed' in c.message
    key(c,'r',6000);key(c,'s',6100)
    assert c.core.state==State.COLLECTING and c.core.baseline is None
    c.update(None,now_ms=18000)
    assert c.core.state==State.FAILED
    key(c,'f',18001)
    assert c.core.baseline is old


def test_successful_recalibration_uses_core():
    c=ready();old=c.core.baseline
    key(c,'r',5000)
    for i in range(31):c.update(raw(c,100+i,(6,10,-1)),now_ms=6000+i*100)
    key(c,'s',9000)
    assert c.core.baseline.version==old.version+1
    assert c.core.baseline.pitch_deg==10


def test_setup_change_never_restores_fallback():
    c=ready();token=c.binding['setup_token']
    key(c,'n',5000)
    assert c.core.baseline is None and c.binding['setup_token']!=token
    key(c,'c',5100);key(c,'f',5200)
    assert c.core.baseline is None and 'No eligible' in c.message


@pytest.mark.parametrize('press',['r','c','s','f'])
def test_invalid_controls_do_not_crash(press):
    c=demo.DemoCalibration()
    assert not key(c,press,0)
    assert 'Control rejected' in c.message


def test_no_signal_tick_and_no_stale_result():
    c=ready()
    assert c.update(None,now_ms=4100) is None
    key(c,'r',5000)
    assert c.update(None,now_ms=17000) is None
    assert c.core.state==State.FAILED and c.core.last_reason=='timeout'
    assert c.core.baseline is None


def test_camera_loss_invalidates_active_or_suspended_baseline():
    c=ready();stream=c.binding['stream_id']
    key(c,'r',5000);c.camera_lost()
    assert c.core.state==State.INVALIDATED
    key(c,'b',5100)
    assert 'Camera unavailable' in c.message
    key(c,'f',5200)
    assert c.core.baseline is None
    c.camera_reopened()
    assert c.binding['stream_id']!=stream
    key(c,'b',5300)
    assert c.core.state==State.COLLECTING


def test_posture_failure_does_not_change_thresholds():
    c=demo.DemoCalibration();cfg=c.core.config;key(c,'b',0)
    for i in range(31):c.update(raw(c,i,(5,13 if i%2 else 5,-2)),now_ms=1000+i*100)
    key(c,'s',4000)
    assert c.core.state==State.COLLECTING and c.quality_readiness.reason=='unstable'
    c.update(None,now_ms=12000)
    assert c.core.state==State.FAILED and c.core.last_reason=='timeout'
    assert c.core.config==cfg


def test_panel_values_and_geometry(monkeypatch):
    import cv2
    c=ready();s=raw(c,40);r=c.update(s,now_ms=4100)
    rows=demo.panel_lines(c,s,r,now_ms=4100)
    assert 'State: valid' in rows
    assert 'Baseline generation: 1' in rows
    assert any('Quality PASS' in line for line in rows)
    assert 'Calibration eligible now: True' in rows
    assert any('NOT gaze or attention' in line for line in rows)
    locations=[]
    original=cv2.putText
    def put(image,text,position,*args):
        locations.append(position)
        return original(image,text,position,*args)
    monkeypatch.setattr(cv2,'putText',put)
    bgr=np.zeros((480,640,3),np.uint8)
    image=demo.render_display(bgr,c,s,r,now_ms=4100)
    assert image.shape[1]==1210
    assert np.array_equal(image[:480,:640],bgr)
    assert all(x>=640 and 0<=y<image.shape[0] for x,y in locations)
    missing=demo.panel_lines(c,None,None,now_ms=4200,error='detector failed')
    assert '-- / -- / --' in missing
    assert any('faces: unknown' in line for line in missing)
    assert 'Calibration eligible now: False' in missing


def test_collecting_progress():
    c=demo.DemoCalibration();key(c,'b',0)
    c.update(raw(c,0),now_ms=500)
    rows=demo.panel_lines(c,None,None,now_ms=500)
    assert 'Warmup left: 500 ms' in rows
    assert 'Rejected attempts: 1' in rows
    assert 'Timeout left: 11.5s' in rows


@pytest.fixture
def local_io(monkeypatch):
    import cv2
    camera=Mock();camera.isOpened.return_value=True
    bgr=np.zeros((20,30,3),np.uint8);bgr[:,:,0]=100
    camera.read.return_value=(True,bgr)
    adapter=Mock()
    adapter.observe.return_value=HeadObservation(signal().head,1,None)
    ownership=[]
    @contextmanager
    def owner(model):
        ownership.append('created')
        try:yield adapter
        finally:ownership.append('closed')
    monkeypatch.setattr(demo,'MediaPipeHeadAdapter',owner)
    monkeypatch.setattr(cv2,'VideoCapture',Mock(return_value=camera))
    monkeypatch.setattr(cv2,'imshow',Mock())
    monkeypatch.setattr(cv2,'waitKey',Mock(return_value=ord('q')))
    destroy=Mock();monkeypatch.setattr(cv2,'destroyAllWindows',destroy)
    render=Mock(return_value=bgr);monkeypatch.setattr(demo,'render_display',render)
    ticks=count(0,50_000_000)
    monkeypatch.setattr(demo.time,'monotonic_ns',lambda:next(ticks))
    captures=count(1_000_000_000,100_000_000)
    monkeypatch.setattr(demo.time,'time_ns',lambda:next(captures))
    return camera,adapter,ownership,destroy,render,bgr


def test_actual_pipeline_and_cleanup(local_io):
    camera,adapter,ownership,destroy,render,bgr=local_io
    assert demo.main([])==0
    adapter.observe.assert_called_once()
    assert adapter.observe.call_args.args[0][0,0].tolist()==[0,0,100]
    s=render.call_args.args[2]
    assert s.face_count==1 and s.head.yaw_deg==5 and not s.head.calibrated
    assert render.call_args.args[3].raw==s.head
    camera.release.assert_called_once();destroy.assert_called_once()
    assert ownership==['created','closed']


@pytest.mark.parametrize('failure',['vision','read','camera','init'])
def test_expected_errors_cleanup(monkeypatch,local_io,failure):
    camera,adapter,ownership,destroy,render,bgr=local_io
    if failure=='vision':
        def fail(*args,**kwargs):raise VisionFrameError('unknown face count')
        monkeypatch.setattr(demo.VisionService,'process_frame',fail)
    elif failure=='read':camera.read.return_value=(False,None)
    elif failure=='camera':camera.isOpened.return_value=False
    else:
        def fail_init(*args):raise demo.HeadAdapterInitializationError('missing model')
        monkeypatch.setattr(demo,'MediaPipeHeadAdapter',fail_init)
    assert demo.main([])==(1 if failure in ('camera','init') else 0)
    destroy.assert_called_once()
    if failure!='init':
        camera.release.assert_called_once();assert ownership[-1]=='closed'
    if failure in ('vision','read'):
        assert render.call_args.args[2:4]==(None,None)
        assert render.call_args.kwargs['error']


def test_read_gap_ticks_and_new_stream(monkeypatch,local_io):
    import cv2
    camera,adapter,ownership,destroy,render,bgr=local_io
    camera.read.side_effect=[(True,bgr),(False,None),(True,bgr)]
    monkeypatch.setattr(cv2,'waitKey',Mock(side_effect=[ord('b'),-1,ord('q')]))
    assert demo.main([])==0
    calls=render.call_args_list
    first=calls[0].args[2];last=calls[2].args[2]
    assert first.stream_id!=last.stream_id
    assert first.frame_id==last.frame_id==0
    assert calls[1].args[2:4]==(None,None)
    assert camera.read.call_count==3


def test_main_vision_errors_still_tick(monkeypatch,local_io):
    import cv2
    camera,adapter,ownership,destroy,render,bgr=local_io
    ticks=iter([0,0,13_000_000_000,13_000_000_000])
    monkeypatch.setattr(demo.time,'monotonic_ns',lambda:next(ticks))
    monkeypatch.setattr(cv2,'waitKey',Mock(side_effect=[ord('b'),ord('q')]))
    def fail(*args,**kwargs):raise VisionFrameError('detector failed')
    monkeypatch.setattr(demo.VisionService,'process_frame',fail)
    assert demo.main([])==0
    controller=render.call_args.args[1]
    assert controller.core.state==State.FAILED and controller.core.last_reason=='timeout'


def test_main_collects_and_finalizes_real_pipeline(monkeypatch,local_io):
    import cv2
    camera,adapter,ownership,destroy,render,bgr=local_io
    # Each loop advances 100ms (update + key clocks); warmup plus >3s samples.
    keys=[ord('b')]+[-1]*43+[ord('s'),ord('q')]
    monkeypatch.setattr(cv2,'waitKey',Mock(side_effect=keys))
    assert demo.main([])==0
    controller=render.call_args.args[1]
    assert controller.core.state==State.VALID
    assert controller.core.baseline.pitch_deg==9
    result=render.call_args.args[3]
    assert result.relative_deg==(0,0,0) and result.calibrated
    assert not render.call_args.args[2].head.calibrated
    assert adapter.observe.call_count==len(keys)
    assert controller.core.baseline.quality.span_ms>=3000


def test_dimension_change_invalidates(monkeypatch,local_io):
    import cv2
    camera,adapter,ownership,destroy,render,bgr=local_io
    camera.read.side_effect=[(True,bgr),(True,np.zeros((40,60,3),np.uint8))]
    monkeypatch.setattr(cv2,'waitKey',Mock(side_effect=[ord('b'),ord('q')]))
    assert demo.main([])==0
    assert render.call_args.args[1].core.state==State.INVALIDATED
    assert 'dimensions changed' in render.call_args.args[1].message


@pytest.mark.parametrize('count,reason',[(0,'no_face'),(2,'multiple_faces')])
def test_main_face_count_policy_visible(local_io,count,reason):
    camera,adapter,ownership,destroy,render,bgr=local_io
    adapter.observe.return_value=HeadObservation(signal().head,count,None)
    assert demo.main([])==0
    s=render.call_args.args[2]
    assert s.face_count==count and s.head.reasons==[reason]
    assert s.head.yaw_deg is s.head.pitch_deg is s.head.roll_deg is None
    result=render.call_args.args[3]
    assert not result.calibrated


def test_terminal_collection_age_stops_at_timeout():
    c=demo.DemoCalibration();key(c,'b',0)
    # Accepted but unstable samples must still timeout without weakening gates.
    for i in range(1,120):c.update(raw(c,i,(5,13 if i%2 else 5,-2)),now_ms=i*100)
    c.update(None,now_ms=12000)
    assert c.core.state==State.FAILED and c.core.buffered_samples==0
    rows=demo.panel_lines(c,None,None,now_ms=28600)
    assert any(line.startswith('Collection age: 12.0s') for line in rows)


@pytest.mark.parametrize('schedule,invalid,first_ms,end_ms,n,span,rejections',[
    ('10fps',False,1000,4000,31,3000,{'warmup':9}),
    ('15fps',False,1000,4867,30,3867,{'warmup':14,'throttled':29}),
    ('30fps',False,1000,4000,31,3000,{'warmup':29,'throttled':60}),
    ('variable',False,1040,6175,30,5135,{'warmup':8,'throttled':19}),
    ('15fps_invalid',True,1072,5896,30,4824,{'warmup':14,'invalid_measurement':15,'throttled':29}),
])
def test_collection_timing_diagnostics(schedule,invalid,first_ms,end_ms,n,span,rejections):
    c=demo.DemoCalibration();key(c,'b',0)
    now=0;accepted=[]
    for i in range(1,400):
        if schedule=='10fps':now=i*100
        elif schedule=='15fps':now=round(i*1000/15)
        elif schedule=='30fps':now=round(i*1000/30)
        elif schedule=='variable':now += [40,85,150,55,210][i%5]
        else:now=i*67
        sample=raw(c,i)
        if invalid and i%5==0:sample=sample.model_copy(update={'face_count':0})
        c.update(sample,now_ms=now)
        if c.last_sample_accepted:accepted.append(now)
        if len(accepted)>=30 and accepted[-1]-accepted[0]>=3000:break
    assert (accepted[0],now,len(accepted),accepted[-1]-accepted[0])==(first_ms,end_ms,n,span)
    assert c.core.rejection_counts==rejections
    assert c.accepted_total==n and c.last_window_span_ms==span
    assert now<12000
    key(c,'s',now)
    assert c.core.state==State.VALID
    assert c.core.baseline.quality.span_ms==span


def test_timeout_clears_buffer_but_diagnostics_preserve_accepted_evidence():
    c=demo.DemoCalibration();key(c,'b',0)
    # Accepted but unstable samples must still timeout without weakening gates.
    for i in range(1,120):c.update(raw(c,i,(5,13 if i%2 else 5,-2)),now_ms=i*100)
    assert c.core.buffered_samples==110
    c.update(None,now_ms=12000)
    assert c.core.buffered_samples==0 and c.accepted_total==110
    assert c.peak_buffered==110 and c.last_window_count==110
    assert c.last_window_span_ms==10900
    assert c.core.rejection_counts=={'warmup':9}
    assert c.finished_ms==12000
    c.update(None,now_ms=28600)
    assert c.collection_elapsed_ms(28600)==12000
    assert c.last_window_count==110


def test_valid_finite_head_can_still_fail_yaw_guard():
    c=demo.DemoCalibration();key(c,'b',0)
    for i in range(1,120):c.update(raw(c,i,(80,9,-2)),now_ms=i*100)
    c.update(None,now_ms=12000)
    assert c.accepted_total==0
    assert c.core.rejection_counts=={'warmup':9,'invalid_measurement':110}
    diag=c.diagnostics(None,now_ms=28600)
    assert diag['last_rejected_head']['valid'] is True
    assert diag['last_rejected_head']['angles'][0]==80
    assert diag['last_reason']=='timeout'


def test_gap_pruning_is_visible_without_changing_core():
    c=demo.DemoCalibration();key(c,'b',0)
    c.update(raw(c,1),now_ms=1000)
    c.update(raw(c,2),now_ms=1100)
    c.update(raw(c,3),now_ms=2201)
    assert c.accepted_total==3
    assert c.core.buffered_samples==1
    assert c.buffer_clear_events==1
    assert c.last_window_count==1 and c.last_window_span_ms==0


def test_order_rejection_and_diagnostics_switch():
    c=demo.DemoCalibration();key(c,'b',0)
    c.update(raw(c,1),now_ms=1000)
    c.update(raw(c,1),now_ms=1100)
    c.update(raw(c,2).model_copy(update={'captured_at_ms':0}),now_ms=1200)
    assert c.core.rejection_counts=={'out_of_order':2}
    assert c.accepted_total==1
    assert demo.parse_args(['--diagnostics']).diagnostics


def test_diagnostics_cli_logs_no_images(monkeypatch,local_io,capsys):
    import json
    assert demo.main(['--diagnostics'])==0
    snapshot=json.loads(capsys.readouterr().out)
    assert snapshot['state']=='not_started'
    assert snapshot['session_matches'] is True and snapshot['stream_matches'] is True
    assert 'image' not in snapshot


def test_auto_finalizes_once_after_quality_not_just_count(monkeypatch):
    c=demo.DemoCalibration();finalize=Mock(wraps=c.core.finalize_calibration)
    monkeypatch.setattr(c.core,'finalize_calibration',finalize)
    key(c,'b',0)
    for i in range(30):c.update(raw(c,i),now_ms=1000+i*100,now_utc=UTC)
    assert c.core.state==State.COLLECTING
    assert c.quality_readiness.reason=='insufficient_span'
    finalize.assert_not_called()
    s=raw(c,30);before=s.model_dump_json()
    result=c.update(s,now_ms=4000,now_utc=UTC)
    assert c.core.state==State.VALID and result.calibrated
    assert c.core.baseline.created_at==UTC
    assert s.model_dump_json()==before and not s.head.calibrated
    for i in range(31,50):c.update(raw(c,i),now_ms=1000+i*100,now_utc=UTC)
    key(c,'s',6000)
    assert finalize.call_count==1 and c.core.baseline.version==1
    key(c,'r',7000)
    for i in range(31):c.update(raw(c,100+i),now_ms=8000+i*100,now_utc=UTC)
    assert finalize.call_count==2 and c.core.baseline.version==2


def test_unstable_keeps_collecting_then_fresh_stable_window_can_succeed(monkeypatch):
    c=demo.DemoCalibration();finalize=Mock(wraps=c.core.finalize_calibration)
    monkeypatch.setattr(c.core,'finalize_calibration',finalize)
    key(c,'b',0)
    for i in range(31):c.update(raw(c,i,(5,13 if i%2 else 5,-2)),now_ms=1000+i*100,now_utc=UTC)
    assert c.core.state==State.COLLECTING
    assert c.quality_readiness.reason=='unstable'
    finalize.assert_not_called()
    # Core's original gap policy clears motion history, not a demo-side filter.
    for i in range(31):c.update(raw(c,100+i),now_ms=5101+i*100,now_utc=UTC)
    assert c.core.state==State.VALID and c.core.baseline.quality.span_ms==3000
    assert finalize.call_count==1


def test_insufficient_and_unstable_never_finalize_until_deadline(monkeypatch):
    for unstable in (False,True):
        c=demo.DemoCalibration();finalize=Mock(wraps=c.core.finalize_calibration)
        monkeypatch.setattr(c.core,'finalize_calibration',finalize)
        key(c,'b',0)
        n=100 if unstable else 10
        for i in range(n):c.update(raw(c,i,(5,13 if i%2 else 5,-2)),now_ms=1000+i*100,now_utc=UTC)
        assert c.core.state==State.COLLECTING
        c.update(None,now_ms=12000,now_utc=UTC)
        assert c.core.state==State.FAILED and c.core.last_reason=='timeout'
        finalize.assert_not_called()


def test_debug_s_waits_until_ready_and_never_duplicates_finalize(monkeypatch):
    c=demo.DemoCalibration();finalize=Mock(wraps=c.core.finalize_calibration)
    monkeypatch.setattr(c.core,'finalize_calibration',finalize)
    key(c,'b',0);key(c,'s',500);key(c,'s',600)
    c.update(raw(c,1),now_ms=1000,now_utc=UTC)
    assert c.core.state==State.COLLECTING and finalize.call_count==0
    for i in range(2,32):c.update(raw(c,i),now_ms=900+i*100,now_utc=UTC)
    key(c,'s',4100)
    assert c.core.state==State.VALID and finalize.call_count==1


def test_exact_deadline_wins_over_new_ready_sample(monkeypatch):
    c=demo.DemoCalibration();finalize=Mock(wraps=c.core.finalize_calibration)
    monkeypatch.setattr(c.core,'finalize_calibration',finalize)
    key(c,'b',0)
    for i in range(30):c.update(raw(c,i),now_ms=8000+i*100,now_utc=UTC)
    assert c.core.state==State.COLLECTING
    c.update(raw(c,30),now_ms=12000,now_utc=UTC)
    assert c.core.state==State.FAILED and c.core.last_reason=='timeout'
    finalize.assert_not_called()


def test_optional_s_at_deadline_expires_without_finalize(monkeypatch):
    c=demo.DemoCalibration();finalize=Mock(wraps=c.core.finalize_calibration)
    monkeypatch.setattr(c.core,'finalize_calibration',finalize)
    key(c,'b',0);key(c,'s',12000)
    assert c.core.state==State.FAILED and c.core.last_reason=='timeout'
    assert c.finished_ms==12000
    finalize.assert_not_called()
