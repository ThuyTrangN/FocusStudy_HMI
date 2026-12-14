# CSV quản trị chọn nhóm dữ liệu — 10/12/2026

Repo D:\Trang\HMI, nhánh trang-backend-completion (giữ tên thực tế do nhánh Trang xung đột tên có /).
Đọc code AdminFilters/admin_bundle/admin_service.export_csv, Sessions intervals, safe CSV, và bàn giao PDF/review trước khi sửa.
Chỉ sửa BE export, schema/query và test/docs. Không thêm migration; không sửa UI, Reports hoặc nguồn AI. Không đổi quyền.

## Endpoint và query

GET /api/v1/admin/evaluations/export.csv
Chỉ require_admin; chưa đăng nhập401, user thường403. Không public grant role hoặc quyền đọc file.
Giữ header Content-Type text/csv;charset=utf-8, BOM UTF-8, attachment filename focusstudy-evaluations.csv,
Cache-Control private,no-store, X-Content-Type-Options nosniff.

Không truyền groups: giữ nguyên exporter và 18 cột legacy, không đổi nội dung/default của client cũ.
Truyền lựa chọn bằng query LẶP:
- ?groups=sessions
- ?groups=surveys
- ?groups=feedback
- ?groups=sessions&groups=surveys&groups=feedback

Không dùng chuỗi phân cách dấu phẩy. Nhóm rỗng/lạ/lặp hoặc quá3 nhóm trả422.
Thứ tự cột luôn sessions → surveys → feedback, không phụ thuộc thứ tự query.
Các filter AdminFilters cũ giữ nguyên: participant_code (khớp chính xác), status, order,
protocol_version, questionnaire_scope+questionnaire_version, created_from/created_to, as_of.
Version filter chọn buổi như danh sách hiện có, không loại khảo sát khác version trong cùng buổi được chọn.
as_of là cutoff NGÀY TẠO BUỔI, không phải khôi phục dữ liệu lịch sử. Xuất đáp án hiện tại tại read snapshot.
Không thêm revision lịch sử vào CSV này.

## Format có groups: một dòng mỗi buổi

Cột luôn có:
evaluation_id, participant_code, created_at_utc, order, protocol_version, status,
created_cutoff_utc, exported_at_utc.

order là A_FIRST/B_FIRST; sessions giữ thứ tự created_at/id hiện có, từng item có condition A/B.
Không join nhân dòng. Số dòng = số buổi phù hợp bộ lọc; không phải số người duy nhất.
Không có kết quả: chỉ header và BOM.

Cột theo nhóm:
- sessions: sessions_json
- surveys: current_session_surveys_json, current_final_survey_json
- feedback: participant_feedback_json, admin_feedback_reviews_json

Danh sách JSON trong từng ô tránh tích Descartes giữa A/B, khảo sát và góp ý.
Phải parse CSV trước, rồi JSON; không tách CSV thủ công bằng dấu phẩy.

### sessions_json

Danh sách {session_id,condition,status,started_at,ended_at,planned_duration_ms,
active_ms,paused_ms,break_ms,duration_source}.
planned_duration_ms là kế hoạch, không dùng thay thời lượng thực tế.
active/paused/break tính bằng compute_durations Sessions từ intervals, chặn mỗi interval tới ended_at
hoặc exported_at cho phiên đang chạy.
Không có intervals: ready trả0 với not_started; trạng thái khác trả null với missing.
Có intervals: duration_source=intervals; không khẳng định dữ liệu intervals legacy đầy đủ.
Không xuất goal, file/PDF hoặc đáp án trong nhóm sessions.

### surveys

current_session_surveys_json: danh sách session_id,condition,status,questionnaire_version,
submitted_at,answers,sus_answers.
current_final_survey_json: status,questionnaire_version,submitted_at,answers,sus_answers.
Chỉ đáp án hiện tại; các trường góp ý chuyển sang nhóm feedback.
not_submitted/invalid/unsupported giữ trạng thái và null khi không có trường.
submitted_at giữ nghĩa lần nộp theo hợp đồng cũ, không được hiểu là thời điểm sửa cuối.

### feedback

participant_feedback_json: kind(session/final),target_id,status,questionnaire_version,
participant_feedback chỉ gồm các trường difficulty_steps, actual_experience, expected_experience,
prompt_exposure, prompt_timeliness, prompt_clarity, comments, improvement_priority nếu hiện có.
Không quy đổi không trả lời thành điểm thấp.

admin_feedback_reviews_json: kind,target_id,admin_review.
admin_review là current review khớp revision/hash của payload hiện tại, gồm source_revision,
internal_note,viewed,handled,updated_by,updated_at; không gồm source_payload hay source_token.
Chưa từng xử lý: note rỗng, flags false, updater/time null. Chưa nộp/nguồn không available: null.
Snapshot xử lý bản cũ không xuất như trạng thái hiện tại. Muốn lịch sử dùng API review/history riêng.

## Phạm vi, an toàn và giới hạn

Dùng scope/admin_bundle hiện có: chỉ evaluation scope, lọc phiên cùng owner buổi; không xuất phiên thường ngoài buổi
hoặc phiên liên kết sai owner. Admin được xem thử nghiệm mọi owner như hợp đồng sẵn có, không giả owner.
Không đọc nội dung file/PDF, camera, mật khẩu, auth token hay storage path.
Dùng safe() trên mọi ô và csv.writer cho escape quote/comma/newline. JSON không flatten thành công thức Excel.
Nếu người dùng tự parse JSON sang bảng mới, họ cần giữ xử lý formula injection khi ghi bảng mới.

Giữ cap hiện có: tối đa1000 buổi,5000 phiên ở phạm vi truy vấn; vượt trả422 ADMIN_SCOPE_TOO_LARGE, không xuất thiếu.
Nhóm sessions thêm cap100000 intervals, vượt cùng lỗi; không cắt ngầm.
Dữ liệu đọc cùng SQLite transaction snapshot từ scope. exported_at là cutoff tính interval mở.
Dùng truy vấn review theo target trong phạm vi bounded; chưa benchmark export tối đa, có thể tối ưu bulk review sau.

Không migration mới, head vẫn20261210_01 của nhiệm vụ review. Không migrate DB thật.
Không commit/push/merge/deploy. UI thử PDF trước đó giữ nguyên.

## Test

File mới backend/tests/evaluation/test_selected_export.py: từng nhóm/7 tổ hợp, mặc định legacy,
query rỗng/sai/lặp, filter/version, không có kết quả, cap buổi/phiên/interval, quyền,
không xuất session khác owner, null thời lượng, current review sau sửa, tiếng Việt/quote/newline và CSV injection.
Kết quả thực chạy:
- Evaluation/Auth hồi quy: 101 passed trước bước cuối tách cột participant/admin.
- Sau tách cột, chạy lại toàn test_selected_export.py + test_admin.py: 47 passed (17 test mới và 30 test admin hiện có).
- Không cộng lượt test trùng nhau thành tổng test riêng.
- Migration head vẫn20261210_01; không tạo migration export.
- git diff --check đạt; Git cảnh báo LF/CRLF theo Windows.
- Một warning Starlette/AnyIO hiện có. Không chạy browser vì không đổi UI.
- Chưa benchmark dữ liệu tối đa hoặc stress concurrent exports.

Ví dụ:
GET /api/v1/admin/evaluations/export.csv?groups=sessions&groups=feedback&order=A_FIRST
GET /api/v1/admin/evaluations/export.csv?groups=surveys&questionnaire_scope=final&questionnaire_version=sus-vi-pilot-v2
