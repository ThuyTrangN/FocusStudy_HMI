# Evaluation pilot trên nhánh Trang

Đã triển khai API, migration, kiểm thử và giao diện cho buổi A/B, khảo sát phiên và SUS. Hợp đồng technical-test, trạng thái pilot và giới hạn tích hợp được ghi trong [bàn giao Evaluation](evaluation-handoff.md).

# Cập nhật Reports ngày 21/11/2026

Reports đã triển khai trên nhánh Trang sau be1: thời gian/timeline Sessions thật, owner qua Auth, CSV và giao diện tiếng Việt. AI/Support có adapter contract và fixture test; nguồn production vẫn báo not_integrated. Evaluation đã có API, migration và giao diện pilot ở mục trên. Xem reports-handoff.md và evaluation-handoff.md để biết hợp đồng và giới hạn.

Nhánh origin/linh tại commit f7a3000 (bản local kiểm tra ngày 21/11/2026) đã có head adapter, VisionService head-only, lõi head calibration, demo webcam và test. Calibration REST service vẫn trả 501; VisionService chưa nối vào server để chạy xuyên suốt phiên học. Support policy còn là interface, các API prompt/shown/feedback/rating vẫn trả 501 trên bản đã kiểm tra. Phân công và đầu vào/đầu ra của luồng thông báo nằm trong module-ownership.md và contracts.md. Trạng thái này chỉ phản ánh commit đã kiểm tra; đối chiếu lại khi nhánh Linh/Kha cập nhật.

Bảng bên dưới là bản ghi trạng thái khung ban đầu, không phản ánh đầy đủ code hiện tại. Nhận định Auth/Sessions/Documents còn là stub đã lỗi thời; không dùng bảng này để kết luận tất cả module đã hoặc chưa nghiệm thu.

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
## Mốc chuẩn bị mở rộng Trang–Huy

| Phần | Đã xác minh trong code hiện tại | Việc tiếp theo |
|---|---|---|
| Documents | Thư viện theo owner, upload/list/search/read/delete; giao diện mở PDF ở tab riêng | Viewer trong trang học; chọn PDF cũ/tải mới cho phiên |
| Sessions–PDF | Một document_id hiện tại | Quan hệ nhiều PDF–phiên, migration và API liên kết do Huy chủ trì |
| Reports | Thời gian Sessions, timeline, CSV; sự kiện end vượt cutoff được cắt; nguồn AI/Support có availability | Bổ sung danh sách tài liệu và đường đọc admin khi hợp đồng sẵn sàng |
| Evaluation | Buổi A/B, khảo sát sau phiên, SUS và nhận xét cuối buổi; tạo buổi có idempotency qua evaluation_002 | Góp ý mở rộng theo questionnaire mới, API và UI admin |
| Auth/admin | Auth thật và kiểm tra owner; UI khôi phục cookie qua /auth/me | Vai trò admin và dependency quyền phía server |
| Tích hợp UI | Build đã đạt sau sửa ba lỗi; 45 test backend đạt trong lần kiểm tra trước | Chưa chạy browser regression chuỗi lưu → sửa chưa lưu → mở lại sau bản sửa form; cần bổ sung kiểm chứng |
| LLM | Chưa tích hợp | Tạm hoãn theo quyết định người dùng |

Hợp đồng mới ở contracts.md và database-design.md là đề xuất triển khai. Các chức năng nhiều PDF, viewer và admin ở bảng này vẫn đang ở bước thiết kế. Phân công đợt mở rộng chỉ giao Trang/Huy. Các nhận định về nhánh AI bên dưới giới hạn ở commit đã kiểm tra. Sau mỗi lần triển khai, cập nhật trạng thái theo test thực chạy, ghi phần còn chờ và migration head.
