# Bàn giao ảnh 07 — Quản trị thử nghiệm

Ngày 13/12/2026. Repo D:\Trang\HMI, main. Chưa commit/push/deploy.
Giữ nguyên các thay đổi backend admin-v7 đang chưa commit và các phần FE ảnh 08/09/tạm dừng khi rời màn đã có.

## Đã triển khai
- Shell admin riêng, sidebar/breadcrumb/mobile drawer, tên/avatar thật, Cài đặt/Trợ giúp dùng lại màn hiện có; quay về không gian học.
- Tổng quan: tìm mã chính xác, ngày tạo buổi theo giờ Việt Nam, trạng thái/thứ tự/version; sắp xếp server; page/limit/nhảy trang; tổng số buổi theo bộ lọc, không gọi đó là số người duy nhất.
- Mục Buổi đánh giá mở buổi đã chọn; nếu chưa chọn thì dẫn về bảng tổng quan kèm hướng dẫn chọn, không tạo danh sách trùng chỉ khác tiêu đề.
- Chi tiết: tiến độ đúng A_FIRST/B_FIRST, consent/version/thời điểm và trạng thái bản cũ, tab phiên/khảo sát/góp ý, đáp án v1/v2/SUS theo catalog, null helpfulness không biến thành điểm thấp; SUS score từ backend.
- Góp ý: API inbox tập trung, literal search, tìm mã một phần, loại nguồn/condition/version/viewed/handled, sắp xếp và phân trang server. Đã xem/Đã xử lý độc lập; mở xem không ghi cờ.
- Editor dùng chung giữa chi tiết và inbox: đọc lại chi tiết buổi hiện tại để lấy review/source_token đúng bản hợp lệ; PATCH chỉ trường thay đổi và token. Nguồn không còn hợp lệ/chưa hỗ trợ chỉ đọc.
- 409 SURVEY_CHANGED khóa lưu, giữ nháp trong bộ nhớ; tải bản mới reset theo server, nháp cũ chỉ để đối chiếu và không tự áp lên nguồn mới. Không ghi chéo nguồn khi chọn nhanh hoặc response cũ về muộn.
- Preview/export: groups sessions/surveys/feedback gửi lặp đúng enum. Bảng giữ nguyên columns/rows string của backend, kể cả JSON và ô rỗng; vùng cuộn cho nội dung đầy đủ. CSV nguyên blob do server trả, tên file an toàn, kiểm tra content-type và thu hồi object URL.
- Quyền admin kiểm tra từ API. 401/403 dọn scope, thoát admin/đọc lại identity; kiểm tra role khi focus và định kỳ 15 giây khi đang hiện trang. Không có UI tự chọn/cấp role.

## Token và trạng thái
- snapshot_token chỉ gắn bộ lọc/sắp xếp của từng danh sách riêng. Đổi filter/sort/limit bỏ token và về trang 1. 409 danh sách tự tải lại từ snapshot mới một lần, có thông báo; lỗi tiếp theo yêu cầu thử lại, không retry vô hạn.
- source_token lấy từ review của nguồn khảo sát hiện tại, gửi nguyên vẹn khi PATCH. Không phải optimistic lock giữa nhiều admin cùng nguồn; giữ semantics partial PATCH/LWW của BE.
- preview_token gắn cùng filters/groups. Sửa bất kỳ filter nháp nào vô hiệu preview ngay; cần áp dụng trước khi preview mới. Chuyển trang preview giữ token. 409 export bỏ token/bảng và yêu cầu xem trước lại; không tự xuất với token mới.
- Token chỉ trong bộ nhớ component, không ghi storage/log của FE hoặc hiển thị UI. API đặt snapshot/preview trong query theo contract BE; cấu hình access log/proxy của triển khai là phạm vi server, không thay đổi trong đợt FE này.
- 401/403 hủy request và unmount toàn bộ state admin. Lỗi GET không hiển thị thành dữ liệu rỗng. Hết quyền không chỉ ẩn sidebar.

## API đã nối
GET /api/v1/admin/evaluations (page,limit,sort_by,sort_order,snapshot_token và AdminFilters)
GET /api/v1/admin/evaluations/{id} (survey gốc và feedback_reviews hiện tại)
GET /api/v1/admin/feedback (các filter inbox, phân trang/snapshot)
PATCH /api/v1/admin/sessions/{id}/survey/review
PATCH /api/v1/admin/evaluations/{id}/survey/review
GET /api/v1/admin/evaluations/export-preview
GET /api/v1/admin/evaluations/export.csv (cùng filters/groups và preview_token)
GET /api/v1/evaluation-questionnaires, /api/v1/auth/me
Dùng API client CSRF/cookie hiện có. Không gọi endpoint tài liệu/báo cáo của user để xem dữ liệu người khác.

## Giới hạn contract thực tế
- AdminSession trong API chi tiết chỉ trả planned_duration_ms và mốc bắt đầu/kết thúc, không trả active_ms/paused_ms/break_ms. UI không lấy hiệu hai mốc làm thời gian học thực tế và không gọi báo cáo owner để lách quyền.
- API chi tiết không trả document_codes hoặc metadata PDF cá nhân; UI ghi chưa có thông tin thay vì bịa D1/D2/PDF. Nếu cần bổ sung hai nhóm trường trên ở chi tiết, cần BE mở rộng contract riêng.
- Không sửa khảo sát của người tham gia, không sửa version, không khởi động phiên/camera thay người tham gia.
- Không triển khai số người duy nhất, chọn dòng/xuất hàng loạt hoặc biểu đồ chưa có yêu cầu/API.
- Ghi chú nháp chỉ trong bộ nhớ editor, không lưu bền khi đóng/rời màn.

## File
Sửa: frontend/src/AdminEvaluationPanel.jsx, AppShell.jsx, main.jsx.
Mới: AdminControls.jsx, AdminOverview.jsx, AdminDetail.jsx, AdminSurvey.jsx, AdminFeedback.jsx, AdminReviewEditor.jsx, AdminExport.jsx, useAdminApi.js, useAdminPage.js, adminUi.js, adminUi.test.js, admin-v7.css.
Test: frontend/tests/image07.admin.js, image07_admin_fixture.py; frontend/playwright.admin.config.js, playwright.admin-regression.config.js.
Helper admin_fixture.py cũ giữ nguyên; fixture ảnh 07 tách riêng, từ chối mọi database ngoài data/history-tests. Setup/quyền/reset chỉ dùng DB test, không chỉnh role hoặc dữ liệu preview.
Không thêm ảnh/font/icon/dependency; dùng bộ nhận diện và icon hiện có.

## Dependency, migration, preview
Admin-v7 không thêm dependency/migration theo docs/admin-v7-api-handoff.md. Runtime hiện tại đã đủ; backend API tests chạy với manifest hiện có.
DB preview giữ nguyên: D:\Trang\HMI\data\study-flow-tests\20261212-194142-249608\browser.sqlite3, revision 20261213_01 từ đợt ảnh 08. Không migrate lại hoặc ghi dữ liệu trong đợt admin này.
Restart đúng backend preview 8001 để nạp router mới; frontend 8083 tiếp tục chạy. Health và OpenAPI đã xác nhận hai route inbox/preview mới.
DB preview hiện chỉ có user, không có admin. Không tự nâng quyền tài khoản đang sử dụng. Kiểm tra bốn màn bằng tài khoản có quyền admin hợp lệ hoặc qua bộ test riêng.

## Kiểm tra
- npm test: 22 đạt (3 bài helper admin mới).
- Build đạt; còn cảnh báo bundle >500 kB và Lucide use client như trước.
- Backend test_admin_v7.py: 21 đạt; chỉ có TestClient deprecation warning.
- UI admin: 8 bài đạt, bao gồm snapshot conflict, page/sort/back giữ filter, A/B, consent/v1/v2/SUS/null, nguồn unknown chỉ đọc, partial review hai cờ, source conflict/nháp, response về muộn, preview/CSV từng ô JSON, preview paging/token, đổi filter, 409 export, JSON giả CSV, chọn groups rỗng và thu hồi quyền.
- Hồi quy user/admin shell: 31 bài đạt cho camera/PDF/lịch sử/Cài đặt/rời màn học/tab PDF.
- Hai luồng A_FIRST/B_FIRST: 2/2 đạt ở lượt cuối khi code ổn định.
- Test chỉ dùng DB riêng trong data/history-tests và data/ui-v7-image07/pytest. Không kiểm thử webcam phần cứng trực tiếp. Không nâng cấp stack hoặc đổi nghiệp vụ user.

## Xem thử và ảnh chụp
http://127.0.0.1:8083 → Quản trị buổi thử (chỉ tài khoản admin).
Ảnh desktop/mobile: data/ui-v7-image07/screenshots/01-overview-desktop.png, 02-overview-mobile.png, 03-detail-desktop.png, 04-detail-mobile.png, 05-feedback-desktop.png, 06-feedback-mobile.png, 07-export-desktop.png, 08-export-mobile.png.
Preview backend log: data/ui-v7-image07/preview-backend.log và preview-backend-error.log.
Không ghi tài khoản đăng nhập hoặc token vào bàn giao/ảnh chụp. Trace của test admin tắt để không lưu query token; CSV test dùng dữ liệu giả và không chứa source token.

