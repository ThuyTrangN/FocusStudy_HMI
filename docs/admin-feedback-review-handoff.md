# BE xử lý góp ý quản trị — 10/12/2026

Repo D:\Trang\HMI, nhánh trang-backend-completion (tên có dấu / xung đột nhánh Trang trên Windows).
Nền fc910fb. Giữ nguyên BE vị trí PDF và các thay đổi UI thử có sẵn; không sửa UI/Reports/AI trong nhiệm vụ này.
Đã đọc chỉ dẫn repo (không tìm thấy AGENTS.md áp dụng), evaluation-versioning, admin-evaluation-handoff, schemas và quyền admin.

## Phạm vi xử lý

Góp ý là một phần của payload session_surveys và evaluation_surveys; không có feedback_id riêng.
Chọn xử lý toàn bộ bản khảo sát, không từng câu riêng: khóa target_id + source_revision + source_hash trong hai bảng riêng cho session/final.
source_revision=0 nếu bản legacy chưa có history. Không tạo revision giả, không sửa payload/submitted_at/history gốc.
source_hash SHA256 JSON canonical toàn payload. source_token = "<revision>:<hash>" là token do server trả, client không tự tính.

Mỗi row review giữ source_payload snapshot để không mất nội dung đã xử lý khi participant sửa.
Bất kỳ thay đổi khảo sát nào tạo revision mới sẽ có trạng thái xử lý mới mặc định; kể cả chỉ thay điểm số hoặc đổi lại nội dung cũ.
PUT khảo sát giống hệt hiện tại vốn không tạo revision, nên giữ trạng thái xử lý.
Cách này thận trọng hơn chỉ so sánh text góp ý, tránh gán nhầm trạng thái giữa các bản.
History review là các phiên bản nguồn đã được xử lý, mỗi nguồn giữ trạng thái quản trị mới nhất; không phải audit log từng lần admin sửa ghi chú.

## API (prefix /api/v1)

Cho phiên:
- GET /admin/sessions/{sid}/survey/review
- PATCH /admin/sessions/{sid}/survey/review
- GET /admin/sessions/{sid}/survey/review/history?offset=0&limit=20

Cho cuối buổi:
- GET /admin/evaluations/{eid}/survey/review
- PATCH /admin/evaluations/{eid}/survey/review
- GET /admin/evaluations/{eid}/survey/review/history?offset=0&limit=20

GET trả:
```json
{
  "kind": "session",
  "target_id": "<UUID>",
  "source_revision": 1,
  "source_token": "1:<SHA256 64 ký tự>",
  "source_payload": {"questionnaire_version": "session-pilot-v2", "...": "..."},
  "internal_note": "",
  "viewed": false,
  "handled": false,
  "updated_by": null,
  "updated_at": null
}
```

Mặc định không ghi DB; false là chưa đánh dấu, không khẳng định admin chưa bao giờ đọc.
GET không tự đánh dấu viewed.
PATCH ví dụ (token lấy nguyên từ GET):
```json
{"source_token":"1:<SHA256 64 ký tự>","internal_note":"Cần bổ sung hướng dẫn","handled":true}
```
Response200 cùng schema GET. internal_note tối đa2000 ký tự; "" xóa nội dung ghi chú.
viewed/handled boolean strict, độc lập. Trường bỏ qua giữ nguyên; null bị từ chối.
Bắt buộc ít nhất một trường xử lý. Client không được gửi updated_by/updated_at/source_payload hay trường thừa.
updated_by từ identity admin, updated_at UTC server; không cho giả timestamp.
PATCH dùng BEGIN IMMEDIATE trước khi kiểm tra source_token và upsert. Token cũ409 SURVEY_CHANGED; không thay review cũ.
Các admin sửa cùng một nguồn theo thứ tự server xử lý (last-write-wins với từng trường PATCH); chưa có ETag/lock riêng cho ghi chú giữa admin.

History trả items cùng schema và next_offset/null; limit1..100, offset>=0, sắp theo revision/hash.
Phân trang offset có thể dịch chuyển nếu phát sinh dữ liệu giữa các lần đọc; FE nên refresh khi cần snapshot ổn định.

## Tích hợp detail

GET /admin/evaluations/{eid} thêm feedback_reviews: danh sách current review cho các khảo sát có status=available.
Khảo sát chưa nộp/invalid/unsupported vẫn giữ status cũ, không đưa vào danh sách này.
List/summary/CSV giữ nguyên để không đổi digest/phân trang, số query hoặc format export.
Endpoint trực tiếp vẫn đọc nguồn JSON có version; payload lỗi trả409 INVALID_SURVEY_SOURCE thay vì500.
Không thêm trường internal_note vào payload participant hoặc CSV hiện tại.

## Quyền và lỗi

Mọi route mới đặt trên router require_admin; PATCH cũng kiểm tra CSRF.
401 chưa đăng nhập;403 user thường/CSRF;404 target hoặc khảo sát chưa tồn tại.
422 input/null/type/length/trường thừa;409 nguồn khảo sát đã thay đổi hoặc hỏng.
Cache-Control private,no-store. Không cấp role, không giả owner, không mở quyền đọc PDF.
Admin bình thường vẫn không đọc owner survey route của người khác.

## Migration và cleanup

20261210_01_feedback_reviews.py, down_revision=20261209_01 (bước PDF).
Hai bảng session_feedback_reviews/evaluation_feedback_reviews, khóa kép ba trường target/revision/hash.
FK tới current survey ON DELETE CASCADE; updated_by FK users RESTRICT.
Snapshot, note, flags, updater/time lưu riêng. Không backfill trạng thái/người/thời điểm.
Xóa survey theo lifecycle hiện có sẽ dọn review; không giữ snapshot mồ côi sau khi xóa dữ liệu.
Downgrade bỏ metadata review mới, không thay payload/history gốc. Không downgrade DB thật.
Nếu Huy có migration khác khi ghép thì nối chain và chạy lại kiểm thử, không để nhiều head.

## Kiểm chứng

Test mới: backend/tests/evaluation/test_feedback_reviews.py.
Bao phủ quyền, CSRF, partial/null/length/strict boolean, trạng thái độc lập, legacy mặc định,
token cũ, participant sửa và đổi lại nội dung, snapshot/history, retry participant không đổi nội dung,
cleanup, source lỗi và migration upgrade/downgrade.
Test PDF chỉ đổi assertion head từ20261209_01 sang20261210_01, không thay nghiệp vụ cũ.
Kết quả thực chạy:
- Lượt rộng Auth/Sessions/Documents/Evaluation/Reports: 191 passed, 1 failed do fixture mới dùng payload bị NOT NULL constraint chặn, chưa đến API.
- Đã sửa fixture mới (không đổi code sản phẩm) và chạy lại toàn bộ file mới: 20 passed.
- Trong lượt rộng, 172 test cũ (bao gồm PDF) đều đạt. Không cộng các lượt test trùng thành số lần đạt.
- Migration mới được kiểm chứng upgrade/downgrade trên DB tạm; một head20261210_01.
- git diff --check không có lỗi whitespace; có cảnh báo LF/CRLF theo Windows.
- Warning: Starlette/AnyIO; fixture migration PDF có sqlite3 datetime adapter deprecation.
Chưa chạy toàn bộ AI suite vì không đổi module AI; chưa kiểm thử browser vì nhiệm vụ chỉ BE.

## Giới hạn triển khai

Chưa commit/push/merge/deploy. Không chạy migration trên DB/PDF/model thật.
Không khởi động server, không đổi cấu hình hoặc UI hiện có.
Không có danh sách góp ý toàn cục mới; FE có thể lấy current review từ detail và API trực tiếp.
Không tạo nghiên cứu/kết quả thật; chỉ dùng tài khoản/dữ liệu fixture.

Lệnh đã chạy từ repo với FOCUSSTUDY_DB/DOCS/MODELS trỏ đường dẫn thử:
```powershell
.venv/Scripts/python.exe -m pytest backend/tests/evaluation backend/tests/auth backend/tests/sessions backend/tests/documents backend/tests/reports -q -p no:cacheprovider
```
