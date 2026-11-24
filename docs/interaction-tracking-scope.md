# Thu tương tác — trạng thái tắt, 24/11/2026

## Hiện trạng đã xác minh

POST /api/v1/sessions/{sid}/interactions tồn tại, Auth/owner, phiên gắn Evaluation, CSRF qua helper chung. Payload: batch_id UUID, items 1–100; mỗi item type click/scroll/key, at có timezone chuẩn hóa UTC, count số nguyên thực 0–10000 (không boolean). BEGIN IMMEDIATE + unique session_id/batch_id: cùng ID/payload trả accepted=true, khác payload409. Lô mới kiểm tra started_at <= at <= ended_at hoặc giờ server; chưa kiểm tra giao active intervals, consent_version hay thu hồi consent. Retry cùng payload đã lưu được trả lại trước kiểm tra mốc mới. Không sửa hợp đồng endpoint kỹ thuật này ở bước Reports.

Consent participation-demo-v1 có version/thời điểm server, nhưng thông báo ghi điều kiện “Nếu bộ đếm tương tác được bật trong bước triển khai riêng...” và “Hiện giao diện chưa tự thu các số đếm này”. Nội dung là đề xuất, chưa phải protocol đo đã được nhóm duyệt. Không có endpoint xác nhận lại/rút consent riêng cho tracking. Legacy consent=true thiếu version/thời điểm không đủ xác định phạm vi. Không tự sửa văn bản v1 đã phát hành, gán consent mới, hoặc suy ra đồng ý tracking chi tiết từ boolean.

**Production tracker vẫn tắt cho mọi phiên**, kể cả running Evaluation có participation-demo-v1. Đây là lựa chọn thận trọng từ hợp đồng hiện tại; không khẳng định văn bản đã được nhóm duyệt. useInteractionTracking chỉ trả trạng thái trung thực; không truy cập DOM, listener, timer, buffer, network hoặc storage. Không có enable flag/client override. Phiên thường không bị ép gắn Evaluation. UI không nói “đang ghi nhận”. Visibilitychange visible chỉ đồng bộ snapshot Sessions theo luồng có sẵn, không đổi trạng thái backend hoặc gửi interaction.

## Đề xuất cách đo cần nhóm chốt — CHƯA triển khai/bật

- Vùng dự kiến: phần DOM đọc tài liệu trong trang học, không gồm menu toàn app, thư viện upload, điều khiển vòng đời, form khảo sát; selector và ranh giới cụ thể cần chốt trước bật.
- Click: chỉ sự kiện click; keyboard activation của button/link tạo click thì chỉ tính click, bỏ key tương ứng để tránh đếm đôi. Không dùng pointerdown + click đồng thời.
- Scroll: chỉ scroll của vùng được chọn, tối đa một lượt trong mỗi cửa sổ 1 giây, timestamp là lần đầu của cửa sổ; không đếm từng pixel. Không dùng wheel như bằng chứng đã cuộn.
- Key: số keydown không repeat ngoài control có click activation, loại input/textarea/select/password/contenteditable và mọi form. Không đọc/lưu key, code, tổ hợp, clipboard, value hoặc nội dung nhập. Cần chốt cách tránh đếm đôi mà vẫn không lưu nội dung phím.
- Timestamp UTC tại thao tác (ISO); count là lượt theo định nghĩa phần mềm, chưa được kiểm chứng như thước đo nghiên cứu. Không gọi là tập trung/accuracy/hiệu quả AI. Tách self_reported_focus, rating prompt và SUS.
- Event trong native PDF iframe và tab riêng không được parent quan sát đầy đủ. Không vượt bảo mật iframe, không giả số lượt đọc PDF, không gán thời lượng PDF từ linked_at/active_document.

## Thiết kế gửi đề xuất, chưa có runtime

Chỉ sau khi có consent/version và eligibility server phù hợp: running + đúng owner/session/evaluation + visible. Pause/break/finish/cancel/logout401/đổi phiên/unmount/consent mất hiệu lực dừng listener ngay. Khi visible lại phải xác minh snapshot và consent trước tiếp tục. StrictMode/remount không tự gửi lại buffer cũ.

Dự kiến buffer tối đa100 items, mỗi item count1 theo timestamp thực (không gán upload-time). Flush mỗi5 giây hoặc trước command pause/finish; chunk <=100, ID UUID riêng, payload bất biến. Thử mạng/5xx tối đa2 lần retry (tổng3 lần) cùng batch_id và nội dung. 401/403/404/409/422 dừng, báo số chưa gửi; 409 cùng ID khác nội dung không tạo ID mới để né. Khi đầy ngừng nhận thêm, báo số lượt bị bỏ; không giữ vô hạn. Không lưu localStorage. Dùng api.js cookie/CSRF, không sendBeacon thiếu header. Failure không chặn control phiên/khảo sát. Race finish/flush phải kiểm chứng với endpoint cho phép giao nhận trễ ở thời điểm active trước finish. Không chuyển lô sang session mới. Rời/đóng tab có thể mất buffer; không hứa exactly-once.

Các con số/thuật toán trên là đề xuất cho bước sau, **không phải tính năng đã chạy hoặc bộ đo đã được duyệt**. Bước này không tạo queue/retry/buffer giả chỉ để tuyên bố hoàn thành.

## Điều kiện để bật trong bước tiếp theo

Nhóm chốt ranh giới đo và nội dung consent version mới nếu cần; giữ văn bản v1. Có thao tác explicit xác nhận phù hợp và cơ chế kiểm tra/rút quyền ở backend, chặn legacy không đủ phạm vi; chốt cách nhận lô cuối/active intervals và idempotency. Sau đó triển khai collector/transport, kiểm thử đủ batching/retry401/403/409/422/full-buffer/visibility/remount/race. Chưa thu dữ liệu người thật hay chỉnh protocol_version.

Kiểm chứng hiện tại: unit gọi hook qua mọi trạng thái/consent giả định không đụng fetch/DOM; browser dùng Evaluation legacy/versioned và phiên thường, thao tác click/phím/cuộn, điều khiển phiên, remount/logout, không request /interactions. Không tuyên bố đã test collector active hoặc retry vì chưa triển khai chúng.
