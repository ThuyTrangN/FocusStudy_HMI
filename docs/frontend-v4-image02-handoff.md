# FocusStudy UI v4 — ảnh 02

Repo `D:\Trang\HMI`, nhánh `main`. Giữ các thay đổi chưa commit của ảnh 01 và backend break countdown. Tác vụ này chỉ chỉnh frontend và tài liệu; không reset/chuyển nhánh/áp dụng stash, không commit/push/deploy, không migrate database người dùng.

## Màn và luồng

- Thiết lập: mục tiêu, preset 25/50/tùy chỉnh (1–1440 phút), ba hoạt động reading/exercise/watching, chọn nhiều PDF, tìm/phân trang, upload và lựa chọn camera mặc định tắt.
- Tạo và bắt đầu: tạo ready → gắn từng PDF → chọn PDF đầu tiên theo thứ tự người dùng chọn → GET snapshot → start → GET xác nhận running. Không tính active trong bước chuẩn bị.
- Không gian học: PDF trái, timer/camera/mục tiêu phải; mobile timer trước PDF. Tab PDF thay active document qua API, dùng viewer PDF.js và vị trí đọc riêng hiện có. Có thêm/gỡ, xác nhận gỡ, mở tab riêng, thử lại lỗi PDF, toàn màn hình.
- Paused: overlay trong PDF, giữ vị trí, đóng băng thời gian học. Resume không bật camera.
- Break: chọn phút trước lệnh break, đếm ngược theo snapshot, hết giờ hiển thị nhãn và vẫn chờ resume/finish.
- Kết thúc: modal mục tiêu và thời gian học thực tế → command finish → GET xác nhận completed → báo cáo. A/B vẫn truy cập khảo sát qua mục Buổi đánh giá; phiên completed trong không gian học cũng giữ nút khảo sát.
- Camera: bấm chủ động để xin quyền; bật/tắt, thu gọn/mở rộng (thu gọn không dừng stream), trạng thái quyền và model độc lập. Không hiển thị đường dẫn model trong thông báo người dùng. Dừng track ngay khi pause/break/finish/cancel, kể cả lỗi API; cleanup khi unmount/logout/401. Không tự mở lại khi resume.

## Contract nghỉ đã dùng

Nguồn: `docs/break-countdown-handoff.md`, schemas/router/service hiện có trong checkout.

`POST /api/v1/sessions/{sid}/break`: trường Command thông thường + `duration_ms`, integer 60000–86400000; mặc định 300000 (5 phút). FE cho nhập 1–1440 phút và nhân 60000.

Snapshot: `break_duration_ms`, `break_ends_at` (UTC từ backend), `break_remaining_ms` tại `server_time`, `break_expired`. FE lấy remaining từ snapshot tại thời điểm nhận (`performance.now`) rồi trừ thời gian đơn điệu. Không dùng giờ máy để tự dựng deadline. GET mới sau command, vì retry idempotent có thể trả cache cũ. Đồng bộ định kỳ 15 giây, focus, visibility, online, refresh.

Hết nghỉ: remaining chặn về 0, không tự resume, không tự bật camera, không ngừng tính break thực tế. Legacy break không có kế hoạch hiển thị “chưa ghi nhận kế hoạch” với giá trị chưa biết, không tự mặc định 5 phút.

Timer học: planned_duration_ms trừ active_ms; chỉ ngoại suy khi running. Pause/break/terminal không tăng active. Hết thời lượng dự kiến không tự kết thúc.

## Phục hồi và idempotency

`sessionStorage` key `focusstudy:setup:<userId>` lưu ID phiên/tài liệu, tên/dung lượng/số trang PDF, mục tiêu/thời lượng/hoạt động, lựa chọn camera và payload command start khi cần. Không lưu token/password/PDF bytes. Xóa khi hoàn tất, đăng xuất hoặc 401. Chỉ dùng trong tab/browser session hiện tại.

- Ghi dấu create-uncertain trước khi gửi, lưu sid ngay khi có phản hồi.
- Link retry đọc GET documents, bỏ qua PDF đã gắn, dùng cùng sid. Upload thành công không lặp lại để retry link.
- Mất phản hồi create: đọc các phiên mở, yêu cầu người dùng kiểm tra và xác nhận dùng một phiên thường ready trước khi tiếp tục; không tự cho rằng phiên bất kỳ là kết quả vừa tạo. Không tạo lại khi còn phiên mở.
- Mất phản hồi start: đọc snapshot; running với start đã ghi nhận thì mở lại, còn ready thì retry đúng event_id/payload cũ. Không gửi start thứ hai nếu GET đã xác nhận running.
- Ready còn kế hoạch có nút mở/tiếp tục chuẩn bị. Bỏ kế hoạch trình duyệt không xóa phiên hoặc PDF trên server.
- Mutation lifecycle giữ pending payload khi network/5xx, retry đúng mã cũ. 409 tải lại snapshot để kiểm tra, không tự sửa version rồi gửi lệnh mới.
- Mất kết quả upload không có idempotency server: không tự upload lại, yêu cầu kiểm tra thư viện. Không hứa hủy request đồng nghĩa rollback server.

## File

- `frontend/src/SessionSetup.jsx`: form, danh sách PDF và điều phối chuẩn bị.
- `frontend/src/setupRecovery.js`: lưu/đọc/xóa phục hồi theo user.
- `frontend/src/StudyPanel.jsx`: workspace, PDF, lifecycle, dialog và đồng bộ snapshot.
- `frontend/src/studyTimers.js`, `studyTimers.test.js`: tính thời gian học/nghỉ, chặn âm, legacy unknown.
- `frontend/src/study-v4.css`: thiết kế ảnh 02 và responsive.
- `frontend/src/WebcamSupport.jsx`: trình bày camera, collapse, giải thích bị chặn và rút gọn thông báo model; giữ logic frame/calibration/support.
- `frontend/src/main.jsx`, `AppShell.jsx`: userId, camera hint, breadcrumb thiết lập và xóa recovery.
- `frontend/tests/image02.spec.js`, `image02_fixture.py`: kiểm thử mới và fixture expiry chỉ cho database thử nghiệm.
- `frontend/tests/ui-v4.spec.js`: cập nhật kỳ vọng tạo/bắt đầu và finish→report mới.
- `frontend/tests/webcam.spec.js`: kỳ vọng thông báo từ chối camera tiếng Việt.

## Kiểm chứng và ảnh

Các suite liên quan: `image02.spec.js`, `ui-v4.spec.js`, `webcam.spec.js`. Kiểm thử database/PDF riêng trong `data/study-flow-tests`, camera giả (không mở camera thật).

Ảnh desktop/mobile: `data/ui-v4-image02/`:
- `01-setup-desktop.png`, `02-setup-mobile.png`.
- `03-running-desktop.png`, `08-running-mobile.png`.
- `04-paused-desktop.png`, `05-paused-mobile.png`.
- `06-break-desktop.png`, `07-break-mobile.png`.

Bao phủ: preset/hoạt động, nhiều PDF, không PDF, thứ tự create/link/select/start, lỗi PDF thứ hai/reload, mất response create/start, recovery/logout, trang đọc riêng, blocked camera, pause error và đúng payload retry, camera-off sau resume, countdown/reload/deadline expiry thực, modal finish/report, A/B/survey, auth/dashboard/admin và guards webcam.

## Giới hạn

- Sidebar và token giữ ảnh 01; PDF viewer dùng PDF.js hiện có, không thêm toolbar zoom hoặc viết lại renderer trong tác vụ này.
- Model assets không có trong môi trường test: trạng thái thiếu được hiển thị thật. Không xác nhận chất lượng nhận diện bằng camera thật.
- Recovery chỉ trong sessionStorage: nếu đóng toàn bộ phiên trình duyệt/mất storage, vẫn tìm phiên ready qua danh sách nhưng không khôi phục tự động danh sách PDF chưa gắn.
- Chọn camera khi thiết lập là lựa chọn nhắc bật sau start, không tự gọi getUserMedia; người dùng bấm Bật webcam thêm một lần để cấp quyền.
- Native fullscreen phụ thuộc trình duyệt; nếu bị chặn có thông báo. Upload không có rollback/idempotency backend nên kết quả không chắc chắn cần người dùng đối chiếu thư viện.
- Bộ test cũ `study-flow.spec.js` và position có kỳ vọng giao diện trước v4; không tuyên bố toàn bộ suite cũ pass. Suite ảnh 02 và suite v4 đã cập nhật kiểm tra các luồng liên quan.
- Backend nghỉ có migration chưa áp dụng cho DB thường. Cần làm theo handoff backend trước khi chạy trên dữ liệu thật; tác vụ FE không thay đổi DB đó.

Không để server thử nghiệm chạy sau bàn giao.

## Kết quả cuối

- `npx playwright test image02.spec.js ui-v4.spec.js webcam.spec.js`: 20/20 pass trong cùng một lượt.
- `npm test`: 11/11 pass.
- `npm run build`: pass; giữ cảnh báo chunk PDF lớn và directive use client của Lucide được Vite bỏ qua.
