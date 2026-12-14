# Bàn giao BE — vị trí đọc PDF theo phiên–PDF

Ngày: 09/12/2026. Repo: D:\Trang\HMI.
Nhánh: trang-backend-completion, nền origin/main e1561f76af942d5d981cbb07ab472c4b1ff9ee04.
Tên trang/backend-completion không tạo được trên Windows vì đã có nhánh Trang; không đổi/xóa nhánh cũ.

## Phạm vi và API

Chỉ bổ sung BE; không đổi UI, Reports, Vision, Calibration, Gaze hoặc Support.
Không tìm thấy AGENTS.md trong repo hoặc tại D:\ và D:\Trang khi kiểm tra.
Đã đối chiếu contracts, database-design, documents-handoff, sessions-multi-pdf-and-admin-handoff và code hiện tại.

- GET /api/v1/sessions/{sid}/documents/{did}/position
- PUT /api/v1/sessions/{sid}/documents/{did}/position

PUT nhận đầy đủ hai trường, không nhận owner_id, timestamp hoặc trường thừa:

```json
{"page_number": 2, "zoom": 125}
```

Response 200 (GET và PUT):

```json
{
  "session_id": "<UUID phiên>",
  "document_id": "<UUID PDF>",
  "page_number": 2,
  "zoom": 125,
  "updated_at": "2026-12-09T09:00:00Z"
}
```

page_number và zoom là số nguyên strict, không chấp nhận boolean, chuỗi hoặc số thực.
Trang trong [1, document.page_count]; zoom là phần trăm nguyên 25–400, 100 nghĩa 100%.
Viewer hiện dùng iframe PDF native, không có hợp đồng numeric zoom riêng. Đây là hợp đồng BE để FE nối sau, không khẳng định đã đọc được toolbar native.

GET chưa có dữ liệu: page_number=1, zoom=100, updated_at=null. Không ghi DB khi đọc mặc định.
Timestamp lưu do server cấp UTC. PUT cùng nội dung giữ nguyên updated_at; cập nhật khác thay timestamp.
Thành công trả Cache-Control: private, no-store.

## Quyền, vòng đời và lỗi

- Require_identity và CSRF cho PUT như endpoint hiện tại.
- Kiểm tra owner của phiên, owner của PDF và liên kết session_documents cho cả GET/PUT. Admin không có bypass owner tại API này.
- GET được đọc trong mọi trạng thái khi còn liên kết.
- PUT cho ready/running/paused/break; completed/cancelled trả 409 SESSION_TERMINATED.
- 401 chưa đăng nhập; 403 CSRF; 404 không tồn tại/không sở hữu/chưa liên kết.
  Error envelope dùng middleware hiện hành. Helper Documents hiện trả HTTP_ERROR cho PDF 404; session/link dùng NOT_FOUND.
- 422 VALIDATION_ERROR cho dữ liệu schema hoặc trang vượt page_count; không sửa dữ liệu đã lưu khi lỗi.
- PUT không đổi tài liệu đang chọn, không ghi thêm thời gian và không tăng session.state_version.
- Lấy BEGIN IMMEDIATE trước khi kiểm tra quyền/liên kết/trạng thái rồi upsert trong cùng transaction SQLite.
- Nhiều client dùng quy tắc lần ghi được xử lý sau cùng thắng; không có If-Match hoặc lịch sử vị trí. Identical retries không tạo bản ghi mới.
- Rollback theo dependency get_db khi lỗi.

## Schema, migration và cleanup

Migration mới: backend/migrations/versions/20261209_01_reading_positions.py
revision=20261209_01; down_revision=20261206_01. Một head mới.

Bảng session_document_positions:
- PK(session_id, document_id)
- page_number INTEGER NOT NULL, CHECK >=1
- zoom INTEGER NOT NULL, CHECK 25–400
- updated_at DATETIME NOT NULL (UTC qua API)
- Composite FK(session_id, document_id) → session_documents, ON DELETE CASCADE.

Không backfill: dữ liệu cũ đọc mặc định, không giả thời điểm cập nhật.
Upper bound page_count kiểm tra tại service theo metadata thật; không phải CHECK liên bảng.

Gỡ PDF khỏi một phiên chỉ dọn vị trí của liên kết đó. Gắn lại bắt đầu mặc định.
Xóa PDF khỏi thư viện dọn vị trí ở mọi phiên, kể cả terminal, theo transaction cleanup hiện có.
Xóa phiên hoặc study-data cũng dọn vị trí; file thư viện giữ theo hợp đồng hiện tại.
Cùng PDF ở hai phiên có hai vị trí độc lập.
Không cần thay hook xóa file hoặc Reports.
Downgrade chỉ bỏ bảng vị trí; sẽ mất vị trí đã lưu, không đụng phiên/PDF. Chỉ thử downgrade trên DB test.

## Kiểm chứng

- Test mới: backend/tests/sessions/test_reading_position.py — 34 passed.
- Bao phủ mặc định không ghi DB, GET/PUT/upsert/retry, số trang/zoom/extra fields, owner hai phía, link, auth/CSRF, các trạng thái, cleanup gỡ/gắn lại/xóa thư viện/xóa phiên/study-data và hai phiên dùng cùng PDF.
- Migration test nâng từ predecessor với dữ liệu users/documents/sessions/links có sẵn, giữ dữ liệu cũ, kiểm tra FK cascade và roundtrip downgrade/upgrade trên DB tạm.
- Hồi quy Auth/Sessions/Documents/Evaluation/Reports: 138 passed (bỏ qua file 34 test mới để không đếm trùng), 1 warning Starlette/AnyIO. Hai tập không trùng nhau: tổng 172 test đạt.
- git diff --check đạt (Git có cảnh báo chuyển đổi LF/CRLF theo cấu hình Windows).
- Không commit; toàn bộ thay đổi còn trên working tree nhánh riêng.
- Không chạy migration hay thao tác DB/PDF/model thật, không chạy server thật, không push/merge/deploy.
- Kiểm thử chạy với FOCUSSTUDY_DB/DOCS/MODELS trỏ thư mục thử; từng fixture dùng tmp_path.
- Có warning dependency Starlette/AnyIO và sqlite3 datetime adapter trong fixture migration; không che warning.

## Hướng dẫn FE và tích hợp

Sau khi session và PDF được liên kết, gọi GET vị trí để khôi phục. Gửi PUT khi có page/zoom numeric từ viewer do FE kiểm soát.
Không gửi request theo từng frame; gộp các thay đổi và bỏ response cũ khi chuyển phiên/PDF.
Nếu PUT nhận 404, tải lại liên kết; 409 terminal thì dừng lưu; 422 giữ vị trí hợp lệ trước đó.
Không gửi PUT để khôi phục vị trí mặc định. GET không tự mở camera hoặc chọn PDF active.

Huy cần ghép migration vào chain chung khi merge; nếu main có migration mới sau nền e1561f7 thì rà/rebase down_revision và chạy lại migration test, không đưa vào hai head độc lập.
FE native PDF hiện chưa tự báo page/zoom nên API này chưa làm giao diện tự resume; cần viewer integration riêng.
Chưa stress test nhiều worker hoặc đo hiệu năng số lượng lớn; không thêm tracking lịch sử đọc hay thời lượng mỗi PDF.

## Lệnh kiểm tra đã chạy

```powershell
# Chạy từ D:\Trang\HMI, FOCUSSTUDY_DB/DOCS/MODELS phải là đường dẫn DB/kho thử.
$env:PYTHONDONTWRITEBYTECODE = '1'
.venv/Scripts/python.exe -m pytest backend/tests/sessions/test_reading_position.py -q -p no:cacheprovider
.venv/Scripts/python.exe -m pytest backend/tests/auth backend/tests/sessions backend/tests/documents backend/tests/evaluation backend/tests/reports --ignore=backend/tests/sessions/test_reading_position.py -q -p no:cacheprovider
```

Không dùng lệnh alembic upgrade head với cấu hình mặc định trỏ DB thật trong đợt này. Migration đã được kiểm chứng bằng test Alembic trên DB tạm.
