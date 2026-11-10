# Kiến trúc
Router nhận dữ liệu Pydantic, gọi service. Service kiểm tra quyền, trạng thái và sở hữu transaction. Repository dùng SQLAlchemy Session của use case. Alembic quản lý SQLite. get_db cấp session theo request, đóng khi kết thúc. Migrations chạy trước Uvicorn trong Docker.

Auth quản lý danh tính. Sessions giữ timer, version và document_id. Documents giữ metadata và file. Reports đọc dữ liệu tổng hợp. Evaluation giữ khảo sát và nhãn. Vision gọi hai adapter và kiểm tra cùng mặt. Calibration quản lý run và baseline theo nhánh. Behavior giữ detector và fusion. Support giữ policy, prompt và feedback. Realtime điều phối các service và loại frame cũ. Xem interface trong từng module.

Service thuần và adapter có thể test độc lập. Khi triển khai feedback dẫn đến break, sessions và support cần dùng cùng transaction. Không lưu frame hoặc nội dung phím trong log.
