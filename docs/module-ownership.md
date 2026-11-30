# Phân công
| Người | Phạm vi | Việc tiếp theo |
|---|---|---|
| Trang | Documents, Reports, Evaluation, trang thử browser | Duy trì API và giao diện ba module; nối Reports với dữ liệu sự kiện và lời nhắc sau khi producer sẵn sàng. |
| Huy | Core, Auth, Sessions, Realtime, điều phối migration và Docker | Review liên kết Sessions–Evaluation, migration và luồng realtime khi ghép các module. |
| Linh | Head adapter, Vision service/matching, Calibration, head behavior | Cung cấp sự kiện hành vi từ tín hiệu đầu; xác minh chất lượng, thời điểm và hợp đồng sự kiện cùng Kha. |
| Kha | Gaze adapter/calibrator, gaze detector, fusion, Support | Chịu trách nhiệm chính về policy quyết định notify/wait/ignore, nội dung lời nhắc, cooldown, trạng thái shown, phản hồi và rating. Chốt đầu vào hành vi cùng Linh và điểm nối báo cáo cùng Trang. |

Từng chủ module viết schema, API, repository, migration và test phần mình. Huy điều phối thứ tự migration. Linh và Kha cùng review tín hiệu trước khi nối coordinator.

Luồng thông báo cần ghép theo thứ tự Vision → Behavior/fusion → Support policy → prompt trên web → shown/feedback/rating → Reports. Điều kiện B trong Sessions hiện bật support state khi tạo phiên; logic tự phát lời nhắc cần được kiểm chứng riêng. Ngưỡng hành vi, nội dung câu nhắc và thời gian hoãn là quyết định của nhóm chủ AI/Support, chưa được tài liệu này chốt thay họ.
## Đợt cải thiện Trang–Huy đã thống nhất ngày 21/11/2026

Phạm vi sản phẩm đã chốt gồm nhiều PDF trong phiên hiện tại, trình đọc PDF trong web, quyền admin quản lý toàn bộ thử nghiệm và góp ý cải tiến demo. PDF đã tải lên ở phiên khác được chọn lại từ thư viện cùng tài khoản. Phiên đã kết thúc tiếp tục giữ lịch sử và số liệu của nó. LLM được hoãn.

| Người chủ trì | Đầu ra | Phối hợp |
|---|---|---|
| Huy | Auth có quyền user/admin và cơ chế cấp quyền phía server; Sessions có quan hệ nhiều PDF, API liên kết và migration tương thích dữ liệu cũ; hàm đếm/gỡ liên kết ở mọi phiên khi xóa PDF khỏi thư viện; dependency bảo vệ admin | Chốt schema, trạng thái phiên, mã lỗi và ví dụ response với Trang trước khi tích hợp |
| Trang | Documents cho chọn PDF cũ/tải mới và xác nhận xóa toàn thư viện; viewer có chuyển trang, zoom, tab riêng; Evaluation có góp ý phiên bản mới và API/admin UI danh sách, chi tiết, thống kê, xuất; Reports hiện danh sách tài liệu phù hợp dữ liệu có thật | Dùng Auth và Sessions API của Huy, xử lý file/metadata và cleanup sau xóa; bàn giao test quyền, test dữ liệu cũ và kịch bản browser |

Các nhiệm vụ mới của đợt này giao cho Trang và Huy. Trạng thái AI/Support tiếp tục được biểu diễn qua availability khi chưa tích hợp.

Thứ tự phối hợp là chốt hợp đồng → Huy bàn giao quyền và API phiên–PDF → Trang ghép viewer/admin/survey → hai người chạy test tích hợp. Có thể dựng UI trong lúc Huy làm backend bằng fixture chỉ trong test. Mỗi bàn giao ghi commit nguồn, migration head, endpoint, payload mẫu, lỗi và test đã chạy. Mọi máy phải giữ migration chain thống nhất.

Tiêu chí nghiệm thu gồm cùng PDF dùng được ở nhiều phiên cùng owner; gỡ liên kết khỏi một phiên giữ được file ở thư viện và liên kết các phiên khác; xóa khỏi thư viện gỡ mọi liên kết nhưng giữ phiên/khảo sát; quyền admin được kiểm tra backend; admin đọc được khảo sát theo đúng version; dữ liệu phiên cũ được migrate; người dùng có thể hoàn thành luồng chính bằng UI. Deadline trên Coreach là ba ngày kể từ lúc giao từng task; thời điểm cụ thể theo task đã đăng.
