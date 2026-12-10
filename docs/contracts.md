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

Kha chịu trách nhiệm chính về quy tắc quyết định khi nào nhắc, chờ hoặc bỏ qua, nội dung lời nhắc và thời gian hoãn. Linh cung cấp sự kiện từ nhánh head và cùng Kha xác nhận tín hiệu, taxonomy và điều kiện chất lượng trước khi policy sử dụng. Huy nối vòng đời phiên và luồng realtime. Trang nhận bản ghi prompt đã hiển thị, phản hồi và rating để tính báo cáo. Các mốc eligible/sent/shown/feedback/rating cần cùng session_id, thời gian UTC và quy tắc truy vấn đến as_of; gửi lại ACK/feedback cần chống trùng. Hiện đây là hợp đồng cần ghép, chưa có bằng chứng luồng tự hiện thông báo chạy xuyên suốt.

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
## Hợp đồng mở rộng nhiều PDF và admin

Các hành vi sản phẩm đã chốt; đường dẫn và tên trường dưới đây là đề xuất kỹ thuật để Trang/Huy xác nhận trước khi coding trên các máy riêng.

| Luồng | API đề xuất và trách nhiệm |
|---|---|
| Thư viện | Giữ POST /documents, GET /documents, GET /documents/{did}/file theo owner. Upload trả Document rồi dùng ID để gắn vào phiên hiện tại |
| Danh sách PDF của phiên | GET /sessions/{sid}/documents trả danh sách có thứ tự, active_document_id và state_version |
| Thêm PDF đã có | PUT /sessions/{sid}/documents/{did}; gửi lại cùng liên kết có cùng kết quả; xác minh cả phiên và PDF cùng owner |
| Gỡ PDF khỏi phiên | DELETE /sessions/{sid}/documents/{did} chỉ gỡ liên kết của phiên được chọn; PDF vẫn ở thư viện và các phiên khác |
| Đếm trước khi xóa thư viện | GET /documents/{did}/usage trả linked_session_count cho owner để UI xác nhận phạm vi xóa; Trang cung cấp route Documents, Huy cung cấp truy vấn liên kết Sessions |
| Xóa PDF khỏi thư viện | DELETE /documents/{did} xóa PDF khỏi thư viện, gỡ khỏi tất cả phiên của owner và xóa file lưu trữ. UI thông báo số phiên bị ảnh hưởng trước khi xác nhận |
| Chọn PDF đang đọc | Dùng lệnh Sessions có event_id và expected_state_version; document_id trong snapshot cũ được định nghĩa là tài liệu hiện tại, chỉ nhận tài liệu đã liên kết |
| Danh tính | GET /auth/me bổ sung role user/admin. Tài khoản đăng ký mặc định user; cơ chế cấp/thu hồi quyền do Huy cung cấp phía server |
| Admin | GET /admin/evaluations và /admin/evaluations/{eid}; GET /admin/evaluations/summary và /admin/evaluations/export.csv. Khai báo route tĩnh trước route UUID |
| Khảo sát | Giữ GET/PUT survey hiện có; phiên bản mới bổ sung góp ý, API vẫn đọc được session-pilot-v1 và sus-vi-pilot-v1 |

Mọi API admin dùng dependency quyền thật, chưa đăng nhập trả 401, user thường trả 403. Admin được quản lý dữ liệu thử nghiệm toàn hệ thống; quyền đọc PDF riêng tư phải được quyết định rõ trước khi mở endpoint đó. Câu trả lời gốc được giữ cho người tham gia; trạng thái admin đã xem/đã xử lý góp ý là dữ liệu riêng. Danh sách và xuất hỗ trợ lọc participant_code, status, order, protocol_version, questionnaire_version, thời gian và phân trang ổn định theo created_at/id.

Trang và Huy xác nhận trạng thái phiên cho phép thêm/gỡ/chọn PDF, response mẫu và lỗi 404/409 trước khi triển khai trên hai máy. Phiên completed/cancelled không được mở lại để ghi thêm thời gian học. Xóa PDF ở thư viện vẫn phải gỡ liên kết trong cả phiên đã kết thúc và giữ số liệu phiên/khảo sát.

Thông báo tham gia giải thích dữ liệu khảo sát được cung cấp cho admin để đánh giá và cải thiện. Ghi nhận phiên bản thông báo và thời điểm xác nhận. Dữ liệu cũ chưa có phiên bản này cần hiển thị là chưa ghi nhận, tránh tự bổ sung sự đồng ý.

Questionnaire mới giữ nguyên bốn câu sau phiên và mười câu SUS. Bổ sung difficulty_steps (bước gặp khó khăn), actual_experience, expected_experience, prompt_exposure (có/không/chưa rõ), prompt_timeliness và prompt_clarity khi đã thấy lời nhắc, improvement_priority. Trang/Huy chốt enum, giới hạn chữ và mã version mới trước triển khai; đáp án thiếu được biểu diễn riêng với điểm thấp. Admin xem nhãn tiếng Việt và version của từng bản, tổng hợp theo version và condition. Điểm SUS nếu bổ sung dùng công thức đã kiểm chứng và hiển thị thang 0–100.

Upload thành công nhưng gắn vào phiên lỗi phải giữ tài liệu đã tải và cho thử lại bước liên kết. Thêm lại PDF đã có dùng cùng document ID. Liên kết tài liệu thể hiện danh sách tài liệu của phiên; thời lượng đọc từng PDF chỉ có khi triển khai dữ liệu lịch sử mở/chuyển tương ứng.
Khi tài liệu đang đọc bị gỡ khỏi phiên hoặc bị xóa khỏi thư viện, Sessions đặt `document_id=null` và tăng `state_version`; người dùng chọn tài liệu còn lại nếu muốn tiếp tục đọc. Reports chỉ hiển thị danh sách PDF còn liên kết ở thời điểm truy vấn, trừ khi nhóm bổ sung lịch sử tài liệu riêng.


## Evaluation đã triển khai ngày 24/11/2026 (ưu tiên hơn các đề xuất cũ)
Giữ session-pilot-v1 và sus-vi-pilot-v1; thêm session-pilot-v2/sus-vi-pilot-v2 **đề xuất chưa được nhóm duyệt nghiên cứu**. Catalogue lời văn dùng chung qua GET /evaluation-questionnaires (require_identity). Sau phiên thêm difficulty_steps/actual_experience/expected_experience/prompt_exposure/timeliness/clarity; cuối buổi chỉ thêm improvement_priority. Schema union theo version; null không trả lời khác not_seen/unsure/điểm thấp; điểm phụ mâu thuẫn trả 422. Chi tiết enum/null/limits: [evaluation-versioning.md](evaluation-versioning.md).
POST /evaluations nhận consent_version tùy chọn chỉ participation-demo-v1; server ghi consented_at UTC khi có version hợp lệ. Payload cũ consent=true vẫn hợp lệ và không được suy ra version/time; giữ protocol_version. GET khảo sát trả payload hiện tại và ETag; PUT If-Match tùy chọn, nội dung khác/ETag cũ trả 409, cùng nội dung không thêm revision. Không có survey idempotency key riêng. Client cũ thiếu If-Match ghi tuần tự và giữ history.
GET /admin/sessions/{sid}/survey/history và /admin/evaluations/{eid}/survey/history dùng require_admin thật, cursor revision tăng/limit tối đa 100; trả payload versioned và provenance, không mở quyền PDF hay giả owner. Current + append revision cùng transaction. GET/PUT cũ không trả history thay payload. Không triển khai admin dashboard.


## 24/11/2026 — Admin Evaluation/SUS đã triển khai
GET admin list/detail/summary/CSV và history đều require_admin. Filter, cursor, read snapshot/cap, response, SUS và CSV được chốt trong [admin-evaluation-handoff.md](admin-evaluation-handoff.md). Owner/PDF contracts giữ nguyên. Không có API ghi/cấp role mới.


## 24/11/2026 — Reports cutoff và PDF hiện liên kết

GET report thêm state_version, linked_documents[{document_id,filename,linked_at}], documents_scope=currently_linked, documents_queried_at. GET events nhận as_of UTC và expected_state_version tùy chọn, response thêm as_of/state_version; cursor mới khóa cutoff/version/sid/type/start/id. Cursor cũ/sai422; version đổi409. Timeline thêm source_end_open để phân biệt nguồn mở được chiếu tới cutoff. CSV vẫn final-only, availability/null và escaping giữ nguyên; trường tài liệu không phải snapshot PDF tại ended_at. Chi tiết reports-handoff.md. Không thay interaction API hoặc consent; frontend tracker đang tắt, thiết kế chưa duyệt ở interaction-tracking-scope.md.


## 09/12/2026 — Vị trí đọc PDF (BE)

GET/PUT /sessions/{sid}/documents/{did}/position (đều dưới /api/v1).
PUT nhận {page_number: integer strict >=1, zoom: integer strict 25..400}; trang không vượt page_count.
GET/PUT trả session_id, document_id, page_number, zoom, updated_at UTC; chưa lưu là trang1/zoom100/updated_at=null và không tạo row.
Kiểm tra owner phiên, owner PDF và liên kết. GET cho terminal; PUT terminal409 SESSION_TERMINATED; thiếu/sai owner/link404; input422. PUT có CSRF.
Upsert theo (sid,did), giống nội dung giữ timestamp; không tăng state_version/chọn PDF/ghi thời gian.
FK composite vào session_documents cascade khi unlink/delete. Chi tiết và giới hạn FE native: [pdf-reading-position-handoff.md](pdf-reading-position-handoff.md).


## 10/12/2026 — Xử lý góp ý quản trị
GET/PATCH /admin/sessions/{sid}/survey/review và /admin/evaluations/{eid}/survey/review, dưới /api/v1.
Require_admin; PATCH có CSRF, bắt buộc source_token và ít nhất một trong internal_note/viewed/handled.
Ghi chú max2000, "" xóa; omitted giữ nguyên; null từ chối. viewed/handled độc lập.
Review tách payload participant, gắn revision+hash và giữ snapshot cũ; source đổi trả409 SURVEY_CHANGED khi PATCH token cũ.
GET /review/history cho từng target trả snapshot xử lý cũ; detail admin thêm feedback_reviews.
Migration20261210_01 nối20261209_01; không backfill trạng thái. Chi tiết [admin-feedback-review-handoff.md](admin-feedback-review-handoff.md).


## 10/12/2026 — CSV quản trị chọn nhóm
GET /admin/evaluations/export.csv hỗ trợ groups lặp: sessions/surveys/feedback. Không truyền giữ 18 cột CSV cũ; query rỗng/lạ/lặp422. Format mới một dòng mỗi buổi, cột JSON theo nhóm; góp ý participant và admin review tách cột, không xuất revision cũ. Giữ quyền và filters/caps; thiếu actual duration là null, không dùng kế hoạch. Không migration mới. Hợp đồng cột và ví dụ: [admin-selected-export-handoff.md](admin-selected-export-handoff.md).
