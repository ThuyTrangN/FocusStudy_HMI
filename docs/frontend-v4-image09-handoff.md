# Ảnh 09 — Giữ trạng thái tab PDF

Repo D:\Trang\HMI. Ngày 13/12/2026. Chưa commit/push/deploy.

## Thay đổi
- PdfTabs tạo reader khi PDF được mở lần đầu, giữ reader đã mở khi chuyển tab; chỉ tab hiện tại có thể hiển thị/tương tác.
- Trang, zoom, chế độ vừa chiều rộng, cuộn dọc/ngang, tài liệu PDF.js và canvas đã render được giữ riêng theo document ID.
- Khi ẩn tab, gửi nốt vị trí mới nhất và tiếp tục hàng đợi ghi đang chạy. Phản hồi ghi chỉ cập nhật thông tin đã lưu của PDF đó, không đổi trang đang xem hoặc tab đang chọn.
- Reader ẩn không đo lại kích thước bằng 0, không phát sinh sự kiện trang/zoom giả; khi mở lại, khôi phục mốc cuộn kể cả sau resize.
- PDF được gỡ khỏi phiên sẽ giải phóng reader/request/object URL. Rời workspace hoặc đăng xuất cũng dọn toàn bộ reader như trước. Chuyển trạng thái kết thúc áp dụng readOnly cho cả reader ẩn.
- Chỉ giữ bộ nhớ trong workspace hiện tại; reload/rời rồi quay lại khôi phục dữ liệu đã được backend xác nhận. Đây không phải lưu bền bản nháp chưa được xác nhận khi đóng trang.
- Backend hiện có cho lưu vị trí từng PDF còn liên kết dù PDF đó không phải tab đang chọn. Không sửa API hoặc database trong đợt này.

## File
frontend/src/PdfTabs.jsx (mới), StudyPanel.jsx, PdfViewer.jsx, PdfPages.jsx, documents-v4.css.
frontend/tests/image09.tabs.js, frontend/playwright.tabs.config.js (mới); cập nhật test toolbar trong image03.documents.js để chọn reader đang hiển thị.

## Kiểm tra
- playwright.tabs.config.js: 3 bài đạt, gồm hai bài mới và hồi quy cuộn trang 34/resize/lưu mới nhất.
- Test mới giữ response PUT trang 34, cuộn sang 35 rồi đổi A/B/A: trang 35 và zoom 150% không bị response cũ ghi đè; PDF B giữ trang 7/125%; cuộn và canvas giữ nguyên; file A chỉ tải một lần; reload đọc đúng vị trí đã lưu.
- Đổi tab trước debounce vẫn lưu tab ẩn; fit/resize giữ trang; gỡ PDF dọn reader; phiên kết thúc không ghi thêm.
- Hồi quy toolbar 40 trang: đạt.
- npm test: 19 đạt. Build đạt, còn cảnh báo bundle >500 kB như trước.
- Hồi quy history/camera/PDF: 18/18 đạt.
- Test dùng database riêng qua launcher history, không thay dữ liệu học của preview.

Xem thử http://127.0.0.1:8083, mở phiên có ít nhất hai PDF rồi đổi qua lại.
Frontend 8083/backend 8001 tiếp tục chạy. Không restart backend cho sửa FE này.

