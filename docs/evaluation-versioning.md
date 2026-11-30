# Khảo sát, consent và lịch sử sửa — 24/11/2026

## Trạng thái nội dung
Đây là **đề xuất kỹ thuật/nội dung để thử demo**, chưa có xác nhận nhóm duyệt bộ câu hỏi hoặc thông báo để thu dữ liệu nghiên cứu chính thức. Docs trước chỉ nêu tên trường; chưa chốt mã version, enum, giới hạn và vị trí câu hỏi. Các quyết định dưới đây được triển khai theo phạm vi người dùng cho phép, cần Trang/Huy/nhóm review trước thử với người tham gia thật. Không thu dữ liệu nghiên cứu trong lần kiểm thử này.

Nguồn lời văn duy nhất: `backend/app/modules/evaluation/questionnaires.json`, được trả qua `GET /api/v1/evaluation-questionnaires` sau đăng nhập. Frontend dùng trực tiếp catalogue; backend có test đồng nhất enum/version và số/thứ tự câu. Giữ nguyên bốn nhãn câu hỏi sau phiên và mười nhãn SUS/thứ tự từ UI v1. Khi thay ý nghĩa/lời văn đã phát hành, thêm version mới và giữ nội dung version cũ; không sửa nội dung dưới cùng version đã ghi nhận consent/câu trả lời.

## Hợp đồng câu hỏi
| Version | Nội dung |
|---|---|
| session-pilot-v1 | Giữ nguyên `answers` gồm annoyance, helpfulness, control, self_reported_focus; bốn khóa bắt buộc; số nguyên strict 1–5; helpfulness cho phép null (chưa đủ trải nghiệm) |
| sus-vi-pilot-v1 | Giữ nguyên sus_answers 10 số nguyên strict 1–5 đúng thứ tự; comments tùy chọn/null tối đa 2.000 ký tự |
| session-pilot-v2 | Giữ nguyên answers v1, thêm các trường góp ý sau phiên bên dưới |
| sus-vi-pilot-v2 | Giữ nguyên mười SUS và comments; thêm improvement_priority ở cuối buổi, không lặp lại câu sau phiên |

Schema là discriminated union theo questionnaire_version; từ chối version lạ/extra fields. Không đổi tên v1, chuyển payload cũ hoặc điền câu trả lời mới. Không thêm/đổi thuật toán điểm SUS tổng hợp.

| Trường mới | Ràng buộc server |
|---|---|
| difficulty_steps (sau phiên) | null/thiếu = không trả lời; nếu có: 1–3 lựa chọn không lặp trong login, open_session, choose_pdf, read_pdf, session_controls, survey, other |
| actual_experience, expected_experience (sau phiên) | null/thiếu = không trả lời; nếu có: 1–2.000 ký tự, từ chối chuỗi chỉ chứa khoảng trắng |
| prompt_exposure (sau phiên) | null/thiếu = không trả lời; seen = đã thấy; not_seen = chưa thấy; unsure = không rõ; không quy đổi thành điểm thấp |
| prompt_timeliness, prompt_clarity (sau phiên) | Khi exposure=seen: bắt buộc cả hai số nguyên 1–5; trường hợp khác: chỉ nhận null/thiếu; **reject 422** điểm mâu thuẫn, không âm thầm normalize |
| improvement_priority (cuối buổi) | null/thiếu = không trả lời; nếu có: 1–3 lựa chọn không lặp trong pdf, navigation, session_controls, prompts, surveys, performance, other |

Danh sách rỗng bị từ chối; UI bỏ chọn hết gửi null. Thứ tự lựa chọn hiện được giữ trong payload; đổi thứ tự danh sách được coi là nội dung khác. V2 có thể bỏ qua toàn bộ góp ý tùy chọn; không khẳng định dữ liệu trống là không có khó khăn. Lời Việt cho mỗi enum nằm trong catalogue. Những lựa chọn/phân bổ/giới hạn này cần nhóm duyệt.

## Consent
Version được server hỗ trợ: `participation-demo-v1`. Nội dung đầy đủ, giữ theo version tại `questionnaires.json` → consent. Nội dung nêu mục đích cải thiện demo, mã/thứ tự A/B, dữ liệu phiên/khảo sát/lịch sử sửa và admin được xem; nếu bộ đếm tương tác được bật riêng thì chỉ số lượt click/scroll/key trong web, không nội dung phím. UI hiện không tự thu số đếm. Consent không cho phép camera, micro hay tracking ngoài web. Đây là thông báo demo chưa duyệt để nghiên cứu chính thức.

POST /evaluations vẫn bắt buộc consent đúng boolean true. Client mới gửi thêm consent_version; server chỉ nhận version được hỗ trợ và tự ghi consented_at UTC. Client gửi timestamp hay văn bản/version tùy ý bị từ chối 422. Không thay protocol_version=pilot-v1. Retry tạo buổi vẫn dùng X-Idempotency-Key cũ: cùng owner/key/body trả buổi cũ và giữ nguyên timestamp; khác body trả 409.
Client cũ thiếu consent_version vẫn được nhận; cột version/time đều null. Dữ liệu legacy không backfill. UI hiển thị đúng: “Đã ghi đồng ý theo dữ liệu cũ; chưa ghi nhận phiên bản thông báo/thời điểm xác nhận.” Không coi người cũ chưa từng đồng ý, không gán thời điểm migration. Không có endpoint xác nhận lại hoặc chỉnh consent trong bước này. PUT khảo sát không nhận/ghi consent_version hoặc consented_at.

## Lưu hiện tại, retry và lịch sử
GET/PUT khảo sát giữ đường dẫn/body v1; GET trả bản hiện tại theo version đã lưu. Response thêm ETag (SHA256 của payload chuẩn hóa). Client mới gửi **một ETag chính xác** qua If-Match; bản chưa từng lưu dùng `"none"`. Không hỗ trợ wildcard/danh sách ETag. Nếu nội dung khác và ETag không khớp, trả 409; không ghi DB. Cùng nội dung là no-op kể cả ETag cũ sau lần lưu đã thành công nhưng mất phản hồi. Không có idempotency key riêng cho khảo sát và không tự retry; UI cho người dùng bấm lưu lại, dùng form và ETag đã mở.

Client cũ không gửi If-Match vẫn tương thích: BEGIN IMMEDIATE serialize kiểm tra + ghi trên SQLite; lần ghi sau thay bản hiện tại nhưng tất cả thay đổi có revision. Điều này không ngăn người dùng client cũ ghi đè bản mới, kể cả dùng v1 thay v2; nội dung bị thay vẫn được giữ trong lịch sử. UI mới luôn gửi If-Match và không có nút hạ v2 về v1.

Hai bảng riêng session_survey_revisions và evaluation_survey_revisions có PK (survey_target_id,revision), revision >=1, FK đến bảng khảo sát hiện tại tương ứng ON DELETE CASCADE, editor_id FK users RESTRICT. Không có target mơ hồ giữa session/evaluation. Mỗi bản ghi có payload, questionnaire_version khớp JSON, provenance, captured_at, edited_at/editor_id khi biết; original_submitted_at chỉ dùng lưu mốc nộp gốc của snapshot legacy.
- **observed**: bản lưu mới/sửa được ứng dụng quan sát; editor từ identity, edited_at/captured_at UTC server. Revision chỉ INSERT, không endpoint chỉnh/xóa revision trực tiếp.
- **legacy_snapshot**: trước lần đầu ghi đè bản cũ chưa có history, lưu nguyên payload cũ; editor_id và edited_at null, captured_at là lúc chụp, original_submitted_at lấy nguyên mốc nộp lần đầu đã lưu. Đây không phải lịch sử sửa đã mất, captured_at không phải thời điểm sửa/nộp gốc.
- PUT cùng nội dung trên legacy không tạo snapshot/revision. Trước sửa đầu tiên, history có thể rỗng. Migration không dựng lịch sử.
- Current upsert, snapshot và revision mới ở cùng transaction. Lỗi một bước rollback toàn bộ. submitted_at của bản hiện tại vẫn là lần nộp đầu như trước; edited_at nằm ở revision. Số revision tính server dưới write lock và PK unique, không do frontend cấp.

## Đọc lịch sử cho admin
- GET `/api/v1/admin/sessions/{sid}/survey/history`
- GET `/api/v1/admin/evaluations/{eid}/survey/history`

Cả hai dùng require_admin: 401 chưa đăng nhập, 403 user thường, 404 target không có. Service đọc target trực tiếp, không giả owner tham gia. Query cursor là revision cuối đã đọc (int >=0, mặc định 0), limit 1–100 (mặc định 20); thứ tự revision tăng, next_cursor null khi hết. Response có kind, target_id, items, next_cursor; item chứa payload/version/provenance/editor ID/mốc thời gian nêu trên. Không đưa email, password, cookie, token hoặc auth session vào response. GET/PUT survey và GET history có private/no-store. Không thêm quyền đọc PDF cho admin, không dashboard/export UI trong đợt này.

Lịch sử không phải kho lưu bất chấp yêu cầu xóa: xóa session cascade khảo sát phiên và history; xóa phiên completed làm mất cặp sẽ xóa SUS hiện tại cùng history SUS như quy tắc Sessions cũ. Xóa study-data của owner cascade cả hai loại history qua bảng cha, giữ tài khoản/PDF và dữ liệu owner khác.

## Migration và vận hành
Head mới `evaluation_003`, parent `0003_session_docs_admin`. Chỉ thêm hai cột consent nullable và hai bảng revision; giữ mọi migration cũ. Các bảng hiện tại có generated columns từ JSON nhưng không có CHECK khóa questionnaire_version=v1, nên không rebuild/copy generated columns hoặc sửa constraint cũ. Không default thời gian/version cho legacy.

Đã thử upgrade từ head cũ trên **bản sao fixture** có tài khoản/PDF metadata, hai phiên, liên kết PDF, v1 sau phiên và SUS; so sánh mọi hàng cũ, payload/consent nguyên vẹn. Nguồn fixture không đổi bytes. Đồng thời thử toàn graph từ DB trống; integrity_check=ok, foreign_key_check không lỗi. Không dùng stamp, không migrate hay sao chép dữ liệu thật. Nếu DB mang 0003 từ graph cũ nhưng thiếu Evaluation, phải đối soát schema riêng; migration mới không che thiếu bảng bằng stamp/backfill giả.

Backend mới cần schema mới trước khi chạy với một DB thực. Task này không nâng DB thật hoặc restart dịch vụ thật. Sau khi được phép nâng thật, cần sao lưu nhất quán và quy trình bảo trì riêng. Downgrade từ chối khi đã có revision hoặc versioned consent; Git revert không khôi phục dữ liệu/schema. Không downgrade để ép đọc v2 bằng code chỉ biết v1.

## Kiểm chứng
107 backend tests pass (24 ca mới trong evaluation/test_versioned_surveys.py), gồm v1 thực, v2 enum/null/giới hạn/conditional, consent/idempotency/timestamp, owner/role, session completed và pair_complete, revision/no-op/ETag/concurrent conflict, rollback current/revision, snapshot legacy, admin history/pagination, cascade và migration. 1 warning deprecation AnyIO/Starlette TestClient. Chưa benchmark tải cao, chưa thử DB engine ngoài SQLite hay crash mất điện.
