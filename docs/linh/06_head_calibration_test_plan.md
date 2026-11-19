# Task 3A — testing, evaluation và roadmap PROPOSED

> **Current behavior:** demo tự finalize khi tất cả core quality gates đạt. Các phần manual-S và diagnosis bên dưới là lịch sử trước bản sửa; xem mục Automatic finalization cuối tài liệu. Không cần bấm S để thành công.

19/11/2026. Matrix ban đầu là kế hoạch Task 3A; Task 3B core/tests đã thực hiện theo amendments và kết quả ở cuối tài liệu. Manual demo và 3C–3E chưa thực hiện. [Design](04_head_calibration_design.md), [contracts](05_head_calibration_contracts.md).

## Baseline thực tế

Đã chạy từ checkout linh bằng environment sẵn có của dự án nguồn, PYTHONDONTWRITEBYTECODE=1; không sửa environment/source:

```powershell
# $python trỏ đến interpreter đã cài dependency backend và Vision.
& $python -B -m pytest -p no:cacheprovider backend/tests -q
```

Kết quả thực: **92 passed, 1 skipped**, 1 Starlette/AnyIO DeprecationWarning. Đây là tests Task2B/scaffold, không phải Calibration chưa triển khai. Smoke model thật opt-in skipped. Không chạy webcam/model thật ở Task3A; user xác nhận demo đã manual verified, chưa có số liệu physical-angle accuracy. Không stage/commit baseline Task2B.

## Deterministic tests cho 3B — chưa viết/chạy

Synthetic VisionSignal, fake monotonic/UTC clocks và scalar angles, không cần camera/model/DB/network. Assertions gồm state, reasons/counters, raw deep equality và baseline version. Không mock thuật toán thống kê đang cần kiểm chứng.

| Case | Expected checks |
|---|---|
| Neutral nonzero ổn định | >=31 samples/span>=3s sau warmup, yaw5/pitch9/roll-2 cộng noise cố định; baseline gần median, không ép zero. |
| Valid uncalibrated | Head.valid=true/calibrated=false/reason uncalibrated eligible; Gaze invalid không chặn. |
| No face / multiple | Reject count0/2; không fabricated angles; brief invalid không invalidate baseline valid; collecting không tăng count. |
| Model/detector errors | No-signal path qua caller gap/tick, không fake count0; deadline vẫn failed khi không frames. |
| Null/NaN/Inf | Reject invalid raw hoặc forged model_construct nonfinite, không contaminate buffer. |
| Excess motion và drift | Fail MAD/p90 hoặc half-shift dù median nhỏ; không chọn đoạn đẹp để normalize movement. |
| Outlier resistance | <=20% isolated spikes, inliers stable pass; >20% fail; joint axis inliers và count/span sau trimming. |
| Insufficient | N29, duration<3s hoặc inlier-span thiếu fail dù prefilter count đủ. |
| Warmup/gap/memory | Không nhận first1s; gap>1s clear window nhưng không deadline; bounded buffer<=120. |
| Timestamp/frame identity | Duplicate/lower frame IDs, equal/backward captured timestamps reject; frame ID gaps allowed; throttling<=10Hz; last_seen chặn replay invalid frames. |
| Clocks | now_ms regression input error; wall clock jump không đổi deadline; exact deadline fails trước quality. |
| Cancel/timeout/retry | Cancel clear buffer, retry explicit new run UUID; timeout no auto restart, no frames vẫn timeout bằng caller tick. |
| Recalibration | SAME_SETUP treo old baseline, failed retry chỉ restore sau explicit exact confirmation; SETUP_CHANGED không restore; success version++; không trộn samples qua runs. |
| Reset | Clears run/buffer/baseline; không giảm version; repeat safe; disposed session không reset để reuse. |
| Session/stream/setup/version | Mismatch collecting invalidates; apply mismatches no delta; caller setup change invalidates; no silent rebind. |
| Angular math | Roll +179/-179 median gần ±180, không0; wrap +179→-179 = +2; exact180→-180; yaw near±90 rejects. |
| Relative semantics | Baseline pitch9,current16→+7; neutral delta0; compound rotation không khẳng định Euler offsets=SO(3). |
| Raw integrity | Không mutate VisionSignal/Head; invalid raw không valid hóa; valid raw no baseline giữ raw valid, relative None; không stale old delta. |
| Schema compatibility | Serialize VisionSignal before/after identical; no added wire fields; existing Protocol/routes/model status giữ nguyên. |
| Lifecycle/ownership | Pause cancels collecting, disconnect invalidates, session end dispose; serialized concurrency caller boundary, component không close model. |
| Config | Strict integer/no bool, impossible timeout/count/span, threshold NaN/nonpositive, invalid UUID/setup và naive UTC fail input validation. |

Test exact threshold và epsilon above, even/odd medians, half-window splitting, repeated finalize/state errors, terminal cancellation và invalidation idempotency. Frozen baseline không chứa mutable samples. Internal copied raw Head có thể mutable cho consumer nhưng không được sửa original.

## Manual webcam plan — chưa thực hiện

1. Camera cố định, đủ sáng, một người. Prompt ngồi tự nhiên hướng màn hình; explicit begin, progress/warmup/rejections, finish/cancel. Hiển thị LOCAL DEMO, raw và relative riêng, không claim attention.
2. Giữ neutral, quay trái/phải/lên/xuống/nghiêng rồi về neutral; baseline không drift khi quay hoặc giữ posture lâu. Residual gần0 chỉ là consistency với reference, không chứng minh góc vật lý0.
3. Che camera/ra ngoài/two faces: không nhận samples, không hiện measurement cũ; timeout/retry explicit. Test model failure riêng, không nhầm no_face.
4. Đổi góc laptop/camera, bấm setup changed→invalidate→begin mới; so baseline raw trước/sau. Thử dịch ghế/working position riêng; không suy camera moved từ pose jump.
5. Đổi camera/resolution/reconnect/session: không silent reuse baseline. Pause/resume kiểm theo policy được Huy duyệt. Cancel/reset kiểm resource cleanup.
6. Lặp ít nhất3 lần/setup, nhiều users/setup sau consent; log config/algorithm/model versions, aggregate quality/count/span/time và reject reasons, không lưu/upload webcam mặc định.

Functional metrics: completion rate/time, repeatability baseline, false reject neutral, false accept intentional motion, lifecycle correctness. Physical-angle accuracy cần independent measured reference/rig và uncertainty; residual/repeatability không đủ. Không tuyên bố experimentally validated performance. Tuning defaults qua dev users/setups, sweep config, khóa trước held-out users; không biến engineering values thành scientific attention thresholds.

## Roadmap — cần approval riêng từng task

| Task | Scope/files PROPOSED | Dependencies / acceptance | Out of scope / approval |
|---|---|---|---|
| 3B | calibration/head_calibration.py; tests/calibration/test_head_calibration.py; docs | Duyệt state/config/internal results; deterministic collector/math/apply; test matrix core và Task2B regression pass | Không demo/DB/API/BE1/Vision mutation. User review Task3A và yêu cầu3B trước code. |
| 3C | backend/demos/head_calibration_webcam.py; tests/calibration/test_head_calibration_demo.py | 3B accepted; begin/finalize/cancel/reset/recalibrate controls, raw/relative UI, cleanup tests và manual verification | Không Gaze/Behavior/server; user duyệt local demo flow và Task3C. |
| 3D | Existing calibration/head_calibrator.py adapter hoặc internal integration chỉ khi consumer rõ; tests/docs | Chốt raw/delta transport, calibration version và result mapping; core+demo accepted, raw VisionService contract giữ nguyên | Không tự đổi wire semantics; Huy/Kha review shared contract, user duyệt implementation. |
| 3E | Huy phối hợp calibration service, Session/Realtime integration boundaries | Registry/auth/dedup/live version checks trước/sau inference, disconnect/session end, DTO mapping và integration tests | Integration plan/approval riêng; không tự merge/cherry-pick BE1. Persistence chỉ khi được yêu cầu riêng. |

## Questions cần team quyết định

- User/Linh: Euler offset near-neutral và yaw guard có phù hợp? Defaults 30samples/3s/12s và retire-old-baseline ngay recalibrate có được duyệt?
- Huy: calibration ở ready/running, run ownership, pause/resume/stream reconnect, live version sau inference, timeout scheduler khi không frames và registry disposal?
- Kha: Head/Gaze baseline/version/quality độc lập, shared result keys và fusion eligibility; Head calibrated không chứng minh Gaze ready.
- Trang: prompt/progress/cancel/retry/setup changed UI, cách diễn đạt không hứa screen-attention detection.
- Team: paired internal raw+relative context hay approved schema extension? neutral target_id/Run.steps? baseline/quality JSON layout và retention?

Đề xuất bước kế tiếp: review ba tài liệu rồi yêu cầu rõ **3B — core logic + deterministic tests**. Không tự bắt đầu, stage/commit/push/PR.


## Task 3B — tests executed

File mới: `backend/tests/calibration/test_head_calibration.py`, 69 test cases. Bao gồm deterministic no-model/no-camera/no-DB signals, actual median/quality math, count/span boundaries và sau trimming, exact MAD/p90/half-shift thresholds, p90 linear interpolation, angular wrap/ambiguity, finite/NaN/null policy, warmup/throttle/dedup/gap/bounded storage, no-frame timeout, cancel/reset/retry/version, no raw mutation, config validation. Fallback coverage: success atomic replace, failed/cancelled/timedout explicit restore, no-confirmation remains unavailable, each session/stream/setup/version mismatch blocks restore, setup change cannot restore, suspended baseline not applied. Test chặn time.time/time.monotonic/thread.start để kiểm core không tự gọi clock/thread.

PowerShell từ repository root; $python là interpreter environment sẵn có (đã dùng environment của dự án nguồn, không thay environment/source cũ):

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
& $python -B -m pytest -p no:cacheprovider backend/tests/calibration -q
& $python -B -m pytest -p no:cacheprovider backend/tests -q
& $python -B -m pip check
& $python -B -c "from backend.app.modules.calibration.head_calibration import HeadCalibrationSession; from backend.app.modules.vision.service import VisionService; print('Imports PASS')"
git diff --check
```

PASS: 69 Calibration cases; 161 full-backend cases (bao gồm Vision hiện có và scaffold); pip check không broken requirements, imports và diff check đạt. SKIPPED: 1 model smoke opt-in. Một Starlette/AnyIO DeprecationWarning, không code failure. FAIL: không có ở final run. BLOCKED: không có cho core; webcam/accuracy evaluation ngoài scope, chưa thực hiện. Không có cấu hình lint backend được dùng, không cài tooling mới.

Đã đọc toàn bộ core/tests mới và audit diff. Hash snapshot xác minh Task 2B và mọi source/test hiện có không thay đổi; chỉ thêm core/test và sửa đúng ba tài liệu 3A. Không stage/commit/push, không 3C/3D/3E. Bước kế tiếp đề xuất user review core, sau đó yêu cầu 3C local demo với explicit recalibration/fallback confirmation UI; chưa bắt đầu.


## Task 3C — actual local demo implementation (manual verification pending)

Files: `backend/demos/head_calibration_webcam.py`, `backend/tests/calibration/test_head_calibration_demo.py`. Không sửa HeadCalibrationSession core, config thresholds, VisionService hoặc public schemas. Không có API/DB/BE1/Gaze/Behavior integration, chưa 3D.

Pipeline thật: VideoCapture BGR → RGB → VisionService.process_frame → raw VisionSignal → HeadCalibrationSession.add_sample/apply_calibration → internal CalibratedHead → preview không mirror + side panel. DemoCalibration chỉ điều phối keyboard/lifecycle/clock; không tính baseline/quality lần hai. Model/camera do main sở hữu và cleanup; VisionService mượn adapter. IDs synthetic, state_version=0, setup_token local. Không network, persistent session, lưu/upload frames hoặc tải model tự động.

### Local prerequisites và PowerShell

Từ repository root của checkout linh. Cần environment có requirements-dev.txt và requirements-vision.txt. Provision model cục bộ tại `backend/models/face_landmarker.task` (binary không commit). Không cần FastAPI hoặc DB.

```powershell
& .\backend\.venv\Scripts\python.exe -m backend.demos.head_calibration_webcam --model backend/models/face_landmarker.task
# Camera khác:
& .\backend\.venv\Scripts\python.exe -m backend.demos.head_calibration_webcam --camera 1 --model backend/models/face_landmarker.task
```

Nếu environment/model hiện vẫn nằm trong project nguồn ở thư mục sibling FocusStudy_HMI-main, có thể dùng nguyên chúng từ checkout Git, không cần copy:

```powershell
& ..\FocusStudy_HMI-main\backend\.venv\Scripts\python.exe -m backend.demos.head_calibration_webcam --model ..\FocusStudy_HMI-main\backend\models\face_landmarker.task
```

Chỉ chạy các lệnh này từ repository root mới, không chạy từ project nguồn thiếu module demo.

### Keyboard controls (focus cửa sổ OpenCV; hoa/thường đều được)

| Key | Actual behavior |
|---|---|
| B | Begin/retry fresh ở not_started/failed/cancelled/invalidated; không silently bỏ baseline valid. B sau failed same-setup bỏ pending fallback để bắt đầu fresh. |
| S | **Finalize thủ công**, thêm so với suggested controls. Core quyết định quality/count/span; không fake success hoặc thay threshold. |
| C | Cancel collecting. Baseline đang suspended không tự restore. |
| R | SAME_SETUP_RECALIBRATION, chỉ khi baseline active và exact binding khớp; treo baseline cũ trong khi thu mẫu. |
| N | User xác nhận setup changed: invalidate active/fallback, đổi setup_token, explicit begin mới. Dùng được khi đang collecting. |
| F | **User xác nhận setup thực sự không đổi** để restore eligible fallback sau failed/cancelled same-setup run; core kiểm exact session/stream/setup/version. Không bấm nếu không chắc setup. |
| X | Reset active/fallback/buffer; generation counter vẫn theo core. |
| Q | Quit; release camera, close model và OpenCV windows. |

Controls sai state hiển thị Control rejected, không crash. Không auto begin/finalize/retry hoặc fallback restore. Demo không biết laptop/camera thật có bị dịch chuyển hay không; F/N là lựa chọn của user, không phải nhận định của model.

### Manual acceptance steps

1. Chạy demo, kiểm raw yaw/pitch/roll, validity/face_count, Gaze unavailable; lúc đầu relative là --, state not_started.
2. B: ngồi tự nhiên hướng màn hình, giữ ổn định. Warmup mặc định1s, sampling<=10Hz; cần >=30 eligible samples **và >=3s sample span**. Với cadence100ms thường cần >=31 samples, elapsed khoảng>=4s kể từ B (warmup+span). Collection age trên UI không phải actual accepted inlier span. Nhấn S khi đã đủ; core có thể fail nếu thiếu span/inliers hoặc motion. Deadline12s, không tự giảm thresholds cho demo.
3. Valid: kiểm baseline/version/quality và relative riêng; neutral residual gần0 là consistency check, không chứng minh vật lý0 hoặc attention. Raw vẫn unchanged/calibrated=false. Turn/tilt rồi về reference; không drift baseline.
4. R rồi C hoặc S sớm để fail: relative unavailable, old baseline không tự quay lại. Chỉ F nếu chắc cùng setup; R thành công thay snapshot và tăng generation. N rồi fail/cancel không được restore old baseline.
5. No-face/multiple/invalid pose không cho relative hợp lệ, panel giữ reasons. Controlled VisionFrameError xóa signal/result cũ, tick vẫn chạy; no signal tới deadline gây failed timeout. Camera read failure hiển thị preview đen, raw/relative --, invalidate active/suspended baseline. Khi frames trở lại tạo stream UUID mới, user cần B. Không tự nối baseline qua gap camera. Nếu dimensions thay đổi invalidate setup và đợi B, không tự calibrate.
6. Q/invalid camera/missing model đều kiểm cleanup và thông báo. Chưa chạy manual webcam trong Task3C; user thực hiện trước commit.

UI hiển thị buffered eligible samples (buffer bị core clear sau finalize), rejected attempts, warmup/deadline, current core reason, baseline angles/generation, successful inlier span/MAD/p90/half drift và current relative eligibility. Không tính các quality metrics riêng bên demo. Panel wrap theo glyph widths, preview tối đa640×480; synthetic valid-state preview đã render/xem, kích thước1210×668. Ảnh QA chỉ là màu tổng hợp, không camera frame.

### Automated verification

Chạy bằng Python environment sẵn có, PYTHONDONTWRITEBYTECODE=1, không tạo cache/bytecode tại source:

```powershell
& $python -B -m pytest -p no:cacheprovider backend/tests/calibration/test_head_calibration_demo.py -q
& $python -B -m pytest -p no:cacheprovider backend/tests -q
& $python -B -m backend.demos.head_calibration_webcam --help
& $python -B -c "from backend.demos.head_calibration_webcam import DemoCalibration; print('Import PASS')"
& $python -B -m pip check
git diff --check
```

Tests dùng core/VisionService thật, mocked detector/camera; không model/hardware/server/DB mandatory. Cover CLI, transitions, fallback confirmation, raw immutability, actual pipeline đến valid, state/progress/render geometry, unstable posture, count0/2, timeout khi VisionFrameError, no stale measurements/camera recovery/new stream, dimensions change và resource cleanup. Một test xuyên pipeline ban đầu fail vì fake capture clock tạo timestamp trùng; đã sửa fixture timestamps tăng theo contract, không đổi thuật toán để pass.

Kết quả cuối: demo tests **25 passed**; backend **186 passed, 1 skipped** (smoke model opt-in), 1 Starlette/AnyIO DeprecationWarning. Imports/CLI/pip check/diff checks PASS. Không có FAIL/BLOCKED cho automated demo. Webcam/model thật chưa được agent kiểm chứng; chưa có calibration physical accuracy evaluation.

### Deviations/limitations

Thêm S finalize explicit thay vì tự finalize dựa vào một progress threshold; tránh duplicate quality/statistics ở UI. Config vẫn nguyên defaults Task3B. Demo giả định camera.read trả về; nếu driver block lâu thì tick/keyboard cũng bị block, chưa thêm thread/timeout backend-specific. Camera frames quay lại dùng capture object hiện tại; nếu device không phục hồi, Q rồi chạy lại. Phiên bản model thật và thao tác vật lý cần user xác minh. Euler offsets không exact SO(3), pose không phải gaze/attention; baseline không được tự học posture kéo dài. Panel có thể lớn trên màn hình nhỏ; synthetic QA không thay manual UI check. Không thay đổi core hoặc các demo trước đó. Chưa stage/commit/push; chờ manual verification, không tự bắt đầu3D.


## Task 3C diagnostic follow-up — timeout/sample collection

### Verdict and evidence boundary

**Root cause of the user's real webcam failure: UNKNOWN.** Observed Head.valid=true, face_count=1, finite angles, failed/timeout, rejects162 and cleared0/30 do not contain per-reason runtime history. No webcam inference was run by the agent. Do not infer that all162 attempts were invalid or that no samples were ever accepted.

**PROVEN:** core clears its buffer on timeout; the old panel kept increasing collection age after terminal failure; finalize was and remains manual S, so even an entirely stable eligible stream times out without S before deadline. **SUSPECTED only:** missing/late S, yaw guard or other eligibility issues in the real run. Finite valid Head is not sufficient: core additionally rejects abs(yaw)>75, calibrated=true, incompatible reasons, count!=1, and ordering problems. No runtime evidence selects one of these causes.

### Source trace (current checkout; paths from repository root)

- `backend/demos/head_calibration_webcam.py::DemoCalibration.__init__:28`: synthetic session/stream UUIDs, setup_token, state_version=0; not persistent sessions.
- `DemoCalibration.handle_key:131`: B invokes core.begin_calibration with the same binding and monotonic key-event time; B does not infer pose or finalize. R/N use their explicit modes. S calls finalize with UTC audit timestamp.
- `main:268`: BGR→RGB→real VisionService, frame_id increments each captured frame even when VisionFrameError occurs; captured_at_ms uses wall-clock Unix ms, so real clock regression can cause out_of_order rejections. Read discontinuity creates new stream, dimensions change invalidates setup; neither is silently merged.
- `vision/service.py::VisionService.process_frame:26`: strict UUID/int validation; observe once; output keeps metadata, raw calibrated=false. Unknown detector count raises VisionFrameError without fake Signal. `vision/head_adapter.py::MediaPipeHeadAdapter.observe:128` obtains pose/count/context from one detect; matrix_to_angles:17 returns finite Euler angles, predict delegates to observation.
- `calibration/head_calibration.py::begin_calibration:189`: pin binding, clear history, start deadline at supplied now_ms. `add_sample:243`: tick first; mismatch invalidates; duplicate frame_id or non-increasing captured timestamp rejected; gap>1000ms clears window; warmup1s; raw eligibility; sample interval100ms; append immutable scalar sample. `_angles:231` includes yaw guard independent of raw Head.valid.
- `head_calibration.py::tick:217` uses the same caller monotonic clock origin as B/update, not captured_at_ms. At first update/tick >=begin+12000 it sets failed/timeout; `_fail:225` clears samples. No frames still expire via demo.update:60 calling tick. S is only in handle_key, never automatic.
- `head_calibration.py::finalize_calibration:271`: deadline, stale-gap, count, inlier span, outlier/MAD/p90/half-drift gates. Success activates baseline; failure retains explicit reason but clears samples. None of these gates were changed in this diagnosis.
- Old panel used now_ms-started_ms in every state, hence 28.6s could be time since B while failure had happened earlier. It did not prove collection continued for28.6s. Actual expiration detection can be later than12s if camera/inference blocks; only runtime logs establish the exact detection instant.

### Existing diagnostics capability

| Condition | Core diagnostic before UI fix | Limitation |
|---|---|---|
| Warmup | warmup counter | Old UI showed only total |
| Sampling rate | throttled counter | Normal at FPS>10, not invalid pose |
| Invalid raw Head | invalid_measurement counter | Combines invalid/count/calibrated/reasons/nonfinite/yaw guard |
| Duplicate/out-of-order IDs or captured timestamp regression/equality | out_of_order counter | Not split into separate timestamp vs frame causes |
| Session/stream/version mismatch | invalidated, binding_changed | Not counted as ordinary sample rejection |
| Stream/setup/camera invalidation | state + caller reason | No calibration resumes silently |
| Gap window clearing | no dedicated core counter | Old samples discarded, old UI hid history |
| Timeout | failed/timeout | Replaces last_reason; buffer cleared |
| Too few samples/span or unstable pose | finalize reason insufficient_samples/insufficient_span/unstable etc | Only evaluated when S/finalize actually runs |

### Deterministic reproduction results (not runtime counts from user)

B at monotonic0, valid nonzero Head(5,9,-2), one face, timestamps/frame IDs increasing; S called at first point satisfying count/span. Variable latency uses repeating40/85/150/55/210ms steps. Intermittent invalid schedule uses67ms steps and count0 each fifth frame.

| Schedule | First accepted ms | Finalize ms | Accepted N | Span ms | Reject counters |
|---|---:|---:|---:|---:|---|
| 10FPS | 1000 | 4000 | 31 | 3000 | warmup9 |
| 15FPS | 1000 | 4867 | 30 | 3867 | warmup14, throttled29 |
| 30FPS | 1000 | 4000 | 31 | 3000 | warmup29, throttled60 |
| Variable latency | 1040 | 6175 | 30 | 5135 | warmup8, throttled19 |
| Intermittent invalid | 1072 | 5896 | 30 | 4824 | warmup14, invalid_measurement15, throttled29 |

All finalize VALID before12s. No sample-interval/deadline incompatibility demonstrated in these schedules.15FPS sampling every second frame gives ~133ms, so 30 samples can pass with span3867ms rather than exactly3000. This is expected throttling, not loss of all eligibility. Very long latency/gaps can still make collection fail legitimately.

Second reproduction:10FPS stable with no S →110 accepted from1000 to11900ms, span10900ms, warmup9 rejects. At12000ms timeout→buffer0; at28600ms old UI still displayed28.6s. This demonstrates how buffer0 can coexist with many accepted samples. Third reproduction yaw80 (still raw valid/finite)→0 accepted, warmup9 + invalid_measurement110, then timeout; only a possible scenario, not asserted as the user's cause.

### Minimal correction and observability

Core/thresholds/VisionService/public schemas unchanged. Demo now:
- Freezes collection age at the actual detected terminal event; late tick can show >12s once and stays frozen (does not falsify blocked-loop timing).
- Honors add_sample return value, retains accepted_total/peak_buffered and the last nonempty window count/span after core clears it. Current buffer0 is still reported honestly. The diagnostic deque mirrors only observed core buffer length, does not decide eligibility/finalize or duplicate baseline statistics.
- Shows warmup/throttled/invalid_measurement/out_of_order breakdown, window-clear events and no-signal counts. Window clear telemetry tracks observed trimming beyond normal maxlen eviction; core invalidation reason distinguishes lifecycle clears. Last window span is candidate span before statistical trimming, not a quality-pass guarantee.
- Adds optional --diagnostics: stdout JSON once/second, no images/files/network. Includes per-reason counts, accepted/window history, last rejected Head values/flags/reasons, current frame_id/captured_at_ms, binding match flags and frame error. Last rejected Head may describe warmup/throttle as well as invalidity; combine it with counters, do not assume its pose caused all rejections.
- Keeps S manual and makes that fact explicit in timeout/help text. No auto-finalize or weaker thresholds.

Regression test `test_terminal_collection_age_stops_at_timeout` was run before correction and FAILED, then passed after fix. Added parameterized FPS/latency/invalid tests, preserved pre-clear history, yaw guard example, gap visibility, merged order-counter behavior, CLI diagnostics JSON test.

### Manual retest from repository root

Using the existing sibling environment/model, without copying or downloading:

```powershell
& ..\FocusStudy_HMI-main\backend\.venv\Scripts\python.exe -m backend.demos.head_calibration_webcam --model ..\FocusStudy_HMI-main\backend\models\face_landmarker.task --diagnostics
```

B once, watch warmup then Accepted total and current window rise. Throttled increasing is expected at high FPS. Wait for >=30 buffered samples AND candidate span>=3000ms, then S before12s; quality can still reject actual instability/outliers. Do not wait for automatic success. If failure persists, return the stdout JSON from B through failure plus whether/when S was pressed; no image recording needed. These aggregates are required to identify actual rejection cause and whether samples were ever accepted. High invalid_measurement count requires last rejected Head angles/flags/reasons (in particular yaw vs75 guard); high out_of_order requires frame/capture timeline. No automatic calibration performance claims.

### Final verification

```powershell
& $python -B -m pytest -p no:cacheprovider backend/tests/calibration -q
& $python -B -m pytest -p no:cacheprovider backend/tests/vision -q
& $python -B -m pytest -p no:cacheprovider backend/tests -q
& $python -B -m backend.demos.head_calibration_webcam --help
& $python -B -c "from backend.demos.head_calibration_webcam import DemoCalibration; print('Import PASS')"
git diff --check
```

PASS: Calibration105; Vision88 with1 skipped; full backend197 with1 skipped; import/CLI/whitespace checks. One Starlette/AnyIO DeprecationWarning. No final automated FAIL. Real runtime cause remains UNKNOWN pending retest diagnostics; model smoke still skipped. Only existing uncommitted Task3C demo/tests/docs updated, no stage/commit/push or3D.


## Automatic finalization — current behavior

### Root cause and scope

Runtime mới xác nhận accepted_total=86, peak=86, last window86/10860ms, không buffer clear, reject phần lớn warmup/throttling; không còn bằng chứng cho giả thuyết toàn bộ Head bị reject. **PROVEN control-flow cause:** demo cũ chỉ gọi finalize qua S, không tự đánh giá quality hoặc activate baseline khi count/span đủ, nên không bấm S trước deadline vẫn dẫn đến timeout. Tuy nhiên86 samples/10860ms không chứng minh chúng pass MAD/p90/drift/outlier gates; không có toàn bộ góc thực tế để kết luận baseline ấy sẽ thành công.

### Minimal internal core API

`HeadCalibrationReadiness` (frozen internal result): ready, reason, samples, span_ms (candidate span), quality (HeadQuality khi đạt). `HeadCalibrationSession.check_readiness(now_ms=...)` read-only: không đổi state, baseline, version, buffer, counters, hoặc monotonic high-water mark; reject invalid/regressing now_ms. Deadline/gap/count/angular ambiguity/outliers/inlier count/inlier span/MAD/p90/half-shift đều được kiểm.

Core `_evaluate_window` chứa chính thuật toán trước đây trong finalize. finalize và readiness dùng chung evaluator; không có thuật toán stability/baseline thứ hai ở demo. Thresholds, gate order, failure semantics của public core finalize, raw contracts và wire schemas giữ nguyên. Readiness không phải activation token và không tự expire; caller vẫn tick. Finalize đánh giá lại cùng window/time trước activate; caller demo serialized nên không có mutation giữa check/finalize. Không background task.

### Demo lifecycle

B/R/N vẫn explicit begin. Sau mỗi sample attempt, demo đọc readiness. **Chỉ khi sample mới được core chấp nhận, readiness.ready=true, và run chưa finalize** mới gọi finalize một lần. Chưa đạt count/span/quality→giữ collecting, tiếp tục thu và hiển thị reason; timeout vẫn12s, tick trước auto-readiness nên deadline thắng. Khi không có signal hoặc current sample invalid, không auto-activate trên old measurement. Thành công→valid, baseline generation tăng một lần, raw Head vẫn calibrated=false và góc raw không đổi. Cancel/reset/setup-change/fallback policies giữ nguyên; begin mới reset guard. Không restore fallback tự động.

S nay là optional readiness/debug check: chưa ready thì chỉ hiển thị reason và tiếp tục collecting, không dùng finalize để thử rồi failed. Nếu đã finalized thì S không gọi lại. S tại deadline cũng tick→failed/timeout. Core finalize trực tiếp vẫn giữ chức năng failure kiểm chứng trước đây cho callers/tests; demo chủ động tránh terminal attempt trước khi ready.

Panel/JSON phân biệt total accepted, current eligible buffer, last nonempty candidate count/span, quality-readiness reason, baseline quality/inlier span và remaining time. Count/span không được gọi là quality pass. Sau success core clear buffer nhưng last-window evidence giữ nguyên. Gặp unstable kéo dài có thể vẫn timeout theo gates hiện tại; không giảm thresholds hoặc tự chọn cửa sổ khác để ép thành công.

### Files changed in this fix

- `backend/app/modules/calibration/head_calibration.py`: thêm internal readiness và tách evaluator dùng chung.
- `backend/demos/head_calibration_webcam.py`: readiness-gated auto-finalize, at-most-once guard, S safe check, labels/JSON.
- `backend/tests/calibration/test_head_calibration.py`: purity, shared-gate parity, deadline/clock tests.
- `backend/tests/calibration/test_head_calibration_demo.py`: auto success, insufficient span, unstable→stable, timeout, deadline priority, no duplicate finalization và new-run generation.
- Tài liệu này: latest behavior/manual instructions. Không sửa teammate modules, VisionService hoặc public schemas. Task3C vẫn chưa commit/push.

### Retest (PowerShell, from Git checkout root)

```powershell
& ..\FocusStudy_HMI-main\backend\.venv\Scripts\python.exe -m backend.demos.head_calibration_webcam --model ..\FocusStudy_HMI-main\backend\models\face_landmarker.task --diagnostics
```

Bấm B một lần, ngồi tự nhiên hướng màn hình và giữ ổn định. Không cần S. Sau warmup1s, sample count/span tăng; readiness thường chuyển insufficient_samples→insufficient_span→ready nếu thực sự ổn định, rồi SUCCESS/valid tự động. Thời gian synthetic ổn định khoảng4–6s tùy cadence, không cam kết cho webcam thật. R tự finalize theo cùng gates; F vẫn cần explicit confirmation sau failed/cancelled same-setup run. N không giữ fallback cũ. Nếu timeout, gửi JSON quality_readiness + rejected + last_window để biết gate chưa đạt; không suy chất lượng từ count đơn thuần.

### Verification

Readiness được kiểm bằng deepcopy state trước/sau và so quality/reason với finalize cùng dataset. Tests cũ timeout với stable stream đã đổi sang accepted-but-unstable stream vì stable stream nay phải tự thành công; các tests core failure không bị thay đổi để nới gates. Spy chứng minh finalized đúng1 lần/run kể cả nhiều frames sau valid, bấm S, và2 lần tổng cho2 run recalibration thành công.

Commands: pytest Calibration, Vision, full backend với `-B -p no:cacheprovider`; CLI --help, imports, pip check, git diff --check. Kết quả cuối: Calibration **119 passed**; Vision **88 passed, 1 skipped**; full backend **211 passed, 1 skipped**. Import/CLI/pip check/whitespace checks PASS. Một Starlette/AnyIO DeprecationWarning; smoke model opt-in skipped. Không có final automated FAIL. Không chạy webcam/model thật bởi agent; chờ manual retest, không bắt đầu3D.


## User manual verification before Task 3C checkpoint

Người dùng xác nhận automatic calibration thành công: state valid, accepted samples30, sample span3797ms, quality PASS, baseline generation1, raw và relative Head hợp lệ. Đây là xác minh thủ công do người dùng cung cấp, không phải agent tự quan sát camera; không chứng minh physical-angle accuracy hoặc attention.
