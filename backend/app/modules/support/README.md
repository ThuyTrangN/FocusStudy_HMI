# Bàn giao Gaze và Support cho Reports

## Chạy và kiểm tra

Từ thư mục gốc, dùng môi trường Python đã cài phụ thuộc backend. Huy cần đối chiếu thứ tự migration trước khi ghép với nhánh khác. Trên nhánh này, `20261211_01` nối sau `20261206_01`. Sao lưu DB đang dùng trước khi nâng cấp.

```powershell
.\.venv-vision\Scripts\python.exe -m alembic -c backend/alembic.ini upgrade head
.\.venv-vision\Scripts\python.exe -m pytest -q backend/tests/support backend/tests/behavior backend/tests/calibration
```

Test tích hợp dùng SQLite tạm, đăng nhập thật và tín hiệu mô phỏng qua WebSocket. Không cần webcam để chạy các test này.

## Giao tiếp với backend

Các đường dẫn dưới đây có tiền tố `/api/v1/sessions/{sid}`. Dùng cookie đăng nhập và gửi `X-CSRF-Token` cho lệnh ghi. Thiếu đăng nhập trả 401, sai CSRF trả 403, sai chủ phiên hoặc sai cặp phiên–lời nhắc trả 404, xung đột trả 409, payload sai kiểu trả 422.

1. Khi phiên đang chạy, gửi `POST /calibrations` với `branch="gaze"`, `profile="screen"`, `event_id` (UUID), `expected_state_version` và `client_at` (ISO 8601 có múi giờ). Giao diện cũ bỏ qua profile sẽ dùng điểm giữa.
2. Dùng `positions` và thứ tự `steps` do server trả. Với mỗi điểm, gửi `POST /calibrations/{cid}/target` gồm `event_id` và `target_id`. Sau khi nhận `hello` trên `/stream`, gửi `{"type":"camera_status","status":"on"}` trước khi gửi frame. Gọi lại cùng điểm để đọc tiến độ. Cần ít nhất 5 mẫu hợp lệ mỗi điểm liên tiếp sau 1.200 ms ổn định cho mắt (350 ms cho đầu). Điểm cuối dùng để kiểm tra độc lập. Gửi `POST /calibrations/{cid}/finish` hoặc `/cancel` với `event_id`.
3. WebSocket phát `prompt` với `id` và `choices`. Sau khi hiển thị, gọi `POST /prompts/{pid}/shown` với `event_id`, `client_at`. Chỉ ACK mới tính đã hiện. `sent_at` là lúc backend tạo lời nhắc để chuyển cho WebSocket, chưa xác nhận người dùng đã thấy.
4. Gửi `POST /prompts/{pid}/feedback` với `event_id`, `choice` thuộc `choices`. Giữ nguyên mã khi thử lại. Cùng lựa chọn trả `duplicate=true` nếu đã lưu. Đổi lựa chọn sau khi trả lời bị từ chối. `take_break` chỉ mở một khoảng nghỉ.
5. Gửi `PUT /prompts/{pid}/rating` với `{"helpful":true}` hoặc `false`. Rating độc lập với phản hồi và yêu cầu đã hiện. Mỗi lời nhắc có một rating hiện hành. Gửi lại cùng giá trị giữ nguyên thời điểm. Khi đổi giá trị, báo cáo tại thời điểm cũ vẫn đọc được giá trị trước đó.

## Chính sách

- Cả A và B có 60 giây chờ từ ACK đầu tiên. Lời nhắc hết hạn sau 15 giây từ khi tạo. Tắt hỗ trợ hủy lời nhắc còn mở.
- Sau `taking_notes`, A không hoãn thêm. B hoãn cúi đầu và nhìn xuống trong 180 giây từ phản hồi đầu tiên. Nhìn ngang không thuộc nhóm này. Hết thời gian hoãn, sự kiện mới đủ điều kiện có thể tạo lời nhắc.
- `snooze` hoãn 3 phút và `studying_elsewhere` hoãn 5 phút cho cả hai điều kiện. Đây là lựa chọn chủ động của người dùng.

## Dữ liệu dành cho Trang và Linh

`SupportSources.load(db, session_id, as_of)` dùng giao dịch đọc của Reports. Router Support đăng ký nguồn qua `get_sources` khi ứng dụng khởi động và tôn trọng nguồn do ứng dụng đã đăng ký. Cả `GET /report`, `GET /events` và `GET /export.csv` dùng cùng nguồn. CSV chỉ có sau khi phiên kết thúc hoặc bị hủy.

- Tra theo `session_id` và UTC, chốt ở thời điểm báo cáo hoặc cuối phiên. Khi tổng hợp nghiên cứu, chỉ lấy phiên có `evaluation_id` tương ứng, sau đó xét `condition`. Phiên thường cũng có thể mang mã A.
- `behavior/runtime_state.py` ghi chung hai nhánh vào `signal_summaries` theo giây. Chỉ lưu mốc tương đối, trạng thái hoặc lý do thiếu tín hiệu, định danh luồng, phiên bản và khoảng học. Không lưu ảnh, video hay góc mắt từng khung hình.
- Độ phủ đầu dùng mẫu đầu hợp lệ theo hợp đồng của Linh. Độ phủ mắt yêu cầu thêm hiệu chỉnh và tư thế hợp lệ. Chỉ nối hai mẫu hợp lệ cùng ngữ cảnh, cách nhau tối đa 2 giây trong khoảng học active. Mẫu lỗi, đổi luồng, đổi khoảng học, đổi phiên bản hoặc đang hiệu chỉnh làm gián đoạn độ phủ. Reports hợp các khoảng đầu và mắt để tránh cộng trùng. `valid_ratio` là tỷ lệ mẫu hợp lệ, không đo mức tập trung.
- Không có mẫu thì `summary.observed_ms=null`. Có mẫu nhưng không có khoảng hợp lệ thì giá trị bằng 0. Xem từng nhánh trong `quality.head` và `quality.gaze`. Không có sự kiện khi đã quan sát được khác với thiếu dữ liệu quan sát.
- `prompt_stats.eligible=0` là chưa tạo lời nhắc. `shown=0` là chưa xác nhận hiển thị, khi đó `response_rate=null`. Số chưa phản hồi bằng `shown - answered`. `rating_stats.rated` đếm riêng. Không suy luận mất tập trung từ các số liệu này.
