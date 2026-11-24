# Reports và giao diện báo cáo

## Kết quả và phạm vi
Reports đọc Sessions thật, kiểm tra owner qua Auth thật, tổng hợp thời gian và timeline, xuất CSV. Giao diện chọn phiên, diễn giải số liệu bằng tiếng Việt; không hiển thị JSON. Không có bảng reports hay migration mới: module chỉ đọc nguồn. Không triển khai Evaluation hoặc pipeline AI/Support.

## Các tài liệu đã đọc trước khi triển khai
Toàn bộ Markdown trong docs trên Trang tại aca2af6 gồm:
- architecture.md: Router → Service → Repository, transaction chung; phù hợp code.
- contracts.md: hợp đồng khung v0.1; phần enum và shape AI vẫn cần chủ module chốt.
- database-design.md: bản đề xuất, không phải bằng chứng bảng đã tồn tại. Reports không tự tạo bảng của Linh/Kha.
- documents-handoff.md: bàn giao độc lập ngày 15/11; câu Auth còn 501, chưa có users và chưa có Git đã lỗi thời so với be1.
- implementation-status.md: bản khung cũ; bổ sung trạng thái Reports ở mục riêng, không xác nhận các module khác đã nghiệm thu.
- module-ownership.md: Trang giữ Reports/Evaluation; Huy giữ Sessions; Linh/Kha cung cấp AI/Support.
Không có Markdown trong thư mục con ở nhánh hiện tại. Không merge linh. Đã đối chiếu nội dung ba tài liệu HMI_FINAL_Nvu.docx, FocusStudy_Dac_ta_Module_Layer.pdf và HMI-FINAL.pdf được đọc trong phiên trao đổi: mục Reports, chỉ số, API và phân công backend.

## Quyết định khi thiết kế khác code
- Timestamp DB Sessions thực tế là SQLAlchemy DateTime, SQLite trả naive; chuẩn hóa theo UTC đang dùng ở Sessions, không đoán timezone máy.
- calibration_version đơn trong schema khung khác calibration_versions theo nhánh ở thiết kế. Timeline giữ trường cũ và thêm calibration_versions tùy chọn, không sửa schema Behavior của người khác.
- Các bảng signal_summaries, behavior_events, calibration_runs, prompts, feedbacks, ratings mới ở thiết kế hoặc khung. Chưa thể truy vấn chúng trong production. support_states không đủ suy ra lịch sử lời nhắc.
- Nguồn chưa nối trả availability=not_integrated và số liệu liên quan null/nhóm rỗng. Khi adapter thật đã nối nhưng trả danh sách rỗng thì availability=available và count=0. Lỗi truy vấn truyền lên handler lỗi, không đổi thành số 0.
- Coverage từng nhánh/bucket/max-gap chưa chốt: Reports nhận các khoảng UTC quan sát đã được producer xác định; không tự suy thời lượng từ số frame. Đây là hợp đồng nối mới đề xuất, cần Linh/Kha xác nhận.

## Code và cách tính
sources.py là Protocol và dữ liệu chuẩn hóa cho nguồn đối tác. PendingSources là mặc định và không tạo bản ghi giả.
repository.py lọc cả sid và owner; lấy intervals đúng phiên. calculations.py kiểm tra khoảng sai/chồng, rồi dùng compute_durations của Sessions cho active/paused/break. elapsed dùng started_at → ended_at hoặc as_of; phần thiếu interval là unaccounted_ms và warning, không gán vào thời gian học.
Phiên kết thúc được chốt ở ended_at; khoảng còn mở bị chặn ở đó. Phiên ready hoặc cancelled chưa start có elapsed=0. Khoảng trước start, sau cutoff, loại sai hay chồng nhau trả 409 REPORT_DATA_INVALID. Khoảng rỗng có độ dài 0 hợp lệ.
Coverage: giao các khoảng quan sát với active; hợp head/gaze là observed_ms, phần active còn lại là unknown_ms. valid_ratio là valid/total riêng mỗi nhánh, không phải accuracy. Calibration dùng union thời gian riêng (có thể trước start), không cộng vào elapsed/active.
Event count theo ID duy nhất; duration theo union từng loại và giao với active. any_event_ms dùng union mọi loại. Không tạo focus score.
Prompt shown đếm shown_at, kể cả prompt đã answered/expired. Các status hiện tại có tiền tố status_. answered và response_rate dựa vào feedback; rating độc lập, helpful_ratio=helpful/rated. Mẫu số 0 trả null.

## API
Giữ ba endpoint dưới /api/v1/sessions/{sid}: GET report, GET events, GET export.csv. Auth thật; owner sai hoặc không có trả 404; chưa login 401. Cache-Control private,no-store.
Report giữ các nhóm cũ và thêm goal/status/as_of/availability/response_rate/warnings.
Events trả Page[TimelineItem], mở rộng BehaviorEvent với category và calibration_versions. Timeline hiện có interval active/paused/break và kết thúc/hủy từ Sessions; observation đến từ provider. Lọc type chính xác, limit 1–100, cursor base64 chứa sid/type và khóa start/id. Cursor ràng buộc sid/type; timeline sắp tăng theo start/id. Phân trang là dữ liệu sống, không snapshot bất biến: bản ghi đến muộn có start trước cursor không xuất hiện cho đến khi tải lại. Interval đang mở có thể cập nhật end giữa các trang.
CSV chỉ completed/cancelled, còn lại 409. CSV dài gồm section,field,value,unit, chứa cùng report và timeline trong một lần load; null là ô rỗng, availability luôn được xuất. UTF-8 BOM, csv writer escape, tiền tố apostrophe cho text bắt đầu ký tự công thức hoặc control whitespace. Tên focusstudy-{sid}.csv.

## Kết nối cần bàn giao

Sự kiện AI có `end` vượt mốc kết thúc phiên hoặc `as_of` được cắt tại mốc báo cáo trước khi đưa vào timeline và CSV. Tổng thời lượng sự kiện dùng cùng mốc đã cắt, rồi giao với các khoảng active. Bản ghi của producer không bị sửa. Kiểm thử hồi quy dùng sự kiện bắt đầu ở phút 15 và kết thúc ở phút 20 của phiên kết thúc ở phút 17; timeline/CSV dừng ở phút 17 và tổng thời lượng là 2 phút.
Huy: giữ UTC/interval không chồng; owner và vòng đời phiên. Reports sử dụng read-only transaction do get_db cấp.
Linh/Kha: implement ReportSources.load(db, session_id, as_of) trong adapter nối; dùng cùng DB, chỉ lấy đúng session, lọc theo as_of và không commit. Sau đó cung cấp qua dependency get_sources trong bootstrap phối hợp Huy. Không tự bật theo việc bảng có tồn tại.
- events: TimelineItem(id,type,source,start,end,quality,calibration_version,category,calibration_versions).
- coverage: Coverage(head/gaze là list khoảng UTC, head_valid/head_total/gaze_valid/gaze_total). Khoảng phải tuân thủ bucket/max-gap do producer đã kiểm chứng; counts và ranges cùng phạm vi active của phiên.
- calibration_ranges: các khoảng bắt đầu/kết thúc UTC đã chốt.
- prompts: PromptRecord(id,status,eligible_at,sent_at,shown_at,feedback,helpful). Một record/prompt, feedback và rating phải tồn tại tại as_of; provider join theo session/owner, không lấy phản hồi tương lai.
None nghĩa chưa nối; [] nghĩa nguồn đã có nhưng không có bản ghi. Test fixture chỉ ở backend/tests/reports.
Đây là điểm nối có test, chưa phải tuyên bố AI/Support đã tích hợp thật.

## Chạy
Tại D:/Trang/HMI, cài backend/requirements-dev.txt bằng .venv/Scripts/python.exe; chạy Alembic theo README trên DB phát triển đã sao lưu khi cần, rồi uvicorn backend.app.main:app --port 8000. Không có migration Reports mới.
Frontend: npm ci --prefix frontend; npm run dev --prefix frontend. Mở http://localhost:8082, đăng nhập, chọn Báo cáo phiên học và chọn phiên đã có. Tạo/điều khiển phiên qua API Sessions/Swagger hiện có nếu chưa có giao diện tạo phiên; GET /auth/csrf lấy token cho lệnh ghi. Reports chỉ thêm màn hình xem, không xây lại Sessions UI.
Nút Cập nhật báo cáo tải lại dữ liệu; CSV chỉ bật sau kết thúc/hủy. Phiên không có dữ liệu AI hiện câu “Dữ liệu quan sát chưa khả dụng cho báo cáo này”.

## Kiểm thử
Backend: .venv/Scripts/python.exe -m pytest backend/tests -q.
Frontend: node --test frontend/src/reportView.test.js; npm run build --prefix frontend.
Test Reports dùng Auth thật, SQLite tạm, owner khác, 401, CSV tiếng Việt/formula, interval mở/kết thúc/sai/chồng, cursor/filter, coverage union, feedback khác rating, null và nguồn lỗi. AI/Support dùng fixture, không phải webcam thật.

## Kết quả kiểm chứng ngày 21/11/2026
- Toàn bộ backend: 43 passed, gồm 9 ca Reports; 1 cảnh báo deprecation BlockingPortal từ dependency.
- Formatter tiếng Việt: 3 test pass bằng node:test.
- Frontend production build: thành công, 25 modules.
- Browser thử thật với Auth và DB tạm riêng: đăng nhập, chọn phiên, report 15 phút active/2 phút paused/17 phút elapsed, timeline và thông báo nguồn AI/Support chưa khả dụng hiển thị đúng. Không dùng dữ liệu người dùng để kiểm tra. Nút CSV được thấy trên giao diện; nội dung tải CSV đã kiểm tra qua API, chưa kiểm tra thao tác download của browser.
- git diff --check: sạch.
- npm ci báo 1 vulnerability high trong dependency tree hiện có; chưa đổi phiên bản dependency trong đợt Reports.
- Chưa kiểm chứng Docker, webcam/AI/Support production, UI mobile và toàn bộ luồng tạo/điều khiển phiên qua browser. UI dùng session có sẵn; dữ liệu fixture không được đưa vào DB ứng dụng.
- Timeline và CSV hiện dựng từ dữ liệu phiên trong bộ nhớ; cần tối ưu truy vấn/streaming khi log rất lớn. Cursor dùng thứ tự ổn định nhưng không đóng băng dữ liệu giữa các trang.

## Điều hướng chung 24/11/2026
StudyPanel mở ReportsPanel bằng initialSessionId của cùng phiên. Remount sau chuyển tab đọc mới report/events; helper API chung xử lý 401, abort và bỏ response cũ. Không thay công thức hoặc nguồn AI. Xem study-flow-handoff.md.
