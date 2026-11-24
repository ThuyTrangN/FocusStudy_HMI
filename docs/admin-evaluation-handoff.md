# Admin Evaluation và SUS — 24/11/2026

## Phạm vi và quyền

Backend chỉ đọc, router riêng `admin_router.py`, service/query admin riêng; không giả owner. Mọi route dưới đây dùng `require_admin` trước truy vấn dữ liệu: chưa đăng nhập 401, user thường 403, ID không tồn tại 404. Đường owner và quyền PDF giữ nguyên; admin không được đọc PDF riêng của người khác. Không có grant API, sửa đáp án hoặc workflow review mới. Response private, no-store.

| GET /api/v1 | Kết quả |
|---|---|
| /admin/evaluations | items, next_cursor, as_of, total_evaluations |
| /admin/evaluations/summary | Số buổi, trạng thái, số khảo sát hiện tại theo version, SUS theo version |
| /admin/evaluations/export.csv | CSV UTF-8 BOM, một dòng mỗi buổi |
| /admin/evaluations/{eid} | Metadata, consent, tất cả lần học/hủy/thử lại, khảo sát hiện tại, tiến độ, SUS |
| /admin/sessions/{sid}/survey/history | Lịch sử sau phiên hiện có, không đổi hợp đồng |
| /admin/evaluations/{eid}/survey/history | Lịch sử cuối buổi hiện có, không đổi hợp đồng |

Route tĩnh được đăng ký trước detail. History được chuyển từ router owner sang router admin, giữ nguyên URL, cursor revision >=0 và limit 20 (tối đa 100).

## Filter, phân trang và tính nhất quán

List/summary/CSV dùng cùng bộ lọc: participant_code khớp chính xác sau trim (1–32 ký tự, không unique); order A_FIRST/B_FIRST; protocol_version; status; questionnaire_scope=session/final đi cùng questionnaire_version (1–64 ký tự chữ/số/_/-). Version session nghĩa là buổi có ít nhất một khảo sát sau phiên hiện tại đúng version, không lọc bỏ các phiên khác khỏi chi tiết. Final nghĩa là version khảo sát cuối buổi hiện tại. Không đếm revision.

created_from/created_to inclusive trên created_at của buổi; yêu cầu ISO datetime có timezone, chuẩn hóa UTC; từ <= đến. as_of tùy chọn là cutoff thời gian tạo buổi, không được ở tương lai. Timestamp session SQLite lưu UTC nhưng mất tzinfo được trả kèm +00:00. UI có thể chuyển sang giờ máy.

List limit mặc định 20, tối đa 100; thứ tự created_at UTC/id tăng dần. Cursor base64 chứa filter fingerprint, cutoff, mốc cuối và digest dữ liệu; token không phải quyền truy cập. Sai token/filter/mốc trả 422. Dữ liệu đáp án/trạng thái thay đổi trong phạm vi giữa hai trang trả 409, yêu cầu tải từ đầu. Buổi mới sau cutoff không chen vào trang sau. Không dùng offset dễ trôi.

Mỗi request đọc Evaluation, Sessions+survey, final bằng ba query bulk trong một SQLite read transaction. Không truy vấn từng buổi. Tối đa 1.000 buổi và 5.000 phiên, quá giới hạn trả 422 ADMIN_SCOPE_TOO_LARGE, không cắt âm thầm. Giới hạn áp dụng sau SQL filters nhưng **trước status tính từ tiến độ**; cần thu hẹp bằng thời gian/metadata/version nếu quá lớn. Detail cũng giới hạn phiên. CSV materialize phạm vi bị chặn này, không tải vô hạn.

List, summary và export là các snapshot request riêng: cùng filter không có nghĩa cùng snapshot đáp án lịch sử. as_of chỉ khóa tập buổi theo thời gian tạo; CSV ghi created_cutoff_utc và xuất bản hiện tại trong snapshot của chính request. Không có export history hoặc snapshot liên request lưu trên server.

## Tiến độ và dữ liệu thiếu

Owner/admin dùng chung hàm thuần progress: theo order, lấy phiên không cancelled của mỗi condition, cần completed và có survey cho cả hai. Giữ nguyên quy tắc hủy/thử lại và trường hợp mất phiên đầu sau khi đã thử phiên sau. Detail liệt kê mọi lần thử còn tồn tại; không coi cancelled là completed. final_submitted nghĩa là tồn tại bản cuối buổi, tách khỏi tính hợp lệ của payload/SUS.

Các status quản trị là nhãn suy ra từ cùng tiến độ: đủ cặp + có final = complete; đủ cặp chưa final = awaiting_final; chưa đủ cặp và không phiên = not_started; có ready/running/paused/break = in_progress; còn lại incomplete. Không dùng status để cho phép ghi khảo sát.

Survey có status not_submitted/available/unsupported_version/invalid_payload và raw payload hiện tại. V1/v2 dùng đúng catalogue hiện có. Không chuyển version, điền null hay diễn giải unknown bằng v2. Consent trả versioned/legacy/not_recorded; legacy không backfill timestamp/version. History giữ provenance observed/legacy_snapshot; captured_at là thời điểm chụp snapshot, không phải thời điểm sửa gốc. Không sửa nội dung consent hoặc protocol.

## SUS và thống kê

Hàm thuần calculations.sus_score chỉ nhận version sus-vi-pilot-v1/v2 và list đúng 10 số nguyên 1–5; boolean/float/string/null/sai độ dài đều không hợp lệ. Câu lẻ answer−1, câu chẵn 5−answer, tổng ×2.5. Không mutate hoặc lưu thay sus_answers. Trả status available/invalid_answers/unsupported_version; chưa có khảo sát trả not_submitted. Chỉ payload hợp lệ mới được tính ở admin.

Tên hiển thị: Điểm SUS về khả dụng (0–100). Điểm 0 là hợp lệ, không phải thiếu; không gán tốt/xấu/phần trăm tập trung/hiệu quả AI. Summary đếm buổi, không đếm người duy nhất. pair_complete và pair_incomplete có mẫu số total_evaluations; final_submitted/final_not_submitted cũng vậy. Số survey sau phiên và cuối buổi tách riêng theo version. SUS mỗi version có submitted, sample_size (bản hợp lệ), not_calculable, mean_score nullable. Không gộp version, không tính revision thành mẫu mới, không suy tác động A/B.

## CSV

Một dòng mỗi Evaluation, không nhân dòng bởi session/revision. Các cột: evaluation_id, participant_code, created_at_utc, order, protocol_version, status, pair_complete, final_submitted, consent_status/version/consented_at_utc, final_questionnaire_version, sus_status, sus_score_0_100, sus_answers_json, final_survey_json, sessions_current_json, created_cutoff_utc. JSON phiên chứa condition, version và đáp án hiện tại. Không có PDF, storage path, token/hash/cookie/email.

csv.writer escape dấu phẩy, ngoặc kép, xuống dòng; UTF-8 BOM giữ tiếng Việt. Mọi cell qua Reports safe helper: thêm apostrophe nếu sau whitespace bắt đầu =,+,-,@ hoặc whitespace đầu chứa tab/CR/LF. JSON lồng nằm trong cell JSON và được CSV escape, không trải thành công thức ở cell riêng. Đáp án gốc vẫn ở JSON, SUS tính riêng. Không xuất lịch sử ngầm.

## Kiểm thử backend và schema

138 backend tests passed, gồm 31 ca mới SUS/admin; 1 warning deprecation AnyIO BlockingPortal từ Starlette. Bao gồm 401/403 trên tất cả endpoint, owner/PDF privacy, filter/date/cursor, query count <=5 SELECT gồm auth, scope cap, B-first/cancel/retry/mất phiên, version unknown/invalid, revision không nhân mẫu, CSV/injection và toàn regression hiện có. Test chỉ dùng DB/PDF fixture riêng.

Không thêm/sửa migration; head vẫn evaluation_003. Schema hiện có đáp ứng truy vấn. Không migrate DB thật, không sửa DB/PDF thật, không cấp role trên tài khoản thật. DB triển khai phải có nền evaluation_003 đã kiểm tra/nâng cấp riêng theo quy trình an toàn; bước này không làm nâng cấp đó.

## Chạy lại và tài khoản thử

Từ D:/Trang/HMI: `.\.venv\Scripts\python.exe -m pytest backend/tests -q`.
Frontend: `npm --prefix frontend test`, `npm --prefix frontend run build`; browser chạy `npm run test:browser` từ frontend. Runner tự tạo DB/PDF trong data/study-flow-tests, không reuse server thật, dùng 8001/8083.

Test backend cập nhật role qua transaction fixture tin cậy. Browser helper `frontend/tests/admin_fixture.py` chỉ nhận DB tên browser.sqlite3 dưới data/study-flow-tests; từ frontend có thể chạy `..\.venv\Scripts\python.exe tests/admin_fixture.py <absolute-test-db> role <test-email> --role admin` rồi refresh để /auth/me trả role. --role user thử thu hồi. Không dùng helper cho DB thật; không có secret cố định hoặc public grant API. Operation legacy-survey chỉ dựng fixture lịch sử cũ, không phải công cụ quản trị production.

## Giới hạn

Chưa benchmark tải cao hoặc chạy DB engine khác SQLite, chưa thu dữ liệu người tham gia thật. V2 vẫn là nội dung đề xuất cần nhóm duyệt. Không có chức năng sửa/xóa câu trả lời, export history hoặc review notes. Giới hạn scope là chủ đích cho demo; tập lớn phải thu hẹp filter.


## UI và kiểm chứng trình duyệt

AdminEvaluationPanel nối main theo role từ /auth/me, có list/filter/trang tiếp/detail/summary/history/CSV, trạng thái lỗi/loading/empty/retry. Quay về danh sách giữ filter; tải lại dùng filter đã áp dụng. AbortSignal + generation loại response của panel/buổi cũ; nút disabled khi pending. Góp ý chỉ render text. Null helpfulness là chưa đủ trải nghiệm; exposure chưa thấy/không rõ không biến thành điểm thấp. UI giữ layout ivory/teal, label và focus hiện có.

Khi API trả 403/401, xóa toàn bộ data admin, rời panel; 403 tải lại /auth/me, 401 theo helper xóa identity. Poll summary mỗi 15 giây và khi window focus để kiểm tra quyền/cập nhật thống kê; không có realtime. Quyền vừa bị thu hồi được nhận ở request tiếp theo (tab nền có thể bị browser throttle). Poll không ghi đè history/detail; muốn bản chi tiết mới thì tải lại/mở lại. List, detail và summary có thể phản ánh các snapshot thời điểm khác nhau. 409 xóa list/cursor/summary và yêu cầu tải lại.

Toàn frontend: 7 unit passed, build passed; toàn browser Edge headless 13 passed gồm hai ca admin mới. Đã xem ảnh 375px/1440px, không tràn ngang, kiểm tra focus/Enter. Browser admin kiểm tra role sau refresh, user direct403, lọc/CSV tiếng Việt, SUS0, v1/v2, legacy consent/history, HTML là text, response detail bị bỏ, retry503, expiry401 và role bị thu hồi thực trong DB fixture. Luồng người tham gia A/B/PDF/khảo sát vẫn pass. Lượt browser đầu 12 pass/1 fail do fixture trùng mã; đã tách mã fixture và chạy lại toàn13 pass, không sửa quy tắc participant_code trong sản phẩm.

Chưa test visual trên Safari/Firefox, tải lớn hoặc người dùng thật; không coi build là kiểm chứng UI. JSON/screenshot/trace nằm ignored data/study-flow-tests, không commit. Không chạy service/migration/maintenance trên dữ liệu thật.

## Commit và rollback

Các phần backend/UI phụ thuộc hợp đồng chung được đóng một commit tính năng cùng test/docs; hash xem bàn giao cuối hoặc `git log -1 --oneline`. Revert toàn bước bằng `git revert <hash-admin-evaluation>` trên working tree an toàn. Không downgrade evaluation_003: task này không thay schema. Revert không sửa DB/PDF; không dùng reset/clean hoặc amend. Không push/deploy.

Kiểm tra cuối: sau siết cursor sai kiểu, 31 test admin/SUS pass lại; sau chỉnh nhãn helpfulness null, 2 browser admin pass lại và build pass. Toàn regression trước đó 138 backend/13 browser pass. Hai server test 8001/8083 đã dừng sau runner.
