# PDF tự đồng bộ trang đang học

Trình đọc PDF.js thay iframe native để nhận biết trang hiện thấy khi cuộn. Chỉ hiển thị điều khiển trang; không có ô zoom. Giữ giá trị zoom trong API để tương thích BE cũ.

Trang có diện tích hiển thị lớn nhất trong vùng đọc được xem là trang hiện tại; tự lưu sau 500ms dừng cuộn. Lệnh lưu xếp tuần tự, thông báo lỗi không giả thành công. Nhập trang rồi Đi đến và lưu cũng được hỗ trợ. Tải lại khôi phục trang đã lưu theo phiên và PDF; đổi PDF độc lập; phiên kết thúc chỉ đọc. Tab PDF riêng không đồng bộ. Trang render canvas theo vùng gần viewport, chưa có text layer để chọn chữ/tìm kiếm.

Kiểm chứng: production build đạt; ba browser tests đạt (lưu/reload/đổi PDF/terminal, lỗi mạng/retry, cuộn trang4/tự lưu/reload). Ca cuộn được chạy lại có assertion canvas render và screenshot. Dependency production audit không có vulnerability tại lần kiểm tra. Chỉ dùng DB thử.

Chạy browser test với web dùng DB thử đang chạy:
FOCUSSTUDY_POSITION_BASE_URL=http://localhost:8082
npx playwright test --config playwright.position.config.js
Đặt FOCUSSTUDY_POSITION_ARTIFACTS ra thư mục evidence ngoài Git nếu cần.
