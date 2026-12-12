# Bàn giao ảnh 06 — Buổi đánh giá và khảo sát

Ngày: 12/12/2026. Repo D:\Trang\HMI, nhánh main. Chưa commit/push/deploy.

## Đã hoàn thành
- Danh sách/chi tiết, lọc theo mã và trạng thái; tab thông tin, đồng ý tham gia, tài liệu/cấu hình.
- Stepper theo A_FIRST hoặc B_FIRST; tiến độ lấy lại từ API, không tự mở lượt tiếp theo hay SUS.
- Tạo buổi với consent chủ động; chọn PDF thật tách biệt mã tài liệu D1/D2; tạo phiên chờ, bắt đầu và mở không gian học; mở báo cáo rồi quay lại đúng buổi.
- Khảo sát sau phiên session-pilot-v2; SUS mặc định sus-vi-pilot-v2 nếu catalog hỗ trợ. Bản đã lưu v1 giữ nguyên version và nội dung.
- Hiển thị đáp án đã lưu; sửa chủ động; xử lý lỗi, tải lại, xung đột ETag và phản hồi thành công bị mất.
- Layout desktop/mobile và điều hướng bàn phím cho tab, form, dialog.

## Hợp đồng và giới hạn
- Consent participation-demo-v1 chỉ ghi lúc tạo theo API hiện tại. Buổi cũ hiển thị thông tin đã ghi; không giả lập API xác nhận lại.
- API danh sách trả toàn bộ buổi thuộc người dùng; tìm/lọc thực hiện trên danh sách đầy đủ này, không giả phân trang máy chủ.
- session-pilot-v2 dùng annoyance/helpfulness/control/self_reported_focus. Chưa đủ trải nghiệm là helpfulness=null, khác điểm 1.
- difficulty_steps tối đa 3; actual_experience/expected_experience tối đa 2000 ký tự. prompt_timeliness/prompt_clarity chỉ gửi khi prompt_exposure=seen. Góp ý v2 giữ cảnh báo đề xuất demo từ catalog.
- SUS theo catalog/version riêng; improvement_priority tối đa 3 nếu version hỗ trợ.
- PUT khảo sát dùng If-Match; xung đột không tự ghi đè. Tạo buổi dùng X-Idempotency-Key; lỗi tạo/bắt đầu phiên đối chiếu trạng thái trước khi thử lại.
- PDF ban đầu được gắn cùng thao tác tạo phiên theo API hiện có. Không bắt buộc PDF nếu backend cho phép; không tự suy ra PDF từ mã D1/D2.
- Bản nháp chỉ giữ trong bộ nhớ trang, có cảnh báo trước khi rời trang. sessionStorage chỉ giữ ID buổi được chọn theo user, không lưu câu trả lời hay trạng thái hoàn thành. Đăng xuất/401 xóa dữ liệu riêng tư.
- FE không thực thi logic hoãn lời nhắc A/B, không tự bật camera. Không sửa backend hoặc migration trong đợt ảnh 06.

## File triển khai
frontend/src/EvaluationPanel.jsx, Questionnaire.jsx, EvaluationParts.jsx, EvaluationSurvey.jsx, CreateEvaluationDialog.jsx, evaluationUi.js, evaluationUi.test.js, evaluationDrafts.js, evaluation-v6.css, main.jsx.
frontend/tests/image06.evaluation.js; frontend/playwright.evaluation.config.js.
Không thêm tài nguyên đồ họa; dùng branding/icon đã có.

## Kiểm tra
- npm test: 19/19 đạt.
- npm run build: đạt; còn cảnh báo bundle >500 kB.
- Backend evaluation/test_versioned_surveys.py và test_evaluation.py: 25/25 đạt, không sửa backend.
- Playwright ảnh 06: 10/10 đạt; chạy lại hai luồng đầy đủ A_FIRST/B_FIRST sau khi bổ sung ảnh chụp: 2/2 đạt.
- Playwright hồi quy history config: 18/18 đạt (lịch sử, CSV, PDF trang 34/lưu vị trí, camera/hiệu chỉnh, auth).
- git diff --check đạt, có cảnh báo chuyển LF/CRLF.
- Test dùng database riêng trong data/history-tests, không thay dữ liệu học đang xem thử.
- Chưa kiểm thử camera phần cứng trực tiếp hoặc toàn bộ admin trong đợt này.

## Xem thử và ảnh chụp
Web: http://127.0.0.1:8083 — mở Buổi đánh giá.
Ảnh desktop/mobile: data/ui-v6-image06/screenshots (01–13: consent, tiến độ, khảo sát, đáp án lưu, SUS, tạo buổi, chọn PDF).
Preview frontend 8083 và backend 8001 tiếp tục chạy. Test servers 8011/8093 đã đóng. Không khởi động lại preview trong đợt này.
