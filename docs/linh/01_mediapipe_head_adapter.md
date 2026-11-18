# Task 1 — MediaPipe Head Adapter

Ngày thực hiện: 18/11/2026. Phạm vi: suy luận hướng đầu thô từ frame đã decode và demo webcam local. Chưa triển khai Vision matching, Calibration, Gaze, Behavior hay Realtime. Không lưu hoặc upload frame.

**Cập nhật Task 1.1:** demo dùng panel riêng thay overlay trực tiếp lên video; xem phần cuối. Các khoảng dòng và mô tả demo trong phần Task 1 bên dưới là snapshot trước Task 1.1, không phải vị trí hiện tại của demo/tests.

## 1. Audit và quyết định giữ contract

Đã đọc `docs/contracts.md`, `docs/architecture.md`, `docs/module-ownership.md`, `docs/implementation-status.md`, source adapter/schema/service và tests/dependencies.

Trước task, `HeadAdapter` chỉ là Protocol, chưa có model hay inference. `vision/service.py:3–5` chỉ trả hai nhánh `not_integrated`; không có caller đang sử dụng HeadAdapter. `schemas.py:6–14` đã định nghĩa Branch/Head với góc hữu hạn hoặc null. `VisionSignal` ở dòng 16–25 có metadata và face_count, nhưng Head không có face_count, landmarks hoặc identity. `gaze_adapter.py:4–6` nhận face_context chưa có cấu trúc cụ thể. Các file này không được thay đổi.

Giữ nguyên chữ ký `HeadAdapter.predict(frame: object) -> Head` và toàn bộ Pydantic schemas. Bổ sung implementation theo structural typing, không đổi Protocol thành concrete class. Không tự nối model vào startup hoặc đổi endpoint models/status: endpoint tiếp tục báo `not_integrated`, phản ánh đúng tình trạng chưa tích hợp service.

Các khoảng trống cần thống nhất trước task tiếp theo: mặt nào được gaze sử dụng; shape face_context; nơi truyền face_count; quy ước dấu và ảnh mirror giữa hai pipeline; cách Vision/Calibration diễn giải valid/uncalibrated. Chưa thêm field chung hoặc tự quyết định cho Kha.

## 2. File thay đổi và vị trí source

Khoảng dòng dưới đây tính trên source sau Task 1, không tính file report này.

| File / thành phần | Dòng | Nguồn gốc và vai trò |
|---|---:|---|
| `backend/app/modules/vision/head_adapter.py`: HeadAdapter.predict | 7–9 | Protocol có sẵn, giữ nguyên contract |
| HeadAdapterInitializationError | 12–13 | Thêm mới, lỗi khởi tạo có exception cause |
| matrix_to_angles | 16–57 | Thêm mới, kiểm tra matrix và tách Euler |
| MediaPipeHeadAdapter | 60–147 | Thêm mới, implementation đồng bộ |
| MediaPipeHeadAdapter.__init__ | 72–97 | Nạp model local, CPU, IMAGE, tối đa hai mặt |
| MediaPipeHeadAdapter._invalid | 100–102 | Head lỗi với toàn bộ góc null |
| MediaPipeHeadAdapter.predict | 104–134 | Validate frame, suy luận, chuyển Head |
| MediaPipeHeadAdapter.close | 136–141 | Đóng model một lần |
| __enter__ / __exit__ | 143–144 / 146–147 | Quản lý vòng đời bằng with |
| `backend/demos/__init__.py` | 1 | Package demo mới |
| `backend/demos/head_webcam.py`: main | 11–56 | Demo mới: camera → inference → overlay → q → cleanup |
| `backend/requirements-vision.txt` | 1–5 | Dependency vision/demo mới, include requirements backend |
| `backend/tests/vision/test_head_adapter.py` | 1–179 | Unit tests mới |
| `backend/tests/vision/test_head_adapter_smoke.py` | 1–23 | Smoke test mới, opt-in |
| `backend/tests/vision/test_head_webcam.py` | 1–67 | Tests demo mới, camera/GUI được mock |
| `docs/linh/01_mediapipe_head_adapter.md` | Toàn file | Báo cáo mới |

Không sửa Gaze, Calibration, Behavior, database, ai_core hoặc các dependency chung. Không khởi tạo Git, commit hay push. Thư mục nhận được không có metadata Git nên không có git diff; bảng trên là danh sách file do task tạo/sửa.

## 3. Chạy demo trên PowerShell

Từ repository root:

```powershell
# Run the following commands from the repository root.
& .\backend\.venv\Scripts\python.exe -m pip install -r .\backend\requirements-vision.txt
& .\backend\.venv\Scripts\python.exe -m backend.demos.head_webcam
```

Chọn camera hoặc model khác:

```powershell
& .\backend\.venv\Scripts\python.exe -m backend.demos.head_webcam --camera 1 --model 'backend/models/face_landmarker.task'
```

Đặt focus vào cửa sổ camera rồi nhấn `q`. Model mặc định được tìm theo vị trí file demo, không tải tự động. Không cần chạy FastAPI. Cần OpenCV có GUI; không cài đồng thời các biến thể opencv-python/opencv-contrib-python/headless dùng chung namespace cv2. Dependency dùng opencv-contrib-python vì môi trường hiện tại đã có bản này.

Overlay xanh hiển thị yaw/pitch/roll, RAW / UNCALIBRATED; overlay đỏ hiển thị INVALID và reason. Camera hiển thị không lật ngang, inference cũng không mirror. Thông báo nhắc physical directions chưa được xác minh. Lỗi mở/đọc webcam hoặc khởi tạo model được ghi ra stderr, chương trình trả mã 1. Camera và cửa sổ được giải phóng trong finally.

## 4. Input/output và execution trace

Input là `numpy.ndarray`, dtype `uint8`, shape `(H, W, 3)`, H/W dương, kênh RGB, đã decode. Adapter không nhận JPEG bytes, BGR, RGBA hay float tensor. Array không contiguous được copy sang contiguous. Không thể tự nhận biết một array đúng shape thực chất có phải BGR hay mirror; caller chịu trách nhiệm.

```python
with MediaPipeHeadAdapter(local_model_path) as adapter:
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    head = adapter.predict(rgb)
```

Ví dụ Head từ một matrix tổng hợp, không phải kết quả camera:

```json
{"valid":true,"calibrated":false,"reasons":["uncalibrated"],"yaw_deg":15.0,"pitch_deg":-20.0,"roll_deg":5.0}
```

Ví dụ không có mặt:

```json
{"valid":false,"calibrated":false,"reasons":["no_face"],"yaw_deg":null,"pitch_deg":null,"roll_deg":null}
```

`valid=True` ở đây chỉ nghĩa hướng đầu thô đủ điều kiện kỹ thuật; không có nghĩa đã calibration, face matching hoặc kiểm chứng tư thế. `calibrated=False` và reason uncalibrated luôn được giữ cho nhánh thành công. Đây là quyết định của implementation cần team xác nhận khi nối service; chưa thay invariant trong schema chung.

Luồng thực tế: `head_webcam.main` → `VideoCapture.read()` trả `(ok, bgr)` → `cvtColor()` trả RGB → `adapter.predict(rgb)` → kiểm tra frame → tạo `mp.Image(SRGB)` → `landmarker.detect(image)` trả FaceLandmarkerResult → đếm `face_landmarks` → lấy `facial_transformation_matrixes[0]` → `matrix_to_angles()` trả tuple `(yaw, pitch, roll)` → dựng Head → demo vẽ text lên BGR → `imshow()` → `waitKey()` nhận q → thoát with gọi close → finally release camera, destroyAllWindows. Không có Vision Service trong call chain hiện tại.

## 5. Model và vòng đời

Constructor kiểm tra đường dẫn local tồn tại và là file; import MediaPipe khi khởi tạo implementation. BaseOptions chỉ định CPU, không yêu cầu GPU. FaceLandmarkerOptions dùng IMAGE, `num_faces=2`, `output_facial_transformation_matrixes=True`, blendshapes tắt. Mặc định confidence của thư viện được giữ; chưa tối ưu ngưỡng hoặc FPS.

IMAGE là suy luận đồng bộ từng frame. Demo có vòng lặp trực tiếp nhưng không dùng LIVE_STREAM hoặc tracking VIDEO; không phải cam kết hiệu năng realtime. Chọn IMAGE để tương thích Protocol không có timestamp, không tự thêm yêu cầu đồng hồ cho caller.

Một adapter sở hữu một model, tái sử dụng qua các frame. Lock serialize predict/close. close idempotent, gọi native close đúng một lần. Đánh dấu closed trước native close; nếu cleanup lỗi thì exception được truyền ra, không retry tự động. Dùng after-close báo RuntimeError. Không dựa vào garbage collection để giải phóng. Constructor lỗi không tạo instance sử dụng được; lỗi native được giữ ở `__cause__`.

## 6. Matrix, hệ tọa độ và công thức

Theo [Face Landmarker](https://developers.google.com/edge/mediapipe/solutions/vision/face_landmarker), matrix mô tả biến đổi canonical face sang detected face. Cách diễn giải sử dụng:

```text
M = [ R  t ]     p_observed = M @ p_canonical (vector cột homogeneous)
    [ 0  1 ]     R = M[:3, :3], t = M[:3, 3]
```

Không lấy góc từ normalized landmark x/y/z; không dùng translation để tính Euler. Python binding đã trả ndarray 4×4 đúng hàng/cột. Source local `mediapipe/tasks/python/components/containers/matrix_c.py`, MpMatrixC.to_numpy, đã chuyển dữ liệu native column-major thành ndarray; adapter không transpose thêm.

[Face Geometry](https://github.com/google-ai-edge/mediapipe/blob/master/docs/solutions/face_mesh.md) mô tả metric space tay phải, camera tại gốc nhìn theo −Z. Quy ước dùng ở đây: +X sang phải, +Y lên trên, +Z hướng về camera. Đây là hệ metric, khác ảnh có hàng pixel tăng xuống dưới. Mối liên hệ hướng chuyển động của người với dấu output vẫn cần kiểm chứng camera/model local.

Định nghĩa chính xác của adapter: phép quay active, extrinsic quanh các trục cố định X rồi Y rồi Z, vector cột:

```text
R = Rz(roll) @ Ry(yaw) @ Rx(pitch)
h = hypot(R00, R10)
yaw   = atan2(-R20, h)
pitch = atan2(R21, R22)
roll  = atan2(R10, R00)
```

Đổi radian sang độ sau cùng. yaw có nhánh chính [−90°, 90°]; pitch/roll trong [−180°, 180°]. Ở gimbal lock `h <= 1e-7`, roll được đặt 0 theo quy ước biểu diễn, pitch = atan2(−R12, R11). Đây là biểu diễn tương đương của matrix hợp lệ, không phải điền zero khi inference lỗi. Không dùng để suy ra tư thế vượt miền đã kiểm chứng.

Trước khi tách góc: matrix phải thực, numeric, 4×4 và hữu hạn; hàng cuối gần [0,0,0,1] với atol 1e-5; RᵀR gần I và det(R) gần +1 trong sai số 1e-3. SVD chỉ chỉnh drift nhỏ về SO(3), không cứu matrix scale/shear/reflection sai. Nếu model thực trả biến đổi ngoài điều kiện rigid này, adapter báo model_error; cần khảo sát trước khi thay tolerance.

Test synthetic xác nhận công thức, thứ tự tích, translation không ảnh hưởng, không transpose nhầm, hai dấu của từng trục và gimbal lock. Chúng không chứng minh rằng người quay trái sẽ nhận yaw dương, hoặc nhìn lên sẽ nhận pitch dương. Chưa hard-code flip sign theo phỏng đoán; chưa gọi identity matrix là baseline camera đã calibration.

## 7. Trạng thái lỗi

| Tình huống | Kết quả |
|---|---|
| Model/dependency thiếu, asset lỗi, native init lỗi | HeadAdapterInitializationError, không trả Head giả |
| Input sai type/dtype/shape hoặc rỗng | ValueError trước inference |
| predict sau close | RuntimeError |
| Không phát hiện mặt, matrix list rỗng | invalid / no_face |
| Phát hiện ít nhất hai mặt | invalid / multiple_faces; không chọn mặt đầu |
| NaN/Inf trong matrix | invalid / non_finite |
| Matrix malformed, không rigid, thiếu matrix, result mâu thuẫn hoặc native detect lỗi | invalid / model_error |
| Native close lỗi | Exception truyền cho owner |

Tất cả Head invalid đều calibrated=false, ba góc null. Không dùng góc 0 làm fallback. Schema hiện chỉ cho reason tổng quát nên malformed matrix và inference exception cùng dùng model_error; chưa có payload diagnostic chi tiết. Không log frame hoặc landmark.

`num_faces=2` là giới hạn output, không phải chứng nhận ảnh chỉ có một người. Mặt quá nhỏ, tối, che khuất hoặc ngoài vùng phát hiện có thể bị bỏ sót. Adapter từ chối nhiều mặt *đã được phát hiện*, không đảm bảo phát hiện mọi mặt. Không dùng num_faces=1 để tuyên bố kiểm tra multi-face.

## 8. Kiểm thử và kết quả thực chạy

Môi trường đã kiểm tra: Python 3.12.10, MediaPipe 1.2.3, NumPy 2.5.4, opencv-contrib-python 5.0.0.93; các bản vision được pin trong requirements-vision.txt. Ban đầu venv thiếu pytest; đã cài pytest 8.3.5 và httpx 0.28.1 theo requirements-dev hiện có.

```powershell
& .\backend\.venv\Scripts\python.exe -m pip install -r .\backend\requirements-dev.txt
& .\backend\.venv\Scripts\python.exe -m pytest backend/tests/vision -q
& .\backend\.venv\Scripts\python.exe -m pytest backend/tests -q
& .\backend\.venv\Scripts\python.exe -m pip check
& .\backend\.venv\Scripts\python.exe -m backend.demos.head_webcam --help
```

Kết quả: vision **49 passed, 1 skipped** (2.41 s); toàn backend **65 passed, 1 skipped** (4.54 s); pip check: **No broken requirements found**; demo --help hoạt động. Một DeprecationWarning từ Starlette/AnyIO có sẵn, không liên quan adapter.

Tests unit mock factory FaceLandmarker, dùng file giả ở tmp_path và matrix tổng hợp: không cần model thật, không mở webcam. Cần cài requirements-vision để có NumPy/MediaPipe/OpenCV. Synthetic helper rotation ở test_head_adapter.py:13–24; fixture adapter:28–39; test góc/gimbal/matrix:46–65; Head/options:68–80; thiếu/nhiều mặt:85–95; malformed/nonfinite:101–113; result/native errors:121–130; input:135–145; cleanup:148–165; init:168–179. Test demo overlays/q ở test_head_webcam.py:13–46 và camera open/read failures ở 50–67.

Smoke opt-in dùng model local thật, không camera, không tải dữ liệu:

```powershell
$env:FOCUSSTUDY_HEAD_SMOKE = '1'
try {
    & .\backend\.venv\Scripts\python.exe -m pytest backend/tests/vision/test_head_adapter_smoke.py -q
} finally {
    Remove-Item Env:FOCUSSTUDY_HEAD_SMOKE
}
```

Có thể đặt FOCUSSTUDY_HEAD_MODEL để đổi asset. Khi đã opt-in mà thiếu model thì fail rõ ràng, không skip âm thầm. Kết quả thực chạy: **1 passed** (2.70 s), model tạo được trên CPU, ảnh đen 256×256 trả no_face, đóng model thành công. Test này không kiểm tra chất lượng matrix khi có mặt, độ chính xác góc hoặc latency.

Lần chạy toàn backend trong sandbox bị treo tại tạo socketpair của Windows asyncio khi khởi tạo TestClient, trước request. Đã dừng, lấy traceback bằng faulthandler và chạy lại ngoài sandbox; kết quả 65 passed ở trên. Không sửa source liên quan để né lỗi môi trường.

Chưa chạy quan sát webcam thật hoặc đo độ chính xác góc. Demo đã được kiểm tra bằng --help và mocks: overlay ba góc, no_face/multiple_faces/model_error, q, release và cleanup.

## 9. Quy trình kiểm chứng webcam thủ công

1. Đóng app đang chiếm webcam, cấp quyền camera Windows, chạy lệnh demo. Kiểm tra feed không mirror và nút q hoạt động. Nếu camera 0 không đúng, thử --camera 1.
2. Ngồi chính diện, camera ngang mắt, đủ sáng. Đọc baseline thô trong vài giây; không yêu cầu góc phải đúng zero. Ghi lại bằng tay giá trị baseline và phiên bản model, không lưu frame.
3. Quay đầu sang trái của người dùng, về giữa, sang phải; mỗi động tác vài lần. Ghi dấu thay đổi yaw so với baseline, hai góc còn lại và mức dao động. Chưa kết luận dấu trước quan sát.
4. Nhìn lên/xuống để kiểm tra pitch; nghiêng tai về vai trái/phải để kiểm tra roll. Tách từng động tác; không dùng di chuyển toàn thân thay quay đầu. Lập bảng động tác thực → delta từng góc → dấu quan sát → đạt/chưa đạt.
5. Ra khỏi khung: phải có INVALID no_face. Cho người thứ hai vào khung, mặt đủ lớn và rõ: khi cả hai được phát hiện phải có INVALID multiple_faces. Thử che khuất/ánh sáng yếu để ghi nhận giới hạn, không xem việc bỏ sót là chứng nhận single-face.
6. Thử camera index sai hoặc model path sai để thấy lỗi rõ ràng; đóng demo bằng q rồi mở lại để kiểm tra tài nguyên được trả. model_error inference đã có test mock; không sửa model asset thật để tạo lỗi.
7. Thống nhất dấu với Kha trên cùng RGB frame không mirror trước khi nối gaze/calibration. Nếu cần mirror chỉ ở UI, phải chốt rõ frame dùng inference. Nếu đổi sign trong tương lai phải thêm test và ghi version quy ước.

Quy trình trên xác nhận hướng dấu và vận hành cơ bản. Muốn tuyên bố sai số góc cần ground truth, tập thử và phép đo riêng; chưa có dữ liệu đó trong task.

## 10. Tích hợp tiếp theo và câu hỏi bảo vệ

Vision cần nhận decoded RGB nhất quán cho cả hai adapter, quản lý lifecycle một lần, xử lý exceptions input/init khác invalid prediction, gắn frame/stream/version/time và loại stale ở tầng điều phối. Head hiện không trả face_count/context nên Vision chưa có dữ liệu matching từ interface này. Team cần chốt contract bổ sung hoặc nguồn context dùng chung trước khi tích hợp; task không dùng mutable last_face_count làm kênh ngầm. Lock giúp không gọi detect đồng thời nhưng không thay thế scheduler/backpressure.

Calibration cần lấy mẫu một mặt đã matched, hợp lệ và nằm trong tư thế được kiểm chứng; lưu baseline với version/quy ước trục nhất quán. Chưa chọn phương pháp trừ góc, chất lượng baseline hay ngưỡng behavior. Không dùng góc null làm zero hoặc đưa uncalibrated raw angles trực tiếp vào kết luận tập trung.

| Câu hỏi | Trả lời dựa trên implementation |
|---|---|
| Vì sao không dùng solvePnP? | Task dùng Face Landmarker đã cung cấp canonical-to-detected matrix; chưa cần thêm camera intrinsics/đối ứng điểm của một pipeline khác. Matrix model không phải ground truth. |
| Vì sao num_faces=2? | Cần có khả năng quan sát mặt thứ hai để từ chối; cấu hình một mặt không đủ chứng minh single-face. Hai cũng không bảo đảm phát hiện mọi người. |
| Vì sao không đảo dấu pitch/yaw? | Chưa kiểm chứng chuyển động vật lý trên camera local; test synthetic chỉ xác nhận quy ước đại số đã định nghĩa. |
| Matrix Python có cần transpose không? | Không; binding local đã decode column-major về ndarray. Transpose thêm sẽ đổi phép quay và sai vị trí translation. |
| Góc zero có nghĩa gì? | Identity rotation theo canonical model; không đồng nghĩa baseline cá nhân hoặc trạng thái tập trung. Lỗi luôn là null. |
| valid=true nhưng calibrated=false có mâu thuẫn không? | Trong adapter valid nói về kết quả thô dùng được; calibration là trách nhiệm nhánh khác. Schema cho phép; ý nghĩa tiêu thụ downstream cần chốt trước tích hợp. |
| Vì sao không chạy VIDEO để nhanh hơn? | Giữ Protocol hiện tại không timestamp; IMAGE là bước độc lập dễ kiểm tra. Tracking, timestamp và hiệu năng sẽ được cân nhắc ở tích hợp realtime. |
| Smoke test chứng minh điều gì? | Native init/inference/cleanup chạy với model local trên ảnh không mặt; chưa chứng minh dấu, accuracy hoặc matrix của mặt thật. |

Bước tiếp theo: chạy quy trình webcam, ghi bảng dấu quan sát; thống nhất context/matching với Kha rồi mới triển khai Vision Service và Calibration ở task riêng.

## 11. Task 1.1 — sửa bố cục và hướng dẫn kiểm tra dấu

Nguyên nhân xác định từ source: mỗi dòng cũ gọi putText hai lần tại cùng tọa độ (viền đen dày 4 pixel rồi chữ màu 1 pixel), có thể tạo cảm giác chữ nhân đôi/dày. Tất cả nội dung đặt trực tiếp trên ảnh, bước dòng cố định 27 pixel, không đo chiều rộng hay điều chỉnh theo độ phân giải. Chưa có ảnh lỗi thực tế để xác nhận có nguyên nhân hiển thị khác; không phát hiện vòng lặp vẽ lại nhiều frame trong source.

`backend/demos/head_webcam.py` thêm render_display: canvas mới gồm video bên trái và panel nền tối bên phải rộng 420 pixel. Preview giữ tỷ lệ và chỉ thu nhỏ khi vượt 800×600; inference vẫn nhận frame RGB gốc. Panel có HEAD POSE, STATUS, MANUAL DIRECTION CHECK và CONTROLS tách riêng. Mỗi dòng vẽ một lần với LINE_AA; đo getTextSize, wrap theo pixel, cộng cả chiều cao/baseline để tránh chồng chữ. Chiều cao canvas theo nội dung; không ép chữ vào khung camera nhỏ. Giá trị invalid hiển thị --, không giữ lại góc cũ. Không đổi Head Adapter, schema, số mặt hoặc dấu góc.

Chạy lại demo sau khi đóng phiên cũ bằng q:

```powershell
# Run the following commands from the repository root.
& .\backend\.venv\Scripts\python.exe -m backend.demos.head_webcam
```

Hướng dẫn luôn hiện trên panel, không cần bật mode: trái/phải tính theo người dùng; quay đầu trái/phải quan sát yaw, nhìn lên/xuống quan sát pitch, nghiêng tai về vai trái/phải quan sát roll. Chỉ đọc khi trạng thái hợp lệ, về giữa trước mỗi động tác, ghi dấu thay đổi so với tư thế giữa. Không tự gán dấu + cho hướng nào. Không tính/lưu baseline hoặc triển khai Calibration trong demo.

File thay đổi Task 1.1: `backend/demos/head_webcam.py`, `backend/tests/vision/test_head_webcam.py`, và report này. Tests bổ sung kiểm tra bounding box chữ không chồng/không vượt panel, vẽ một lần, không sửa input frame và giới hạn kích thước preview tại 320×240, 640×480, 1280×720, 1920×1080 cho cả valid/invalid. Tests vòng lặp camera/q/cleanup cũ vẫn chạy.

Lệnh thực chạy: `& .\backend\.venv\Scripts\python.exe -m pytest backend/tests/vision -q` → **57 passed, 1 skipped**; smoke test model thật mặc định skip và không chạy lại trong Task 1.1 vì adapter không đổi. `--help` của demo chạy thành công. Đã render và xem preview từ ảnh màu tổng hợp, không phải frame webcam; không lưu ảnh camera. Chưa quan sát lại webcam thật hoặc kiểm chứng hướng vật lý. Window mới có kích thước tối đa khoảng 1220×720 với các trạng thái được test; màn hình nhỏ hơn có thể cần giảm tỷ lệ hiển thị hệ điều hành. Feed độ phân giải thấp giữ kích thước gốc nên có vùng trống bên dưới.

Giới hạn còn lại: xác nhận trực tiếp bố cục trên màn hình dùng trình chiếu và ghi bảng dấu thực nghiệm bằng camera; chưa có căn cứ đổi dấu hoặc tuyên bố độ chính xác. Không thay Calibration, Gaze, Behavior hay Realtime, không commit/push.

Model asset: `backend/models/face_landmarker.task` must be provisioned locally before running model-dependent commands. The model binary is not committed. All PowerShell commands above assume the repository root as the current directory.
