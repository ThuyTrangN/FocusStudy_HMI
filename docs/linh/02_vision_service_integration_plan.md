# Task 2A — Audit và thiết kế tích hợp Vision Service / Face Matching

> Task 2B Head-only đã được triển khai cục bộ ngày 18/11/2026 theo yêu cầu người dùng. Các mục 1–10 bên dưới giữ nguyên làm hồ sơ thiết kế Task 2A; những câu “chưa triển khai/chưa được duyệt 2B” trong hồ sơ đó là trạng thái lịch sử. Xem mục 11 để biết trạng thái hiện tại. Chưa commit/push; chờ kiểm tra webcam thủ công.

Ngày: 18/11/2026. **Chỉ audit và thiết kế; chưa triển khai Task 2B.** Trong task này chỉ tạo báo cáo này, không sửa application code, tests, dependencies hoặc database; không commit/push. Các tên hàm được đánh dấu “đề xuất” chưa tồn tại.

## 1. Hiện trạng kiểm chứng từ repository

Đã đọc `docs/contracts.md`, `docs/architecture.md`, `docs/module-ownership.md`, `docs/implementation-status.md` và source dưới đây. Tài liệu trạng thái khung chưa phản ánh đầy đủ Head Adapter đã thêm; source là bằng chứng về implementation. Người dùng xác nhận webcam chạy, overlay đã sửa và chuyển động làm dấu góc thay đổi. Chưa nhận bảng động tác → dấu cụ thể, nên không tự kết luận trái là dương hay âm, hoặc độ chính xác góc.

| Source chính xác | Thành phần / tình trạng thực tế |
|---|---|
| `backend/app/modules/vision/head_adapter.py` | `HeadAdapter.predict(frame: object) -> Head` là Protocol. `MediaPipeHeadAdapter.__init__`, `predict`, `close`, `__enter__`, `__exit__` là implementation thật; `matrix_to_angles` xử lý matrix. |
| Cùng file: `MediaPipeHeadAdapter.predict` | RGB uint8 H×W×3, không mirror; IMAGE đồng bộ, CPU, num_faces=2. Một detect trả landmarks và matrix; đếm mặt bên trong nhưng chỉ trả Head, không trả bbox/context/count. Lỗi detect bị chuyển model_error nên caller không phân biệt được count chưa biết với count đã biết. |
| `backend/app/modules/vision/gaze_adapter.py` | Chỉ `GazeAdapter(Protocol).predict(frame: object, face_context: object) -> Branch`. Không có implementation L2CS-Net, checkpoint loader, crop/preprocess, close hoặc readiness trong file này. Không thấy source L2CS theo tìm kiếm repository ngoài venv. Không suy luận khả năng của bản Kha có thể đang giữ riêng. |
| `backend/app/modules/vision/face_matching.py` | Chỉ docstring “Match head and gaze crops from the same frame before combining branches.” Không có hàm matching, bbox, threshold hoặc face ID. |
| `backend/app/modules/vision/service.py` | Chỉ `status() -> ModelsStatus`, luôn trả head/gaze ready=false, reason=not_integrated. Chưa nhận frame hoặc gọi adapter. |
| `backend/app/modules/vision/schemas.py` | `Branch`: valid, calibrated, reasons, yaw_deg/pitch_deg nullable FiniteFloat. `Head` thêm roll_deg. `VisionSignal`: UUID session_id/stream_id, nonnegative frame_id/state_version/captured_at_ms/face_count, processed_at UTC, head và gaze bắt buộc. `Readiness.reason` là str. |
| `backend/app/modules/vision/router.py` | `model_status()` gọi module-level service.status; docstring xác nhận chưa nạp model. |
| `backend/demos/head_webcam.py` | `main()` gọi Head trực tiếp, `render_display()` vẽ preview/panel riêng. Chưa tạo VisionSignal, chưa gọi service hoặc Gaze. |
| `backend/app/realtime/schemas.py` | `Frame` có frame_id, captured_at_ms, state_version, image_base64, cid/target_id; không chứa session_id hoặc stream_id. `Hello` có stream_id. `Signal.payload` là VisionSignal. |
| `backend/app/realtime/endpoint.py` | `stream(socket, sid)` kiểm tra Origin, accept rồi gửi NOT_IMPLEMENTED và close. Chưa parse/decode frame, auth/session ownership hoặc cấp stream ID. |
| `backend/app/realtime/coordinator.py`, `connection_manager.py` | Chỉ docstrings về sequence/stale và stream ownership, chưa có class/hàm thực thi. |
| `backend/app/modules/sessions/schemas.py` | `SessionSnapshot` có id/status/state_version/server_time; `SupportState.capabilities` có head/gaze. Schema không phải một session đang hoạt động. |
| `backend/app/modules/sessions/service.py` | `create`, `snapshot`, `start_session` và các thao tác còn lại raise unavailable. `session_rules.py` chỉ docstring. |
| `backend/app/core/dependencies.py` | `require_identity()` raise unavailable; không dùng session REST để tạo phiên demo thật được. |
| `backend/app/modules/calibration/head_calibrator.py`, `gaze_calibrator.py` | Mỗi file có `Calibrator(Protocol).finish(samples: list[VisionSignal]) -> CalibrationResult`; chưa có thuật toán. |
| `backend/app/modules/calibration/schemas.py` | `CalibrationResult` có branch/status/baseline/quality/reasons/version. Chưa có invariant chi tiết của baseline/quality. |
| `backend/app/modules/behavior/head_detector.py`, `gaze_detector.py` | Chỉ docstrings, chưa có detector thực thi. |
| `backend/app/core/contracts.py` | `Model` cấm extra fields; UTC chuẩn hóa datetime có timezone. Không thể nhét bbox/count_unknown vào Head/VisionSignal hiện tại. |
| `backend/app/core/config.py`, `backend/app/main.py` | `Settings.load()` mặc định models là đường dẫn tương đối `models`; `lifespan()` hiện chỉ quản lý settings/engine. Demo Head dùng đường dẫn dựa trên vị trí script. Chưa có lifecycle model dùng chung. |
| `backend/tests/vision/test_head_adapter.py`, `test_head_adapter_smoke.py`, `test_head_webcam.py` | Có tests Head/demo; chưa có tests service hoặc matching. `backend/tests/test_scaffold.py::test_startup_and_contracts` kỳ vọng readiness not_integrated, startup không cần model. |

### Các xung đột / hợp đồng còn thiếu

1. Head trả góc nhưng giấu face_count/context. Không thể dựng VisionSignal đúng chỉ bằng `predict()`; không được suy ngược count từ valid hoặc reasons.
2. VisionSignal.face_count bắt buộc là số nguyên không âm. Khi detector lỗi/chưa có model, count là **chưa biết**, không phải 0. Không có cách biểu diễn unknown trong schema này. Đề xuất không phát signal cho frame đó; trả lỗi service riêng cho caller, thay vì sửa schema hoặc dùng 0 giả.
3. Branch reasons không có disabled/model_missing/not_integrated. Đề xuất dùng model_error cho gaze không khả dụng; readiness giải thích cụ thể ở ngoài signal. Thêm enum mới phải được duyệt riêng.
4. Gaze trả Branch không có bbox/face ID; nếu tự chọn mặt, service không thể xác minh bằng output hiện tại. Cùng frame, một face detector trả một mặt, hay góc gần nhau đều không chứng minh cùng mặt.
5. Pydantic chỉ kiểm tra kiểu/FiniteFloat, chưa bắt buộc valid=true phải có góc, hoặc invalid phải null. Service tương lai phải kiểm tra invariant, không xem “parse được schema” là đủ.

## 2. Thiết kế tối thiểu được đề xuất

Ưu tiên **một nguồn phát hiện/chọn vùng mặt dùng chung**, tận dụng detection đã có trong MediaPipe, thay vì thêm detector độc lập hoặc chạy MediaPipe hai lần. Kha cần xác nhận có thể suy luận gaze từ crop được chỉ định. Chưa coi đề xuất này là hợp đồng đã duyệt.

```mermaid
flowchart TD
    A[Demo: frame BGR + metadata local] --> B[RGB gốc, không mirror]
    B --> C[Head.observe: một lần MediaPipe detect]
    C --> D{Số mặt đã biết?}
    D -->|Không| E[Lỗi frame riêng; không phát VisionSignal]
    D -->|0 hoặc ít nhất 2| F[Hai nhánh invalid; không gọi Gaze]
    D -->|1| G[Head + FaceContext bbox cùng kết quả]
    G --> H{Gaze có sẵn và dùng crop chỉ định?}
    H -->|Có| I[Gaze.predict cùng RGB và context]
    H -->|Không| J[Gaze invalid, góc null]
    F --> K[VisionSignal có metadata + processed_at UTC]
    I --> K
    J --> K
    K --> L[Panel demo và kiểm tra payload trong bộ nhớ]
```

Không dùng REST/WS, database hoặc session thật để có demo đầu tiên. Metadata demo mang UUID và version mô phỏng được ghi rõ là LOCAL DEMO. Đây là đường đi local webcam → VisionService → VisionSignal → UI, không phải browser → backend realtime đã hoạt động.

### API service đề xuất, chưa viết code

`backend/app/modules/vision/service.py::VisionService.process_frame(rgb_frame, *, session_id, stream_id, frame_id, state_version, captured_at_ms) -> VisionSignal`.

- Kiểm tra input RGB uint8, shape, metadata trước inference. Chụp bộ metadata bất biến cho lời gọi đồng bộ; không đọc mutable “current frame” sau inference.
- Gọi `MediaPipeHeadAdapter.observe(rgb_frame)` đúng một lần; không gọi thêm predict cho cùng frame.
- Áp dụng gate số mặt/context, gọi `GazeAdapter.predict(rgb_frame, face_context)` khi có adapter và vùng được xác nhận.
- Kiểm tra kết quả nhánh: hợp lệ phải có đủ góc hữu hạn; invalid phải null các góc; lỗi/exception không được thành zero. Gaze lỗi không làm mất kết quả Head còn dùng được.
- Tạo `processed_at=datetime.now(timezone.utc)` sau xử lý nhánh, giữ nguyên metadata đã nhận. Không gắn calibration version vào schema chưa có field đó.
- `VisionService.readiness()` đề xuất trả ModelsStatus của chính instance; không global mutable singleton. **Giữ nguyên module-level `status()` và HTTP route trong demo Task 2B đầu tiên**; chưa quảng bá model đã nối FastAPI khi thực tế chỉ demo local dùng nó.

Caller tương lai chịu auth, quyền session, stream ownership, frame order và recheck state_version sau inference. Service nhận version không có nghĩa đã xác thực version với DB. Không triển khai các nhiệm vụ Realtime đó trong 2B.

## 3. Dữ liệu Head cần bổ sung tối thiểu

Đề xuất tạo `backend/app/modules/vision/frame_context.py` chứa hai dataclass immutable dùng nội bộ Python, **không sửa Pydantic wire schemas**:

| Kiểu đề xuất | Field tối thiểu | Ý nghĩa |
|---|---|---|
| `FaceContext` | `bbox_xyxy: tuple[int, int, int, int]` | Pixel gốc, RGB không mirror, half-open x0,y0,x1,y1. |
| `HeadObservation` | `head: Head`, `face_count: int \| None`, `face_context: FaceContext \| None` | Kết quả một lần detect. None count nghĩa không biết do detector/result lỗi, không phải no_face. |

`MediaPipeHeadAdapter.observe(frame) -> HeadObservation` là method **mới cần người dùng duyệt trước Task 2B**. Giữ `HeadAdapter.predict(frame) -> Head` như cũ, implementation predict gọi observe và trả observation.head; bảo toàn các kết quả/lỗi public cũ. Dùng một đường inference và một lần lock; không để predict giữ Lock rồi gọi observe cũng giữ Lock gây deadlock. Không expose native landmarker hoặc đọc `_landmarker` từ service. Không dùng last_face_count/last_context mutable để ghép kết quả giữa hai lời gọi.

Số mặt là số landmarks groups được phát hiện trong result hợp lệ, tối đa 2 với cấu hình hiện tại; khi trả 2 nghĩa “ít nhất hai mặt được phát hiện”, không phải tổng số người thật. Result không nhất quán về container/count thì count=None. Nếu chỉ bước chuyển pose matrix lỗi nhưng detection structure hợp lệ, vẫn giữ count đã biết; Head invalid và context có thể vẫn dùng được cho Gaze.

Chỉ tạo bbox/context khi có đúng một nhóm landmarks hợp lệ. Lấy envelope min/max x/y của landmarks mặt đó, đổi sang pixel gốc bằng floor cho đầu / ceil cho cuối, clamp trong [0,W]/[0,H], yêu cầu 0≤x0<x1≤W và 0≤y0<y1≤H. Kiểm tra x/y hữu hạn trước clamp; bbox rỗng/sai thì không tạo context. Đây là **landmark envelope**, không phải bbox detector đã được chứng minh tối ưu cho L2CS. Không phát toàn bộ landmarks hoặc matrix ra ngoài nếu Kha chỉ cần bbox.

Đề xuất bbox không có padding mặc định. Kha sở hữu crop margin/resize/normalization và cần thử envelope này trên checkpoint thực; nếu model đòi loại crop khác thì sửa thiết kế trước, không tự chọn margin rồi tuyên bố tương thích.

## 4. face_context tối thiểu và quy ước hai nhánh

Ví dụ contract **đề xuất**, không phải source đã thêm:

```text
frame: RGB uint8 shape (480,640,3), không mirror
face_context: FaceContext(bbox_xyxy=(180,90,420,390))
crop tương ứng: frame[90:390, 180:420]
gaze.predict(frame, face_context) -> Branch
```

- Cả hai nhánh dùng cùng RGB gốc và cùng lời gọi process_frame; không dùng ảnh preview đã resize hoặc vẽ chữ. Gaze không sửa frame/context. Caller không tái sử dụng buffer khi đang xử lý.
- Gaze được giao bbox của mặt MediaPipe đã chọn; **không tự redetect, chọn mặt lớn nhất/đầu tiên, hoặc đổi bbox sang mặt khác** trong chế độ shared-crop. Kha cần xác nhận điều này qua code/tests, không chỉ giữ nguyên chữ ký Protocol.
- Context chưa cần crop array, RGB flag, mirror flag, confidence, timestamp, face ID hoặc session ID: dữ liệu frame truyền riêng, quy ước cố định, identity/metadata nằm trong lời gọi đồng bộ duy nhất. Không cache context qua frame, không track người qua thời gian. Nếu chuyển sang async/batching, phải bổ sung frame key và luật đối chiếu bằng thiết kế riêng, không tái sử dụng giả định đồng bộ.
- Kha sở hữu việc chuyển RGB sang định dạng thư viện nội bộ nếu cần; chưa biết implementation L2CS cụ thể nên chưa khẳng định thư viện đó nhận RGB hay BGR. Không chuyển nhầm hai lần.
- Output yaw/pitch của gaze dùng độ theo schema. Không giả định gaze cùng hệ trục vật lý với head; Kha xác nhận reference frame và dấu bằng dữ liệu thật. Head giữ nguyên convention Task 1.
- Hai nhánh ở service thô chưa calibration: đề xuất calibrated=false, valid chỉ nói góc thô dùng được, reasons=[uncalibrated] khi thành công. Kha cần đồng ý semantics này; không tự chuyển gaze đã calibrated về raw bằng việc đổi flag. Adapter gaze tích hợp phải trả raw hoặc contract phải được xem lại.

## 5. Face matching: chọn chiến lược nào?

| Phương án | Khả năng xác minh | Quyết định đề xuất |
|---|---|---|
| Shared selection: MediaPipe → bbox → Gaze crop-only | Head và crop gaze có cùng nguồn detection trong cùng frame, không có hai thuật toán tự chọn mặt. | Ưu tiên, ít code nhất nếu Kha hỗ trợ. |
| Hai detector độc lập | Cần biết bbox mà mỗi nhánh thực sự sử dụng trong tọa độ cùng frame, xử lý ambiguity và threshold được kiểm chứng. Branch hiện không trả evidence này. | Chưa triển khai; nếu Kha không hỗ trợ crop-only thì quay lại chốt hợp đồng. |
| Cùng frame, cả hai valid hoặc góc tương tự | Không chứng minh cùng mặt. | Không dùng. |

Trong phương án ưu tiên, `backend/app/modules/vision/face_matching.py::validate_face_context(frame, context)` **đề xuất** chỉ xác minh bbox nằm đúng miền, crop không rỗng và policy single-face trước gọi gaze. Chọn tên “validate” để không tuyên bố đã so khớp hai detector. Tính cùng nguồn được bảo đảm bằng luồng dữ liệu và contract crop-only; geometry validator một mình không kiểm tra được code Kha có tuân thủ hay không.

Không thêm face recognition/embedding/tracking. Vẫn có thể bỏ sót người thứ hai; crop rộng có thể chứa người bị detector bỏ sót. Do đó shared selection bảo đảm nguồn vùng mặt theo contract, không bảo đảm nhận dạng sinh trắc hoặc phát hiện mọi người trong ảnh.

Nếu bắt buộc hai detector: cần đề xuất observation gaze có actual bbox trong RGB gốc và frame identity, so với head bbox (ví dụ IoU + luật reject ambiguity). Không đặt ngưỡng số tùy tiện trong 2A; bbox detector và landmark envelope có shape khác nhau. Thiếu evidence, mismatch hoặc ambiguous phải gaze invalid/unmatched_face, không ghép bừa. Giữ Head nếu còn độc lập hợp lệ, không dùng đôi kết quả cho calibration/fusion. Đây là thay đổi contract cần Linh/Kha/người dùng duyệt, không nằm trong lộ trình tối thiểu đã đề xuất.

## 6. State/error policy và Head-only an toàn

| Điều kiện | Head | Gaze | Signal/cách xử lý đề xuất |
|---|---|---|---|
| Detection thành công, count=0 | invalid/no_face | invalid/no_face | Signal count=0; không gọi gaze. |
| Detection thành công, count=2 | invalid/multiple_faces | invalid/multiple_faces | Signal count=2, hiểu là count bị cap; không gọi gaze. |
| count=1, pose/context tốt, gaze chưa có/disabled/init lỗi | Kết quả Head raw | invalid/model_error, góc null | Signal count=1; readiness gaze=false với reason cụ thể. |
| count=1, cả hai adapter raw thành công | Raw, calibrated=false | Raw, calibrated=false | Signal cùng metadata, không tuyên bố đã calibration. |
| count=1, context tốt, pose matrix lỗi | invalid/model_error hoặc non_finite | Có thể chạy độc lập từ context hợp lệ | Không lấy lỗi góc head làm bằng chứng detection thất bại. |
| count=1, bbox/context không hợp lệ | Giữ Head nếu pose tốt | invalid/unmatched_face | Không gọi gaze; không tự tạo crop toàn ảnh. |
| count=1, gaze detect/inference exception hoặc output thiếu góc/sai invariant | Giữ Head nếu tốt | invalid/model_error hoặc non_finite nếu xác định NaN/Inf | Không sử dụng output partial/stale. |
| Detector lỗi, native result không đáng tin hoặc Head model không có | Không có observation với count đáng tin | Không gọi gaze | Raise `VisionFrameError` đề xuất; **không dựng VisionSignal**, UI báo lỗi, không giữ góc frame trước. |
| Input frame/metadata sai | Không chạy | Không chạy | ValueError/validation error, không signal. |
| Version/frame cũ khi nối realtime sau này | Không dùng kết quả | Không dùng kết quả | Caller/coordinator loại sau inference; chưa triển khai trong 2B. |

Thứ tự policy: shared frame gates no_face/multiple_faces trước kiểm tra adapter gaze, nên các reason đó vẫn được trả khi gaze chưa sẵn sàng; readiness tách riêng. Khi có đúng một mặt mà gaze không dùng được mới dùng model_error. Không thêm enum disabled/model_missing trong Task 2B tối thiểu. Cần người dùng/Kha đồng ý mapping tổng quát này.

**Head-only không giả Gaze:** service nhận gaze=None, không tạo fake adapter cho production/demo. Branch gaze luôn invalid với góc null theo bảng. Demo hiển thị “Gaze unavailable — head-only”; không ghi N/A thành 0 hoặc valid=true. Có thể tạo fake gaze hợp lệ trong unit tests, nhưng phải ghi MOCK và không dùng làm bằng chứng model thật hoạt động.

Head là nguồn detection bắt buộc của thiết kế này: nếu không nạp được thì demo báo lỗi rõ và không phát signal. Ứng dụng FastAPI hiện vẫn khởi động không model do không gắn factory demo vào lifespan. Không hứa có gaze-only khi detector dùng chung chưa sẵn sàng.

## 7. Metadata, lifecycle và ranh giới tương lai

### Metadata

- Session_id/stream_id là UUID được caller truyền, không lấy từ ảnh. Trong local demo, uuid4 một lần lúc mở demo và uuid4 cho mỗi camera stream mới; ghi rõ không phải session DB đã authorized.
- Frame_id tăng theo mỗi frame đọc thành công trong stream, không đổi về 0 mà giữ cùng stream_id. State_version demo cố định 0 có nhãn mô phỏng; browser thật phải lấy snapshot được Huy xác thực.
- Demo đặt captured_at_ms bằng thời gian local lúc capture theo Unix milliseconds và ghi rõ clock demo. Với browser, giữ nguyên captured_at_ms nhận từ Frame; `docs/contracts.md` nói mốc đồng hồ client chưa chốt. Không suy độ trễ bằng processed_at - captured_at_ms giữa hai clock chưa đồng bộ.
- Processed_at UTC aware do service tạo sau xử lý. Đo latency local nếu cần bằng monotonic quanh process_frame, không đổi ý nghĩa timestamp contract.
- WS Frame không có sid/stream_id: tương lai sid từ route đã kiểm tra owner, stream_id từ connection/Hello; không tin UUID do client tự cung cấp ngoài contract. Đây là việc tích hợp với Huy sau 2B.

### Lifecycle

Không thêm manager/service locator. Demo sở hữu adapter, tạo một lần và dùng `contextlib.ExitStack` để đăng ký cleanup ngay khi từng adapter nạp xong. VisionService nhận adapter đã khởi tạo và **mượn** chúng, không tự close; owner đóng service-use trước adapters. Như vậy không double-close và cleanup vẫn được thử cho mọi resource nếu khởi tạo gaze hoặc một callback cleanup lỗi. Camera release/destroyAllWindows vẫn trong finally.

Gaze=None là cấu hình head-only. Nếu optional gaze khởi tạo lỗi, owner ghi readiness reason cụ thể không chứa frame, tiếp tục head-only; không tự tải checkpoint hoặc import Torch khi không dùng gaze. Kha cần cung cấp lifecycle close/context manager; Protocol gaze hiện không có lifecycle nên chưa thể giả định gọi close được. Head-only không cần thêm dependency gaze. Model path truyền rõ từ CLI/factory, tránh nhầm backend/models với Settings.models khi khác working directory.

Chưa tích hợp `backend/app/main.py::lifespan` hoặc HTTP readiness: cần Huy quyết định ownership model khi có server thật. Không implement authorization, reconnect, cancellation, queue hoặc scheduler trong Task 2B. Một vòng lặp đồng bộ phù hợp demo; latency/FPS hai model cần đo thực tế.

### Calibration / Behavior

Giữ nguyên VisionSignal cho consumer sau này; không thêm baseline, version calibration hoặc behavior event vào task này. Calibration phải tự chọn sample raw hợp lệ, cùng mặt theo contract đã xác nhận, trong run/target đúng và có đủ số lượng/chất lượng; head-only không được làm gaze calibration thành công. Không dùng angle 0 thay sample thiếu, không yêu cầu calibrated=true để thu mẫu raw calibration. Behavior chỉ hoạt động khi quy ước góc, calibration và policy được chốt; chưa có bằng chứng accuracy hoặc threshold.

## 8. Phân công và các xác nhận bắt buộc

### A. Linh có thể thực hiện độc lập sau khi người dùng duyệt 2B

- Bổ sung HeadObservation/observe mà không đổi predict/Head schemas; derive count/context từ cùng result; tests giữ backward compatibility.
- Viết geometry validator, service raw và Head-only demo, metadata mapping, branch invariants, xử lý lỗi không biết face_count, lifecycle Head.
- Viết tests adapter/service/matching/demo bằng fixtures và mocks; không giả là Gaze thật.

### B. Cần implementation của Kha

- Adapter L2CS-Net, checkpoint local, dependencies/cấu hình thiết bị, preprocessing được kiểm tra và phép đổi output sang độ.
- Suy luận crop-only hoặc evidence actual bbox nếu không thể crop-only; close/readiness và thực nghiệm dấu gaze.
- Chạy dual-model demo thật; chỉ Kha cung cấp model/source thì mới xác nhận bước này hoạt động.

### C. Phải thống nhất trước tích hợp hai nhánh

1. Kha có nhận RGB gốc + FaceContext bbox pixel half-open, không mirror và **không tự chọn mặt** được không?
2. Landmark envelope có phù hợp crop model không? Padding/clamp/resize do ai làm; reference crop thực tế nào đã chạy được?
3. Gaze output là raw degree, valid/calibrated/reasons theo semantics nào; reference frame và dấu ra sao?
4. Constructor/config model và close/context manager cụ thể là gì; có thể chạy CPU không, thiếu checkpoint báo gì?
5. Chấp nhận field context tối thiểu, không frame ID trong synchronous scope và không cache? Nếu async thì chưa dùng contract tối thiểu này.
6. Chấp nhận policy unknown count → lỗi frame riêng, missing gaze → invalid/model_error + readiness, nhiều mặt → reject; nếu không thì phải duyệt schema thay thế trước code.

Với người dùng: duyệt additive observe/HeadObservation/FaceContext và policy không phát signal khi count unknown. Đây là bổ sung interface tích hợp, không phải tự ý sửa contract đã được duyệt trong Task 1.

### Tin nhắn ngắn có thể gửi cho Kha

> Kha ơi, Linh đề xuất MediaPipe detect một lần/frame RGB uint8 gốc không mirror, lấy head và bbox cùng mặt. Gaze nhận `predict(frame_rgb, FaceContext(bbox_xyxy=(x0,y0,x1,y1)))`, bbox pixel half-open; chỉ crop mặt được chỉ định, không redetect/chọn mặt khác. Kha xác nhận giúp có làm crop-only được không, bbox từ landmarks có phù hợp không và margin/resize cần gì? Output đề xuất Branch góc raw theo độ, calibrated=false; thiếu model/lỗi trả invalid với góc null. Nhờ Kha gửi entry point/checkpoint config, preprocessing, close/lifecycle và bảng dấu yaw/pitch đã thử. Nếu bắt buộc detector riêng, báo actual bbox/context cần thêm để mình chốt matching trước, chưa ghép hai kết quả chỉ dựa trên valid nhé.

Tin nhắn chỉ được soạn trong tài liệu, chưa gửi cho bất kỳ ai.

## 9. Roadmap Task 2B — từng bước có kết quả kiểm tra được

Mọi file/hàm ở bảng này là **thay đổi tương lai, chưa thực hiện**. Chỉ triển khai sau xác nhận người dùng; nhánh head-only không phải tự động được cho phép bởi việc tạo tài liệu này.

| Bước | File tạo/sửa chính xác | Input → output | Dependency / test strategy | Kết quả và manual check |
|---|---|---|---|---|
| 1. Expose observation cùng lần detect | Tạo `backend/app/modules/vision/frame_context.py`; sửa `backend/app/modules/vision/head_adapter.py`; sửa `backend/tests/vision/test_head_adapter.py` | RGB → HeadObservation; predict vẫn → Head | Chỉ deps vision hiện có. Mock 0/1/2 faces, count unknown, pose lỗi nhưng detection tốt, malformed/nonfinite landmarks, bbox sát biên/rỗng; assert một detect/lời gọi và predict giữ contract cũ | Có count/context đáng tin để ghép; smoke model local và webcam kiểm tra số mặt, không đổi dấu Head. |
| 2. Validate context | Sửa `backend/app/modules/vision/face_matching.py`; tạo `backend/tests/vision/test_face_matching.py` | Frame + FaceContext → context hợp lệ hoặc reject rõ | Bước 1. Tests half-open, không normalized, bounds, crop rỗng; không viết IoU giả định khi chưa có detector thứ hai | Bbox đúng RGB gốc; kiểm tra rectangle trên preview quy đổi tỷ lệ, không crop nhầm do mirror/resize. |
| 3. Service Head-only | Sửa `backend/app/modules/vision/service.py`; tạo `backend/tests/vision/test_service.py` | Frame + metadata → VisionSignal hoặc VisionFrameError | Bước 1–2. Gaze=None; tests metadata exact, UTC, 0/2 faces, unknown count không signal, exceptions, partial failures, nullable angles, readiness riêng instance | Signal thật từ Head, gaze luôn invalid; không đổi schemas/router/status HTTP hiện tại. Manual chạy với model có/thiếu, ra khỏi khung và thêm người. |
| 4. Demo local xuyên suốt | Tạo `backend/demos/vision_webcam.py`; tạo `backend/tests/vision/test_vision_webcam.py`; cập nhật chính báo cáo này với lệnh/kết quả 2B | Camera BGR → RGB → service → signal → UI | Bước 3. Tái sử dụng render_display, không đổi demo Head cũ; thêm vùng/status riêng cho metadata, face_count và Gaze unavailable, không vẽ đè text; mock q/read/init/cleanup và lỗi frame để xóa góc cũ | Ưu tiên milestone trình diễn đầu tiên: LOCAL DEMO/head-only, q thoát, không lưu/upload ảnh. UUID/version có nhãn mô phỏng. |
| 5. Nối Gaze thật, có điều kiện | Kha cung cấp/thêm implementation vào `backend/app/modules/vision/gaze_adapter.py` hoặc báo đường dẫn module thật trước khi chốt; Linh cập nhật `backend/demos/vision_webcam.py`, `backend/app/modules/vision/service.py`, `backend/tests/vision/test_service.py`, `backend/tests/vision/test_vision_webcam.py` nếu cần; dependency gaze chỉ thêm sau khi Kha xác nhận | RGB/context → Branch thật; service → hai nhánh raw cùng nguồn mặt | Bắt buộc xác nhận mục 8 và source/checkpoint Kha. Test spy kiểm tra cùng frame và đúng bbox, không gọi gaze ở gate 0/2, exceptions/invalid output, cleanup init partial; smoke opt-in model thật | Manual camera kiểm tra crop, dấu gaze, hai người, một model lỗi và độ trễ. Không có Kha thì dừng ở bước 4, không thay bằng số giả. |

Không dự kiến sửa `schemas.py`, `realtime/*`, `sessions/*`, `calibration/*`, `behavior/*`, DB hoặc `main.py` trong milestone tối thiểu. Nếu Kha cần face matching giữa hai detector, hoặc yêu cầu HTTP readiness/server lifecycle, phải sửa và duyệt roadmap trước; không mở rộng bước 5 âm thầm.

Lệnh nghiệm thu **dự kiến sau khi các file được triển khai**, không phải kết quả Task 2A:

```powershell
# Run the following commands from the repository root.
& .\backend\.venv\Scripts\python.exe -m pytest backend/tests/vision -q
& .\backend\.venv\Scripts\python.exe -m pytest backend/tests -q
& .\backend\.venv\Scripts\python.exe -m backend.demos.vision_webcam --head-only
```

CLI `vision_webcam --head-only` chưa tồn tại; nó là mục tiêu bước 4. Gaze-enabled CLI/config chỉ chốt khi có entry point và checkpoint Kha, không cung cấp lệnh giả để người dùng chạy hiện tại. Smoke Head có sẵn vẫn có thể dùng theo report Task 1.

## 10. Rủi ro, blocker và tiêu chí nghiệm thu

- **Blocker hiện tại:** chưa được duyệt bổ sung observation; chưa biết Kha có hỗ trợ shared crop không; chưa có Gaze implementation/checkpoint trong repository. Head-only có thể làm độc lập sau duyệt; dual-model chưa sẵn sàng.
- Unknown count không thể biểu diễn trong VisionSignal hiện tại: đề xuất exception phải được duyệt. Nếu team cần phát signal cho mọi frame thì phải thảo luận sửa schema, không sentinel 0.
- Landmark envelope khác crop detector model gaze; cần thực nghiệm trước khi tuyên bố tương thích. Cùng crop không chứng minh mọi mặt được phát hiện hoặc identity liên tục qua thời gian.
- Dấu Head đã thay đổi theo chuyển động theo báo cáo người dùng, nhưng chưa có bảng quy ước cụ thể. Dấu gaze và reference frame còn chưa biết; không tự flip.
- Session/auth/WS hiện chưa thực thi; demo local không chứng minh transport, stale rejection hoặc security integration đã hoạt động.
- Hai model tuần tự trên CPU có thể chậm; cần đo latency thực tế, không cam kết FPS. Không thêm queue/concurrency trước khi có nhu cầu đo được.
- Shared schemas thiếu invariant ngữ nghĩa và enum trạng thái model chi tiết; tests service phải bao phủ, readiness không thay thế prediction validity.

Nghiệm thu 2B tối thiểu: model Head local thật chạy qua service tạo signal; metadata không bị đổi; số mặt đúng theo detector/cap; 0/2 mặt không gọi gaze; gaze None luôn invalid; lỗi detector không giả no_face; góc invalid null; demo đọc được, q/cleanup hoạt động, không lưu frame. Các tests phải được chạy và báo kết quả thực tế. Hai nhánh chỉ được gọi là tích hợp sau khi đã chạy adapter/model gaze thật và kiểm chứng crop cùng nguồn.

**Kiểm tra đã thực hiện trong Task 2A:** đọc source/docs và tìm call sites, không chạy model, webcam hoặc tests để xác minh một integration chưa tồn tại. Không có kết quả test mới và không tuyên bố tích hợp đã chạy. Các kiểm tra/commands trong roadmap là kế hoạch, không phải bằng chứng thực thi.

## VIỆC NGƯỜI DÙNG CẦN LÀM TIẾP THEO

1. Review mục 2–7: có duyệt HeadObservation/observe, FaceContext bbox-only, synchronous RGB không mirror, no-signal khi count unknown và head-only gaze invalid/model_error không? Chỉ duyệt tài liệu không tự động khởi chạy Task 2B; hãy xác nhận rõ phạm vi triển khai.
2. Gửi tin nhắn mục 8 cho Kha; xác nhận crop-only có khả thi, crop/normalization, raw-degree output/sign, checkpoint/dependencies và close/lifecycle. Nếu cần detector riêng, gửi yêu cầu evidence bbox để thiết kế lại matching trước.
3. Câu hỏi còn mở: Gaze nhận envelope này được không; có redetect không; padding do ai làm; dấu/reference frame cụ thể; semantics valid/uncalibrated; output khi thiếu model; lịch có source/checkpoint. Với Huy sau này: timestamp clock, stream/session ownership và lifecycle FastAPI — chưa chặn demo local nhưng chặn production realtime.
4. Gửi lại bằng chứng: phản hồi Kha bằng văn bản; source/entry point và API example nếu đã có (không gửi credential); bảng động tác Head trái/phải/lên/xuống/nghiêng → dấu delta đã quan sát; log text readiness/error hoặc kết quả lệnh khi có. Không cần gửi hay lưu raw camera images mặc định.
5. **Task 2B có thể bắt đầu nhánh Head-only bước 1–4 sau khi người dùng duyệt các quyết định trên. Chưa sẵn sàng cho dual-model bước 5 trước xác nhận/source của Kha. Hiện chưa bắt đầu Task 2B.**

ĐÃ DỪNG TẠI TASK 2A. Chờ người dùng xác nhận trước khi triển khai Task 2B.

Model asset: `backend/models/face_landmarker.task` must be provisioned locally before running model-dependent commands. The model binary is not committed. All PowerShell commands above assume the repository root as the current directory.


## 11. Task 2B — triển khai thực tế Head-only

### File/function mapping và luồng

- `frame_context.py`: frozen dataclasses `FaceContext`, `HeadObservation`; `FaceContext.__post_init__` kiểm tra integer half-open box không rỗng, `validate_bounds` kiểm tra biên ảnh. Frozen container không làm public Pydantic Head thành frozen; consumer không được mutate Head của observation.
- `head_adapter.py`: `observe` validate RGB, khóa lifecycle, detect đúng một lần, trả observation; `_context` lấy envelope landmarks; `predict` delegate và trả `.head`. Protocol và pose conversion không đổi.
- `service.py`: `VisionService.__init__` mượn adapter; `process_frame` validate frame/metadata trước observe, áp policy, tạo VisionSignal với UTC sau xử lý; `VisionFrameError` nghĩa frame không có signal đáng tin. `status()` và API readiness giữ nguyên. `gaze_readiness_reason=not_integrated` chỉ là thông tin nội bộ, không phải inference failure.
- `vision_webcam.py`: `main(argv)` sở hữu adapter/camera, BGR→RGB→service→signal; `render_signal` dùng renderer Head cũ và footer trạng thái. UUID synthetic cho session/stream, frame_id tăng mỗi frame đọc được, version=0, captured_at_ms dùng Unix ms local. Không DB/auth/WS/upload/lưu ảnh.
- Tests mới: `test_observation.py`, `test_service.py`, `test_vision_webcam.py`.

Input: numpy uint8 H×W×3 RGB gốc không mirror, H/W>0; session_id/stream_id là UUID objects; frame_id/state_version/captured_at_ms là Python int >=0, không bool/coercion. Output giữ metadata và public VisionSignal schema; processed_at timezone-aware UTC sau xử lý. Adapter/service không cache frame hoặc kết quả cũ.

| Detector count | Head | Gaze | Output |
|---|---|---|---|
| 0 | invalid/no_face, góc null | invalid/no_face, góc null | Signal count=0 |
| 1 | pose thật; valid raw vẫn calibrated=false | invalid/model_error, góc null | Signal count=1 |
| >=2 | invalid/multiple_faces, góc null | invalid/multiple_faces, góc null | Signal count thực detector, cap cấu hình 2 |
| None | invalid/model_error nội bộ | không suy luận | VisionFrameError; không phát Signal |

BBox: floor minima/ceil maxima của landmark normalized nhân kích thước gốc, giao với [0,W]×[0,H] để loại vùng ngoài ảnh. Không thêm padding; reject envelope degenerate/nonfinite/missing hoặc giao rỗng. Box half-open integer nằm trong ảnh, không phải identity/matching evidence. Bbox lỗi không làm Head pose tốt thành invalid; context=None, không dùng unmatched_face. Pose lỗi vẫn giữ count đáng tin. Result no-face nhưng có pose matrix là không nhất quán → count unknown.

Lỗi input/metadata → ValueError trước inference; detector failure được adapter biểu diễn count=None và service chuyển thành VisionFrameError. Unexpected exceptions từ injected adapter không bị service nuốt. Demo xóa signal cũ khi lỗi frame có kiểm soát; lỗi camera dừng với thông báo và cleanup. Service không close adapter; demo context manager close model, finally release camera/destroy windows.

### Chạy thủ công từ repository root (PowerShell)

Chuẩn bị Python environment với requirements-dev.txt và requirements-vision.txt, đặt model cục bộ tại `backend/models/face_landmarker.task` (không commit binary). Không có download tự động.

```powershell
& .\backend\.venv\Scripts\python.exe -m backend.demos.vision_webcam --head-only --model backend/models/face_landmarker.task
# Camera khác:
& .\backend\.venv\Scripts\python.exe -m backend.demos.vision_webcam --head-only --camera 1 --model backend/models/face_landmarker.task
```

Kiểm tra không mặt/một mặt/hai mặt, ra khỏi khung, pose/valid/calibrated=false, Gaze unavailable, q và cleanup. Các lệnh trong roadmap 2A cho Gaze/tính năng tương lai vẫn là kế hoạch.

### Verification tự động

Đã chạy từ checkout linh bằng Python environment sẵn có của dự án nguồn (chỉ dùng interpreter, không sửa source/environment); tắt bytecode và cache pytest:

```powershell
# $python là executable của environment đã có đủ dependency.
& $python -B -m pytest -p no:cacheprovider backend/tests -q
& $python -B -m pip check
 git diff --check
```

Kết quả: **92 passed, 1 skipped**, một Starlette/AnyIO DeprecationWarning; pip check không có dependency hỏng. Smoke model thật vẫn opt-in, chưa chạy. Không có tuyên bố đã kiểm chứng webcam/model thật trong Task 2B. Không thấy cấu hình lint/format của backend nên không thêm công cụ mới.

### Giới hạn, khác biệt với kế hoạch

Chưa có Gaze/crop-only contract đã kiểm chứng với Kha, matching hai model, calibration hoặc đo FPS/accuracy/dấu vật lý. Không sửa schemas, public model-status, startup, Realtime hoặc BE1. Face geometry nằm trực tiếp trong FaceContext/adapter thay vì thêm helper chưa có consumer vào face_matching.py. Demo dùng adapter context manager vì chỉ có một resource model, không cần ExitStack. Nhận UUID object/int nghiêm ngặt để tránh coercion metadata; cần review nếu caller tương lai muốn truyền UUID strings. Bbox clipping không phải padding và cần kiểm chứng thực tế với crop model Gaze trước khi tích hợp. Chờ người dùng kiểm tra webcam trước commit hoặc Task 2C.
