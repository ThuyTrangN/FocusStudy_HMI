# FocusStudy UI v4 — ảnh 03

Repo: `D:\Trang\HMI`, nhánh main. Chỉ sửa frontend, kiểm thử và tài liệu trong tác vụ này. Giữ các thay đổi chưa commit có sẵn, gồm backend break countdown. Không commit/push/deploy; không thay database hay dừng preview của người dùng.

## Đã hoàn thành

- Thư viện: danh sách metadata thật (ngày tải lên), tìm kiếm API, cursor/tải thêm, loading/rỗng/lỗi/thử lại, xem PDF trong ứng dụng và quay lại; mở tab riêng. Giữ nguyên thứ tự API, không có bộ lọc sắp xếp giả.
- Upload: chọn nhiều hoặc kéo thả, kiểm tra PDF/không rỗng/100 MB trước gửi; trạng thái từng file và tiến trình không xác định. Retry chỉ file lỗi, không gửi lại file thành công. Mất phản hồi có thể đã lưu trên server: yêu cầu kiểm tra thư viện, không tự retry. Ngừng chờ không đảm bảo rollback.
- Menu ba chấm: thư viện có mở/mở tab riêng/xóa; trong phiên có mở tab riêng/gỡ. Có Escape, bấm ngoài, phím mũi tên và trả focus.
- Modal thêm: hai nguồn thư viện/tải mới, giữ lựa chọn khi tìm kiếm/tải thêm/chuyển tab; file đã liên kết checked/disabled, không cộng vào số thêm mới. Đối chiếu liên kết trước ghi; lỗi đối chiếu chặn chọn/thêm và có retry. Gắn từng file, hiển thị kết quả từng file; retry chỉ phần còn thiếu. Không đổi active hiện có; nếu trống, chọn file gắn thành công đầu tiên theo thứ tự lựa chọn. Không cho thêm khi đang upload.
- Gỡ: modal tên file, chỉ unlink; backend quyết định active sau gỡ, không xóa file trong thư viện.
- Xóa: đọc usage thật, lỗi usage chặn xác nhận; mô tả phạm vi và thời điểm đếm. Xử lý deletion_committed/404; kết quả mạng chưa chắc chắn được GET lại trước retry. Phát sự kiện document-deleted để đồng bộ phiên/thư viện và thu hồi blob URL khi đóng viewer.
- PDF.js toolbar: trước/sau, nhập trang, zoom 25–400%, vừa chiều rộng, fullscreen vùng đọc và tab riêng. Giữ cuộn → trang → lưu server, chống phản hồi lưu cũ thắng vị trí mới, giữ trang/tỷ lệ vị trí khi zoom/resize. Mỗi PDF có vị trí riêng. Chỉ render canvas lân cận. Ngoài phiên không ghi vị trí; phiên terminal chỉ xem/zoom cục bộ. Tab riêng không đồng bộ cuộn.
- Modal dùng dialog native, có vòng focus/Escape, tên truy cập cho nút icon; responsive mobile không tràn ngang toàn trang.

## File của đợt này

Thêm: `frontend/src/DocumentUi.jsx`, `DocumentDialogs.jsx`, `PdfUploadQueue.jsx`, `useDocumentList.js`, `documents-v4.css`.

Sửa: `frontend/src/DocumentsPanel.jsx`, `PdfViewer.jsx`, `PdfPages.jsx`, `StudyPanel.jsx`, `main.jsx` (import CSS).

Kiểm thử: `frontend/tests/document-helpers.js`, `image03.documents.js`, `frontend/playwright.documents.config.js`. Dùng lại bộ scroll và backend test riêng có sẵn (`pdf-scroll.scroll.js`, `start_pdf_scroll_backend.py`, `playwright.scroll.config.js`) và hồi quy webcam hiện có; không đổi backend sản phẩm.

## API sử dụng

Tiền tố `/api/v1`:

- GET `/documents?query=&limit=10&cursor=…`; POST `/documents` multipart file.
- GET `/documents/{id}`, `/documents/{id}/file`, `/documents/{id}/usage`; DELETE `/documents/{id}`.
- GET `/sessions/{sid}`, `/sessions/{sid}/documents`.
- PUT/DELETE `/sessions/{sid}/documents/{did}`; PUT `/sessions/{sid}/active-document/{did}`.
- GET/PUT `/sessions/{sid}/documents/{did}/position`, body `{page_number, zoom}`; zoom là phần trăm nguyên 25–400 theo schema BE hiện tại. Vừa chiều rộng lưu tỷ lệ hiệu dụng, không lưu chế độ fit riêng.

## Kiểm chứng

- `npm run build`: đạt; Vite cảnh báo bundle >500 KB, chưa tối ưu tách chunk trong đợt này.
- `npm test`: 11/11 đạt (API, countdown học/nghỉ, trạng thái và tracking).
- `npx playwright test --config playwright.documents.config.js`: 14/14 đạt — 6 bài ảnh 03, 1 bài cuộn/lưu/khôi phục và race ghi vị trí, 7 bài camera dùng fixture stream/socket, không bật camera thật.
- Sau bổ sung chuyển qua lại hai PDF và ảnh mobile xóa/gỡ: chạy lại 3 bài liên quan, 3/3 đạt.
- Có kiểm tra file quá 100 MB, sai loại, retry chỉ file lỗi; query trả muộn; cursor; lựa chọn qua tìm kiếm/phân trang; gắn một phần lỗi; usage lỗi/xóa lỗi/mất phản hồi sau server đã xóa; terminal không PUT vị trí; cuộn trang 34/40, zoom/resize/reload, vị trí riêng từng PDF; canvas được giới hạn lân cận; fullscreen; menu Escape; logout loại UI riêng tư.
- Không chạy lại toàn bộ E2E A/B/admin hoặc camera phần cứng thật trong đợt này. Unit countdown và hồi quy camera đạt; luồng A/B/admin không được thiết kế lại.

## Ảnh và chạy thử

Ảnh PDF là tài liệu kiểm thử riêng, không phải tài liệu người dùng. Thư mục `data/ui-v4-image03/screenshots`:

1. `01-library-desktop.png`, `02-library-mobile.png`.
2. `03-add-modal-desktop.png`, `05-add-modal-mobile.png`.
3. `04-unlink-desktop.png`, `09-unlink-mobile.png`.
4. `06-delete-desktop.png`, `10-delete-mobile.png`.
5. `07-toolbar-desktop.png`, `08-toolbar-mobile.png`.

Test dùng backend 8011 / Vite 8093, database mới dưới `data/pdf-scroll-tests`, server test đã đóng sau chạy. Preview người dùng vẫn ở http://127.0.0.1:8083, backend 8001; kiểm tra health OK và model head/gaze đều ready. Không thay database/khởi động lại preview. Fixture backend kiểm thử không nạp model nên ảnh test có cảnh báo model; không phản ánh trạng thái preview thật.

## Giới hạn chủ động

- Chưa có chọn kiểu sắp xếp toàn thư viện vì thiếu API hỗ trợ cùng cursor; không sửa BE/migration.
- Upload fetch không có phần trăm giả. Đóng modal không đảm bảo hủy mutation đã được server nhận; mở lại đối chiếu lại.
- Số usage là snapshot; không khóa thay đổi liên kết giữa kiểm tra và xóa.
- PDF.js hiện raster canvas, chưa bổ sung text layer/outline/thumbnails vì ngoài phạm vi toolbar được yêu cầu. Layout theo mẫu nhưng giữ các trạng thái lưu/lỗi thật; không dùng dữ liệu/avatar minh họa.
