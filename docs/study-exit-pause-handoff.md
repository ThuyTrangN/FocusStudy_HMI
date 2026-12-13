# Tự tạm dừng khi rời màn học trong FocusStudy

Ngày 13/12/2026. Chưa commit/push/deploy.

- main.jsx gom các lối rời màn học qua một guard: sidebar/logo/menu tài khoản, danh sách phiên, báo cáo, đánh giá, đổi phiên và đăng xuất.
- StudyPanel đọc trạng thái mới nhất từ backend. Phiên running được gửi lệnh pause và xác nhận trước khi đổi màn; camera dừng ngay khi bắt đầu xử lý.
- Đổi màn không tự kết thúc phiên. Quay lại giữ paused, người dùng bấm Tiếp tục học mới chạy lại.
- Phiên ready/paused/break/terminal giữ trạng thái backend; không gửi pause sai trạng thái. Thời gian nghỉ vẫn là một khoảng riêng, không cộng vào thời gian học.
- Nếu lỗi ghi, đọc lại để đối chiếu. Nếu vẫn running hoặc chưa đọc được, ở lại màn học và báo chưa xác nhận. Retry giữ mã lệnh khi kết quả trước chưa rõ. Khóa thao tác tránh điều hướng/gửi trùng.
- Luồng kết thúc được backend xác nhận mở báo cáo trực tiếp, không bị guard chặn vì thao tác finish còn đang cleanup.
- Logout/401 đổi generation và hủy request để phản hồi cũ không điều hướng hoặc khôi phục dữ liệu riêng tư.
- Phạm vi hiện tại: chuyển màn trong ứng dụng. Không thêm pause do chuyển tab trình duyệt/blur/minimize hoặc đóng tab. Các hành vi này cần được chọn riêng; FE không bảo đảm gửi pause thành công khi trình duyệt bị đóng.
- Không sửa backend hoặc database cho thay đổi này. Test dùng database riêng.

File: frontend/src/main.jsx, frontend/src/StudyPanel.jsx, frontend/tests/study-exit.spec.js, frontend/playwright.exit.config.js.

Kiểm tra: 4 bài exit đạt (thời gian backend dừng, trở lại cần resume, pause lỗi không rời màn, mất response được đối chiếu, báo cáo/finish/logout, ready/break). npm test 19 đạt; build đạt, còn cảnh báo bundle lớn như trước. Hồi quy hai luồng A_FIRST/B_FIRST: 2/2 đạt; history/camera/PDF: 18/18 đạt.

Xem thử http://127.0.0.1:8083.

