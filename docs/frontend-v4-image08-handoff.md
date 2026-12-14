# Bàn giao ảnh 08 — Cài đặt, Trợ giúp và trạng thái

Ngày 13/12/2026. Repo D:\Trang\HMI; mốc backend 110455a. Đã sửa quy tắc mật khẩu ở backend theo yêu cầu mới; không sửa migration, chưa commit/push/deploy.

## Chức năng
- Hai trang riêng Cài đặt/Trợ giúp, sidebar cuối trang, breadcrumb và menu tài khoản.
- Xem/sửa tên thật; email chỉ đọc; cập nhật tên/avatar trên topbar sau khi server xác nhận.
- Avatar: xem, chọn để tải ngay, thay, xác nhận xóa; kiểm tra MIME JPG/PNG/WebP và 5 MiB; backend kiểm tra nội dung thực. Không có crop/ảnh xem trước; không dùng object URL hoặc base64 lưu cục bộ. Ảnh lỗi dùng chữ cái tên. Cache theo revision.
- Đổi mật khẩu gồm current_password/new_password/confirm_password, hiện/ẩn, validation và lỗi theo trường. Quy tắc mới 4–32 ký tự, không bắt buộc chữ/số, khác mật khẩu hiện tại; backend quyết định cuối cùng. Không trim mật khẩu, không thay quy tắc đăng nhập/đăng ký cũ. Thành công xóa form, giữ phiên hiện tại; các phiên khác bị thu hồi thật bởi backend.
- Model đầu/hướng nhìn độc lập theo API, loading/lỗi/thử lại; không lộ đường dẫn mô hình, không mở webcam từ Cài đặt.
- Đã bỏ toàn bộ mục Tùy chọn học tập. Không đọc tùy chọn camera/reduced motion cũ từ localStorage; vẫn theo prefers-reduced-motion của hệ điều hành và cần người dùng chủ động bật/cấp quyền camera.
- FAQ/hướng dẫn trong file riêng, tìm có/không dấu, accordion bàn phím, điều hướng thật và trạng thái không có kết quả.
- Banner kết nối chỉ nêu trạng thái trình duyệt/kiểm tra health; không suy ra mất đồng bộ từ lỗi GET. Không tự gửi lại thao tác ghi.
- Thư viện trống có nút tải, tìm rỗng có xóa tìm kiếm; giữ 10 PDF/trang.
- Lỗi PDF và lỗi đọc/lưu vị trí có retry riêng. Khi chưa đọc được vị trí, retry GET thay vì PUT không có dữ liệu. PDF lỗi không dừng phiên. Giữ luồng thử gắn lại PDF trên phiên vừa tạo đã có từ ảnh 02/03.

## API đã nối
GET/PATCH /api/v1/auth/me
PUT/GET/DELETE /api/v1/auth/me/avatar (PUT multipart file)
POST /api/v1/auth/me/password (3 trường mật khẩu)
POST /api/v1/auth/logout
GET /api/v1/models/status
GET /api/v1/health
Dùng API client CSRF/cookie hiện có. Không thêm API lưu tùy chọn/FAQ.

## Dependency và migration
Đã chạy pip install -r backend/requirements.txt trong .venv và .venv-vision, theo pin dự án. Pillow==12.3.0; môi trường vision trước có Pillow 13.0.0, đã về đúng pin. Không đổi manifest/lockfile, không thêm dependency frontend.
Migration đã chạy tới 20261213_01 trên database xem thử:
D:\Trang\HMI\data\study-flow-tests\20261212-194142-249608\browser.sqlite3
Backup SQLite bằng backup API trước migration:
D:\Trang\HMI\data\ui-v8-image08\preview-before-account-20261213-085219.sqlite3
Metadata: data/ui-v8-image08/preview-migration.json.
Không tạo lại DB. Test dùng DB mới trong data/history-tests và data/ui-v8-image08/pytest.

## File
Mới: frontend/src/SettingsPanel.jsx, AccountAvatar.jsx, HelpPanel.jsx, helpContent.js, ConnectionNotice.jsx, settings-v8.css.
Sửa: AppShell.jsx, main.jsx, StudyPanel.jsx, WebcamSupport.jsx, DocumentsPanel.jsx, PdfViewer.jsx.
Test: frontend/tests/image08.settings.js, frontend/playwright.settings.config.js.
Không thêm tài nguyên hình ảnh; dùng branding/icon đã có, avatar từ tài khoản.

## Kiểm tra
- npm test: 19 đạt. Build đạt; còn cảnh báo bundle >500 kB và use client của Lucide như trước.
- Backend auth/test_account_settings.py: 16 đạt, có cảnh báo TestClient deprecation.
- UI ảnh 08 hiện có 7 tình huống: tên/avatar, mật khẩu 4 ký tự và thu hồi phiên khác/không còn tùy chọn, FAQ, model, read error/401/offline, lưu tên lỗi, retry PDF/vị trí.
- Hồi quy history config: 18 đạt (PDF trang 34, camera/hiệu chỉnh, lịch sử/báo cáo/CSV).
- Desktop/mobile có ảnh, không tràn ngang. Chưa kiểm thử webcam phần cứng trực tiếp; test dùng stream giả và API thật hoặc fixture theo tình huống. Không chạy lại toàn bộ admin/A-B trong đợt này.

## Xem thử
http://127.0.0.1:8083 → Cài đặt / Trợ giúp.
Backend 8001 và frontend 8083 tiếp tục chạy; head/gaze đều ready khi kiểm tra preview.
Ảnh: data/ui-v8-image08/screenshots/01-settings-desktop.png, 02-settings-mobile.png, 03-help-desktop.png, 04-help-mobile.png, 05-pdf-errors.png.
Log preview: data/ui-v8-image08/preview-*.log.

Cập nhật yêu cầu: mật khẩu mới chỉ 4–32 ký tự, vẫn phải khác mật khẩu cũ và xác nhận khớp. Backend settings_service.py và test_account_settings.py đã cập nhật; không sửa mật khẩu/tài khoản thật khi test.

