"""Deterministic scalar-only calibration tests; no model/camera/DB/network."""
from dataclasses import FrozenInstanceError, replace
from datetime import datetime, timezone, timedelta
from uuid import UUID

import pytest

from backend.app.modules.calibration.head_calibration import (
    CalibrationInputError, CalibrationStateError, HeadCalibrationConfig,
    HeadCalibrationSession, HeadCalibrationState as State, RecalibrationMode as Mode,
)
from backend.app.modules.vision.schemas import Branch, Head, VisionSignal

SID, STREAM = UUID(int=1), UUID(int=2)
UTC = datetime(2026, 11, 19, tzinfo=timezone.utc)
BIND = dict(session_id=SID, stream_id=STREAM, setup_token="camera-A", state_version=4)


def signal(i=0, angles=(5, 9, -2), **changes):
    s = VisionSignal(session_id=SID, stream_id=STREAM, frame_id=i, state_version=4,
                     captured_at_ms=i * 100, processed_at=UTC, face_count=1,
                     head=Head(valid=True, calibrated=False, reasons=["uncalibrated"],
                               yaw_deg=angles[0], pitch_deg=angles[1], roll_deg=angles[2]),
                     gaze=Branch(valid=False, calibrated=False, reasons=["model_error"],
                                 yaw_deg=None, pitch_deg=None))
    return s.model_copy(update=changes, deep=True)


def begin(config=None):
    core = HeadCalibrationSession(config or HeadCalibrationConfig())
    core.begin_calibration(**BIND, now_ms=0)
    return core


def feed(core, n=31, start=1000, offset=0, angles=lambda i: (5, 9, -2), interval=100):
    for i in range(n):
        assert core.add_sample(signal(offset+i, angles(i)), now_ms=start+i*interval)
    return start+(n-1)*interval


def calibrated():
    core = begin()
    end = feed(core)
    baseline = core.finalize_calibration(now_ms=end, now_utc=UTC)
    assert baseline is not None
    return core, baseline


def test_stable_nonzero_raw_integrity_and_schema():
    core, b = calibrated()
    assert (b.yaw_deg, b.pitch_deg, b.roll_deg) == (5,9,-2)
    assert b.version == 1 and b.state_version == 4
    assert b.quality.inliers == 31 and b.quality.span_ms == 3000
    assert b.quality.mad_deg == (0,0,0)
    s = signal(40, (5,16,-2)); before = s.model_dump_json()
    result = core.apply_calibration(s, setup_token='camera-A')
    assert result.relative_deg == (0,7,0) and result.calibrated
    assert not result.raw.calibrated and result.raw.pitch_deg == 16
    assert result.raw.reasons == ['uncalibrated']
    result.raw.pitch_deg = 99
    assert s.model_dump_json() == before
    assert core.baseline == b
    with pytest.raises(FrozenInstanceError): b.pitch_deg = 0


@pytest.mark.parametrize('change', [
    {'face_count':0}, {'face_count':2},
    {'head':Head(valid=False,calibrated=False,reasons=['model_error'],yaw_deg=None,pitch_deg=None,roll_deg=None)},
    {'head':Head(valid=True,calibrated=True,reasons=[],yaw_deg=1,pitch_deg=2,roll_deg=3)},
    {'head':Head(valid=True,calibrated=False,reasons=['stale'],yaw_deg=1,pitch_deg=2,roll_deg=3)},
    {'head':Head.model_construct(valid=True,calibrated=False,reasons=[],yaw_deg=float('nan'),pitch_deg=2,roll_deg=3)},
    {'head':Head.model_construct(valid=True,calibrated=False,reasons=[],yaw_deg=1,pitch_deg=float('inf'),roll_deg=3)},
    {'head':Head(valid=True,calibrated=False,reasons=[],yaw_deg=1,pitch_deg=2,roll_deg=None)},
    {'head':Head(valid=True,calibrated=False,reasons=[],yaw_deg=75.001,pitch_deg=2,roll_deg=3)},
])
def test_invalid_raw_rejected_and_no_stale_delta(change):
    core = begin(); s=signal(**change)
    before=s.model_dump()
    assert not core.add_sample(s,now_ms=1000)
    assert core.buffered_samples == 0
    assert not core.apply_calibration(s,setup_token='camera-A').calibrated
    core,b=calibrated()
    result=core.apply_calibration(s,setup_token='camera-A')
    assert result.relative_deg is None
    assert core.baseline == b and s.model_dump() == before


def test_head_only_gaze_never_blocks():
    core=begin()
    end=feed(core)
    assert core.finalize_calibration(now_ms=end,now_utc=UTC)


def test_warmup_throttle_order_and_replay():
    core=begin()
    assert not core.add_sample(signal(0),now_ms=999)
    assert core.last_reason=='warmup'
    assert not core.add_sample(signal(0),now_ms=1000)  # seen warmup frame
    assert core.add_sample(signal(1),now_ms=1000)
    assert not core.add_sample(signal(2),now_ms=1099)
    assert core.last_reason=='throttled'
    assert not core.add_sample(signal(2),now_ms=1100)
    assert not core.add_sample(signal(3,captured_at_ms=100),now_ms=1100)
    assert core.add_sample(signal(10),now_ms=1100)  # missing IDs allowed
    assert core.rejection_counts['out_of_order']==3
    counts=core.rejection_counts;counts['out_of_order']=999
    assert core.rejection_counts['out_of_order']==3


@pytest.mark.parametrize('n,interval,reason',[(29,100,'insufficient_samples'),(30,100,'insufficient_span')])
def test_count_span_boundaries(n,interval,reason):
    core=begin();end=feed(core,n=n,interval=interval)
    assert core.finalize_calibration(now_ms=end,now_utc=UTC) is None
    assert core.last_reason==reason and core.state==State.FAILED


def test_exact_minimum_count_and_span():
    cfg=replace(HeadCalibrationConfig(),min_span_ms=2900)
    core=begin(cfg);end=feed(core,n=30)
    assert core.finalize_calibration(now_ms=end,now_utc=UTC).quality.span_ms==2900


def test_gap_and_stale_finalize():
    core=begin();feed(core,n=10)
    assert core.add_sample(signal(20),now_ms=3000)
    assert core.buffered_samples==1
    assert core.finalize_calibration(now_ms=4001,now_utc=UTC) is None
    assert core.last_reason=='gap'


def test_gap_exact_limit_preserves_window():
    core=begin();feed(core,n=10)
    assert core.add_sample(signal(20),now_ms=2900)
    assert core.buffered_samples==11


def test_timeout_no_frames_and_deadline_precedes_quality():
    core=begin()
    assert not core.tick(now_ms=11999)
    assert core.tick(now_ms=12000)
    assert core.state==State.FAILED and core.last_reason=='timeout'
    assert not core.tick(now_ms=12001)
    core=begin();feed(core)
    assert core.finalize_calibration(now_ms=12000,now_utc=UTC) is None
    assert core.last_reason=='timeout'


def test_add_at_timeout_and_bounded_storage():
    cfg=replace(HeadCalibrationConfig(),max_buffer_samples=31)
    core=begin(cfg);feed(core,n=60)
    assert core.buffered_samples==31
    assert not core.add_sample(signal(100),now_ms=12000)
    assert core.state==State.FAILED


@pytest.mark.parametrize('fraction,success',[(0.2,True),(0.225,False)])
def test_joint_outlier_resistance(fraction,success):
    core=begin();n=40;spikes=int(n*fraction)
    # Put spikes inside window so inlier span remains long enough.
    end=feed(core,n=n,angles=lambda i:(35,39,28) if 5<=i<5+spikes else (5,9,-2))
    b=core.finalize_calibration(now_ms=end,now_utc=UTC)
    assert (b is not None)==success
    if b:assert b.quality.inliers==32 and b.pitch_deg==9
    else:assert core.last_reason=='outliers'


@pytest.mark.parametrize('angles',[
    lambda i: (5, 9+(-4 if i%2 else 4),-2),  # MAD
    lambda i: (5, 9+(-6 if i<3 else 6 if i>=28 else 0),-2),  # p90
    lambda i: (5, 9+(-2 if i<15 else 2),-2),  # half-window shift
])
def test_unstable_motion(angles):
    core=begin();end=feed(core,angles=angles)
    assert core.finalize_calibration(now_ms=end,now_utc=UTC) is None
    assert core.last_reason=='unstable'


def test_angular_wrap_and_ambiguity():
    core=begin();end=feed(core,angles=lambda i:(5,9,179 if i%2 else -179))
    b=core.finalize_calibration(now_ms=end,now_utc=UTC)
    assert abs(b.roll_deg)>=179
    result=core.apply_calibration(signal(40,(5,9,179)),setup_token='camera-A')
    assert abs(result.relative_deg[2])<=2
    core=begin(replace(HeadCalibrationConfig(),outlier_abs_deg=180))
    end=feed(core,angles=lambda i:(5,9,(-120,0,120)[i%3]))
    assert core.finalize_calibration(now_ms=end,now_utc=UTC) is None
    assert core.last_reason=='angular_ambiguity'


def test_exact_wrap_delta_and_yaw_guard_boundary():
    core=begin();end=feed(core,angles=lambda i:(75,9,179))
    core.finalize_calibration(now_ms=end,now_utc=UTC)
    assert core.apply_calibration(signal(40,(75,9,-179)),setup_token='camera-A').relative_deg==(0,0,2)
    assert core.apply_calibration(signal(41,(75,9,-1)),setup_token='camera-A').relative_deg[2]==-180


@pytest.mark.parametrize('field,value',[('session_id',UUID(int=9)),('stream_id',UUID(int=9)),('state_version',5)])
def test_binding_changes_invalidate_and_prevent_apply(field,value):
    core=begin()
    assert not core.add_sample(signal(**{field:value}),now_ms=1000)
    assert core.state==State.INVALIDATED
    core,b=calibrated()
    assert not core.apply_calibration(signal(**{field:value}),setup_token='camera-A').calibrated
    assert core.baseline==b  # apply is read-only; lifecycle caller invalidates


def test_same_setup_success_is_suspended_and_atomic():
    core,old=calibrated()
    core.begin_calibration(**BIND,now_ms=5000,mode=Mode.SAME_SETUP_RECALIBRATION)
    assert core.baseline is None
    assert not core.apply_calibration(signal(100),setup_token='camera-A').calibrated
    end=feed(core,start=6000,offset=100,angles=lambda i:(6,10,-1))
    new=core.finalize_calibration(now_ms=end,now_utc=UTC)
    assert new.version==2 and new.id!=old.id and new.pitch_deg==10
    assert core.baseline is new


@pytest.mark.parametrize('terminal',['failed','cancelled','timeout'])
def test_fallback_requires_explicit_confirmation(terminal):
    core,old=calibrated()
    core.begin_calibration(**BIND,now_ms=5000,mode=Mode.SAME_SETUP_RECALIBRATION)
    if terminal=='failed':assert core.finalize_calibration(now_ms=6000,now_utc=UTC) is None
    elif terminal=='cancelled':core.cancel()
    else:assert core.tick(now_ms=17000)
    assert core.baseline is None and not core.apply_calibration(signal(100),setup_token='camera-A').calibrated
    assert core.restore_fallback(**BIND)
    assert core.baseline is old and core.state==State.VALID


@pytest.mark.parametrize('field,value',[('session_id',UUID(int=9)),('stream_id',UUID(int=9)),
                                      ('setup_token','camera-B'),('state_version',5)])
def test_stale_fallback_cannot_restore(field,value):
    core,old=calibrated()
    core.begin_calibration(**BIND,now_ms=5000,mode=Mode.SAME_SETUP_RECALIBRATION)
    core.cancel();other=dict(BIND);other[field]=value
    assert not core.restore_fallback(**other)
    assert core.state==State.INVALIDATED and core.baseline is None
    with pytest.raises(CalibrationStateError):core.restore_fallback(**BIND)


def test_setup_change_never_restores_and_invalidate_clears_suspended():
    core,old=calibrated()
    core.invalidate('setup_changed')
    assert core.baseline is None and core.state==State.INVALIDATED
    core.begin_calibration(**dict(BIND,setup_token='camera-B'),now_ms=5000,mode=Mode.SETUP_CHANGED)
    core.cancel()
    assert not core.restore_fallback(**BIND)
    core,old=calibrated()
    core.begin_calibration(**BIND,now_ms=5000,mode=Mode.SAME_SETUP_RECALIBRATION)
    core.cancel();core.invalidate('stream_interruption')
    assert core.state==State.INVALIDATED


def test_reset_retry_and_versions():
    core,old=calibrated();core.reset();core.reset()
    assert core.state==State.NOT_STARTED and core.baseline is None
    core.begin_calibration(**BIND,now_ms=5000)
    end=feed(core,start=6000)
    assert core.finalize_calibration(now_ms=end,now_utc=UTC).version==2
    core.begin_calibration(**BIND,now_ms=10000);core.cancel();core.cancel()
    core.begin_calibration(**BIND,now_ms=11000)
    assert core.state==State.COLLECTING


def test_state_errors_and_no_automatic_restart():
    core=HeadCalibrationSession()
    with pytest.raises(CalibrationStateError):core.add_sample(signal(),now_ms=0)
    with pytest.raises(CalibrationStateError):core.finalize_calibration(now_ms=0,now_utc=UTC)
    with pytest.raises(CalibrationInputError):core.begin_calibration(**BIND,now_ms=0,mode=Mode.SAME_SETUP_RECALIBRATION)
    core.begin_calibration(**BIND,now_ms=0)
    with pytest.raises(CalibrationStateError):core.begin_calibration(**BIND,now_ms=0)
    with pytest.raises(CalibrationStateError):core.restore_fallback(**BIND)
    core.cancel();core.tick(now_ms=13000)
    assert core.state==State.CANCELLED


@pytest.mark.parametrize('change',[{'sample_interval_ms':True},{'warmup_ms':-1},{'min_samples':19},
    {'max_buffer_samples':30},{'timeout_ms':4000},{'sample_interval_ms':1001},
    {'max_mad_deg':float('nan')},{'max_p90_abs_deg':0},{'min_inlier_fraction':1.1},
    {'max_abs_raw_yaw_deg':90},{'min_span_ms':12000}])
def test_bad_configs(change):
    with pytest.raises(CalibrationInputError):replace(HeadCalibrationConfig(),**change)


def test_clock_and_audit_time_validation():
    core=begin();core.tick(now_ms=500)
    with pytest.raises(CalibrationInputError):core.tick(now_ms=499)
    with pytest.raises(CalibrationInputError):core.tick(now_ms=True)
    feed(core)
    with pytest.raises(CalibrationInputError):core.finalize_calibration(now_ms=4000,now_utc=UTC.replace(tzinfo=None))
    b=core.finalize_calibration(now_ms=4000,now_utc=UTC.astimezone(timezone(timedelta(hours=7))))
    assert b.created_at==UTC and b.created_at.tzinfo==timezone.utc
    core.reset()
    with pytest.raises(CalibrationInputError):core.begin_calibration(**BIND,now_ms=0)


@pytest.mark.parametrize('change',[{'session_id':'bad'},{'stream_id':None},{'setup_token':''},{'state_version':True}])
def test_invalid_begin_metadata(change):
    core=HeadCalibrationSession();binding=dict(BIND);binding.update(change)
    with pytest.raises(CalibrationInputError):core.begin_calibration(**binding,now_ms=0)
    assert core.state==State.NOT_STARTED


@pytest.mark.parametrize('gate,values,threshold',[
    ('max_mad_deg',lambda i: 2 if i%2 else -2,2),
    ('max_p90_abs_deg',lambda i: -6 if i<4 else 6 if i>=36 else 0,6),
    ('max_half_shift_deg',lambda i: -2 if i<20 else 2,4),
])
@pytest.mark.parametrize('epsilon,passes',[(0,True),(-0.00001,False)])
def test_quality_threshold_boundaries(gate,values,threshold,epsilon,passes):
    cfg=replace(HeadCalibrationConfig(),max_mad_deg=10,max_p90_abs_deg=10,max_half_shift_deg=10)
    cfg=replace(cfg,**{gate:threshold+epsilon})
    core=begin(cfg);end=feed(core,n=40,angles=lambda i:(5,9+values(i),-2))
    assert (core.finalize_calibration(now_ms=end,now_utc=UTC) is not None)==passes


def test_trimming_must_preserve_inlier_count_and_span():
    core=begin()
    end=feed(core,n=31,angles=lambda i:(35,9,-2) if i==15 else (5,9,-2))
    # 30 inliers still span exactly 3000ms.
    b=core.finalize_calibration(now_ms=end,now_utc=UTC)
    assert b and b.quality.inliers==30
    core=begin();end=feed(core,n=31,angles=lambda i:(35,9,-2) if i==0 else (5,9,-2))
    assert core.finalize_calibration(now_ms=end,now_utc=UTC) is None
    assert core.last_reason=='insufficient_span'
    core=begin();end=feed(core,n=31,angles=lambda i:(35,9,-2) if i in (10,20) else (5,9,-2))
    assert core.finalize_calibration(now_ms=end,now_utc=UTC) is None
    assert core.last_reason=='insufficient_samples'


def test_no_wall_clock_or_background_dependency(monkeypatch):
    import time
    import threading
    def forbidden(*args,**kwargs):raise AssertionError('Background/wall clock forbidden')
    with monkeypatch.context() as patch:
        patch.setattr(time,'time',forbidden)
        patch.setattr(time,'monotonic',forbidden)
        patch.setattr(threading.Thread,'start',forbidden)
        core=begin();end=feed(core)
        baseline=core.finalize_calibration(now_ms=end,now_utc=UTC)
    assert baseline and baseline.created_at==UTC


def test_config_cannot_change_mid_run():
    core=begin()
    with pytest.raises(AttributeError):core.config=replace(core.config,min_span_ms=2900)


def test_apply_unknown_forged_count_is_never_eligible():
    core,b=calibrated()
    for count in (None,True,-1):
        assert not core.apply_calibration(signal(face_count=count),setup_token='camera-A').calibrated


def test_setup_changed_begin_drops_active_baseline_without_restore():
    core,b=calibrated()
    core.begin_calibration(**dict(BIND,setup_token='camera-B'),now_ms=5000,mode=Mode.SETUP_CHANGED)
    assert core.baseline is None
    core.finalize_calibration(now_ms=6000,now_utc=UTC)
    assert not core.restore_fallback(**BIND)


def test_p90_linear_interpolation():
    core=begin();end=feed(core,n=40,angles=lambda i:(5,14 if i>=36 else 9,-2))
    baseline=core.finalize_calibration(now_ms=end,now_utc=UTC)
    assert baseline.quality.p90_abs_deg[1]==pytest.approx(0.5)


def test_forged_boolean_version_is_invalid_input():
    core=begin()
    with pytest.raises(CalibrationInputError):
        core.add_sample(signal(state_version=True),now_ms=1000)
    assert core.buffered_samples==0


def test_readiness_is_read_only_and_agrees_with_finalization():
    from copy import deepcopy
    core=begin();end=feed(core)
    before=deepcopy(core.__dict__)
    result=core.check_readiness(now_ms=end)
    assert result.ready and result.reason=='ready'
    assert result.samples==31 and result.span_ms==3000
    assert core.check_readiness(now_ms=12000).reason=='timeout'
    assert core.__dict__==before  # no clock advance, failure or sample mutation
    baseline=core.finalize_calibration(now_ms=end,now_utc=UTC)
    assert baseline.quality==result.quality
    assert core.check_readiness(now_ms=end).reason=='valid'
    with pytest.raises(FrozenInstanceError):result.ready=False


@pytest.mark.parametrize('case,reason',[
    ('count','insufficient_samples'),('span','insufficient_span'),('unstable','unstable'),
    ('gap','gap'),('outliers','outliers'),('ambiguity','angular_ambiguity'),
])
def test_readiness_and_finalize_share_failure_gates(case,reason):
    from copy import deepcopy
    core=begin();n=29 if case=='count' else 30 if case=='span' else 31
    if case=='ambiguity':core=begin(replace(core.config,outlier_abs_deg=180))
    angles=(lambda i:(5,13 if i%2 else 5,-2)) if case=='unstable' else (
           (lambda i:(35 if i<10 else 5,9,-2)) if case=='outliers' else (
           (lambda i:(5,9,(-120,0,120)[i%3])) if case=='ambiguity' else (lambda i:(5,9,-2))))
    end=feed(core,n=n,angles=angles)
    if case=='gap':end+=1001
    before=deepcopy(core.__dict__)
    readiness=core.check_readiness(now_ms=end)
    assert not readiness.ready and readiness.reason==reason
    assert core.__dict__==before and core.state.value=='collecting'
    assert core.finalize_calibration(now_ms=end,now_utc=UTC) is None
    assert core.last_reason==reason


def test_readiness_deadline_never_changes_state_and_clock_checks():
    core=begin()
    assert not core.check_readiness(now_ms=12000).ready
    assert core.state.value=='collecting'
    assert core.tick(now_ms=12000)
    assert core.state.value=='failed'
    with pytest.raises(CalibrationInputError):core.check_readiness(now_ms=11999)
    with pytest.raises(CalibrationInputError):core.check_readiness(now_ms=True)
