# Cập nhật nghiệm thu — 24/11/2026

V1/v2, consent/history, admin/SUS/CSV đã kiểm thử. Tracker vẫn tắt; nội dung demo không đồng nghĩa đã được duyệt thu chính thức.

Nguồn trạng thái hiện tại: [Nghiệm thu tích hợp cuối](final-acceptance.md), gồm kết quả thực chạy, DB thật giữ nguyên, commit và giới hạn. Các mục bên dưới là **nhật ký bàn giao theo mốc lịch sử**; nhận định chưa có admin, read_bytes hoặc chưa commit chỉ áp dụng tại mốc tương ứng, không thay thế bảng nghiệm thu mới.

---

# Bàn giao Evaluation cho pilot

Trang triển khai backend, migration, kiểm thử và tab **Buổi đánh giá** trên nhánh Trang. Các quy tắc và lời văn dưới đây là đề xuất cho pilot. Nhóm cần duyệt trước khi thu dữ liệu chính thức.

## Chạy demo

Tại D:\Trang\HMI, dùng hai cửa sổ PowerShell. Trên database dùng chung, người quản lý cần lưu bản sao trước khi nâng schema. Để demo riêng, đặt FOCUSSTUDY_DB và FOCUSSTUDY_DOCS thành đường dẫn demo trước khi chạy cả migration và backend trong cùng cửa sổ.

~~~powershell
.\.venv\Scripts\python -m alembic -c backend/alembic.ini upgrade head
.\.venv\Scripts\python -m uvicorn backend.app.main:app --port 8000
~~~

~~~powershell
cd D:\Trang\HMI\frontend
npm.cmd run dev
~~~

Mở http://localhost:8082, đăng nhập và chọn **Buổi đánh giá**. Tạo mã người tham gia, chọn thứ tự, nhập hai mã tài liệu theo thứ tự thực hiện và xác nhận đồng ý. Tạo phiên đọc 25 phút theo lượt gợi ý, có thể chọn thêm PDF trong tài khoản. Bấm **Bắt đầu học**, **Hoàn tất phiên**, điền và lưu khảo sát. Lặp lại cho lượt còn lại. Mở khảo sát cuối buổi, lưu và xem lại. Mã tài liệu do điều phối viên gán, UI chưa xác minh ánh xạ mã nghiên cứu sang tên PDF. Trang **Báo cáo phiên học** có thể chọn từng phiên do Evaluation tạo.

## Căn cứ và phạm vi

Đối chiếu README, architecture, contracts, database-design, module-ownership, documents-handoff, reports-handoff và implementation-status với mã nguồn. Bảng trạng thái khung mô tả giai đoạn ban đầu. Auth và Sessions hiện đã có luồng thật. Quyền sở hữu, lệnh chuyển trạng thái, CSRF và thời gian chạy theo backend hiện hành. Evaluation bổ sung persistence và validation cho hợp đồng route cũ. Chưa xác nhận pipeline Support tạo khác biệt thực nghiệm giữa A và B.

## Hợp đồng pilot

- Chỉ nhận phase pilot và protocol_version pilot-v1. Lưu mã người tham gia 1–32 ký tự, thứ tự A_FIRST/B_FIRST, hai mã tài liệu phân biệt và đồng ý rõ ràng. Chủ sở hữu do Auth xác định.
- Lượt sau chỉ mở sau khi lượt trước completed và có khảo sát. Phiên cancelled vẫn hiển thị trong lịch sử và cho phép thử lại. Hai phiên hoàn tất với hai khảo sát mới mở SUS. Xóa phiên đã hoàn tất làm mất điều kiện hoàn tất và xóa SUS gắn với cặp đó. Nếu xóa lượt đầu sau khi đã thử lượt sau, tạo buổi mới để giữ đúng thứ tự.
- session-pilot-v1 gồm annoyance, helpfulness, control, self_reported_focus. Bốn khóa bắt buộc, điểm nguyên 1–5. Riêng helpfulness có thể null khi chưa đủ trải nghiệm. Khác với đánh giá từng lời nhắc trong Reports.
- sus-vi-pilot-v1 gồm 10 câu về toàn web, mỗi câu một số nguyên 1–5, nhận xét tối đa 2.000 ký tự. Backend giữ đáp án gốc. Phiên bản này chưa xuất điểm SUS tổng hợp. Cả nhóm cần review bản dịch, câu hỏi, điều kiện tham gia, phân bổ tài liệu và thời lượng 25 phút của UI trước khi chốt protocol final.
- PUT khảo sát thay toàn bộ bản trả lời hiện tại; gửi lại cùng nội dung vẫn chỉ có một bản. submitted_at là thời điểm nộp lần đầu. Pilot chưa có lịch sử chỉnh sửa đáp án.
- Interactions chỉ nhận click/scroll/key, thời điểm UTC trong khoảng từ started_at đến ended_at hoặc hiện tại, 1–100 item/lô, count nguyên 0–10.000. Client sản xuất dữ liệu chỉ gửi số đếm trong web ở phiên đã đồng ý. UI hiện chưa cài bộ đếm tự động. POST lặp cùng session, batch_id và danh sách đã chuẩn hóa trả accepted; đổi nội dung trả 409.
- Annotations dùng event_id làm mã yêu cầu riêng theo phiên. Chỉ scope technical-test; offset mili giây từ started_at, đầu và cuối nằm trong phiên. Server yêu cầu đồng thời ID owner trong FOCUSSTUDY_TECHNICAL_ANNOTATORS và ID phiên trong FOCUSSTUDY_TECHNICAL_SESSIONS (danh sách cách nhau bằng dấu phẩy). Mặc định danh sách rỗng. Nhãn head_down, head_turned, gaze_away, no_face, neutral, unlabelable là mô tả quan sát pilot. Linh/Kha cần xác nhận định nghĩa, thời điểm và trường hợp không thể gán nhãn. Cùng event_id và cùng payload trả lại nhãn; đổi nội dung trả 409.

## API và lưu trữ

POST /evaluations nhận header tùy chọn `X-Idempotency-Key` là UUID. Frontend giữ cùng mã khi thử lại một thao tác tạo buổi. Cùng owner, mã và payload trả buổi đã tạo; cùng mã nhưng payload khác trả 409. Database bảo đảm duy nhất `(owner_id, request_id)` qua revision `evaluation_002`. Frontend giữ ID và buổi vừa tạo nếu bước tải danh sách sau POST lỗi, rồi cho tải lại danh sách riêng. GET khảo sát đã lưu làm mới form, gồm giá trị helpfulness null và nhận xét. Khi mở web, GET /auth/me khôi phục đăng nhập từ cookie; lỗi mạng cho phép thử lại.

Tất cả đường dẫn bên dưới có tiền tố /api/v1, dùng cookie đăng nhập. Gửi X-CSRF-Token cho request ghi. Tài nguyên của owner khác và ID không tồn tại trả 404.

| Luồng | API |
|---|---|
| Tạo, chọn, đọc tiến độ | POST /evaluations, GET /evaluations, GET /evaluations/{eid} |
| Tạo, điều khiển phiên | POST /sessions với evaluation_id, condition và các trường Sessions, sau đó dùng start/finish/cancel với state_version và event_id |
| Khảo sát phiên | GET và PUT /sessions/{sid}/survey |
| SUS | GET và PUT /evaluations/{eid}/survey |
| Số đếm, nhãn thử kỹ thuật | POST /sessions/{sid}/interactions và POST /sessions/{sid}/annotations |

Các endpoint GET danh sách và đọc lại khảo sát là phần mở rộng. GET khảo sát chưa từng nộp trả 404. GET evaluation trả session_ids, sessions có condition/status/surveyed/state_version, next_condition, pair_complete và final_submitted. UI có thể phân biệt thiếu phiên và thiếu khảo sát qua sessions. Reports dùng cùng session ID; không trộn thang SUS hoặc tự đánh giá tập trung vào chỉ số báo cáo. Khi mở báo cáo của phiên A/B, sự kiện AI kéo dài qua cuối phiên chỉ hiển thị đến mốc kết thúc phiên trên timeline và CSV; từng phiên được xử lý độc lập.

Revision evaluation_001 theo sau documents_001, tạo evaluations, session_surveys, evaluation_surveys, interaction_batches, interaction_items, annotations. Hai bảng khảo sát dùng FK làm PK để bảo đảm mỗi đối tượng có một bản trả lời hiện tại. SQLite lưu payload đã kiểm tra và chiếu các cột nghiên cứu bằng generated columns. FK study_sessions.evaluation_id dùng SET NULL; bảng con của phiên/buổi dùng CASCADE. Xóa study-data giữ tài khoản và tài liệu PDF. Migration kiểm tra liên kết evaluation_id cũ trước khi thay schema. Nếu DB cũ có ID từ giai đoạn stub, phải đối chiếu owner và nguồn liên kết trước khi nâng cấp. Không tự xóa các ID đó.

## Kiểm chứng và phối hợp

- Backend chạy toàn bộ pytest trên DB test. 44 test đạt, gồm regression Reports và kịch bản Evaluation dùng Auth thật. Kịch bản kiểm tra migration sau documents_001 đang có dữ liệu, FK, sai owner, thứ tự B trước A, hủy/thử lại, giới hạn đầu vào, idempotency, quyền annotation, mở lại SQLite, cascade, giữ PDF và dữ liệu người khác. Bộ Documents kiểm tra upgrade/downgrade DB trống.
- Vite build đạt. Ba test formatter Reports đạt. Edge headless với DB, tài khoản và profile tạm đã kiểm tra thứ tự A trước B, validation bắt buộc, lưu hai khảo sát phiên, lưu và đọc lại SUS. Đây là thử phần mềm. Chưa thu dữ liệu người tham gia, kiểm chứng khả dụng hoặc chạy tải đồng thời.
- Huy review backend/app/modules/sessions/models.py, backend/app/modules/sessions/service.py, backend/migrations/env.py và backend/migrations/versions/evaluation_001_evaluation.py. Linh/Kha xác nhận taxonomy và hành vi Support trước khi diễn giải A/B. Frontend hoàn chỉnh có thể tái sử dụng hợp đồng trên và thêm producer tương tác sau khi chốt phạm vi đồng ý.

## Kịch bản Trang trình bày với cô

Dùng tài khoản demo và hai PDF dễ phân biệt. Khởi động web theo mục Chạy demo ở đầu tài liệu.

| Bước | Trang thao tác trên web | Điều cần chỉ cho người xem |
|---|---|---|
| 1 | Đăng nhập, mở **Tài liệu PDF**, tải lên hai bài đọc và mở thử từng tệp. | Người dùng chọn được tài liệu đã lưu trong tài khoản. |
| 2 | Mở **Buổi đánh giá**, tạo buổi với mã DEMO01, chọn A rồi B và nhập hai mã bài đọc theo thứ tự. | Ghi nhận sự đồng ý và xác định trước tài liệu của mỗi lượt. |
| 3 | Chọn PDF thứ nhất, tạo phiên A, bấm **Bắt đầu học**. Mở **Báo cáo phiên học**, chọn phiên theo tên mục tiêu và bấm **Cập nhật báo cáo**. | Báo cáo tạm hiển thị thời gian đã ghi nhận. Nút tải CSV sẽ mở khi phiên kết thúc. |
| 4 | Quay lại **Buổi đánh giá**, chọn lại DEMO01, hoàn tất A và lưu khảo sát sau phiên. Tạo B với PDF thứ hai rồi thực hiện tương tự. | Người xem thấy thời điểm lượt B được mở. Nếu chưa trải nghiệm lời nhắc, chọn phương án tương ứng ở câu hỏi về mức hữu ích. |
| 5 | Điền khảo sát cuối buổi rồi mở **Xem / sửa khảo sát cuối buổi**. | Khảo sát từng phiên ghi trải nghiệm của lượt đó. Mười câu SUS ghi trải nghiệm dùng toàn bộ web. |
| 6 | Mở lại báo cáo của phiên A và tải CSV. Đối chiếu thời gian học trong báo cáo với trường active_ms của bản xuất, lưu ý đơn vị mili giây. | Trang có thể trình bày cùng một phiên bằng lời Việt trên web và số liệu trong CSV. Thời lượng 25 phút khi tạo phiên là kế hoạch, thời gian báo cáo lấy từ phiên thực tế. |

Khi cô hỏi về dữ liệu AI, Trang có thể nói “Phần thời gian lấy từ Sessions. Báo cáo hiện cho biết nguồn quan sát nào chưa tích hợp. Nhóm cần nối dữ liệu AI và lời nhắc thực tế trước khi đánh giá tác động của điều kiện B.”

Sau demo, ghi lại thứ tự và thời lượng nhóm duyệt, hai PDF tương ứng với mã nào, các câu khảo sát cần sửa và người xác nhận dữ liệu Support ở điều kiện B. Dùng các quyết định này để chuẩn bị buổi thử với người tham gia.

## Luồng học chung 24/11/2026
Tạo phiên A/B trả snapshot và chuyển sang StudyPanel bằng đúng ID; mở lại không tạo phiên. Điều khiển vòng đời chuyển về trang học. Khi hoàn tất, nút khảo sát mở đúng session_id/evaluation_id; tiến độ và SUS dựa vào backend. Không thay câu hỏi/schema/consent trong đợt này. Xem study-flow-handoff.md và implementation-status.md cho kết quả mới.


## Backend khảo sát/version/consent/history — 24/11/2026
Phần này thay mô tả “chưa có lịch sử” ở trên. Đã thêm v2 đề xuất, giữ nguyên v1, consent participation-demo-v1 (UTC server, legacy null), ETag/no-op, revision atomic và hai endpoint admin history. Model/schema/service/repository/router đi cùng migration evaluation_003 (parent 0003_session_docs_admin); không chạy migration trên DB thật.
Hợp đồng đầy đủ, enum, nội dung cần nhóm duyệt, provenance và quy tắc xóa: [evaluation-versioning.md](evaluation-versioning.md). Catalogue JSON là nguồn nhãn chung cho API và UI; không thu nghiên cứu thật. Regression 107 backend pass, fixture migration mới/cũ integrity/FK tốt. Dashboard admin và xác nhận lại consent cũ chưa triển khai.


## UI participant và bàn giao cuối cùng — 24/11/2026
- EvaluationPanel tải catalogue từ server; tạo buổi có thông báo consent đầy đủ và checkbox không tick sẵn. Gửi version rõ ràng; đọc lại version/thời điểm server hoặc nguyên câu trạng thái legacy.
- Questionnaire.jsx hiển thị version đã lưu. V1 không tự trở thành v2; nút chuyển v2 là thao tác rõ ràng, giữ bốn đáp án/SUS cũ nhưng không tự điền góp ý. Form mới dùng v2 có nhãn đề xuất chưa duyệt.
- Exposure có bốn trạng thái gồm không trả lời; chuyển exposure bỏ điểm phụ cũ. Browser kiểm tra backend reject khi chọn quá 3 bước, giữ form chưa lưu để sửa.
- Mở lại bản đã lưu bỏ bản nháp và GET payload/ETag từ DB. Lưu với If-Match, 409 yêu cầu mở lại trước khi sửa, không âm thầm đổi ETag rồi ghi đè. Network/lost-response cho phép bấm lưu lại; không tự retry. Catalogue lỗi có nút tải lại ngoài fieldset bị khóa. Cleanup scope và generation bỏ response của buổi đã rời.
- Luồng A/B, cancel/retry, hai khảo sát rồi SUS và phiên thường giữ quy tắc backend. Chưa có UI admin history/dashboard hay thao tác xác nhận lại consent cũ.
- Kết quả cuối: 107 backend pass, 7 frontend unit pass, 11 Edge browser pass; build Vite pass. Browser có v1/v2, consent legacy/mới, conditional fields/null, chưa lưu/mở lại, conflict, lost-response retry, catalogue lỗi/422, đổi buổi nhanh, toàn A/B→SUS, focus Enter và ảnh 375/1440 đã xem không tràn ngang. Không coi build là bằng chứng UI.
- Dữ liệu test riêng; không thay DB/PDF thật, không migrate thật, không restart dịch vụ thật, không push/deploy. Code cần schema evaluation_003 trước khi dùng với DB thực; bước nâng DB thật chưa được thực hiện.

Commit backend `556b01d` giữ model/service/migration/tests cùng nhau; commit UI tiếp theo giữ component/test/browser/docs. Khi hoàn tác, revert UI trước rồi backend. Git revert chỉ đổi code, không hạ schema hoặc chuyển câu trả lời v2 thành v1. Nếu môi trường đã có v2/history, không chạy lại code cũ chỉ biết v1 trên DB đó; cần kế hoạch bảo toàn/đọc dữ liệu riêng. Downgrade có dữ liệu consent/history bị chặn. Không dùng reset/amend/rebase.


## 24/11/2026 — Nền admin/SUS
Admin router/service/query riêng, dùng chung progress thuần với owner; history giữ URL và quyền. SUS tính từ current answers theo version, không đổi payload. Xem [bàn giao admin](admin-evaluation-handoff.md) cho endpoint/filter/quyền/CSV/kiểm thử và fixture role. Head vẫn evaluation_003, không migrate dữ liệu thật.


### UI admin đã hoàn thiện trong phạm vi đọc
Có danh sách/chi tiết, filter, thống kê SUS, CSV, consent và history. Dữ liệu nhạy cảm được xóa khỏi UI khi nhận401/403; poll15s/focus không thay history đang đọc. 138 backend, 7 unit frontend, 13 browser toàn suite và build pass; xem admin-evaluation-handoff.md cho giới hạn/fixture/revert. Các ghi chú “chưa có UI admin” ở mốc cũ phía trên được thay thế bởi mốc này. Không có sửa/xóa khảo sát hoặc admin PDF.


## 24/11/2026 — Điểm nối interaction còn tắt

Đã đối chiếu POST /sessions/{sid}/interactions: Auth/owner/Evaluation, CSRF, Batch UUID/items/type/at/count và reserve_event idempotency hiện có. Backend không đổi; regression toàn bộ gồm test lô trùng/cùngID-khácbody/giới hạn/thời điểm. Chưa có eligibility tracking theo consent_version/thu hồi consent/giao active intervals. Không dùng consent=true hoặc participation-demo-v1 để tự bật đo mới. UI StudyPanel hiển thị chưa bật, hook không tạo listener/POST. Nhóm cần chốt định nghĩa đo và consent trước bước triển khai collector/transport. Không sửa nội dung v1 đã ghi nhận hoặc protocol; không tự dựng re-consent. Xem [interaction-tracking-scope.md](interaction-tracking-scope.md) để phân biệt hiện trạng với batching/retry đề xuất. Reports giữ self-report, rating prompt và SUS tách biệt.
