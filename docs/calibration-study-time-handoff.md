# Thời gian hiệu chỉnh tách khỏi thời gian học

Ngày 14/12/2026. Repo D:\Trang\HMI. Chưa commit/push/deploy.

- Bắt đầu thu mẫu tạo session_intervals.kind=calibration, đóng active trong cùng transaction. status phiên vẫn running để camera/thu mẫu hoạt động; snapshot có calibration_active cho timer FE.
- Finish (valid/failed) hoặc cancel đóng calibration và mở active nếu phiên vẫn running. Nếu pause/break/finish/cancel đã đóng khoảng, không tự mở lại phiên.
- Mỗi phiên một lượt thu mẫu tại một thời điểm. Retry cùng event không tạo khoảng trùng; request khác bị từ chối trước khi thay run đang dùng.
- Snapshot, dashboard, tính active deadline và selected export không cộng khoảng calibration vào học/tạm dừng/nghỉ. Report chấp nhận loại khoảng mới, tách calibration_ms và timeline, không cộng trùng elapsed.
- Interval lưu bền trong DB; watchdog hết hạn lượt thu mẫu sau 5 phút và khôi phục active nếu phiên còn running để tránh kẹt sau mất kết nối/restart. Không phụ thuộc FE để loại trừ thời gian học.
- FE đọc snapshot ngay sau begin/finish/cancel, ngừng ngoại suy active_ms khi calibration_active. Giữ nguyên model/permission và quyền chủ động camera.
- Giới hạn: đang ở màn hướng dẫn/chuẩn bị nhưng chưa bấm bắt đầu thu mẫu vẫn là thời gian học. Các khoảng giữa hai lượt cũng tính học. Bản ghi lịch sử trước migration không được diễn giải lại hoặc sửa thời gian học đã ghi; chú thích báo cáo nêu rõ ngoại lệ cũ.

Migration 20261214_01 mở rộng check constraint kind, sau 20261213_01. Không xóa dữ liệu hay sửa các khoảng cũ.
DB preview: data/study-flow-tests/20261212-194142-249608/browser.sqlite3.
Backup SQLite trước migrate: data/calibration-clock/before-calibration-20261214-125144.sqlite3; metadata data/calibration-clock/migration.json.

File BE: calibration/timing.py (mới), calibration/router.py và service.py; sessions/models.py, schemas.py, service.py, auto_finish.py; reports/calculations.py và service.py; migration mới.
File FE: useCalibration.js, WebcamSupport.jsx, CalibrationWizard.jsx, StudyPanel.jsx, studyTimers.js, sessionView.js, SessionReport.jsx, ReportBlocks.jsx, reportUi.js, reports-v5.css, helpContent.js.
Tests: sessions/test_calibration_timer.py (mới), test_migrations_chain.py, image04.integration.js và test báo cáo hiệu chỉnh có sẵn.

Kiểm tra: 41 BE tests liên quan đạt; 5 BE tests chạy lại sau sửa bảo vệ trùng run đạt. npm test 23 đạt; build đạt (cảnh báo bundle lớn như trước). Browser kiểm tra timer không đổi khi thu mẫu và backend active_ms không tăng; 19 tình huống hồi quy đạt qua các lượt chạy; hai fixture camera cũ đã được kiểm tra lại sau khi đồng bộ snapshot.
Test dùng database riêng, không sửa dữ liệu học của người dùng. Preview vẫn ở http://127.0.0.1:8083.
