# Task 3A — testing, evaluation và roadmap PROPOSED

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
