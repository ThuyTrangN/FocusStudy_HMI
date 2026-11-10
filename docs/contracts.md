# Hợp đồng v0.1
Các model Pydantic trong modules/*/schemas.py và realtime/schemas.py là hợp đồng của khung. REST ở /api/v1. Kiểu UUID cho ID thực thể, timestamp có timezone chuẩn hóa UTC, duration/captured_at_ms là ms, góc dùng độ. captured_at_ms là thời gian của client, chưa thống nhất mốc giữa các clock.

| Chỗ nối | Dữ liệu và trách nhiệm |
|---|---|
| Browser ↔ REST | SessionSnapshot tách activity_mode, condition và support.enabled. Command dùng event_id và expected_state_version. Error bọc trong error. Huy và từng chủ API chốt cùng Trang. |
| Browser ↔ WS | JPEG gốc trong frame, frame_id tăng theo stream, state_version, cid/target khi calibration. Hello công bố giới hạn. Huy/Trang và hai chủ adapter chốt. |
| Adapters → Vision | VisionSignal giữ frame, stream, version, thời điểm và face_count. Linh/Kha xác nhận matching, trục/dấu bằng dữ liệu thật. |
| Vision → Calibration/Behavior | CalibrationResult có baseline/quality nullable, status, reasons và version từng nhánh. Linh/Kha chốt schema chi tiết sau thử model. |
| Behavior → Policy | BehaviorEvent có start/end, source, quality, calibration_version. PolicyDecision có notify/wait/ignore, reason, event_ids và điều kiện hoãn. Linh/Kha chốt enum sự kiện. |
| Policy/Feedback → DB/report/UI | Prompt theo dõi eligible/sent/shown/expiry, choices và trạng thái. FeedbackResult mang choice, effects, snapshot, support_state và duplicate. Kha/Huy/Trang ghép ACK, rating và báo cáo. |

Ví dụ phản hồi thật của khung:
```json
{"head":{"ready":false,"reason":"not_integrated"},"gaze":{"ready":false,"reason":"not_integrated"}}
```
Ví dụ lỗi (request_id thay đổi theo request):
```json
{"error":{"code":"NOT_IMPLEMENTED","message":"Chức năng chưa triển khai.","details":{"feature":"auth.identity"},"request_id":"a128bdf1-da65-43a5-a935-2219ce15af37"}}
```
Ví dụ một nhánh gaze bị thiếu trong hợp đồng tương lai:
```json
{"valid":false,"calibrated":false,"reasons":["model_error"],"yaw_deg":null,"pitch_deg":null}
```
Các payload WS tương lai dùng type/payload trong khung, cần thống nhất với browser trước khi tích hợp. Cấu trúc baseline/quality/effects, taxonomy sự kiện, câu hỏi survey, sign theo adapter, ngưỡng và kích thước/FPS phải được kiểm chứng hoặc chốt với chủ module. Các schema này có thể thu hẹp khi triển khai. Không dùng số 0 để điền góc thiếu.
