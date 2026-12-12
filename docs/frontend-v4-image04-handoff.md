# FocusStudy UI v4 — ảnh 04

Repo `D:\Trang\HMI`, nhánh `main`. Đợt này chỉ sửa frontend, kiểm thử và tài liệu; giữ nguyên các thay đổi backend/migration có sẵn, ảnh 01/02/03 và database của preview. Chưa commit/push/deploy.

## Hành vi đã triển khai

- Bấm **Bật camera** mở modal “Camera do bạn quyết định”. Chỉ “Cho phép và kiểm tra” mới gọi getUserMedia với `audio:false`; “Tiếp tục không camera”/Escape không xin quyền. Không nhớ lựa chọn để tự bật lại. Nội dung giải thích khung hình gửi tới máy chủ; kiểm tra luồng decode/inference hiện tại không thấy cơ chế lưu ảnh/video.
- Thẻ camera thật có bật/tắt, trạng thái kết nối xử lý, thu gọn/mở rộng, thẻ tắt và thông báo lỗi quyền/thiết bị/kết nối riêng. Thu gọn vẫn giữ stream; không dùng chân dung giả. Không đưa đường dẫn model hoặc lỗi nội bộ vào sản phẩm.
- Wizard riêng **Chuẩn bị → Đầu → Hướng nhìn → Kiểm tra**. Preview dùng lại cùng MediaStream; không tạo thêm capture/socket. Chuẩn bị có model và hướng dẫn; bước đầu lấy mốc giữa; hướng nhìn lấy target/thứ tự/tọa độ/số mẫu từ BE, bao gồm điểm kiểm tra. Chỉ advance khi progress đủ và chỉ báo đạt sau finish được BE xác nhận.
- Màn thu mẫu nền sáng, chấm teal, thông tin tiến độ ngắn và Hủy; ẩn preview/hướng dẫn dài. Tọa độ là phần trăm của cùng vùng đích cố định, không thay đổi tọa độ BE. Resize/thay đổi vùng đích hủy lượt; vùng nhỏ hơn 240×180 px không thu mẫu (giới hạn bố cục FE, không phải tiêu chí chất lượng BE).
- Kết quả Đầu/Hướng nhìn độc lập, retry một nhánh giữ nhánh còn lại. Stepper chỉ dùng dấu đạt cho nhánh có kết quả `valid`; không đánh dấu đạt cho nhánh bị bỏ qua. Hiển thị model, kết quả hiệu chỉnh và tín hiệu gần nhất thành ba dòng riêng; camera bật không tự chứng minh hai nhánh đang dùng được.
- Hủy/đổi trạng thái/đổi phiên bỏ phản hồi cũ; run tạo về muộn được gửi cancel. Nếu cancel thất bại trong khi camera còn hoạt động, tắt camera và báo rõ. Pause/break/finish/cancel/logout/401/rời màn dừng track và đóng socket; không chờ API dừng thành công. Resume không tự mở camera. getUserMedia về muộn bị dừng track ngay.
- Lời nhắc lấy từ socket thật, không tạo mẫu trong sản phẩm. Chỉ hiện choice do BE cung cấp, trong năm enum hỗ trợ. Acknowledge shown trước khi cho phản hồi/đánh giá. Retry feedback giữ nguyên event_id, choice và prompt ID. “Đang học ngoài web”/“Nghỉ một chút” đóng camera ngay trước chờ API; snapshot/effects vẫn do BE xác nhận.
- Đánh giá “Hữu ích/Không hữu ích” dùng endpoint riêng và giữ theo đúng lời nhắc, kể cả camera đã tắt hoặc lời nhắc khác tới. Có trạng thái lưu/lỗi/retry riêng. Các thẻ đã nhận có thể đóng; không mất đánh giá chỉ vì incoming prompt thay đổi.
- Không có bộ đếm hoãn A/B tại FE. Phản hồi `taking_notes` gửi đúng enum; BE quyết định hoãn nhóm nhìn xuống ở B. Không áp dụng hoãn vì nhìn xuống, vì đang ở B, hoặc trước khi feedback được ghi nhận.

## Giới hạn backend được giữ nguyên

**Chỉ hiệu chỉnh khi phiên `running`. Thời gian hiệu chỉnh vẫn tính vào thời gian học.** Có thông báo này trong bước Chuẩn bị. Không gửi pause/resume để giả dừng timer. Chuyển wizard lên trước bước bắt đầu cần BE bổ sung sau.

GET `calibrations/current` hiện trả mốc **valid** gần nhất của mỗi nhánh, không phải lịch sử mọi lượt thất bại. FE giữ kết quả thất bại vừa nhận trong vòng đời component để hiển thị/retry; sau tải lại toàn trang, chỉ khôi phục được dữ liệu BE cung cấp. Một lượt thất bại không đồng nghĩa BE đã xóa mốc valid cũ. Không sửa quy tắc này ở FE.

Vùng thu mẫu giữ nguyên trong từng lượt. Nếu đổi cửa sổ, phải làm lại nhánh đó; không tự kéo giãn vị trí đã kiểm chứng. Tab trình duyệt bị ẩn cũng dừng camera, theo cơ chế bảo vệ hiện có.

## File sửa/thêm

Thêm:

- `frontend/src/CalibrationWizard.jsx`: modal giải thích, wizard, thẻ trạng thái độc lập, preview dùng chung stream.
- `frontend/src/useCalibration.js`: API và lifecycle từng run, progress/finish/cancel, chặn phản hồi cũ.
- `frontend/src/SupportPrompts.jsx`: thẻ lời nhắc, shown, feedback, rating độc lập và retry đúng request.
- `frontend/src/cameraUi.js`, `cameraUi.test.js`: nhãn trạng thái/thông điệp an toàn và unit test.
- `frontend/src/camera-v4.css`: giao diện camera/wizard/lời nhắc, responsive/reduced motion.
- `frontend/tests/camera-fixture.js`, `image04.camera.js`, `image04.integration.js`, `frontend/playwright.camera.config.js`.

Sửa:

- `frontend/src/WebcamSupport.jsx`: nối media/socket hiện có với UI mới, quyền chủ động và cleanup.
- `frontend/src/main.jsx`: import CSS.
- `frontend/src/useApiScope.js`: cho phép signal đọc cục bộ kết hợp scope và gửi **chỉ cancel calibration** để cleanup sau scope đóng; cleanup vẫn dùng cùng auth/CSRF, không bỏ kiểm tra quyền.
- `frontend/tests/webcam.spec.js`: giữ 7 tình huống hồi quy, cập nhật thao tác sang modal/wizard.

Không thêm thư viện hoặc tài nguyên ảnh; dùng Lucide/font/token đã có. Ảnh màu xanh hình tròn trong screenshot là video canvas của fixture kiểm thử, không phải avatar hay tài nguyên sản phẩm.

## API đã nối

Tiền tố `/api/v1`:

- GET `/models/status` và `/sessions/{sid}/calibrations/current`.
- POST `/sessions/{sid}/calibrations`: Command + `branch:head|gaze`, `profile:center|screen`.
- POST `/sessions/{sid}/calibrations/{cid}/target`: `event_id`, `target_id`; đọc `samples`, `required` từ phản hồi.
- POST `/sessions/{sid}/calibrations/{cid}/finish|cancel`: `event_id`.
- WebSocket `/sessions/{sid}/stream`: camera_status, frame, signal, frame_dropped, prompt, error theo contract hiện tại.
- PUT `/sessions/{sid}/support`: enabled + Command.
- POST `/sessions/{sid}/prompts/{pid}/shown`: event_id, client_at.
- POST `/sessions/{sid}/prompts/{pid}/feedback`: event_id, choice trong return_to_study/taking_notes/studying_elsewhere/snooze/take_break.
- PUT `/sessions/{sid}/prompts/{pid}/rating`: helpful boolean.

Không thiếu endpoint cho năm thao tác trong ảnh. Không bổ sung enum, ngưỡng chất lượng, cooldown hay quy tắc A/B phía FE.

## Kiểm thử và ảnh

- Build đạt; vẫn có cảnh báo Vite bundle lớn hơn 500 KB, chưa tối ưu chia chunk trong đợt này.
- Unit test: 13/13 đạt, gồm API, countdown học/nghỉ, tracking và nhãn trạng thái camera độc lập.
- Bộ trình duyệt đầy đủ trước bổ sung nhánh lỗi cancel: 23/23 đạt (6 ảnh 03, 8 ảnh 04, 1 tích hợp timer/auth với API thật, 1 PDF scroll/race, 7 hồi quy camera).
- Sau bổ sung lỗi cancel: chạy lại 17 bài camera/integration/hồi quy, 17/17 đạt. Ba bài ảnh 04 liên quan ảnh mobile/retry cũng đã chạy lại và đạt trước đó.
- Có kiểm tra không xin quyền trước thao tác; không đủ mẫu không finish; tọa độ BE tùy chỉnh và required=7; chờ finish xác nhận; kết quả từng nhánh, retry riêng gaze không chạy lại head; resize, hủy, phản hồi muộn, switch phiên, quyền/thiết bị/model, thu gọn, pause/break/terminal, retry feedback giữ event, rating không nhầm lời nhắc.
- Tích hợp dùng database riêng và API phiên thật: active_ms tăng khi wizard thu mẫu; pause dừng track; resume không bật lại; phản hồi 401 về đăng nhập và dọn camera/UI.
- Hồi quy PDF giữ cuộn trang 34/40, zoom/resize, khôi phục sau reload, vị trí độc lập và terminal read-only.
- Chưa kiểm chứng chất lượng nhận diện bằng camera phần cứng thật hoặc toàn bộ E2E đánh giá A/B/admin trong đợt này. Các kiểm thử camera dùng MediaStream canvas và socket có kiểm soát; BE không thay đổi.

Thư mục ảnh: `data/ui-v4-image04/screenshots`:

- Camera tắt: `01-camera-off-desktop.png`, `10-camera-off-mobile.png`.
- Modal quyền: `02-permission-desktop.png`, `03-permission-mobile.png`.
- Chuẩn bị: `04-prepare-desktop.png`, `11-prepare-mobile.png`.
- Thu mẫu: `05-collect-desktop.png`, `12-collect-mobile.png`.
- Kết quả: `06-results-desktop.png`, `07-results-mobile.png`.
- Lời nhắc: `08-reminder-desktop.png`, `09-reminder-mobile.png`.

## Preview và chạy lại

Preview người dùng vẫn là http://127.0.0.1:8083, backend 8001. Không restart hoặc đổi DB. Kiểm tra cuối: health OK, head/gaze đều ready.

Test dùng backend 8011 / Vite 8093, database mới dưới `data/pdf-scroll-tests`; server test tự đóng khi xong. Chạy lại từ `frontend`:

```powershell
npm run build
npm test
npx playwright test --config playwright.camera.config.js
```
