# Kiến trúc
Router nhận dữ liệu Pydantic, gọi service. Service kiểm tra quyền, trạng thái và sở hữu transaction. Repository dùng SQLAlchemy Session của use case. Alembic quản lý SQLite. get_db cấp session theo request, đóng khi kết thúc. Migrations chạy trước Uvicorn trong Docker.

Auth quản lý danh tính. Sessions giữ timer, version và document_id. Documents giữ metadata và file. Reports đọc dữ liệu tổng hợp. Evaluation giữ khảo sát và nhãn. Vision gọi hai adapter và kiểm tra cùng mặt. Calibration quản lý run và baseline theo nhánh. Behavior giữ detector và fusion. Support giữ policy, prompt và feedback. Realtime điều phối các service và loại frame cũ. Xem interface trong từng module.

Service thuần và adapter có thể test độc lập. Khi triển khai feedback dẫn đến break, sessions và support cần dùng cùng transaction. Không lưu frame hoặc nội dung phím trong log.
## Trang học và quản trị thử nghiệm ở giai đoạn tiếp theo

Người dùng đăng nhập → mở phiên hiện tại → chọn nhiều PDF từ thư viện hoặc tải mới → gắn PDF vào phiên → chọn tài liệu để đọc trong viewer. Một PDF có thể dùng lại từ các phiên trước trong cùng tài khoản. Viewer có chuyển trang, zoom, trạng thái tải/lỗi, mở tab riêng và điều khiển bằng bàn phím. Trạng thái đang xem phải cập nhật đúng khi đổi PDF.

Documents chịu trách nhiệm file và metadata; Sessions chịu trách nhiệm danh sách tài liệu của phiên, tài liệu hiện tại và vòng đời học. Frontend dùng API có Auth; dữ liệu đọc PDF đi qua kiểm tra owner. Reports đọc phiên và tài liệu liên quan; Evaluation gắn phiên A/B cùng khảo sát.
Gỡ PDF từ trang học chỉ xóa liên kết của phiên hiện tại. Xóa PDF tại thư viện xóa file và gỡ tài liệu khỏi tất cả phiên của owner; giao diện xác nhận rõ phạm vi này trước khi gửi lệnh. Sessions đồng bộ tài liệu hiện tại và state_version để các màn hình đang mở tải lại đúng trạng thái.

Đường vào quản trị dùng trang riêng sau Auth. Backend kiểm tra quyền admin tại API. Trang admin gọi Evaluation để xem toàn bộ buổi thử, tiến độ hai phiên, khảo sát theo version, góp ý và trạng thái thiếu dữ liệu; Reports cung cấp báo cáo phiên qua điểm đọc có kiểm tra quyền quản trị được thống nhất với Huy. API người tham gia tiếp tục kiểm tra owner.

Trang triển khai viewer, questionnaire và admin UI/API nghiệp vụ; Huy triển khai quyền, dữ liệu/API phiên–PDF và migration chung. Dữ liệu quan sát chưa tích hợp hiển thị trạng thái availability. Nội dung báo cáo dùng template từ số liệu tính được; LLM được hoãn.
