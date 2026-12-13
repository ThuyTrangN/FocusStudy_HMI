# FocusStudy UI v4 — ảnh 05

Repo `D:\Trang\HMI`, nhánh `main`. Giữ các thay đổi chưa commit và ảnh 01–04; không sửa nghiệp vụ backend, không tạo migration mới. Chưa commit/push/deploy.

## Đã triển khai

- Lịch sử dạng bảng: mục tiêu, ngày tạo, học thực tế, trạng thái và thao tác. Có tìm mục tiêu, ngày bắt đầu/kết thúc lọc, đủ sáu trạng thái, xóa bộ lọc và các trạng thái tải/rỗng/lỗi/thử lại.
- Phân trang số dùng `page/limit`, tổng số phiên/trang từ BE; chọn 5/10/20/50/100 dòng, trước/sau, các trang số và nhảy trang. Giữ `as_of` giữa các lần chuyển trang; đổi filter/limit hoặc làm mới thì lấy mốc mới. Xóa làm trang rỗng sẽ về trang hợp lệ theo tổng mới.
- Card tổng thời gian và số phiên lấy từ dashboard API, đều ghi **Toàn bộ lịch sử**. Số phiên **theo bộ lọc** hiển thị riêng cạnh bảng. API phân trang hiện chưa trả tổng thời lượng theo filter, nên FE không cộng các dòng hiện tại hoặc giả thống kê toàn thư viện.
- Báo cáo có bắt đầu/kết thúc, thời gian học thực tế/tạm dừng/nghỉ/trôi qua, trạng thái final/tạm thời và mốc snapshot. Không dùng thời lượng dự kiến làm thời gian đã học.
- Timeline dùng khoảng `session_active/session_paused/session_break` do BE trả, vị trí/độ rộng theo thời gian thật. Khoảng thiếu không được đổi thành học. Có danh sách văn bản tương đương, cursor tải thêm và chú thích dữ liệu chưa tải hết. Sự kiện khác nằm trong vùng mở rộng.
- **Tài liệu đang liên kết** dùng report.linked_documents. Mở bằng PDF.js ngoài ngữ cảnh ghi vị trí phiên, có quay lại và tab riêng; không tạo lịch sử file đã gỡ. Không thêm metadata mà API chưa có.
- Camera dùng đúng ba giá trị `used`: true/false/null. Hiển thị trạng thái complete/partial/unknown, tổng bật do BE trả, từng khoảng bật/kết thúc/thời lượng/lý do. Partial được cảnh báo rõ; timeout 30 giây chỉ là chú thích sai số, không cộng/trừ ở FE. Khoảng timed out có ended_at null vẫn hiển thị lý do timeout, không gọi là camera đang bật.
- Coverage Đầu/Hướng nhìn độc lập: observed_ms/unknown_ms trong thời gian học và valid_ratio trên số mẫu. 0 được giữ là số đo, null là thiếu dữ liệu. Không lấy thời gian bật camera làm mẫu số, không tạo điểm tập trung/AI. Báo cáo không mở camera, microphone hoặc stream nhận diện.
- CSV tải nguyên nội dung endpoint BE, kiểm tra Content-Type để không tải JSON/HTML dưới đuôi CSV. Có loading/lỗi/retry, tên file an toàn và thu hồi blob URL.
- Xóa phiên bằng modal có metadata, xuất CSV trước xóa và cảnh báo phạm vi dữ liệu, giữ PDF thư viện. Phiên đánh giá có cảnh báo xóa khảo sát/liên kết; với phiên completed, BE còn xóa khảo sát tổng kết của buổi nếu có. Không xóa optimistic. Khi mất phản hồi, GET đối chiếu trước retry; xử lý phiên không còn truy cập, về trang hợp lệ và đồng bộ tổng/bảng. Xuất CSV không tự xóa phiên.
- Quay lại từ report nội bộ giữ filter/page; report mở từ Tổng quan/Phiên học/không gian học quay lại đúng nguồn. Xóa dọn session đã nhớ nếu khớp. Modal dùng component native dialog có focus/Escape hiện có.

## API và đơn vị

Tiền tố `/api/v1`:

- GET `/sessions?page=&limit=&q=&status=&date_from=&date_to=&date_field=created_at&tz=Asia/Ho_Chi_Minh&sort_by=created_at&sort_order=desc[&as_of=…]`.
- GET `/sessions/dashboard?days=7&recent_limit=1`: `total_sessions`, `total_active_ms` cho toàn bộ lịch sử.
- GET `/sessions/{sid}/report`, `/sessions/{sid}/events?as_of=&expected_state_version=&limit=100`; cursor tiếp theo theo BE.
- GET `/sessions/{sid}/export.csv`, GET/DELETE `/sessions/{sid}`.
- PDF dùng endpoint file hiện có.

Ngày lọc là ngày **tạo phiên**, theo giờ Việt Nam (UTC+7). Gửi YYYY-MM-DD nguyên dạng; BE áp dụng đầu ngày bao gồm và cận trên là đầu ngày kế tiếp loại trừ. Hiển thị ngày giờ nhất quán Asia/Ho_Chi_Minh.

Thời lượng API là mili giây. valid_ratio là 0…1, hiển thị phần trăm số mẫu hợp lệ/tổng mẫu. Quy tắc hợp lệ riêng từng nhánh do BE quyết định (đầu đo được không tự đồng nghĩa hiệu chỉnh đã đạt). Không ép các thời gian khác ý nghĩa bằng nhau. camera.total_on_ms là hợp các khoảng camera bật đã ghi nhận, không phải observed_ms.

## Migration và preview

Đã xác định đúng DB đang mở qua process cổng 8001, sao lưu bằng SQLite backup API rồi chạy migration có sẵn:

- DB: `D:\Trang\HMI\data\study-flow-tests\20261212-194142-249608\browser.sqlite3`.
- Backup: `D:\Trang\HMI\data\ui-v5-image05\preview-before-camera-history-20261212-230053.sqlite3`.
- Revision: `20261212_03` → `20261212_04`; SQLite quick_check OK.
- Bản ghi thao tác: `data/ui-v5-image05/preview-migration.json`.

Backend cũ chưa nạp API page/camera nên đã thông báo rồi restart riêng backend. Launcher mới ghim cùng DB/documents, không chọn DB theo mtime: `C:\Users\THINKBOOK\Documents\ChatGPT\HMI\tmp\fe-v4-05\preview.py`.

Preview vẫn http://127.0.0.1:8083, backend 8001. Kiểm tra health OK, OpenAPI có page/camera, cả head và gaze ready. Không tạo dữ liệu thử vào DB preview. Các phiên cũ chưa có lịch sử camera được giữ unknown/partial đúng dữ liệu, không backfill giả.

## File của đợt này

- Viết lại `frontend/src/ReportsPanel.jsx` cho lịch sử và điều hướng report.
- Thêm `SessionReport.jsx`, `ReportBlocks.jsx`, `DeleteSessionDialog.jsx`, `useReportCsv.js`, `reportUi.js`, `reportUi.test.js`, `reports-v5.css` trong frontend/src.
- Sửa `frontend/src/main.jsx`: CSS, nguồn quay lại và dọn session đã xóa.
- Thêm `frontend/playwright.history.config.js`, `frontend/tests/start_history_backend.py`, `history_fixture.py`, `image05.history.js`.
- Không sửa component camera/PDF/timer hoặc quy tắc A/B. Bản sửa nút thông báo không tắt camera được giữ và có hồi quy.

## Kiểm chứng

- Build đạt; Vite vẫn có cảnh báo chunk lớn hơn 500 KB.
- Unit FE: **16/16 đạt**.
- Test BE hiện có cho camera history và numbered pages: **13/13 đạt**, DB tạm riêng; có một cảnh báo thư viện TestClient deprecated, không có lỗi test.
- Ảnh 05: **9/9 đạt** — tìm/lọc/phân trang/trở về đúng trang, report thật, CSV, coverage lưu trong DB, camera false/null/partial, xóa cuối trang mất phản hồi giữ PDF, cận ngày Việt Nam, truy vấn về muộn, coverage 0/null, xóa lỗi/retry, xuất trước xóa, 401 và trở về dashboard.
- Hồi quy PDF scroll/race + 7 webcam + tích hợp camera/timer/auth: **9/9 đạt**, chạy trên DB riêng. Bài dashboard ban đầu thiếu bước làm mới dữ liệu fixture đã được sửa setup và chạy lại toàn bộ 9 bài ảnh 05, tất cả đạt.
- Test report có chặn getUserMedia và xác nhận không mở camera. Test media hồi quy dùng stream/socket fixture, không dùng camera vật lý. Chưa chạy lại toàn bộ E2E admin/đánh giá A/B.

Test dùng backend 8011/Vite 8093, DB mới dưới `data/history-tests`; launcher tự migrate head cho DB test. Fixture chỉ cho ghi DB history.sqlite3 dưới đường dẫn này, không dùng DB preview. Server test tự đóng khi hoàn thành.

Chạy lại từ frontend:

```powershell
npm run build
npm test
npx playwright test --config playwright.history.config.js
```

## Ảnh desktop/mobile

Trong `data/ui-v5-image05/screenshots`:

- `01-history-desktop.png`, `02-history-mobile.png`.
- `03-report-camera-desktop.png`, `04-report-camera-mobile.png`.
- `05-report-no-camera-desktop.png`, `11-report-no-camera-mobile.png`.
- `06-report-unknown.png`, `12-report-unknown-mobile.png`.
- `07-report-partial-desktop.png`, `08-report-partial-mobile.png`.
- `09-delete-desktop.png`, `10-delete-mobile.png`.

Ảnh và dữ liệu được tạo trong môi trường kiểm thử riêng. Không có ảnh chân dung, nhận xét AI hoặc số liệu minh họa hardcode trong sản phẩm.
