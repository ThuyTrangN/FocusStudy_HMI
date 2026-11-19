"""Deterministic mapper boundary tests; no model, camera, DB or Realtime."""
from copy import deepcopy
from dataclasses import FrozenInstanceError, replace
from datetime import timedelta, timezone
from unittest.mock import Mock
from uuid import UUID

import pytest

from backend.app.modules.calibration.head_context import make_head_input, make_head_gap
from backend.app.modules.calibration.head_calibration import HeadCalibrationSession, RecalibrationMode
from backend.app.modules.vision.schemas import Head
from .test_head_calibration import calibrated, signal, feed, BIND, UTC

OPTIONS = dict(setup_token='camera-A',context_epoch=7,observed_monotonic_ms=5000)


def test_active_calibration_metadata_raw_and_exactly_one_apply(monkeypatch):
    core,b=calibrated();s=signal(42,(5,16,-2));before=s.model_dump_json()
    state=deepcopy(core.__dict__)
    apply=Mock(wraps=core.apply_calibration);monkeypatch.setattr(core,'apply_calibration',apply)
    result=make_head_input(s,calibration=core,**OPTIONS)
    apply.assert_called_once_with(s,setup_token='camera-A')
    assert apply.call_args.args[0] is s
    assert result.relative_deg==(0,7,0) and result.calibration_valid
    assert result.baseline_id==b.id and result.calibration_generation==b.version
    for key in ('session_id','stream_id','frame_id','state_version','captured_at_ms','processed_at'):
        assert getattr(result,key)==getattr(s,key)
    assert result.context_epoch==7 and result.observed_monotonic_ms==5000
    assert result.availability=='measurement' and result.face_count==1
    assert result.raw==s.head and result.raw is not s.head
    assert not result.raw.calibrated and result.raw.pitch_deg==16
    assert result.reasons==() and s.model_dump_json()==before
    del core.__dict__['apply_calibration']
    assert core.__dict__==state
    result.raw.pitch_deg=999;result.raw.reasons.append('model_error')
    assert s.model_dump_json()==before
    with pytest.raises(FrozenInstanceError):result.context_epoch=8


def test_no_baseline_keeps_valid_raw(monkeypatch):
    core=HeadCalibrationSession();s=signal()
    apply=Mock(wraps=core.apply_calibration);monkeypatch.setattr(core,'apply_calibration',apply)
    result=make_head_input(s,calibration=core,**OPTIONS)
    assert result.raw.valid and not result.raw.calibrated
    assert result.relative_deg is None and not result.calibration_valid
    assert result.baseline_id is result.calibration_generation is None
    assert 'baseline_unavailable' in result.reasons
    assert 'uncalibrated' in result.reasons
    apply.assert_called_once()


@pytest.mark.parametrize('count,reason',[(0,'no_face'),(2,'multiple_faces'),(1,'model_error')])
def test_invalid_measurements_preserve_policy_and_active_provenance(count,reason,monkeypatch):
    core,b=calibrated()
    head=Head(valid=False,calibrated=False,reasons=[reason],yaw_deg=None,pitch_deg=None,roll_deg=None)
    s=signal(face_count=count,head=head);before=s.model_dump_json()
    apply=Mock(wraps=core.apply_calibration);monkeypatch.setattr(core,'apply_calibration',apply)
    result=make_head_input(s,calibration=core,**OPTIONS)
    assert result.face_count==count and result.raw.reasons==[reason]
    assert result.raw.yaw_deg is result.raw.pitch_deg is result.raw.roll_deg is None
    assert not result.calibration_valid and result.relative_deg is None
    assert result.baseline_id==b.id and result.calibration_generation==b.version
    assert reason in result.reasons and 'invalid_measurement' in result.reasons
    assert s.model_dump_json()==before
    apply.assert_called_once()


@pytest.mark.parametrize('field,value',[('session_id',UUID(int=99)),('stream_id',UUID(int=99)),('state_version',5)])
def test_binding_mismatch_does_not_rebind_invalidate_or_leak_foreign_baseline(field,value):
    core,b=calibrated();state=deepcopy(core.__dict__)
    result=make_head_input(signal(**{field:value}),calibration=core,**OPTIONS)
    assert not result.calibration_valid and result.relative_deg is None
    assert result.baseline_id is result.calibration_generation is None
    assert 'binding_changed' in result.reasons
    assert core.baseline is b and core.__dict__==state
    assert getattr(result,field)==value


def test_setup_mismatch_is_unavailable_without_lifecycle_effect():
    core,b=calibrated();state=deepcopy(core.__dict__)
    result=make_head_input(signal(),calibration=core,**dict(OPTIONS,setup_token='camera-B'))
    assert result.setup_token=='camera-B' and result.relative_deg is None
    assert result.baseline_id is None and 'binding_changed' in result.reasons
    assert core.__dict__==state


def test_generation_and_epoch_are_independent_caller_metadata():
    core,old=calibrated()
    first=make_head_input(signal(),calibration=core,**OPTIONS)
    core.begin_calibration(**BIND,now_ms=5000,mode=RecalibrationMode.SAME_SETUP_RECALIBRATION)
    suspended=make_head_input(signal(100),calibration=core,**dict(OPTIONS,context_epoch=8))
    assert suspended.baseline_id is None and not suspended.calibration_valid
    end=feed(core,start=6000,offset=100,angles=lambda i:(6,10,-1))
    b=core.finalize_calibration(now_ms=end,now_utc=UTC)
    final=make_head_input(signal(140,(6,17,-1)),calibration=core,
                          **dict(OPTIONS,context_epoch=9,observed_monotonic_ms=10000))
    assert first.baseline_id!=final.baseline_id and b.id==final.baseline_id
    assert final.calibration_generation==2 and final.context_epoch==9
    assert final.relative_deg==(0,7,0)
    assert first.calibration_generation==1 and first.context_epoch==7


def test_suspended_fallback_not_read_and_restore_is_explicit():
    class GuardedCalibration(HeadCalibrationSession):
        def __getattribute__(self,name):
            if name=='_fallback':raise AssertionError('Mapper must never inspect fallback')
            return super().__getattribute__(name)
    core=GuardedCalibration();core.begin_calibration(**BIND,now_ms=0)
    end=feed(core);core.finalize_calibration(now_ms=end,now_utc=UTC)
    core.begin_calibration(**BIND,now_ms=5000,mode=RecalibrationMode.SAME_SETUP_RECALIBRATION)
    mapped=make_head_input(signal(100),calibration=core,**OPTIONS)
    assert mapped.relative_deg is None and mapped.baseline_id is None
    core.cancel()
    assert not make_head_input(signal(101),calibration=core,**OPTIONS).calibration_valid


@pytest.mark.parametrize('discontinuity',[False,True])
@pytest.mark.parametrize('known_frame',[False,True])
def test_gap_has_no_fabricated_measurements_or_baseline(discontinuity,known_frame):
    options=dict(BIND,context_epoch=12,observed_monotonic_ms=9000,reason='detector_error',
                 discontinuity=discontinuity)
    if known_frame:options.update(frame_id=42,captured_at_ms=4200)
    gap=make_head_gap(**options)
    assert gap.raw is gap.relative_deg is gap.face_count is gap.processed_at is None
    assert not gap.calibration_valid and gap.baseline_id is gap.calibration_generation is None
    assert gap.availability==('discontinuity' if discontinuity else 'no_signal')
    assert gap.reasons==('detector_error',)
    assert gap.frame_id==(42 if known_frame else None)
    assert gap.captured_at_ms==(4200 if known_frame else None)
    assert gap.context_epoch==12 and gap.state_version==4


@pytest.mark.parametrize('field,value',[
    ('context_epoch',True),('context_epoch',-1),('observed_monotonic_ms',1.5),
    ('observed_monotonic_ms',-1),('setup_token',''),
])
def test_bad_caller_metadata_before_apply(field,value,monkeypatch):
    core,b=calibrated();apply=Mock(wraps=core.apply_calibration)
    monkeypatch.setattr(core,'apply_calibration',apply)
    with pytest.raises(ValueError):make_head_input(signal(),calibration=core,**dict(OPTIONS,**{field:value}))
    apply.assert_not_called()


@pytest.mark.parametrize('field,value',[
    ('session_id','bad'),('stream_id',None),('state_version',True),
    ('frame_id',True),('frame_id',None),('captured_at_ms',-1),
    ('face_count',None),('face_count',True),('face_count',-1),
    ('processed_at',UTC.replace(tzinfo=None)),
    ('processed_at',UTC.astimezone(timezone(timedelta(hours=7)))),
])
def test_malformed_raw_signal_never_coerced_or_faked(field,value,monkeypatch):
    core=HeadCalibrationSession();apply=Mock(wraps=core.apply_calibration)
    monkeypatch.setattr(core,'apply_calibration',apply)
    with pytest.raises(ValueError):make_head_input(signal(**{field:value}),calibration=core,**OPTIONS)
    apply.assert_not_called()


def test_missing_signal_requires_explicit_gap():
    with pytest.raises(ValueError):make_head_input(None,calibration=HeadCalibrationSession(),**OPTIONS)


@pytest.mark.parametrize('change',[
    {'reason':''},{'discontinuity':1},{'frame_id':-1},{'context_epoch':True},
    {'captured_at_ms':5},{'session_id':'bad'},{'state_version':True},
])
def test_bad_gap_metadata(change):
    options=dict(BIND,context_epoch=7,observed_monotonic_ms=5,reason='missing_frame')
    options.update(change)
    with pytest.raises(ValueError):make_head_gap(**options)


def test_same_invocation_does_not_accept_precomputed_foreign_raw_result(monkeypatch):
    core,b=calibrated()
    earlier=core.apply_calibration(signal(1),setup_token='camera-A')
    apply=Mock(return_value=earlier);monkeypatch.setattr(core,'apply_calibration',apply)
    with pytest.raises(ValueError):make_head_input(signal(2,(5,16,-2)),calibration=core,**OPTIONS)
    apply.assert_called_once()


@pytest.mark.parametrize('change',[
    {'baseline_id':UUID(int=99)},{'calibration_version':99},
    {'relative_deg':(0,float('nan'),0)}, {'relative_deg':None},
])
def test_inconsistent_core_result_cannot_claim_success(change,monkeypatch):
    core,b=calibrated();s=signal(40)
    adjusted=replace(core.apply_calibration(s,setup_token='camera-A'),**change)
    monkeypatch.setattr(core,'apply_calibration',Mock(return_value=adjusted))
    with pytest.raises(ValueError):make_head_input(s,calibration=core,**OPTIONS)


def test_matching_raw_head_does_not_make_mapping_a_realtime_stale_guard():
    core,b=calibrated()
    first=make_head_input(signal(42),calibration=core,**OPTIONS)
    older=make_head_input(signal(1),calibration=core,**dict(OPTIONS,context_epoch=3))
    assert first.calibration_valid and older.calibration_valid
    assert older.frame_id==1 and older.context_epoch==3
    # Mapping is stateless: authoritative epoch/order rejection remains caller work.


def test_single_frame_invalid_head_preserves_raw_and_never_creates_delta():
    core,b=calibrated()
    s=signal(head=Head(valid=True,calibrated=False,reasons=['uncalibrated'],
                       yaw_deg=None,pitch_deg=9,roll_deg=-2))
    result=make_head_input(s,calibration=core,**OPTIONS)
    assert result.raw.valid and result.raw.yaw_deg is None
    assert not result.calibration_valid and result.relative_deg is None
    assert result.baseline_id==b.id


@pytest.mark.parametrize('value',[True,'5',float('nan'),float('inf')])
def test_mutated_raw_angles_are_rejected_without_coercion(value,monkeypatch):
    core=HeadCalibrationSession();s=signal();s.head.yaw_deg=value
    apply=Mock(wraps=core.apply_calibration);monkeypatch.setattr(core,'apply_calibration',apply)
    with pytest.raises(ValueError):make_head_input(s,calibration=core,**OPTIONS)
    apply.assert_not_called()
