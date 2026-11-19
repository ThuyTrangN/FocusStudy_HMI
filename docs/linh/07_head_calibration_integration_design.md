# Task 3D-A — Head Calibration integration boundary

**Task 3D-A design + Task 3D-B mapper implemented.** Audit ngày19/11/2026. Task3D-A là hồ sơ design-only; Task3D-B đã triển khai DTO/builders ở mục4 và cập nhật actual status tại mục12. Lifecycle/Behavior/BE1/Gaze integration vẫn PROPOSED; public schemas giữ nguyên. Paths dưới đây từ repository root; số dòng là snapshot audit, không phải API guarantee.

## 1. Baseline và evidence

Checkout `linh`, HEAD `be62206cfb63a3dfe383fbe66eaa7fa21e6c8d77`, tracking origin/linh, working tree sạch trước tác vụ. `origin/be1` Git object hiện có = `aca2af6e4f0dfb3f3ed564fd14605d468546410c`; đọc bằng git show, không checkout/fetch/merge/cherry-pick. Đây là remote-tracking snapshot, không khẳng định live remote vừa cập nhật.

| Existing source | Phân loại / bằng chứng |
|---|---|
| vision/head_adapter.py:8, :61, :128 | HeadAdapter.predict Protocol giữ nguyên; MediaPipeHeadAdapter.observe thật, một detect cho pose/count/context. Raw RGB không mirror, finite Euler degrees; predict delegates. |
| vision/frame_context.py:7, :23 | FaceContext bbox pixel half-open; HeadObservation count int hoặc None. Frozen wrapper, nested public Head không frozen; không identity tracking. |
| vision/service.py:14, :26 | VisionService.process_frame thật: DI adapter, UUID/int metadata validation, raw Head luôn calibrated=false, unknown count raises VisionFrameError:10. status:5 vẫn public readiness scaffold not_integrated. Không global model. |
| vision/schemas.py:6, :13, :16 | Branch/Head/VisionSignal public payload: raw góc, calibrated flag, nullable finite angles; metadata/session/stream/state_version, processed_at UTC. Không calibration generation hoặc relative fields. |
| calibration/head_calibration.py:118, :135, :144 | HeadBaseline, CalibratedHead, HeadCalibrationSession thật; baseline.version khác baseline.state_version. Baseline pin session/stream/setup/state_version. |
| calibration/head_calibration.py:199, :253, :281, :302, :414 | begin_calibration/add_sample/finalize/check_readiness/apply_calibration thật. Readiness và finalize dùng chung evaluator:315. Chỉ finalize mutate active baseline/generation; apply giữ raw copy và trả relative internal. |
| calibration/head_calibration.py:227, :366, :374, :395, :405 | tick/cancel/restore_fallback/invalidate/reset thật. No background timer; suspended fallback không được áp, restore chỉ exact binding và caller confirmation. Reset giữ monotonic origin/generation. Không suspend/rebind/dispose method trong core. |
| calibration/head_calibrator.py:5, gaze_calibrator.py:5 | Shared Calibrator.finish(list[VisionSignal])->CalibrationResult là Protocol, chưa concrete service adapter. Core online không tự conform Protocol này. |
| calibration/service.py:7–24; router.py:13–34 | begin/current/target/finish/cancel vẫn unavailable stubs. Schemas thật, ORM models docstring, Repository chỉ giữ caller DB Session; chưa persistence Calibration. |
| calibration/schemas.py:14, :23, :36 | CalibrationResult id/status/baseline/quality/version; Progress cid/required/samples; Current head/gaze. Dict payload meanings chưa fully agreed; không tự map từ core ở đây. |
| behavior/head_detector.py:1, smoothing.py:1, runtime_state.py:1, fusion.py:1 | Docstring scaffolds; chưa classification/thresholds/runtime. BehaviorEvent trong schemas.py:5 có calibration_version nhưng chưa event producer. |
| realtime/coordinator.py:1, endpoint.py:8, sessions/service.py:7 trên linh | Coordinator chỉ docstring, WS NOT_IMPLEMENTED, Session service stubs. Không nhầm với BE1. |
| vision/gaze_adapter.py:4, face_matching.py:1 | GazeAdapter Protocol và matching docstring; không checkpoint loader, preprocessing hoặc Gaze inference thật. |

Đã đọc source trong vision/calibration/behavior/realtime/sessions, schemas/ownership và docs/contracts.md, architecture.md. Đã đối chiếu docs/linh/01,02,04,05,06: có phần lịch sử PROPOSED/manual-S cũ; mục Automatic finalization trong06 là behavior Task3C hiện tại. Docs04/05 là hồ sơ thiết kế và amendments, không chứng minh APIs đã integrated. User đã xác nhận webcam auto-calibration valid,30 samples/3797ms, quality PASS, generation1; không suy physical-angle accuracy/attention hoặc server integration từ demo. Không chạy model/tests mới trong tác vụ documentation-only này; checkpoint trước ghi211 passed/1 skipped, không báo đó là test result mới của3D-A.

## 2. Data contract options

| Option PROPOSED | Compatibility / clarity | Tests / Realtime cost |
|---|---|---|
| A extend VisionSignal | Có thể chở relative/version ra browser nhưng đổi public wire schema, cần Huy/Kha/Trang versioning và clients | Schema/API/WS consumer migration, không cần cho internal milestone |
| B giữ VisionSignal raw, một internal enriched input | **CHỌN**: raw không đổi, relative và provenance rõ; Head-only độc lập, không cần wrapper hierarchy | Read-only mapping/tests dễ; raw Signal WS vẫn compatible, relative UI server transport cần thiết kế riêng khi thực sự cần |
| C đổi nghĩa existing Head angles thành offsets | Shape giống nhưng semantic break, mất raw, dễ double-calibrate; calibrated flag không đủ mang generation/time | Consumer behavior sai âm thầm; không chọn |

Không thêm generic pipeline manager/event bus. Một HeadCalibrationSession đã có và một internal DTO + hàm mapping nhỏ là đủ cho boundary đầu tiên. Không đặt calibration state trong VisionService, không tự sửa raw Head.calibrated=true. Existing CalibratedHead.calibrated chỉ nói current relative result hợp lệ, không khẳng định attention/gaze.

```mermaid
flowchart LR
 A[Decoded original RGB + trusted metadata] --> V[VisionService: raw VisionSignal]
 V --> C[HeadCalibrationSession: collect / readiness / finalize / apply]
 V --> W[Existing WS Signal: raw unchanged]
 C --> E[One internal HeadBehaviorInput]
 V --> E
 E -. future only .-> B[Head Behavior consumer]
 L[Caller lifecycle + monotonic clock + active binding] --> C
 L --> E
```

Baseline, relative output và raw signal giữ riêng. Caller gọi tick, khi collecting add_sample, accepted + readiness.ready thì finalize một lần, sau đó apply. Auto-finalize là điều phối đã có trong demo, không phải VisionService behavior hoặc API calibration server hiện hữu. Future adapter có thể tái dùng thứ tự này; không copy UI/keyboard class sang backend service.

## 3. Ownership matrix PROPOSED

| Trách nhiệm | Owner / nơi sống | Boundary |
|---|---|---|
| Head calibration math/state/baseline generation | Linh; existing Calibration core | Một instance theo active session/stream; không DB/model ownership |
| Trusted session/stream binding, session state_version | Huy; Session/Realtime owner | Sid từ authorized route, stream từ controlling connection; client Frame không tự gán binding |
| setup_token và lifecycle epoch | Caller (demo hiện có; Huy ở server tương lai) | Explicit setup assertion, không đo camera movement bằng pose; epoch tăng để invalidate work đang chạy |
| Sampling/deadline/gap clock | Caller cung cấp monotonic_ms cho core | Cùng clock origin trong lifetime owner; audit UTC riêng, không trừ server UTC với client capture clock |
| Calibration id/generation | Core; consumer giữ pair (baseline UUID, generation) | Generation không phải session state_version; reset không giảm counter nhưng owner mới có thể bắt đầu1, nên UUID/stream vẫn cần |
| Model creation/close | Demo hiện tại; Huy/Linh chốt backend lifespan/worker factory | VisionService mượn initialized adapter, Calibration không close nó; không global model constructor |
| Network decode/limits/auth/data transport | Huy; endpoint/coordinator, Trang client mapping | RGB decode có giới hạn, raw WS Signal giữ nguyên; enriched context chỉ internal |
| Future Behavior logic | Linh; behavior/head_detector.py tương lai | Nhận DTO, không sở hữu auth/DB/calibration/model; reset buffers qua discontinuity |
| Gaze/calibration/fusion | Kha phối hợp Linh | Readiness/generation độc lập, shared face context chỉ sau agreement |

## 4. Typed internal input — implemented by Task 3D-B (details in section12)

Một DTO không kế thừa public WS schema. Tên/file đề xuất: `backend/app/modules/calibration/head_context.py` cho mapping Head calibration output; consumer Head Behavior nhận type này, không import Session ORM hoặc Realtime. Có thể chuyển type sang nơi consumer chung sau review, không tạo nhiều duplicate payload types.

```python
from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import UUID
from backend.app.modules.vision.schemas import Head, VisionSignal
from backend.app.modules.calibration.head_calibration import HeadCalibrationSession

@dataclass(frozen=True)
class HeadBehaviorInput:                     # implemented internal only
    session_id: UUID
    stream_id: UUID
    state_version: int                      # authoritative validated version
    context_epoch: int                      # caller lifecycle revision, not baseline generation
    setup_token: str
    frame_id: int | None                     # None only for timer/discontinuity without a frame
    captured_at_ms: int | None               # original client timestamp, no clock conversion
    processed_at: datetime | None            # original Vision UTC; None if no measurement
    observed_monotonic_ms: int               # caller clock at processing/commit, same origin
    availability: Literal["measurement", "no_signal", "discontinuity"]
    face_count: int | None                   # unknown is None, never fake zero
    raw: Head | None                         # defensive copy, original raw values/flags/reasons
    relative_deg: tuple[float, float, float] | None
    calibration_valid: bool                  # eligible relative measurement for THIS frame
    baseline_id: UUID | None                 # active baseline provenance, even on invalid raw
    calibration_generation: int | None       # pair with UUID; not sufficient by itself
    reasons: tuple[str, ...]                 # internal reason namespace, no new public literals

# Implemented read-only builder; calls existing apply once under caller serialization.
def make_head_input(raw_signal: VisionSignal, *,
                    calibration: HeadCalibrationSession, setup_token: str,
                    context_epoch: int, observed_monotonic_ms: int) -> HeadBehaviorInput: ...

def make_head_gap(*, session_id: UUID, stream_id: UUID, state_version: int,
                  setup_token: str, context_epoch: int, observed_monotonic_ms: int,
                  reason: str, frame_id: int | None = None,
                  captured_at_ms: int | None = None,
                  discontinuity: bool = False) -> HeadBehaviorInput: ...
```

Invariants: UUID IDs, strict nonnegative ints (no bool), aware UTC khi processed_at có giá trị, finite degree offsets nếu present; raw deep copy để downstream không mutate VisionSignal. Frozen wrapper không làm public Head deeply frozen: consumer nhận ownership copy, không share mutable Head giữa concurrent queues. Builder gọi existing calibration.apply_calibration(raw_signal, setup_token=...) đúng một lần bên trong cùng serialized owner commit, rồi snapshot calibration.baseline để tạo DTO. Không nhận CalibratedHead tùy ý từ queue: type hiện hữu không chứa frame identity nên so raw angle equality không thể chứng minh provenance khi nhiều frames có góc giống nhau. Pairing với raw frame phải được bảo đảm bằng cùng invocation/epoch, không giả có metadata trong CalibratedHead. Builder kiểm raw copy và baseline binding; không làm calibration math lần hai.

Measurement exists nhưng raw invalid/count0/count>=2 → availability=measurement, raw giữ invalid Head/null angles, relative=None, calibration_valid=false, reasons gồm original policy và internal unavailable reason khi cần. Raw valid/no baseline → raw valid vẫn true, relative=None/false; không biến uncalibrated raw thành detector failure. Valid calibration requires count1, raw eligible, adjusted.calibrated=true, finite relative và adjusted baseline id/version khớp active snapshot; không recompute Euler offsets ở mapper. CalibratedHead hiện trả id/version=None khi invalid measurement; builder lấy active_baseline snapshot từ injected core trong cùng serialized invocation để giữ provenance của baseline đang active nhưng KHÔNG đánh dấu frame calibrated. Không đọc private fallback.

No-signal (VisionFrameError/decode failure) → raw=None, face_count=None, relative=None, false; known frame identity giữ nếu có. Timer/disconnect event không có frame → frame_id/captured_at/processed_at=None và availability=discontinuity/no_signal theo loại. make_head_gap conservative baseline refs=None vì không có calibrated measurement; epoch mới/discontinuity làm consumer xóa buffers, không fabricate Head hoặc VisionSignal. Không gửi gap nội bộ như raw WS signal count0. Đây là record nội bộ, không thêm WS type ở3D-A.

Relative angles alone thiếu: không biết baseline còn active, frame nào, elapsed bao lâu, invalid/missing data, calibration run/generation đã thay hay session/stream/setup cũ. Consumer tương lai chỉ tích lũy sustained behavior khi calibration_valid=true, session/stream/version/epoch/baseline key và ordering đều đúng. Missing/invalid/discontinuity phải ngắt/reset temporal buffer; không lấy last valid angle điền khoảng trống. Độ lệch pose không đồng nghĩa attention; không đề xuất classifier/threshold behavior ở đây.

## 5. Lifecycle policy PROPOSED và core compatibility constraints

Không thêm SUSPENDED vào public/core enum. Suspend là caller ngừng route/apply/behavior và invalidate work epoch, không giả có core.suspend(). Core hiện pin exact state_version và không có rebind method. Vì vậy chọn initial server policy bảo thủ: **mọi authoritative version change invalidate calibration/fallback**, kể cả document attach bump; không sửa signal version để lách binding. Đây là tradeoff usability phải Huy review, không phải tính năng đã có. Nếu team muốn giữ baseline qua start/pause/document-change cần API rebind có kiểm chứng và plan riêng; không được silently mutate frozen baseline.

| Event | Owner action đề xuất |
|---|---|
| Authorized running session + active stream | Tạo core nếu cần; user explicit begin; không tự calibration mỗi reconnect/start. Initial integration ưu tiên calibrate sau start để tránh ready→running bump làm baseline vừa tạo mất hiệu lực. |
| collecting | tick theo monotonic cả khi không có frame; add accepted samples; check_readiness + finalize một lần; không retry terminal finalize. |
| Same-setup recalibration | Explicit begin SAME_SETUP, epoch++, baseline cũ suspended; relative unavailable trong collecting, reset Behavior buffers. Failure/cancel chỉ explicit confirmed exact binding restore; restore epoch++ để không reuse queued results. |
| Setup changed / camera convention/device/resolution change | Suspend downstream ngay, epoch++, core.invalidate, clear buffers, explicit new begin SETUP_CHANGED; không infer movement từ pose alone. |
| Pause/break/visibility hidden | Suspend delivery/behavior ngay; cancel collecting. Pause/break version bump→invalidate cả baseline/fallback. Hidden cùng version có thể giữ baseline snapshot nhưng không apply khi hidden; resume cần explicit setup confirmation theo UI policy, không auto-learn. |
| Resume/start/version bump | Current conservative policy invalidates old binding, cần new begin; không auto restore qua version khác. |
| No face/multiple/raw invalid tạm thời | Invalid measurement/gap tới consumer, reset temporal accumulation; không tự baseline adaptation hoặc invalidate mọi lần no-face. Collection gates/gap policy giữ nguyên. |
| Model failure/no signal | tick vẫn chạy; gap record, không fake count0; baseline valid có thể giữ khi same binding/setup, output hiện tại unavailable. |
| Reconnect/replaced controlling stream | epoch++, invalidate và dispose old core/consumer buffers, tạo stream UUID mới; không transplant baseline hoặc suspended fallback. |
| User reset | core.reset + epoch++, xóa buffers; run generation counter của core vẫn không rollback. Reset không thay session permissions/status. |
| Session finish/cancel/delete/logout/authorization lost | Suspend trước, invalidate, cancel in-flight work logically bằng epoch, remove registry references/dispose consumer. Dispose là owner action, chưa có core.dispose(). |
| Process restart | Không restore baseline mặc định, chưa persistence; new owner/run identities, cần explicit calibration. |

Timeout không có frames cần Huy chọn caller scheduling heartbeat/event-loop deadline, không background thread trong core. Demo loop tick không phải bằng chứng server scheduler đã có.

## 6. BE1 exact integration point và những thay đổi cần review

Snapshot reference `origin/be1` ở SHA trên, không code đang chạy trên linh:

| Git object path / dòng | Actual behavior và proposed hook |
|---|---|
| realtime/coordinator.py:15, :24–40 | StreamCoordinator.process_frame lọc frame_id<=last và captured timestamp<last; equality timestamp được BE1 chấp nhận, core Calibration reject equality. Giữ raw transport policy hoặc chốt strict uniform ordering; không coi endpoint filter đã đủ cho calibration. |
| realtime/coordinator.py:42–74 | **Đúng chỗ thay placeholder:** block now/status(), fake Head/Gaze/VisionSignal face_count0. Thay bằng bounded decode JPEG→original RGB + DI VisionService.process_frame; dùng sid/stream trusted, frame metadata sau validation; giữ return Signal(type=signal,payload=raw) ở:76. Không thay public model-status để bật inference. |
| realtime/coordinator.py:27 | current_state_version có tham số nhưng chưa được dùng; chưa có pre/post-inference state/session/stream checks hoặc HeadCalibrationSession. |
| realtime/endpoint.py:53–71 | Auth/owner DB check và version snapshot chỉ lúc connect. Không đủ cho version thay khi REST lifecycle chạy. |
| realtime/endpoint.py:76–89 | Server tạo stream UUID, manager.register, coordinator, Hello limits. Hook tạo/bind per-stream calibration owner sau auth; DI backend model/service phải chốt lifecycle riêng. |
| realtime/endpoint.py:100–108 | Frame.model_validate, await coordinator.process_frame(frame,current_version); catch Exception rồi pass. Cần phân biệt malformed payload, decode error, controlled VisionFrameError và unexpected bug; không silent swallow lỗi inference/integration. |
| realtime/endpoint.py:110–117 | visibility/camera status hiện pass; finally chỉ unregister. Cần route lifecycle events vào owner và invalidate/dispose trên disconnect. |
| realtime/connection_manager.py:20–38 | register đóng socket cũ, unregister compare stream; chưa callback calibration/worker invalidation. is_connected:52 chỉ boolean, không proof stream_id còn controlling; cần authoritative stream equality check. |
| modules/sessions/service.py:158–230 | execute_lifecycle_command: owner/version/dedup, status change, state_version++:213, commit:230. Sau successful commit cần ordered lifecycle notification/snapshot update cho registry; duplicate cached command không trigger event lần hai. |
| modules/sessions/service.py:264–297, detach_document:317 | Document changes cũng bump state_version, cần handle theo conservative policy, không coi version chỉ đổi khi pause. |
| modules/sessions/service.py:37–77 | build_snapshot capabilities hiện false tại:47; không được đổi thành true chỉ vì Head model ready hoặc calibration tồn tại; semantics shared cần team chốt. |

BE1 calibration schemas/service vẫn stubs giống main; không có run registry/persistence sẵn. Frame.cid/target_id là hints cần validate belongs authorized run/branch/target, không đủ authorize calibration. Session ownership từ authorized sid, không tin client UUID; Head-only dùng existing required gaze Branch invalid/model_error, không fake successful gaze.

### Proposed processing sequence — không implementation

1. Huy lấy current authoritative session status/version và active stream, reject stale frame/version trước decode/inference. Kiểm tra actual encoded/decoded byte/dimension limits; Hello.limits hiện chỉ advertised, chưa thấy enforcement trong loop. Không lưu/log frames.
2. Snapshot token `(sid, stream, setup_token, state_version, context_epoch, active baseline UUID/generation)`; order checks frame_id/capture; update accepted admission tracking có policy rõ. Decode original RGB; không mirror theo browser preview, không gọi adapter hai lần.
3. Run VisionService bằng adapter DI ngoài calibration; synchronous CPU inference không block event loop lâu: backend executor/bounded concurrency do Huy/Linh review, không giữ DB transaction/owner lock suốt inference.
4. Khi inference trả về, revalidate live session/version/control stream/setup/epoch **trước** add_sample/apply/behavior/publication. Stale result bị discard, không làm ô nhiễm calibration samples. Sau VisionFrameError chỉ current accepted binding mới được tick/gap.
5. Under per-owner serialized commit, tick/add/readiness/finalize/apply, map DTO. Nếu finalize làm baseline thay, bump context_epoch và emit record với epoch/new baseline key mới trong cùng commit. Đổi generation reset consumer temporal buffers; không gọi old-gen output dưới new-gen metadata.
6. Trước consumer/send recheck current token hoặc enqueue dưới cùng ordered owner authority; raw output giữ VisionSignal gốc. Một result đã tính dưới snapshot cũ không được remap im lặng bằng baseline mới. No-signal đi error/gap path, không raw Signal giả.

`context_epoch` là proposed scalar counter trên owner, tăng khi begin/recalibrate/cancel/reset/invalidate/restore và baseline activation; không framework hay wire field. Cần nó vì generation chỉ tăng khi finalize success: begin treo baseline, cancel/reset/invalidation/restore có thể làm validity đổi mà generation không tăng. Pair(UUID,generation)+epoch ngăn stale work sau reset, fallback restore hoặc reconnect, kể cả owner mới lại generation1. Caller-generated DTO không được dựa vào generation số đơn độc.

Lock lifecycle/sample/publish commit phải nằm trong cùng ordered authority do Huy sở hữu; một lock riêng trong coordinator không tự đồng bộ với DB updates bên REST. Chốt initial single-worker owner semantics; multi-worker/process cần shared authority/routing/invalidation policy trước deploy. Đây là integration dependency, không tuyên bố chỉ thêm before/after if là giải quyết mọi race. Cancellation logical dùng epoch, kể cả CPU inference không cancel ngay vẫn discard output. Không giữ lock lâu hoặc thêm unbounded queues.

## 7. Gaze compatibility boundary

Head calibration không kiểm Gaze.valid/readiness, không yêu cầu Kha có checkpoint. Gaze measurement/calibration generations và readiness độc lập; khi future fusion chỉ consume branches hợp lệ cùng frame identity/time và evidence face context được review. Không trộn Head baseline vào Gaze hoặc đánh dấu gaze calibrated khi Head pass.

Existing GazeAdapter.predict(frame:object,face_context:object)->Branch chỉ là Protocol; không assume L2CS constructor/checkpoint/device/crop-only/resize/output signs/units ngoài public Branch degree contract dự kiến. Actual checkpoint, preprocessing, coordinates, conversion và cleanup phải Kha cung cấp/verify. FaceContext bbox original RGB half-open hiện có nhưng VisionSignal không expose nó; không fabricate bbox hoặc infer matching từ two valid flags. Nếu cần dual adapter trong một frame, Vision-owned future integration phải chia sẻ observation context từ cùng detect trước khi mất context, không re-detect chỉ để phục hồi bbox và không thêm vào public schema ở đây. Pose valid nhưng context=None vẫn có Head-only, không được gọi là identity matched.

Shared requirements cần chốt: cùng RGB gốc không mirror/frame UUID tuple, bbox convention và crop ownership, counts known/unknown, actual same-face evidence, angle signs/reference/units, model lifecycle và per-branch failure/availability. Không đề xuất crop format/checkpoint path giả. Internal HeadBehaviorInput không chứa Gaze result hoặc fusion rules; thêm branch khi có consumer và approved contract.

## 8. Deterministic test strategy PROPOSED

Không viết tests trong3D-A. Fake clocks, synthetic VisionSignal/CalibratedHead và fake owner snapshots, không webcam/DB cho pure mapping tests. Existing core quality tests giữ nguyên.

| Case | Expected assertion |
|---|---|
| Valid raw + active calibration | relative from apply, calibration_valid=true, exact id/generation/meta; raw model_dump_json unchanged; mapper không làm angle math lần hai |
| Valid raw + no baseline | raw.valid true, delta None, calibration_valid false; không fake detector error |
| Invalid Head; count0/count>=2 | policy reasons/null angles giữ nguyên; no usable delta, active baseline provenance có thể retained nhưng flag false |
| No signal / dropped frame / missing timer event | raw/count None, no zero count fabricated, observed monotonic clock rõ; consumer clears temporal buffer, không reuse last pose |
| Duplicate/lower frame IDs, equal/backward capture time | deterministic admission and calibration-rejection behavior; không double-count, timestamp policy disagreement explicit |
| Generation changes / fallback restore / reset | old DTO discarded by baseline key/epoch; begin/cancel invalidates queued work dù generation chưa tăng |
| Session/stream/setup mismatch | no calibration sample mutation; no foreign baseline apply; reconnect generation1 khác UUID vẫn rejected |
| Stale state_version before inference | inference not called; no registry side effects |
| State/stream/epoch change during delayed inference | output discard trước collection/apply/send; test pause/reconnect/reset race bằng controlled async barriers |
| Concurrent finalize and frame processing | serialize once per run, immutable active snapshot; owner epoch changes atomically with successful activation |
| Insufficient/unstable collection | no terminal trial-finalize; tick timeout wins; no threshold weakening |
| Begin/cancel/reset/invalidate/dispose | explicit transitions, no automatic recalibration/restore; no retained owner/model reference after dispose; shared model not closed per-client |
| Head-only without Gaze | fake gaze unavailable không chặn head quality/behavior input; public gaze stays invalid |
| Schema/transport | raw Signal serializes unchanged, no new WS fields; internal gap never masquerades as count0 signal |

Future BE1 integration tests with Huy: live REST version changes, cached command idempotency, auth loss, decoded limits, controlling-stream replacement, finally disposal, known errors surfaced vs unexpected logged without frames/tokens. Functional correctness không chứng minh attention classifier hoặc physical pose accuracy.

## 9. Small-task roadmap PROPOSED / approval gates

| Task đề xuất | Implementable scope | Acceptance / approval |
|---|---|---|
| 3D-B local internal input mapper | Trên linh độc lập: calibration/head_context.py + tests/calibration/test_head_context.py; reuse raw/core public methods, no Behavior classifier | User duyệt DTO/invariants, pure deterministic tests pass; không đổi VisionSignal/demo/BE1 APIs |
| 3D-C local lifecycle adapter harness | Trên linh: một calibration-owned coordinator/helper cho ordering/tick/readiness/apply; fake lifecycle/in-flight tokens tests; optional demo reuse sau review | User duyệt scope và conservative version policy; no duplicate calibration math, no server dependencies, raw regression pass |
| Team contract review | Huy/Kha/Trang chốt state_version policy, begin commands/status, epoch ownership, results/progress transport, independent Gaze semantics | Không bắt đầu team-file edits trước agreement; no PR/merge implied |
| BE1 integration task riêng | Huy sở hữu endpoint/coordinator/session callbacks/model startup DI; Linh hỗ trợ calibration mapping; decoder và staged race/error tests | Explicit integration approval/branch strategy trước code; không thực hiện bằng merge BE1 trong3D-A |
| Future Head Behavior task riêng | Consumer DTO trong Behavior sau khi data/lifecycle tests ổn | Cần classification semantics, evaluation và approval; không suy attention từ delta và không tự triển khai ở3D |

Không thêm persistence hoặc schema extension trong local mapper milestone. OptionB giữ khả năng wire extension sau này nếu Trang thực sự cần relative display qua WS; cần versioned proposal riêng thay vì reuse public Head fields.

## 10. Open decisions cần team/user review

1. Huy: active registry ở đâu, authoritative version/stream checks và ordered REST notification sau commit, single-worker vs distributed ownership? Core strict pin có chấp nhận invalidate khi đổi document không, hay cần future explicit compatible rebind?
2. Huy/Linh: calibration khi running hay ready; khi ready→start tăngversion, baseline mới có cần làm lại? Initial conservative running-only phù hợp không? Timeout khi không frames dùng existing heartbeat scheduler hay deadline callback nào (chưa có trong core)?
3. User/Trang: setup-changed/hidden/pause UX, explicit fallback confirmation; head baseline không chứng minh gaze/attention. Relative/progress có cần wire transport không, hay internal-only milestone đủ?
4. Kha: actual Gaze implementation/preprocessing/output/lifecycle và shared FaceContext compatibility; không yêu cầu Gaze cho Head-only. Phân biệt head_valid, calibration_valid, matching_valid, gaze_ready và fusion eligibility.
5. Linh: DTO file/name, strict invariant handling và observed monotonic time semantics cho future Behavior; capture clock client chưa standardized nên không dùng serverUTC-clientcapture để đo duration/latency.
6. Team: CalibrationResult.baseline/quality dict mapping/version/id và neutral target ownership; existing Calibrator.finish(list) không đủ stream lifecycle metadata, cần concrete adapter được review, không sửa Protocol tùy tiện.

## 11. Delivery boundary

Chỉ tạo tài liệu này. Existing source/tests/docs khác không sửa, không thay thresholds/wire schema, không stage/commit/push hoặc integrate BE1. Proposals không phải API đã tồn tại. Bước tiếp theo khuyến nghị: review DTO và lifecycle/version tradeoffs, rồi yêu cầu rõ3D-B local mapper nếu đồng ý.


## 12. Task 3D-B — actual implementation and verification

### Files and scope

- `backend/app/modules/calibration/head_context.py`: HeadBehaviorInput, make_head_input, make_head_gap và local metadata validation helpers.
- `backend/tests/calibration/test_head_context.py`:50 deterministic model-independent cases.
- Tài liệu này giữ lại thiết kế3D-A, đánh dấu mapper đã có và các phần integration còn là đề xuất. Không xóa hoặc thay thế tài liệu cũ bằng một thiết kế khác.

Task3D-B bắt đầu đúng linh/HEAD be62206; chỉ docs07 uncommitted trước khi làm. Kết thúc chưa stage/commit/push, không PR; core/Vision/schema/demo/tests hiện có giữ nguyên. Không có Behavior classifier, API, database, lifecycle orchestration hoặc BE1 integration được triển khai.

### Actual builder contract

Public factory signatures đúng mục4. HeadBehaviorInput là frozen internal dataclass, không wire/Pydantic schema mới. Consumer phải dùng builders để có validation; direct dataclass construction chỉ là typed storage, không được coi là validated external input. Raw Head được deep copy; nested Head vẫn mutable cho consumer nhưng không alias VisionSignal. No inference, learning, angle subtraction hoặc baseline estimation trong mapper.

make_head_input validate VisionSignal type, UUID metadata, strict nonnegative state_version/frame/capture/epoch/monotonic integers (no bool), nonempty setup_token, UTC aware processed_at, known nonnegative face_count và raw Head theo schema hiện có. Không coercion malformed numeric angles; NaN/Inf/strings/bools bị ValueError. Raw valid nhưng thiếu angle được public schema cho phép; core quyết định relative unavailable, mapper không bịa góc hoặc valid hóa. Contradiction valid Head với count0/multiple hoặc unknown count trong VisionSignal bị reject, không sửa input cho pass.

Sau valid input, gọi **calibration.apply_calibration(raw_signal, setup_token=...) đúng1 lần**, cùng signal object của invocation; snapshot public calibration.baseline ngay sau đó dưới serialization của caller. Không nhận precomputed CalibratedHead từ bên ngoài; không đọc private fallback. Raw copy equality và relative finite/provenance được kiểm tra để tránh inconsistent core return. Invalid metadata bị reject trước apply, không tính là một mapped frame thành công.

Mapper không tự tính delta. Core calibrated result được map khi raw/count/active matching baseline hợp lệ, relative có3 số finite và UUID/generation khớp. Không active baseline hoặc suspended→relative=None, calibration_valid=false, refs=None. Baseline active **matching binding** vẫn được giữ UUID/generation trên invalid raw measurement để thể hiện provenance, nhưng flag luôn false. Foreign session/stream/setup/state_version baseline không được expose provenance như baseline của frame hiện tại; refs=None, binding_changed reason. Không rebind/invalidate core để làm khớp. Generation/calibration UUID khác session state_version; epoch được caller truyền nguyên giá trị.

Raw field giữ góc/valid/calibrated/reasons; public Head.calibrated không bị settrue. Internal reasons khi unavailable kết hợp nguyên raw reasons và core reason (dedup), ví dụ no_face + invalid_measurement hoặc uncalibrated + baseline_unavailable. Khi calibrated thành công internal reasons lấy core adjusted reasons; raw vẫn giữ uncalibrated như dữ liệu gốc. Không thêm public Literal hoặc giả là gaze/attention/matching hợp lệ.

make_head_gap validate binding/epoch/clock/reason, optional frame_id/captured_at_ms. Có captured timestamp thì phải có frame ID; có frame ID nhưng chưa biết capture time được phép. No signal/discontinuity luôn raw=None, face_count=None, relative=None, processed_at=None, calibration_valid=false, baseline refs=None. Không khởi tạo Head/VisionSignal giả hoặc count0. Caller có thể truyền known rejected-frame identity để giữ provenance. Missing signal phải dùng hàm này; make_head_input(None) hoặc forged unknown-count VisionSignal raises ValueError.

### Ownership/limitations unchanged

Factories không gọi begin/tick/finalize/reset/invalidate/restore và không thay calibration state. Không tự sinh/tăng context_epoch, đọc clock, lưu ordering history hoặc xác thực authorization. observed_monotonic_ms được validate numeric và propagate, không kiểm clock origin/trend so với lịch sử mà mapper không sở hữu. Source pairing cùng invocation không thay thế lock/serialization; caller phải giữ apply + baseline snapshot trong cùng ordered lifecycle authority. Nếu caller không serialize, code này không hứa thread/distributed safety. Realtime phải tự reject stale frames/generation/epoch trước và sau inference như thiết kế. Tests cố ý chứng minh frame ID cũ/epoch cũ vẫn có thể map nếu caller chưa reject; không claim mapper cung cấp stale-result guard.

### Deterministic tests and results

Coverage: active calibration/raw metadata/relative7deg, invalid Head/count0/count2, valid raw/no baseline, missing angle, changed generation/epoch, session/stream/setup/version mismatch, unchanged calibration state, suspended fallback guard, deep-copy raw immutability, exact1 apply, explicit gaps/discontinuities, malformed metadata/angles, inconsistent relative/provenance rejection. Gaze luôn unavailable trong signals tổng hợp, không chặn Head mapping. Không cần webcam/model/network/database hoặc BE1 imports.

Đã chạy từ repository root bằng interpreter environment sẵn có (environment source project chỉ dùng để chạy Python, không sửa source cũ), PYTHONDONTWRITEBYTECODE=1:

```powershell
& $python -B -m pytest -p no:cacheprovider backend/tests/calibration/test_head_context.py -q
& $python -B -m pytest -p no:cacheprovider backend/tests/calibration -q
& $python -B -m pytest -p no:cacheprovider backend/tests/vision -q
& $python -B -m pytest -p no:cacheprovider backend/tests -q
& $python -B -m pip check
& $python -B -c "from backend.app.modules.calibration.head_context import HeadBehaviorInput, make_head_input, make_head_gap; print('Mapper imports PASS')"
git diff --check
```

PASS: mapper50, Calibration169, Vision88 (+1 skipped), full backend261 (+1 skipped); dependencies/imports/whitespace checks. Một Starlette/AnyIO DeprecationWarning. Model smoke vẫn opt-in skipped; không báo webcam verification mới hoặc physical accuracy. Không có final automated FAIL/BLOCKED cho mapper.

### Remaining proposals / next task

3D-B core boundary đã có; chưa có consumer Behavior, local orchestration helper, BE1 callbacks/registry/decode, raw/relative WS transport hoặc Gaze integration. Huy cần chốt authoritative epoch/version/stream và serialized lifecycle/in-flight rejection; Kha cần shared face context/Gaze contracts sau này, không là prerequisite cho mapper. Đề xuất user review rồi duyệt3D-C local lifecycle harness với fake events/race simulation; không tự triển khai hoặc dùng mapper tests làm bằng chứng Realtime concurrency đã an toàn.
