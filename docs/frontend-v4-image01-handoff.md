# FocusStudy UI v4 — ảnh 01

Triển khai tại `D:\Trang\HMI`, trên main `6b0dbc2`. Không sửa backend/migration; không áp dụng stash, commit, push hay deploy.

## Hoàn thành

- Auth hai cột, minh họa mới, hiện/ẩn mật khẩu, xác nhận mật khẩu FE, tối thiểu 4 ký tự.
- Chính sách riêng trong `privacyPolicy.js`, modal có vòng focus/ESC và giữ form. Checkbox không chọn sẵn, bắt buộc trước khi gửi đăng ký. API chỉ nhận name/email/password: chưa lưu consent chính sách trên server; consent A/B giữ riêng.
- Đăng nhập và khôi phục cookie mở Tổng quan; tiếp tục phiên qua thao tác rõ ràng.
- Sidebar, breadcrumb, menu tài khoản, chữ cái avatar, mobile drawer và quyền admin hiện có.
- Tổng quan: tạo nhanh 25/50/tùy chỉnh, trạng thái ready, xử lý phiên mở và kết quả tạo không chắc chắn; thống kê API, biểu đồ, phiên gần đây và resumable. Không có phiên sắp tới.
- Danh sách: nhóm trạng thái, tìm mục tiêu/mã, sắp xếp ngày tạo, cursor, mở phiên/báo cáo; không dựng tổng đếm từ trang hiện tại.

## File

- `frontend/src/main.jsx`: tích hợp shell, route nội bộ và màn mặc định.
- `AppShell.jsx`: sidebar/topbar/account/mobile drawer.
- `AuthMenu.jsx`, `privacyPolicy.js`: auth/chính sách.
- `DashboardPanel.jsx`, `SessionsPanel.jsx`, `StudyCards.jsx`, `studyUi.js`: dữ liệu và giao diện học.
- `Brand.jsx`, `BrandPreview.jsx`, `v4.css`: logo/icon/token/trang mẫu.
- `frontend/public/study-corner.png`: minh họa tạo bằng OpenAI image generation cho tác vụ này, không cắt mockup.
- `frontend/public/focusstudy-leaf.svg`: logo lá dựng lại theo mẫu; không phải asset gốc của nhóm. Logo inline dùng cùng hình học trong Brand.jsx.
- `frontend/index.html`: favicon và root div tránh lồng landmark main.
- `frontend/package*.json`: thêm lucide-react 1.91.0, bộ icon Lucide.
- `frontend/tests/ui-v4.spec.js`: 6 kịch bản browser cho phần mới và tích hợp.

Font dùng Segoe UI/Arial có sẵn trên máy, không tải font bên ngoài. Illustration gần tinh thần mẫu, không tái tạo hoàn toàn. Không dùng ảnh người làm avatar. Chưa có Cài đặt/Trợ giúp nên không tạo điều hướng giả. Nội dung màn học/PDF/báo cáo/đánh giá/admin giữ hiện trạng trong shell mới.

## Kiểm tra

- `npm run build`: pass; cảnh báo chunk lớn và directive use client của Lucide được Vite bỏ qua.
- `npm test`: 9/9 pass.
- Browser: 5 kịch bản UI/PDF và 7 kịch bản webcam pass trong lượt chạy 13 test. Kịch bản A/B ban đầu lỗi do test chưa chờ form tải xong; sửa chờ required selects, chạy lại riêng A/B/admin: pass. Tổng 13 kịch bản đã qua, không phải một lượt 13/13 duy nhất.
- Xác minh auth, 4 ký tự, policy/focus, tạo ready/409, dashboard thật, pagination/filter, phản hồi muộn, 401/logout, mobile, PDF upload/read, lifecycle, CSV, A/B/SUS, admin export và thu hồi quyền. Camera kiểm thử giả, không mở camera thật.
- Database tự tạo riêng trong `data/study-flow-tests`; dữ liệu thường không bị sửa.
- Ảnh: `data/ui-v4/screenshots/` (login, register, overview, sessions, mobile/tablet, brand preview).
- npm audit: cảnh báo high ở Vite 6.4.1 có sẵn; không tự nâng dependency ngoài phạm vi. Lucide không được báo là nguồn cảnh báo đó.

## Cách xem

Chạy backend theo README, rồi tại frontend chạy `npm run dev`; ứng dụng ở `http://localhost:8082`. Trang branding nội bộ: `/__brand`. Không xuất hiện trong menu chính. Không để server kiểm thử chạy sau bàn giao.

## Giới hạn chính sách dự thảo

Code có xử lý frame qua realtime, ownership PDF/session và role admin; không thêm cơ chế lưu ảnh/video trong tác vụ này. Chưa xác minh hạ tầng triển khai, log/proxy, backup, thời hạn lưu trữ hay đơn vị/liên hệ vận hành. Cần nhóm xác nhận các điểm này trước khi sử dụng chính sách công khai. Không tự bịa thông tin liên hệ. Lịch sử đồng ý chính sách tài khoản cần backend bổ sung sau.

Suite browser cũ `study-flow.spec.js`/position vẫn có giả định đăng nhập và reload vào Không gian học, nhãn điều hướng cũ và một số assertion iframe trước PDF.js; chưa tuyên bố toàn suite cũ pass. Suite v4 kiểm tra trực tiếp các luồng bị ảnh hưởng theo hành vi mới.
