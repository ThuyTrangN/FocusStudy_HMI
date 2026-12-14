# Ghép main vào nhánh Trang — 12/12/2026

Giữ dashboard/history/timestamps và cleanup calibration từ main, đồng thời giữ reading-position API/schema/service của Trang. Không thay đổi UI chưa commit.

Migration mới 20261212_01 nối hai head 20261210_01 và 20261211_01 bằng merge revision không có DDL. Không sửa down_revision của migration đã tồn tại. Chỉ kiểm thử DB tạm, chưa migrate DB thật.

Kiểm thử: lượt toàn BE có 266 passed, 1 skipped và 5 lỗi kỳ vọng head cũ. Sau cập nhật test sang 20261212_01, chạy lại 7 test migration/integration đạt. Module Vision skip theo dependency môi trường, không chứng nhận model thật. Không thay đổi DB triển khai.
