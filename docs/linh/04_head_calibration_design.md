# Task 3A — Head Calibration design (PROPOSED / DESIGN ONLY)

19/11/2026. Thiết kế Task 3A đã được duyệt cho core Task 3B với amendments bên dưới. Các phần API/BE1/Gaze/Behavior và 3C–3E vẫn là đề xuất chưa triển khai. Xem [contracts](05_head_calibration_contracts.md) và [test plan](06_head_calibration_test_plan.md).

## Audit repository

`linh`, tracking origin/linh, HEAD `1c2a19c5641c529d9ba9abe7a359862b5fdb8fa4`. Task 2B chưa commit: 3 modified + 5 untracked files, giữ nguyên baseline. Không stage/merge/fetch BE1. Git object origin/be1 được đọc tại `aca2af6e4f0dfb3f3ed564fd14605d468546410c`, không tuyên bố đây là HEAD live mới nhất.

| Source từ repository root | Existing contract/implementation |
|---|---|
| backend/app/modules/vision/head_adapter.py:8 | HeadAdapter.predict Protocol; matrix_to_angles:17; MediaPipeHeadAdapter:61, observe:128, predict:125, close:173 thật; một detect/observation, Euler RzRyRx, yaw principal ±90. |
| backend/app/modules/vision/frame_context.py:7 | FaceContext và HeadObservation:23 frozen containers, nested Head vẫn mutable; không identity tracking. |
| backend/app/modules/vision/service.py:14 | VisionService.process_frame:26 thật, DI adapter; raw calibrated=false, count unknown raises VisionFrameError:10; status:5 giữ scaffold. |
| backend/app/modules/vision/schemas.py:6 | Branch finite nullable angles; Head:13; VisionSignal:16 không có baseline/calibration_version. |
| backend/app/modules/vision/gaze_adapter.py:4; face_matching.py:1 | GazeAdapter Protocol; matching docstring; chưa có Gaze hoặc matching thật. |
| backend/app/modules/calibration/head_calibrator.py:5 | Calibrator Protocol.finish(samples:list[VisionSignal])->CalibrationResult, chưa thuật toán. Gaze file cùng Protocol thuộc Kha. |
| backend/app/modules/calibration/schemas.py:14 | CalibrationResult status not_started/collecting/valid/failed/invalidated/cancelled; baseline/quality nullable dict, version>=0. Begin:8 extends Command; Target:11, Progress:23, Run:31, Current:36. |
| backend/app/modules/calibration/service.py:7 | begin/current/target/finish/cancel đều unavailable; models docstring, repository chỉ giữ Session; router có routes nhưng chưa service thật. |
| backend/app/modules/behavior/ | head_detector, gaze_detector, fusion, smoothing, runtime_state chỉ docstrings; schemas.py:5 có BehaviorEvent.calibration_version. |
| backend/app/realtime/endpoint.py:8; coordinator.py:1 | linh WS NOT_IMPLEMENTED; coordinator docstring. schemas.py:12 Frame có cid/target_id tùy chọn. |
| backend/app/modules/sessions/service.py:7; schemas.py:30 | Service stubs; SessionSnapshot status/version/capabilities không phải calibration state. |
| backend/tests/calibration/ | Chỉ __init__.py; chưa calibration tests. Vision có observation/service/demo tests. |

Đã đọc toàn bộ các module trên và docs/contracts.md, architecture.md, module-ownership.md, implementation-status.md, docs/linh/01_mediapipe_head_adapter.md và 02_vision_service_integration_plan.md. Source ưu tiên hơn tài liệu scaffold; mục 11 tài liệu 02 mô tả Task2B thật, phần 2A là lịch sử. User xác nhận webcam manually verified; agent không đo camera hoặc physical accuracy. Backend regression audit: 92 passed, 1 skipped (chi tiết test plan).

BE1 read-only: calibration schemas/service giống linh (git diff origin/main origin/be1 cho calibration, realtime/schemas.py và sessions/schemas.py trống). BE1 sessions/service.py có build_snapshot, execute_lifecycle_command và lifecycle wrappers thật với ownership/version/dedup; capabilities vẫn false. StreamCoordinator.process_frame lọc frame_id/timestamp nhưng tạo placeholder face_count=0/angles null, không decode/call Vision thật; current_state_version chưa được dùng. Endpoint xác thực đầu kết nối, lấy version một lần, tạo stream UUID/Hello và bắt Exception trong frame loop. Chưa có Calibration integration hoặc stale-after-inference check hoàn chỉnh; không dùng placeholder BE1 làm sample.

## Mục đích và kiến trúc

Thiết lập reference cho người/setup hiện tại sau prompt ngồi tự nhiên hướng màn hình. Raw neutral không cần 0. Không sửa camera intrinsics, sai số model hay chứng minh đang nhìn màn hình/tập trung; không thay Gaze.

| Option | Đánh giá |
|---|---|
| A trong VisionService | Không chọn: trộn raw inference và session calibration state. |
| B component ngoài Calibration | Dễ test nhưng thêm nơi chứa state trùng module; không chọn. |
| C HeadCalibrationSession chuyên biệt trong shared Calibration | **Chọn**: Linh sở hữu Head core, DI config/clock, không DB, không sửa Gaze/shared Protocol. |
| D trong Session/Realtime | Huy sở hữu lifecycle/registry, không nên chứa thuật toán thống kê Head. |

Đề xuất file calibration/head_calibration.py, không generic manager. Demo/caller giữ component theo session/stream, serialize events; Huy sở hữu registry/auth/lifecycle/persistence tương lai. Model owner vẫn demo hoặc backend lifespan tương lai; calibration không tạo/close model. Kha giữ gaze_calibrator. Core độc lập khỏi BE1.

```mermaid
flowchart LR
 RGB --> A[observe]
 A --> V[VisionService raw VisionSignal]
 V --> C[HeadCalibrationSession: collect or apply]
 C --> D[Demo: raw and internal relative result]
 C -. future approved integration .-> B[Behavior with baseline version]
 H[Explicit user action and caller lifecycle] --> C
```

## State machine

Giữ status enum sẵn có: valid=CALIBRATED, not_started=UNCALIBRATED. Không nhầm calibration version với session state_version.

```mermaid
stateDiagram-v2
 [*] --> not_started
 not_started --> collecting: explicit begin
 valid --> collecting: explicit recalibrate / suspend or invalidate baseline
 failed --> collecting: explicit retry
 cancelled --> collecting: explicit retry
 invalidated --> collecting: explicit begin
 collecting --> valid: finalize passes all gates
 collecting --> failed: quality failure or deadline
 collecting --> cancelled: user cancel
 failed --> valid: explicit confirmed same-setup fallback
 cancelled --> valid: explicit confirmed same-setup fallback
 collecting --> invalidated: stream/session/setup changed
 valid --> invalidated: setup changed or lifecycle ended
 collecting --> not_started: reset
 valid --> not_started: reset
 failed --> not_started: reset
 cancelled --> not_started: reset
 invalidated --> not_started: reset
```

Begin tạo run UUID, pin session/stream/setup_token/state_version, clear buffer. Task 3B amendment: SAME_SETUP_RECALIBRATION treo baseline cũ, không áp khi collecting; SETUP_CHANGED bỏ baseline cũ ngay. Failure/cancel không tự rollback; chỉ restore_fallback với exact binding confirmation mới khôi phục cùng setup. Begin khi collecting là state error. Không auto retry/restart. Invalid frames reject, không reset deadline. Gap>1s xóa cửa sổ samples liên tục nhưng deadline giữ nguyên. Caller phải tick/finalize deadline ngay cả không có frame. Pause/break trong collecting cancel; baseline valid tạm ngưng apply, resume cùng setup/stream chỉ khi caller xác nhận không đổi, nếu không invalidate. Session/stream change invalidates; kết thúc dispose owner. Version đổi phải explicit lifecycle handling, không tự rebind. Reset không hồi sinh session đã đóng. Brief no-face/multiple/model errors không tự invalidate baseline valid, chỉ current output invalid; không reuse góc frame cũ.

## Sampling defaults — tunable engineering proposals, chưa scientific validation

| Config | Default | Lý do |
|---|---:|---|
| warmup_ms | 1000 | User ổn định sau prompt |
| sample_interval_ms | 100 | <=10Hz giảm frame correlation |
| min_samples / min_span_ms | 30 / 3000 | Đủ count và >=3s independent gates |
| timeout_ms | 12000 | Tính từ begin, kể cả warmup |
| max_gap_ms / max_buffer_samples | 1000 / 120 | Window liên tục, bounded memory |
| max_mad_deg / max_p90_abs_deg per axis | 2 / 5 | Jitter và motion |
| max_half_shift_deg | 3 | Chặn slow drift giữa nửa đầu/cuối |
| outlier_abs_deg / min_inlier_fraction | 8 / 0.8 | Spike resistance nhưng không cherry-pick đoạn nhỏ |
| max_abs_raw_yaw_deg | 75 | Tránh singular ±90, không attention threshold |

Eligible: cùng run/session/stream/version/setup, face_count=1, raw Head.valid=true, calibrated=false, ba góc finite, reasons không có error; uncalibrated được phép. Không yêu cầu Gaze/bbox để thu Head-only. Single face không chứng minh identity nếu đổi người.

Require frame_id tăng nghiêm ngặt trong stream; captured_at_ms tăng nghiêm ngặt (equal/backward reject), không đòi liên tục IDs. Clock sampling/span/timeout là caller monotonic_ms cùng origin, không processed_at-captured_at giữa clock khác nhau. Track last_seen sau identity/order gate kể cả frame invalid/throttled để chặn replay; interval áp lên accepted samples. Không interpolate missing frames. No-signal detector error là gap event/tick, không fabricate count=0.

## Baseline math và semantics

wrap(a)=((a+180) mod 360)-180, degree [-180,180). Theo axis, anchor a0 đầu window; unwrap ai=a0+wrap(ai-a0), reject cloud range>=180 (ambiguous branch). Yaw còn phải thỏa singular guard. Median provisional mj; joint inliers khi mọi |wrap(ai-mj)|<=8; require fraction>=0.8. Baseline bj=wrap(median(inliers unwrapped)), không average +179/-179 thành 0. Không iterate trimming đến khi đạt.

Trên inliers: min count/span; MAD=median(|wrap(ai-b)|); p90(abs residual) linear interpolation index=(n-1)*.9; median chronological half-window shift <=3 mỗi axis, mỗi half>=10 samples. Tất cả gates phải pass; quality lưu rejection counts. Stable off-screen posture vẫn có thể pass: cần user hướng dẫn, không giả có screen-attention verification.

Baseline immutable snapshot: run_id, generation version tăng mỗi successful finalize, session/stream/setup_token, yaw/pitch/roll, created_at UTC, count/span/quality, config snapshot và algorithm=euler_offset_v1. Active/invalidated ở owner; snapshot cũ không apply sau invalidation. Reset không giảm generation trong owner lifetime; owner mới dùng run UUID khác.

Delta_j=wrap(raw_j-baseline_j); pitch16-baseline9=+7. Đây là Euler component offset gần neutral, **không** rotation tương đối SO(3) chuẩn cho combined rotations lớn. VisionSignal không có matrix, không giả R_baseline^-1 R_current. Nếu cần exact rotation phải propose internal input riêng sau review.

Giữ public Head/VisionSignal raw semantics, calibrated=false như Task2B. apply trả internal CalibratedHead(raw copy, relative_deg, baseline id/version, calibrated/reasons riêng). Internal calibrated=true chỉ current raw valid + baseline active/context đúng; remove uncalibrated chỉ trong internal result, không sửa raw. Invalid/no baseline→relative=null; raw valid giữ nguyên. Public schema không mang cả raw/delta/version, vì vậy 3D phải team duyệt transport/semantics trước set public calibrated=true; không âm thầm overwrite góc bằng delta hoặc thêm wire literal.

## Recalibration, Gaze và open dependencies

Quay đầu, dịch ghế, đổi working posture, laptop angle hay camera move đều có thể đổi pose; pose alone không xác định nguyên nhân. User explicit setup changed→invalidate→explicit begin. Camera device/resolution/orientation/coordinate convention change là event đáng tin để invalidate; pose jump không đủ. Không automatic drift learning, không normalize sustained distracted posture; camera move không báo event có thể không phát hiện được.

Head và Gaze calibration/version độc lập, Head không bật Gaze/fusion. Behavior cần raw+delta/valid/quality/version/time/gap events, không đồng nhất pose deviation và concentration. Huy chốt registry/auth/dedup, live version before/after inference, lifecycle và persistence sau này. Kha chốt Gaze result mapping/matching/crop/fusion eligibility; Trang chốt prompt/progress/retry/setup-change UI.

Task 3B đã triển khai core theo clock policy, Euler offset/domain, internal-only result và defaults đã duyệt (vẫn chưa scientifically validated); chính sách fallback theo amendment thay retire-old-baseline vô điều kiện. Trước 3D/3E cần raw/delta wire semantics/version transport, neutral target_id, calibration ready/running, pause/reconnect và baseline/quality dict keys. Không dùng SupportState.capabilities làm proof calibration.


## Task 3B — actual implementation status

Đã có `backend/app/modules/calibration/head_calibration.py` và 69 deterministic tests trong `backend/tests/calibration/test_head_calibration.py`. Core không có model inference, wall-clock calls, background timer/thread, server, DB hoặc demo. Chưa có 3C/3D/3E.

Mode mặc định SETUP_CHANGED, không silent fallback. SAME_SETUP_RECALIBRATION yêu cầu active baseline khớp exact session/stream/setup/state_version. Khi collecting baseline property=None; thành công thay snapshot mới và tăng generation. Thất bại/hủy giữ private suspended fallback, apply vẫn unavailable. Caller gọi restore_fallback xác nhận exact binding; mismatch hủy fallback và invalidated. Compatibility state_version hiện là equality nghiêm ngặt, không tự suy compatible sau lifecycle changes. Invalidate/reset xóa cả fallback; begin mới cũng bỏ fallback cũ chưa restore. Reset không giảm generation hoặc reset monotonic origin. Không tự restore khi không biết setup còn hợp lệ.

Caller tick(now_ms) xử lý deadline không có frames, không background scheduler. Finalize reject stale final window nếu last sample gap>max_gap dù chưa có frame mới. Gap clearing và rolling bounded buffer không đổi deadline. Config kiểm cả count và span achievable trước deadline với interval, capacity và gap constraints. Yaw guard áp cả collect/apply để không xuất Euler deltas tại vùng singular đã loại.

Raw public Head/VisionSignal không mutate; internal CalibratedHead.raw là deep copy, relative_deg riêng. Frozen baseline/config/quality snapshot; không có continuous learning. Euler offsets gần reference không phải exact SO(3) relative rotation. Physical-angle/attention performance chưa được đo.

Verification: Calibration **69 passed**; full backend **161 passed, 1 skipped**, một Starlette/AnyIO deprecation; pip check/import checks PASS. Không chạy webcam/model thật, không stage/commit/push. Task 2B source/tests giữ nguyên theo hash audit.
