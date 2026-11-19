# Task 3A — internal contracts PROPOSED

19/11/2026. Phần snippet bên dưới giữ làm thiết kế Task 3A; core Task 3B đã triển khai, xem phần Actual API amendments cuối tài liệu. Các shared API/transport mappings vẫn PROPOSED. Xem [design](04_head_calibration_design.md), [tests](06_head_calibration_test_plan.md).

## File/ownership và existing interface

Đề xuất calibration/head_calibration.py do Linh sở hữu, không DB/REST/model dependency. Caller serialize operations, giữ registry theo session/stream; core không generic manager/singleton. Kha sở hữu gaze_calibrator.py. Không đổi shared schema/router/service trong 3B.

Existing head_calibrator.py:5 có Calibrator Protocol.finish(samples:list[VisionSignal])->CalibrationResult; giữ nguyên. HeadCalibrationSession dưới đây không tự conform Protocol: finish(list) thiếu clock/run context. Concrete adapter về sau phải được khởi tạo với metadata/clock, không suy elapsed time từ client timestamp; chỉ thêm khi có consumer thật.

## Type-annotated interface proposals (không implementation)

```python
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from uuid import UUID
from backend.app.modules.vision.schemas import Head, VisionSignal

class HeadCalibrationState(str, Enum):
    NOT_STARTED = "not_started"
    COLLECTING = "collecting"
    VALID = "valid"
    FAILED = "failed"
    INVALIDATED = "invalidated"
    CANCELLED = "cancelled"

@dataclass(frozen=True)
class HeadCalibrationConfig:
    warmup_ms: int = 1000
    sample_interval_ms: int = 100
    min_samples: int = 30
    min_span_ms: int = 3000
    timeout_ms: int = 12000
    max_gap_ms: int = 1000
    max_buffer_samples: int = 120
    max_mad_deg: float = 2.0
    max_p90_abs_deg: float = 5.0
    max_half_shift_deg: float = 3.0
    outlier_abs_deg: float = 8.0
    min_inlier_fraction: float = 0.8
    max_abs_raw_yaw_deg: float = 75.0

@dataclass(frozen=True)
class HeadQuality:
    accepted: int
    rejected: int
    inliers: int
    span_ms: int
    mad_deg: tuple[float, float, float]       # yaw,pitch,roll
    p90_abs_deg: tuple[float, float, float]
    half_shift_deg: tuple[float, float, float]

@dataclass(frozen=True)
class HeadBaseline:
    id: UUID                               # run UUID
    version: int                           # calibration generation
    session_id: UUID
    stream_id: UUID
    setup_token: str                        # caller-issued, not biometric
    yaw_deg: float
    pitch_deg: float
    roll_deg: float
    created_at: datetime                    # aware UTC
    quality: HeadQuality
    config: HeadCalibrationConfig
    algorithm_version: str                  # euler_offset_v1

@dataclass(frozen=True)
class CalibratedHead:
    raw: Head                              # defensive deep copy
    relative_deg: tuple[float, float, float] | None
    calibrated: bool
    baseline_id: UUID | None
    calibration_version: int | None
    reasons: tuple[str, ...]                # internal only

class CalibrationStateError(RuntimeError): ...
class CalibrationInputError(ValueError): ...

class HeadCalibrationSession:
    def __init__(self, config: HeadCalibrationConfig) -> None: ...
    @property
    def state(self) -> HeadCalibrationState: ...
    @property
    def baseline(self) -> HeadBaseline | None: ...  # active only
    def begin_calibration(self, *, session_id: UUID, stream_id: UUID,
                          setup_token: str, state_version: int,
                          now_ms: int) -> UUID: ...
    def add_sample(self, signal: VisionSignal, *, now_ms: int) -> bool: ...
    def finalize_calibration(self, *, now_ms: int,
                             now_utc: datetime) -> HeadBaseline | None: ...
    def cancel(self) -> None: ...
    def invalidate(self, reason: str) -> None: ...
    def reset(self) -> None: ...
    def apply_calibration(self, signal: VisionSignal, *,
                          setup_token: str) -> CalibratedHead: ...
```

Config validate strict ints (no bool), positive durations except warmup>=0, min_samples>=20, buffer>=min_samples, achievable sample count/span before timeout-warmup; finite positive thresholds/fraction in (0,1], yaw limit<90. Clock now_ms monotonic same origin, strict nonnegative; now_utc aware UTC, no hidden real clock in core. Baseline uses scalar/tuples, frozen deep snapshot. Internal result raw copy remains mutable Pydantic object for consumer but cannot mutate original. Never store images or mutable input objects in sample history.

## Method/error contracts

| API PROPOSED | Inputs/outputs và invariants |
|---|---|
| begin_calibration | Explicit start/retry, create run UUID, pin session/stream/setup/version, clear buffer, retire old baseline. Collecting→begin raises state error, no overlapping run. |
| add_sample | Only collecting; deadline checked first. >=deadline→failed,false. Session/stream/version mismatch→invalidated,false. Duplicate/order/invalid/throttled reject false with diagnostics, no fake samples. Gap>1s clears window; timeout unchanged. Scalar snapshot only. |
| finalize_calibration | Only collecting. Deadline wins; quality fail→failed,None with reasons, success→valid, baseline version++, snapshot. Require caller tick even if no frames. Repeated terminal finalize state error; HTTP dedup belongs to Huy/service. |
| cancel | collecting→cancelled, clear buffer; repeat cancelled no-op, other states state error; no fallback to old baseline. |
| invalidate | collecting/valid→invalidated, clear active baseline/buffer and keep reason; repeat no-op; other terminal/not_started stays unchanged. |
| reset | clear run/baseline/buffer/diagnostics, not_started; preserve generation counter. Owner disposed at session end cannot be resurrected by reset. |
| apply_calibration | Read-only, no learning. Active baseline and same session/stream/setup/pinned state_version required; mismatches return relative=None/calibrated=false internal reason. Invalid/count!=1/already calibrated input similarly no delta. Eligible active input returns wrapped delta + id/version. Never mutate raw/public signal. |

setup_token is not in VisionSignal: add_sample uses pinned setup; caller must invalidate before routing a changed setup. Identity/version mismatch in collecting invalidates; apply itself stays pure, caller owns lifecycle invalidation. Brief invalid frame never auto-recalibrates. Capture frame_id/timestamp order tracking updates after identity/order validation even if rejected for head validity/throttling; clock regression raises input error, not silently reorder.

Bad API types/config/clock regression→CalibrationInputError; invalid transition→CalibrationStateError. Expected insufficient/unstable/timeout are documented state/results, no exception swallowing. Internal proposed diagnostics snapshot: state/run_id/accepted/rejected/required/span/remaining_timeout/reject_reasons/quality; no image. Internal reasons baseline_unavailable, mismatch, insufficient_samples, unstable, timeout, cancelled, setup_changed are not new public Head Literal values.

## Shared result and transport boundaries

Existing CalibrationResult supports branch=head, id, status, version, baseline/quality dicts. PROPOSED mapping: baseline schema_version=1, algorithm=euler_offset_v1, angles_deg={yaw,pitch,roll}, session_id/stream_id/run_id UUID strings, setup_token, created_at ISO UTC, config snapshot; quality count/span/MAD/p90/half-shift and rejection counts. Only valid exposes active baseline; failed/cancelled/invalidated baseline=null. Team must review keys/retention; no persistence implemented.

Existing Begin(Command) event_id/expected_state_version/client_at are shared service responsibilities. Target.target_id=str may eventually select neutral target but allowed value/Run.steps require agreement. Current public VisionSignal has no raw+delta/version pair: 3B/3C internal output only; no change to public Head angles or calibrated flag. 3D must agree transport semantics. BehaviorEvent.calibration_version exists, not equal SessionSnapshot.state_version. Head/Gaze generations independent.

## Precise read-only BE1 function index

Git object snapshot origin/be1 at aca2af6; numbers generated from object contents, not working-tree code:

`origin/be1:backend/app/modules/calibration/schemas.py`

```text
8: class Begin(Command):
11: class Target(Event):
14: class CalibrationResult(Model):
23: class Progress(Model):
31: class Run(Model):
36: class Current(Model):
```

`origin/be1:backend/app/modules/calibration/service.py`

```text
7: def begin(sid: UUID, body: Begin) -> Run:
11: def current(sid: UUID) -> Current:
15: def target(sid: UUID, cid: UUID, body: Target) -> Progress:
19: def finish(sid: UUID, cid: UUID, body: Event) -> CalibrationResult:
23: def cancel(sid: UUID, cid: UUID, body: Event) -> CalibrationResult:
```

`origin/be1:backend/app/modules/sessions/service.py`

```text
37: def build_snapshot(
81: def create(body: CreateSession, user: UserModel, db: Session) -> SessionSnapshot:
122: def list_sessions(
145: def snapshot(sid: UUID, user: UserModel, db: Session) -> SessionSnapshot:
158: def execute_lifecycle_command(
234: def start_session(sid: UUID, body: Command, user: UserModel, db: Session) -> SessionSnapshot:
239: def pause_session(sid: UUID, body: Command, user: UserModel, db: Session) -> SessionSnapshot:
244: def break_session(sid: UUID, body: Command, user: UserModel, db: Session) -> SessionSnapshot:
249: def resume_session(sid: UUID, body: Command, user: UserModel, db: Session) -> SessionSnapshot:
254: def finish_session(sid: UUID, body: Command, user: UserModel, db: Session) -> SessionSnapshot:
259: def cancel_session(sid: UUID, body: Command, user: UserModel, db: Session) -> SessionSnapshot:
264: def attach_document(
317: def detach_document(db: Session, user_id: str | UUID, document_id: str | UUID) -> None:
336: def delete_session(sid: UUID, user: UserModel, db: Session) -> None:
347: def delete_study_data(user: UserModel, db: Session) -> None:
```

`origin/be1:backend/app/realtime/coordinator.py`

```text
15: class StreamCoordinator:
24: async def process_frame(
```

`origin/be1:backend/app/realtime/endpoint.py`

```text
23: async def stream(socket: WebSocket, sid: str):
```


## Task 3B — Actual API amendments (supersede original proposal)

Core file: `backend/app/modules/calibration/head_calibration.py`. Classes implemented: HeadCalibrationConfig, HeadCalibrationState, HeadQuality, HeadBaseline, CalibratedHead, HeadCalibrationSession, RecalibrationMode, CalibrationInputError, CalibrationStateError. Public schemas/shared Calibrator Protocol không đổi; core không tự conform finish(list).

Giữ begin/add/finalize/apply/cancel/invalidate/reset như đề xuất, bổ sung:

```python
class RecalibrationMode(str, Enum):
    SETUP_CHANGED = "setup_changed"
    SAME_SETUP_RECALIBRATION = "same_setup_recalibration"

# Additional keyword on begin_calibration:
# mode: RecalibrationMode = RecalibrationMode.SETUP_CHANGED

def tick(self, *, now_ms: int) -> bool: ...
def restore_fallback(self, *, session_id: UUID, stream_id: UUID,
                     setup_token: str, state_version: int) -> bool: ...
```

HeadBaseline thêm state_version:int pin compatibility, độc lập version generation. SAME_SETUP chỉ nhận active baseline có binding exact; suspended fallback private, baseline property trả None trong collection/failure trước confirmation. restore chỉ cho failed/cancelled; không fallback→False; exact confirmation→valid và phục hồi snapshot cũ (generation không tăng); mismatch→invalidated và bỏ fallback. Malformed confirmation raises CalibrationInputError, không restore. Không có silent fallback, không generic transaction framework. Setup changed hoặc invalidate/reset loại cả active lẫn suspended references. New begin không carry pending fallback từ run trước.

Methods/properties thực tế:
- begin_calibration, add_sample, finalize_calibration, apply_calibration, cancel, invalidate, reset.
- tick safe ở mọi state, True chỉ khi collecting vừa timeout; caller chịu trách nhiệm gọi khi thiếu frames.
- restore_fallback như trên; không được gọi khi collecting/valid.
- config/state/baseline/buffered_samples/last_reason read-only properties; rejection_counts là defensive dict copy.

Config frozen và property không cho thay mid-run. Default config dùng stdlib, không dependency mới. now_ms cùng monotonic origin kể cả reset; now_utc aware được normalize UTC, không dùng làm deadline. Diagnostic rejected tính các input attempt bị reject, quality.accepted là candidates trong current bounded window; inliers/span/MAD/p90/half_shift là final quality, không nhầm tổng mọi samples từ đầu run.

add_sample validate strict UUID/version/frame_id/captured timestamps. Timestamp bằng/giảm hoặc duplicate IDs bị reject; malformed metadata raises input error. Expected model/detector errors đi qua no-signal caller tick/gap, không nhập count0 giả. apply pure/read-only, từ chối mismatch binding/invalid raw/no active baseline mà không mutate public signal hoặc tự thay lifecycle. Caller phải explicit invalidate trên setup/stream/session change; setup_token không nằm trong wire signal nên caller chịu trách nhiệm sự thật về setup.

Không đổi Head.calibrated, góc raw hoặc wire fields. Delta calibrated/reasons chỉ internal result; relative is None khi invalid/unavailable. Constructor khởi tạo UUID run bằng uuid4, không lấy wall clock hoặc chạy thread. Baseline generation chỉ tăng khi finalize thành công, reset không giảm.
