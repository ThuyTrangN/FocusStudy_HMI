# Nghiệm thu BE của Trang — 10/12/2026

## Kết luận trong phạm vi

| Nhiệm vụ | Kết quả | Bằng chứng |
|---|---|---|
| Vị trí đọc PDF | Đạt BE | API/owner/CSRF/validation/upsert/terminal/cleanup; test migration và tích hợp |
| Xử lý góp ý admin | Đạt BE | Partial PATCH, quyền, nguồn cũ, revision/hash, snapshot; stale409; không đổi participant payload/history |
| CSV chọn nhóm | Đạt BE | 7 tổ hợp, legacy18 cột, filters/caps/quyền, thời lượng thật/null, CSV injection và đối chiếu DB |
| Migration mới + dữ liệu cũ | Đạt trên fixture | Một head20261210_01; nâng từ20261206_01 và20261209_01; FK check, business data nguyên vẹn |
| Toàn bộ backend trong môi trường hiện tại | Đạt các test chạy được, chưa đạt bao phủ toàn Vision | 243 passed,1 skipped; thêm3 integration passed riêng |

Không gọi việc skip là đạt. Nhiệm vụ BE của Trang đủ tiêu chí đã kiểm chứng; không chứng nhận AI thật/model checkpoints, UI production hay DB triển khai.

## Repo, nhánh và phạm vi

D:\Trang\HMI. Remote origin=https://github.com/ThuyTrangN/FocusStudy_HMI.git.
Nhánh thực tế trang-backend-completion: tên trang/backend-completion xung đột nhánh Trang trên Windows.
Nền e1561f76af942d5d981cbb07ab472c4b1ff9ee04; commit PDF fc910fb.
Review/CSV và nghiệm thu còn working tree, chưa commit/push/merge.
Không fetch/switch/reset trong lượt nghiệm thu.
Đã đọc code/diff tracked từ e1561f7 và các file mới untracked, hợp đồng/schema/quyền, migrations,
evaluation-versioning, bàn giao PDF/review/export, và test. Không tìm thấy AGENTS.md áp dụng tại D:\, D:\Trang, repo/subdirectories.

Giữ nguyên UI thử từ lượt trước. Ba file PdfViewer.jsx/StudyPanel.jsx/style.css được đối chiếu SHA256 đầu/cuối giống nhau.
Chỉ thêm backend/tests/evaluation/test_trang_acceptance.py và tài liệu tổng hợp trong lượt này.
Không phát hiện lỗi sản phẩm buộc sửa sau các test hiện tại; không refactor Reports/AI/Support/Head/Calibration.
Hai ca test migration đầu lỗi vì tạo fixture admin sau mốc snapshot; sửa mốc test rồi3/3 đạt, không thay production để né test.

## API vị trí đọc PDF

GET/PUT /api/v1/sessions/{sid}/documents/{did}/position.
PUT:
```json
{"page_number":2,"zoom":125}
```
Response200:
```json
{"session_id":"<UUID>","document_id":"<UUID>","page_number":2,"zoom":125,"updated_at":"2026-12-10T03:00:00Z"}
```
Chưa lưu GET: trang1,zoom100,updated_at=null; không tạo row.
Trang/zoom integer strict; trang1..page_count; zoom25..400%.
Cùng giá trị PUT giữ timestamp; server cấp UTC, không tin owner/timestamp client.
Check owner cả session/document và link. Admin không bypass owner.
GET terminal được; PUT ready/running/paused/break được, completed/cancelled409 SESSION_TERMINATED.
401 identity;403 CSRF;404 session/document/link không khả dụng;422 validation.
PUT không tăng state_version/ghi thời gian/chọn PDF. SQLite BEGIN IMMEDIATE + upsert, last processed write wins.
Cleanup composite FK vào session_documents: unlink dọn đúng vị trí, relink mặc định;
xóa thư viện dọn mọi vị trí kể cả terminal, giữ session/survey; xóa phiên/study-data dọn vị trí, giữ file theo lifecycle.
Không lưu lịch sử đọc hoặc tự suy thời gian đọc mỗi PDF.

## API review admin

GET/PATCH /api/v1/admin/sessions/{sid}/survey/review.
GET/PATCH /api/v1/admin/evaluations/{eid}/survey/review.
Mỗi route có GET /review/history?offset=0&limit=20 (limit1..100).
GET trả kind,target_id,source_revision,source_token,source_payload,internal_note,viewed,handled,updated_by,updated_at.
PATCH:
```json
{"source_token":"<token nguyên từ GET>","internal_note":"Cần bổ sung hướng dẫn","handled":true}
```
Nguồn là toàn bản khảo sát, không từng câu. Key target+revision+SHA256 canonical payload.
Legacy chưa có revision dùng0, không tạo lịch sử giả. Snapshot giữ nguồn đã xử lý.
GET không đánh dấu viewed, không tạo row; mặc định flags false,note rỗng,updater/time null.
PATCH bỏ trường giữ nguyên; note="" xóa; null sai; max2000; bool strict.
source_token + ít nhất một trường xử lý bắt buộc; không nhận updater/time/payload từ client.
Participant sửa bất kỳ nội dung khảo sát → nguồn mới mặc định; đổi lại payload cũ vẫn revision mới.
Participant retry identical không tạo revision → giữ xử lý. Old snapshot vẫn qua review/history.
Stale token409 SURVEY_CHANGED; payload nguồn lỗi409 INVALID_SURVEY_SOURCE; missing404.
Admin-only401/403; PATCH CSRF; không grant role, không mở quyền PDF/owner survey.
Detail GET admin/evaluations/{eid} thêm feedback_reviews cho khảo sát available; list/summary giữ nguyên.
Xóa survey theo vòng đời hiện tại cascade review. History review giữ trạng thái mới nhất mỗi nguồn,
không phải log mỗi lần admin chỉnh note; admin PATCH cùng nguồn last-write-wins từng trường.
Không đổi payload/revision/submitted_at gốc.

## CSV chọn nhóm

GET /api/v1/admin/evaluations/export.csv?groups=sessions&groups=surveys&groups=feedback.
Không groups: exporter legacy giữ18 cột. Empty/unknown/duplicate groups422.
Một dòng mỗi evaluation; không tích Descartes. Các mảng JSON trong ô giữ từng session condition.
Cột chung:
evaluation_id,participant_code,created_at_utc,order,protocol_version,status,created_cutoff_utc,exported_at_utc.
sessions: sessions_json.
surveys: current_session_surveys_json,current_final_survey_json.
feedback: participant_feedback_json,admin_feedback_reviews_json.
JSON feedback admin loại source_payload/source_token; chỉ current matching review, không revision cũ.
planned_duration_ms tách active_ms/paused_ms/break_ms. Intervals chặn tới ended_at/captured time.
Không có intervals ở phiên đã bắt đầu/terminal → null/missing, ready→0/not_started.
Giữ filters, date/order/version rules của AdminFilters. Version lọc buổi, không cắt surveys trong buổi.
as_of cũ là cutoff ngày tạo, không khôi phục lịch sử. Current payload và đọc cùng SQLite snapshot.
Max1000 buổi/5000 phiên, selected sessions thêm100000 intervals; vượt422 ADMIN_SCOPE_TOO_LARGE, không xuất thiếu.
Admin chỉ đọc evaluation scope và session cùng owner evaluation; không thêm owner impersonation.
BOM UTF8, csv.writer+safe(), filename download, cache private/no-store/nosniff giữ.
Không xuất PDF/frame/video, auth secrets, storage path; không mở endpoint quyền mới.
Chi tiết cột: admin-selected-export-handoff.md.

## Migration và lưu ý cho Huy

Chuỗi mới:20261206_01 →20261209_01(PDF) →20261210_01(review). Một head20261210_01.
CSV không migration. Bảng mới không backfill timestamp/flags, dữ liệu cũ trả defaults rõ ràng.
Nghiệm thu:
- DB mới lên head qua các fixture API.
- test_reading_position nâng DB có users/documents/sessions/links từ20261206_01.
- test_trang_acceptance nâng fixture có PDF/session/surveys/revision từ20261206_01 và20261209_01.
- Từ20261209_01 giữ vị trí đọc có sẵn; từ20261206_01 chưa có bảng vị trí → default sau upgrade.
- FK check sạch; payload/history không đổi khi admin thao tác; test downgrade chỉ DB fixture.
Huy ghép theo chain thực tế ở main; nếu có migration song song, review/rebase down_revision và chạy lại test,
không tự tạo hai head hoặc chạy downgrade DB thật. Không chỉnh applied migration ở DB đã triển khai.
Bước triển khai DB thật cần kế hoạch backup/migration riêng, chưa được thực hiện trong task này.

## Hướng dẫn FE

- PDF: GET sau khi liên kết; PUT giá trị numeric khi thay trang/zoom, debounce và bỏ response cũ khi đổi target.
  Đọc defaults không tự PUT; dừng ghi nếu terminal409 hoặc link404.
  Native PDF không tự cung cấp page/zoom; UI integration riêng chưa phải custom viewer đầy đủ.
- Admin: lấy source_token từ GET hoặc detail, PATCH chỉ các trường sửa;409 thì tải nguồn mới.
  Không gộp note admin vào participant survey payload; history review và history survey khác nhau.
- Export: lặp groups query (không gửi comma string), giữ bộ lọc đã áp dụng; parse CSV trước, JSON sau.
  Không cộng số dòng JSON thành số người; dùng condition để phân biệtA/B.
  UI chưa nối review hoặc selected export trong nhiệm vụ BE này.

## Kiểm thử thực chạy và bằng chứng

Từ D:\Trang\HMI với:
```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
$env:FOCUSSTUDY_DB='C:/Users/THINKBOOK/Documents/ChatGPT/HMI/tmp/trang-acceptance-only/fallback.sqlite3'
$env:FOCUSSTUDY_DOCS='C:/Users/THINKBOOK/Documents/ChatGPT/HMI/tmp/trang-acceptance-only/docs'
$env:FOCUSSTUDY_MODELS='C:/Users/THINKBOOK/Documents/ChatGPT/HMI/tmp/trang-acceptance-only/models'
.venv/Scripts/python.exe -m pytest backend/tests -q -p no:cacheprovider --junitxml=C:/Users/THINKBOOK/Documents/ChatGPT/HMI/tmp/trang-acceptance-only/backend.xml
.venv/Scripts/python.exe -m pytest backend/tests/evaluation/test_trang_acceptance.py -q -p no:cacheprovider --junitxml=C:/Users/THINKBOOK/Documents/ChatGPT/HMI/tmp/trang-acceptance-only/integration.xml
.venv/Scripts/python.exe -m alembic -c backend/alembic.ini heads
git diff --check
```
Toàn suite trước khi thêm integration mới:243 passed,1 skipped,2 warnings,95.20s.
Integration sau sửa fixture:3 passed,1 warning,6.10s. Hai tập không trùng:246 test đạt,1 module bị skip.
Vision test_model_readiness.py dùng pytest.importorskip("numpy"); .venv thiếu NumPy nên module không được collect.
Không cài dependency hoặc khẳng định test Vision đó đạt; không có kiểm thử model thật trong nghiệm thu này.
Warnings Starlette/AnyIO và sqlite3 datetime adapter ở migration fixture; không lỗi test.
git diff --check không lỗi whitespace (cảnh báo LF/CRLF theo Windows).
Evidence XML nằm ngoài repo, không đưa vào commit. Mỗi fixture tự dùng tmp_path.
Không đụng DB/PDF/model thật, không dừng/chạy server thật, không push/merge/deploy.

## Danh sách file BE bàn giao so với nền main e1561f7

- backend/app/modules/sessions/{models.py,positions.py,router.py,schemas.py,service.py}
- backend/app/modules/evaluation/{admin_router.py,models.py,schemas.py,reviews.py,selected_export.py}
- backend/migrations/versions/{20261209_01_reading_positions.py,20261210_01_feedback_reviews.py}
- backend/tests/sessions/test_reading_position.py
- backend/tests/evaluation/{test_feedback_reviews.py,test_selected_export.py,test_trang_acceptance.py}
- docs/{contracts.md,database-design.md,documents-handoff.md,pdf-reading-position-handoff.md,
  admin-feedback-review-handoff.md,admin-selected-export-handoff.md,trang-backend-completion-handoff.md}

Ngoài phạm vi bàn giao BE: các thay đổi frontend và docs/pdf-reading-position-ui-test.md có sẵn từ lượt trước,
không stage/commit chung tự động. BE PDF đã ở commit fc910fb; review/export/acceptance chưa commit.
Diff manifest không có DB/PDF/model/secrets/evidence mới. Không in hoặc quét nội dung dữ liệu thật.

## Việc còn chờ / giới hạn

- Chạy module Vision bị skip trong môi trường có NumPy nếu cần chứng nhận toàn AI; ngoài ba nhiệm vụ.
- Chưa stress export tối đa, nhiều worker hoặc nhiều admin concurrent; metadata xử lý last-write-wins từng trường.
- History review offset có thể dịch nếu có update; chưa snapshot cursor lịch sử xử lý.
- Vị trí PDF không If-Match, chưa đo đọc từng trang; API không đảm bảo viewer native mọi browser.
- Có intervals không chứng minh toàn bộ legacy timeline đầy đủ; current_survey CSV không thay thế revision archive.
- Trước merge cập nhật main, rà migration/file Sessions của Huy, chạy lại phần bị ảnh hưởng và review commit riêng.
