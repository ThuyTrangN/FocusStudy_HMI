# Calibration, camera và realtime — 07/12/2026

Nền: focusstudy-webcam-support-fix-bug, c82a5b5. Hai PDF bàn giao của Kha/Linh
xác nhận backend đã có screen profile và SQLite; frontend trước đây chỉ dùng center.
Đợt này nối frontend và sửa realtime, không đổi model/checkpoint hay ngưỡng nghiên cứu.

## Hành vi

- Head thu tại center; gaze gửi profile=screen và dùng steps/positions từ backend.
  Overlay phủ viewport cố định, polling target lấy samples/required; đủ mẫu mới chuyển.
  Hủy khi đóng camera, đổi phiên, đổi kích thước, ẩn tab hoặc rời component. Timeout
  từng target 45 giây báo thử lại, không coi thời gian chờ là thành công.
- Kết quả/quality/version do backend quyết định. Hiển thị trạng thái calibrated riêng
  từng nhánh, hướng dẫn nhìn giữa để kiểm tra baseline khi mở lại. Không tự mở camera.
- Dừng media ngay trước REST pause/break/finish/off/feedback nghỉ/học ngoài web.
  Lỗi REST giữ camera tắt và có retry. getUserMedia và socket/calibration cũ không
  được cập nhật component hiện tại. Frame đang chờ quá 10 giây sẽ đóng camera.
- Receiver WS không chờ inference. Mỗi socket có một task; frame dư bị bỏ và có ACK.
  Trước/sau inference kiểm tra auth, owner, running/version và current stream.
  Camera/visibility generation loại kết quả cũ; sau guard mới ghi mẫu, áp calibration,
  tạo observation/prompt. Công việc model chạy ở thread; gate không chờ ngăn tạo
  hàng đợi native khi reconnect. Lệnh hủy không thể cắt ngang native model call đã
  chạy nhưng kết quả của nó bị bỏ, không có side effect nghiệp vụ.
- Chỉ tạo sự kiện từ góc khi nhánh calibrated và baseline hiện tại sử dụng được.
  No-face là thông báo quan sát riêng. Không khóa episode nếu prompt bị hoãn/chặn.
- Calibration vẫn lưu SQLite và kiểm tra lại theo stream. Feedback ghi chú ở B
  hoãn head-down/gaze-down, không hoãn gaze ngang; A chỉ ghi phản hồi.
- Không lưu frame/video, không bật tracker tương tác, không sửa kho DB/PDF thật.

## Cách chạy và thử

Từ root: dùng .venv-vision, cài requirements-vision.txt và L2CS theo README.
Với DB demo riêng đã backup hoặc DB mới, chạy alembic upgrade head rồi uvicorn
backend.app.main:app --host 127.0.0.1 --port 8000. Frontend: npm run dev.
Mở localhost:8082, tạo phiên/bắt đầu, bật webcam, hiệu chỉnh đầu rồi mắt.
Thử thiếu mẫu/che mặt, hủy/thử lại, tắt/bật webcam, pause/nghỉ/kết thúc;
thử mất kết nối backend. Camera phải tắt ngay và không tự mở lại.

## Kiểm chứng và giới hạn

Backend tests dùng DB tạm, bao phủ migration bảo toàn dữ liệu, calibration nhiều
target/verification, restart/recheck, suppression A/B và lệnh off/finish/logout/
reconnect khi inference bị chặn. Browser tests gồm luồng ứng dụng thật và fixture
component với MediaStream giả/API calibration giả để kiểm tra race và trạng thái.
Fixture không chứng minh độ chính xác model hay hiệu quả nhắc trên người thật.

Chưa nghiệm thu webcam thật, hướng/trục các biên trên từng máy, đo precision/recall,
latency p95, CPU/RAM hoặc nghiên cứu A/B. Chưa làm coverage report, PDF viewer mới,
Docker AI hoặc tracker. Chưa migrate DB học thật, commit, push hay deploy.


## Kết quả thực chạy của đợt này

- .venv-vision: toàn bộ backend 173 pass, 0 fail, 0 skip; một cảnh báo deprecation
  Starlette/AnyIO. Hai test migration dùng head từ ScriptDirectory, giữ kiểm tra
  dữ liệu/FK/integrity trên bản sao.
- Frontend unit: 9 pass; Vite build pass. Toàn browser 25 pass (17 ca cũ + 8 ca
  regression mới). Sau guard cuối hủy do resize, 8 ca liên quan chạy lại pass;
  không cộng lượt chạy lại thành ca độc lập. Đã xem ảnh overlay target.
- Replay ảnh portrait đã có qua giải mã JPEG và hai model thật: 1 khuôn mặt,
  head.valid=true, gaze.valid=true; chưa calibrated đúng kỳ vọng. Không bật camera.
- Không thay DB học thật, không chạy migration lên DB thật, không tự chạy dịch vụ
  cổng 8000/8082 hoặc commit/push/deploy.

## Chạy thử local với DB riêng

PowerShell thứ nhất tại D:\Trang\HMI (đảm bảo cổng 8000 trống):

```powershell
$env:FOCUSSTUDY_DB='data/webcam-local-test.sqlite3'
$env:FOCUSSTUDY_DOCS='data/webcam-local-documents'
.\.venv-vision\Scripts\python.exe -m alembic -c backend/alembic.ini upgrade head
.\.venv-vision\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

PowerShell thứ hai tại D:\Trang\HMI\frontend: `npm run dev`.
Mở http://localhost:8082, đăng ký tài khoản demo mới (DB này tách biệt dữ liệu cũ).
Để dùng DB cũ, chuẩn bị backup SQLite nhất quán trước khi migration; không xóa
hay ghi đè DB cũ bằng DB test. Các lệnh env trên chỉ có hiệu lực trong terminal đó.

## Kiểm tra trước commit

Sau bổ sung cửa sổ gaze ổn định và thời gian chờ chuyển target: 7 test calibration đạt. Bộ 173 backend / 25 browser ở trên là kết quả trước bổ sung này.
