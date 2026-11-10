# Trạng thái khung
| Thành phần | Hiện tại |
|---|---|
| FastAPI, Swagger, SQLite, Alembic | Khởi động không cần model. Migration environment sẵn sàng, chưa có bảng nghiệp vụ. |
| GET /api/v1/health | Liveness. |
| GET /api/v1/models/status | Công khai trong giai đoạn khung, hai nhánh trả ready=false và reason=not_integrated. Khi Auth hoàn tất, áp dụng quyền như đặc tả. |
| REST nghiệp vụ | Swagger mô tả schema đích. Request hợp lệ trả 501 NOT_IMPLEMENTED. Request sai định dạng có thể trả 422. Auth dependency dừng thao tác, kể cả khi có cookie. |
| WebSocket | Origin được phép nhận error và close 1000. Origin khác bị từ chối trước accept. Chưa nhận frame, xác thực user hay phát signal. |
| Frontend | Trang trạng thái đọc health. Chưa có camera, timer hoặc màn hình nghiệp vụ. |
| Lưu trữ và AI | Chưa có thao tác dữ liệu người dùng, model, threshold hoặc kết quả suy luận. |

Thay placeholder theo từng use case sau khi có authorization, transaction và test tương ứng.
