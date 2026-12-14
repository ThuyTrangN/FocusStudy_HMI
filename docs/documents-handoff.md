# Cập nhật nghiệm thu — 24/11/2026

Backend dùng FileResponse và Range đã thử byte; client vẫn blob/native. Viewer nâng cao và mobile PDF fitting chưa nghiệm thu đầy đủ.

Nguồn trạng thái hiện tại: [Nghiệm thu tích hợp cuối](final-acceptance.md), gồm kết quả thực chạy, DB thật giữ nguyên, commit và giới hạn. Các mục bên dưới là **nhật ký bàn giao theo mốc lịch sử**; nhận định chưa có admin, read_bytes hoặc chưa commit chỉ áp dụng tại mốc tương ứng, không thay thế bảng nghiệm thu mới.

---

# A. Tổng quan và trạng thái bàn giao

**Cập nhật tích hợp ngày 21/11/2026:** Trên nhánh Trang hiện tại, Auth/Sessions đã được triển khai; Sessions có `detach_document` và Evaluation có giao diện tạo phiên gắn một PDF. Reports đọc thời gian phiên từ Sessions và cắt sự kiện AI vượt cuối phiên tại mốc kết thúc trong timeline/CSV. Documents quản lý file và liên kết `document_id`; phép tính thời gian nằm ở Sessions/Reports. Các đoạn bên dưới mô tả trạng thái bàn giao Documents độc lập trước khi tích hợp, nên cần đọc cùng cập nhật này.

FocusStudy hỗ trợ sinh viên tự học, quản lý phiên và đọc tài liệu PDF. Documents do Trang phụ trách, cung cấp thư viện tài liệu riêng theo user để Sessions sử dụng. PDF nằm trên filesystem; SQLite chỉ chứa metadata.
Đã triển khai ORM, repository, storage, service, năm endpoint, migration có kiểm tra prerequisite, test và component React thử upload/tìm/đọc/xóa. Các lớp Documents đã chạy qua FastAPI TestClient với SQLite và filesystem thật trong thư mục tạm.
Chưa tích hợp production: Auth vẫn trả 501; bảng users và migration Auth chưa có; Sessions chưa cung cấp detach_document. Vì vậy không thể demo đăng nhập và CRUD toàn luồng thật. Không có bypass xác thực production. Hàm detach và danh tính chỉ được thay thế trong test.
Nguồn đối chiếu: HMI_FINAL_Nvu.docx (bản 15/11), FocusStudy_Dac_ta_Module_Layer.pdf, HMI-FINAL.pdf và docs/database-design.md, contracts.md, module-ownership.md. Bản mới chuyển cả bốn người làm backend; ưu tiên bản mới cho phân công. Thiết kế DB còn ghi đề xuất: triển khai Documents theo bảng hiện có, ghi rõ các quyết định kỹ thuật dưới đây.
Đường dẫn kiểm tra: D:/Trang/HMI. Không tìm thấy AGENTS.md bên trong dự án. git status trả “not a git repository”; không commit/push. File Documents gốc được sao lưu ở tmp/documents-handoff/original. Không sửa dữ liệu thật.
Reports, Evaluation và pipeline AI ngoài phạm vi lần bàn giao này. Đây là bàn giao Documents độc lập, không phải xác nhận toàn FocusStudy đã hoàn thành.

# B. Kiến trúc và các file

Luồng request: Browser → Router → Service → Repository → SQLite. Service đồng thời gọi FileStorage → thư mục PDF. Auth cung cấp user.id; get_db cung cấp SQLAlchemy Session.
backend/app/modules/documents/models.py: DocumentRecord dùng Base chung; mô tả bảng và ràng buộc. schemas.py giữ nguyên Document, chỉ công bố năm trường API.
repository.py: truy vấn theo owner, tìm hash, tìm tên, phân trang, thêm/xóa và flush; không commit. service.py: kiểm tra quyền, chuyển ORM sang schema, điều phối commit/rollback và cleanup.
file_storage.py: nhận stream theo khối 1 MiB, giới hạn dung lượng, SHA256, parse PDF, lưu file .part, publish sang tên ngẫu nhiên .pdf. dependencies.py: cấp storage và tìm interface Sessions. router.py: giữ nguyên endpoint và nhận identity qua dependency chung.
backend/migrations/versions/documents_001.py: tạo bảng/index, kiểm tra users đã tồn tại. backend/tests/documents/test_documents.py: các test nghiệp vụ và tích hợp ASGI. frontend/src/DocumentsPanel.jsx: trang thử; main.jsx gắn component. backend/requirements.txt thêm pypdf==7.1.0.
Upload: ghi .part → kiểm tra PDF → tra hash theo owner → nếu trùng, xóa .part và trả metadata cũ → nếu mới, đổi tên ngẫu nhiên → flush metadata → commit. Khi ghi DB thất bại, rollback và dọn file. IntegrityError được kiểm tra lại để trả tài liệu thắng cuộc đua upload trùng.
List: lọc owner, tìm chuỗi tên literal, sắp created_at giảm dần rồi id giảm dần. Cursor là offset dạng chuỗi, limit 1–100. Khi danh sách thay đổi giữa các trang có thể dịch vị trí; chưa có snapshot pagination.
Read: kiểm tra owner rồi đọc byte PDF; file thiếu trả 503. Hiện đọc toàn bộ file vào RAM, tối đa 100 MB mỗi lần; chưa triển khai range/streaming. PDF parser xác minh cấu trúc và trang, không phải phần mềm quét mã độc.

# C. Dữ liệu và tính nhất quán

documents.id: UUID chuỗi, khóa chính. owner_id: UUID chuỗi, FK users.id, RESTRICT. filename: tên hiển thị đã bỏ thành phần đường dẫn/control characters, tối đa 255 ký tự.
storage_key: UUID ngẫu nhiên .pdf, UNIQUE; không lấy tên client làm đường dẫn. file_size: INTEGER byte > 0. sha256: chuỗi hex SHA256, UNIQUE cùng owner_id. page_count: INTEGER > 0. created_at: chuỗi UTC ISO8601 có microsecond do ứng dụng cấp.
Index (owner_id, created_at, id) phục vụ danh sách. Schema Document chỉ trả id, filename, file_size, page_count, created_at; không lộ hash hay storage_key. Không thêm Base riêng.
Giới hạn chọn 100 MB thập phân = 100.000.000 byte theo đặc tả 100MB. Constructor FileStorage cho phép thay max_bytes khi test; chưa có biến môi trường cho giới hạn này. FOCUSSTUDY_DOCS điều khiển thư mục gốc.
Xóa: service gọi detach(db,user_id,document_id) trước, đổi file thành .deleting, xóa metadata và commit. Nếu transaction lỗi, rollback và khôi phục tên file. Sau commit mới unlink file .deleting. Nếu unlink lỗi, trả 503 với thông báo metadata đã xóa, cần dọn .deleting; không báo thành công giả.
SQLite và filesystem không có transaction phân tán. Mất điện/process chết giữa rename và commit có thể để .deleting hoặc file mồ côi. Chưa có job phục hồi tự động. Khi xử lý sự cố: dừng ghi, backup DB/kho file, đối chiếu storage_key; khôi phục .deleting nếu bản ghi còn, chỉ dọn file đã xác nhận không được tham chiếu. Không xóa hàng loạt theo tuổi file.
Migration hiện là root tạm vì repo chưa có revision nào. Upgrade chủ động thất bại nếu thiếu users. Huy phải cung cấp Auth migration và nối down_revision trước merge; không tạo users giả trong production. Test tạo bảng users tối thiểu trong DB tạm rồi chạy upgrade/downgrade thật.

# D. API và hợp đồng ghép nhóm

Mọi endpoint dưới /api/v1 đều phụ thuộc require_identity(). Auth hiện fail closed 501; khi Huy hoàn thành phải trả đối tượng có id và giữ cookie/CSRF đúng hợp đồng.
POST /documents: multipart field file; trả 201 Document, cả khi dedup trả bản ghi cũ. Lỗi chính 413 quá dung lượng, 422 PDF rỗng/hỏng/mã hóa, 409 constraint không giải quyết được, 500 lỗi nội bộ.
GET /documents: cursor?, limit=20, query?; trả {items:[Document],next_cursor:string|null}. 422 nếu cursor/limit không hợp lệ. Chỉ lấy owner hiện tại.
GET /documents/{did}: trả Document hoặc 404. GET /documents/{did}/file: application/pdf, private/no-store và nosniff; 404 sai owner/không có, 503 file mất. DELETE /documents/{did}: 204; 404 không thuộc owner, 501 thiếu Sessions hook, 503 cleanup sau commit thất bại.
Lỗi đi theo handler chung: {error:{code,message,details,request_id}}. HTTPException hiện có code HTTP_ERROR; lỗi parser không đưa nội dung file/path ra response. Lỗi không dự kiến được handler chung che thành INTERNAL_ERROR.
Ví dụ request sau khi Auth hoàn thành: POST /api/v1/documents với multipart file=lesson.pdf và cookie phiên hợp lệ. Ví dụ cấu trúc response (giá trị minh họa, không phải log): {"id":"123e4567-e89b-12d3-a456-426614174000","filename":"lesson.pdf","file_size":431,"page_count":1,"created_at":"2026-11-15T08:00:00Z"}.
Chữ ký thực tế: get_owned_document(db,user_id,document_id) -> Document; upload(db,user_id,file,filename,storage) -> Document; list_documents(db,user_id,cursor=None,limit=20,query=None); read_file(db,user_id,document_id,storage); delete_document(db,user_id,document_id,storage,detach).
Huy gọi get_owned_document bằng DB session chung trước khi attach. Hàm này chỉ đọc, không commit. upload/delete là use case sở hữu transaction; không gọi chúng giữa transaction có thay đổi unrelated đang chờ commit.
Huy cần bổ sung sessions.service.detach_document(db,user_id,document_id): giữ mọi phiên, clear document_id, tăng state_version, xử lý đồng bộ runtime/snapshot cần thiết và không commit. Dependency tự tìm hàm này, thiếu thì trả 501. Test hiện dùng SQL stub cập nhật cùng transaction; chưa chứng minh concurrency attach/delete với Sessions thật.
Frontend dùng cookie same-origin. Component chưa ghép token CSRF vì Auth contract thực thi chưa có; phải bổ sung cùng Huy trước demo thật. Trang thử hiển thị tối đa 100 tài liệu, gợi ý thu hẹp tìm kiếm; chưa có nút trang tiếp.

# E. Chạy và demo

Dependencies dự án: Python 3.11/3.12, các gói backend/requirements-dev.txt và pypdf==7.1.0. Node theo README; Nginx/Docker là phương án triển khai.
Tại D:/Trang/HMI: python -m venv .venv; .\.venv\Scripts\python.exe -m pip install -r backend/requirements-dev.txt. Venv hiện có trên máy kiểm thử không khởi chạy được vì Python gốc không còn dùng được; không ghi đè venv này. Có thể tạo .venv-documents mới bằng Python 3.12 đang hoạt động.
Sau khi ghép users migration: python -m alembic -c backend/alembic.ini upgrade head. Hiện chạy lệnh trên DB mới sẽ báo cần Auth users; đây là dependency thật, không nên tạo tay users trong DB sản phẩm.
Chạy kiểm tra: python -m pytest backend/tests -q. Chạy backend: python -m uvicorn backend.app.main:app --reload --port 8000. Swagger local: http://localhost:8000/docs.
Frontend: npm ci --prefix frontend; npm run dev --prefix frontend. Vite dùng 8082 và proxy backend 8000. Docker: docker compose up --build -d, web và Swagger qua localhost:8082 và localhost:8082/docs. Docker chưa chạy kiểm chứng; migration prerequisite hiện vẫn chặn khi thiếu Auth.
Demo hiện có thể làm tự động: chạy test_lifecycle để upload, dedup, list, read, đổi user kiểm tra 404, xóa và kiểm tra version phiên. Đây là test có fixture, không gọi là demo login production.
Demo thật sau tích hợp: đăng nhập → upload PDF → xem danh sách → mở PDF → upload lại để kiểm tra ID giữ nguyên → gắn vào phiên → xóa PDF → xác nhận phiên còn, document_id=null và version tăng → dùng user khác kiểm tra 404.
Lỗi 501 auth.identity: Auth chưa triển khai. 501 sessions.detach_document: thiếu hook Sessions. 422: kiểm tra PDF hoặc cursor. 413: giảm file dưới 100 MB. 503 file thiếu: kiểm tra volume và storage, không sửa metadata tùy tiện. Swagger mở được không chứng minh CRUD đã ghép Auth.

# F. Kiểm chứng và bằng chứng

Kết quả cuối backend: 16 passed, 1 warning, 3.49 giây. Bằng chứng: tmp/documents-handoff/test-results.txt. Warning là deprecation BlockingPortal từ thư viện, không phải test thất bại.
12 test Documents (kể cả tham số hóa): lifecycle hợp lệ/metadata/read/list/search; dedup cùng owner; khác owner; truy cập/xóa sai owner; invalid cursor; năm trường hợp PDF không hợp lệ; giới hạn; DB commit failure cleanup; lỗi publish cleanup; delete rollback; migration; upload đồng thời. Một số hành vi được kiểm tra chung trong lifecycle. Tổng pytest thực tế gồm 16 case với 4 test scaffold.
Test dùng SQLite và filesystem thật trong tmp_path; FK bật và kiểm tra foreign_key_check. Auth identity override và Sessions detach stub chỉ nằm trong test. Các endpoint chạy qua FastAPI TestClient (ASGI), chưa kiểm chứng socket HTTP hoặc browser tương tác thật sau đăng nhập.
Môi trường: Windows, Python bundled 3.12; dependencies riêng trong tmp/documents-handoff/packages, không dùng venv hỏng. Lệnh thực tế: đặt PYTHONPATH=D:/Trang/HMI/tmp/documents-handoff/packages, gọi Python bundled -m pytest backend/tests -q --tb=short. Python bundled ở C:/Users/THINKBOOK/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe.
Frontend npm ci và npm run build --prefix frontend thành công: Vite 6.4.1, 22 modules transformed. npm audit báo một vulnerability high trong dependency tree; chưa tự nâng major hoặc dùng audit fix --force vì có thể đổi stack chung.
Chưa kiểm chứng: Docker (không thấy executable), Auth/cookie/CSRF thật, Sessions thật và xung đột attach/delete; browser UI, file cực lớn/độ trễ parser, disk-full/permission thật, phục hồi sau process crash. Test lỗi ghi/DB dùng injection. Không có bằng chứng ảnh demo giả.
Migration test chạy upgrade khi thiếu users và xác nhận fail rõ; tạo users fixture rồi upgrade, foreign_key_check và downgrade pass. Down_revision vẫn cần Huy điều phối. Upload đồng thời kiểm tra hai worker cùng owner/content trả cùng ID và chỉ một file .pdf.

# G. Bàn giao và phối hợp

Thay đổi chính: bảy file Documents gồm models/repository/storage/service/dependencies/router (schemas giữ nguyên); migration documents_001; test_documents.py; requirements; DocumentsPanel.jsx và main.jsx. Sao lưu file cũ ở tmp/documents-handoff/original. Không reset/commit/push; repo hiện không có Git.
Trước merge: Huy cung cấp Auth CurrentUser, users ORM được đăng ký vào Base.metadata trước flush, users migration và down_revision; cung cấp detach_document không commit và cập nhật runtime. Trang cùng Huy chốt CSRF frontend và test Sessions thật. Các nhánh không sửa trực tiếp repository của nhau.
Giới hạn cần ưu tiên tiếp: phục hồi .deleting/mồ côi sau crash; streaming/range cho đọc PDF; giới hạn request trước multipart parser ở proxy; ổn định pagination khi có thay đổi; UI phân trang; kiểm tra vulnerability frontend. Chỉ dùng phiên bản hiện tại trong phạm vi demo có kiểm soát sau tích hợp.
Bài trình bày 3–5 phút: Em phụ trách Documents, tức quản lý PDF để người học đọc trong phiên. Em tách file khỏi database: file ở kho lưu trữ, DB lưu thông tin và quyền sở hữu. Thiết kế theo Router, Service, Repository; storage xử lý file riêng nên có thể kiểm thử từng phần.
Khi upload, hệ thống đọc theo khối, giới hạn dung lượng, kiểm tra PDF bằng parser và đếm trang. Tên file lưu do hệ thống sinh, không dùng đường dẫn người dùng gửi. SHA256 giúp nhận ra nội dung trùng dù đổi tên. Unique theo owner và hash đảm bảo mỗi người có thư viện riêng, kể cả hai request đến cùng lúc.
Mỗi thao tác đều dùng user.id từ Auth để tìm tài liệu. Không tồn tại và sai owner cùng trả 404. API chỉ đưa metadata cần hiển thị, không đưa đường dẫn nội bộ. Khi đọc, hệ thống kiểm tra quyền rồi mới trả PDF.
Khi xóa, Documents cần Sessions gỡ liên kết và tăng version trong cùng transaction. File chuyển tạm sang .deleting, rollback thì khôi phục; commit xong mới xóa vật lý. Em cũng ghi rõ giới hạn là database và filesystem không thể commit nguyên tử khi mất điện.
Em đã chạy 16 test toàn backend, gồm upload hợp lệ, lỗi PDF, quyền, dedup đồng thời, rollback và migration; build frontend thành công. Auth và Sessions hiện là khung nên test dùng fixture, chưa khẳng định toàn luồng production hoàn tất. Khi ghép nhóm, em cần Huy cung cấp identity, bảng user và hook Sessions; sau đó sẽ chạy demo đăng nhập và phiên học thật.
Câu hỏi: Vì sao tách metadata/file? Để DB nhẹ, query quyền/danh sách rõ và file phục vụ riêng. SHA256 làm gì? So sánh nội dung, không phụ thuộc tên. Vì sao theo owner? Không chia sẻ tài liệu hay metadata giữa user ngoài ý muốn.
Kiểm tra quyền ở đâu? Service truy vấn cả id và owner_id qua repository; router nhận identity từ dependency Auth. DB lỗi sau lưu file? Rollback rồi dọn file đã tạo; test đã mô phỏng commit lỗi. Xóa ảnh hưởng phiên? Hook Sessions clear document_id và tăng state_version, giữ phiên; hiện kiểm chứng bằng stub. Có chống mất điện tuyệt đối không? Chưa; cần đối soát và phục hồi kho file, đã ghi giới hạn.
Kết luận bàn giao: phần Documents đã có triển khai và test độc lập; còn điều kiện ghép Auth/Sessions/migration/CSRF. Không dùng số test pass để thay thế chứng minh tích hợp production.

## Tích hợp trang học 24/11/2026
DocumentsPanel dùng chung thư viện và chọn/gắn PDF trong StudyPanel. Upload và gắn tách riêng, lỗi gắn giữ PDF để thử lại. Tab thư viện đọc /usage.session_count trước xác nhận xóa; trang học chỉ gỡ liên kết. PdfViewer tối thiểu native iframe/blob, mở tab riêng, tải/lỗi/cleanup; chưa thay read_bytes hoặc làm range/zoom nâng cao. Xem study-flow-handoff.md.


## Phục vụ PDF — 24/11/2026 (thay phần read_bytes cũ)
FastAPI 0.115.12 / Starlette 0.46.2 thực tế, không nâng dependency. Owner check trước khi lấy đường dẫn nội bộ; path chặn traversal, symlink và Windows ADS. File thường thiếu/không đọc được trả 503 không lộ kho. OwnedPdfResponse dùng FileResponse 64 KiB/chunk, inline tên UTF-8, application/pdf, private/no-store, nosniff. Hoãn response.start đến body đầu tiên để lỗi open sau stat vẫn trả 503. Lỗi I/O sau khi đã gửi body làm kết nối thất bại; người đọc phải thử lại. Kho phải do ứng dụng quản lý, không hỗ trợ tiến trình ngoài thay symlink/file giữa các bước.
Đã thử request ASGI thật: full 200 đúng bytes; single/prefix/open-ended/suffix Range 206 đúng bytes, Content-Range/Length; malformed 400; vượt EOF 416; If-Range ETag/date khớp 206, không khớp full 200; Range sai owner 404, không auth 401. 17 test Documents pass. Test cấm Path.read_bytes khi GET. Chưa benchmark RAM, không khẳng định multi-range liên trình duyệt. PdfViewer vẫn fetch blob toàn bộ: RAM client chưa giảm.


## Xóa nhất quán — 24/11/2026
Gỡ khỏi phiên dùng Sessions DELETE, giữ file và phiên khác. Xóa thư viện lấy usage.session_count trước confirm; count chỉ là ảnh chụp tại thời điểm kiểm tra, không gửi làm điều kiện DELETE. Usage lỗi/hủy không gọi DELETE; khóa thao tác trong lúc xử lý. Backend dùng detach hook sẵn có, cùng transaction xóa metadata; gỡ toàn bộ liên kết kể cả completed/cancelled. Active document được clear và tăng version đúng quy tắc hook; phiên chỉ có liên kết không-active không tăng version. Không sửa hook/repository, tài khoản/khảo sát/PDF khác giữ nguyên.
File đổi tên không ghi đè .deleting có sẵn. Trên Windows rename đang bị reader giữ có thể thất bại: rollback, trả DOCUMENT_FILE_BUSY 409 để thử lại. Trên POSIX dùng hard-link độc quyền rồi unlink nguồn (filesystem cần hỗ trợ hard-link); crash giữa hai bước tạo conflict có thể đối soát. Không khẳng định khóa đọc/xóa liên tiến trình hoặc transaction nguyên tử giữa SQLite/filesystem.
Lỗi DB: rollback, đọc lại metadata trước compensation để tránh khôi phục nhầm sau commit đã thành công nhưng mất acknowledgement. Còn metadata thì restore không ghi đè; restore lỗi giữ .deleting, báo DOCUMENT_RECOVERY_REQUIRED. Không xác minh được outcome thì báo DOCUMENT_DELETE_OUTCOME_UNKNOWN, yêu cầu refresh/đối soát, không đoán thành công. Sau commit, unlink lỗi trả 503 DOCUMENT_CLEANUP_PENDING với details.deletion_committed=true; UI vẫn gỡ mục khỏi danh sách, thông báo đúng trạng thái và tải lại. File .deleting được giữ cho maintenance.
StudyPanel nhận sự kiện cùng tab; giữa các tab không realtime, dùng focus hoặc poll 15 giây (trừ lúc đang xử lý/pending command), hoặc nút Cập nhật phiên. Khi snapshot không còn active PDF, viewer unmount, abort fetch và revoke blob URL. Tab PDF riêng đã tải nội dung không thể bị thu hồi bytes đã nhận. Không tự xóa PDF khi upload thành công nhưng attach lỗi.
Kiểm thử bổ sung: request qua socket Uvicorn/Vite/Edge xác nhận full/Range đúng byte; ASGI instrument read cho file >200 KB, mọi read <=64 KiB và cấm read_bytes. Test xóa kiểm tra rename lỗi, commit rollback, commit đã thành công nhưng lỗi ACK, compensation lỗi, unlink sau commit lỗi, conflict giữ bằng chứng, phiên terminal và khảo sát còn nguyên, usage tăng từ 1 lên 3 vẫn xóa hết liên kết. Browser kiểm tra usage lỗi/hủy, quyền/conflict, xóa khi đọc và khi tải chậm, cleanup đã commit. Lỗi hệ điều hành dùng injection; chưa thử mất điện thật.


## Maintenance và xác nhận cuối
Công cụ local mới: `backend/app/modules/documents/maintenance.py`. Hướng dẫn đầy đủ: [documents-maintenance.md](documents-maintenance.md). Mặc định report-only; apply chọn restore/quarantine cụ thể, yêu cầu offline confirmation và PID đã dừng. DB luôn read-only, không purge file. Restore kiểm tra hash/size, không ghi đè; mồ côi và part đủ điều kiện được cách ly giữ bytes.
Kiểm tra thêm: chuẩn hóa Content-Range lỗi 416 thành `bytes */N` vì Starlette 0.46.2 mặc định thiếu unit. Ca Windows mở file thật rồi DELETE xác nhận 409 và metadata còn, đóng reader rồi DELETE 204. Regression toàn bộ 82 passed trước bổ sung header/test Windows cuối; sau bổ sung chạy lại toàn Documents/maintenance 37 passed (0 skipped), browser ca xóa/Range 1 passed. Trước đó toàn bộ browser 8 passed, hai ca xóa chạy lại sau bổ sung 403/409 đều passed; unit frontend 7 passed, build passed. Không cộng các lần chạy có test trùng nhau thành tổng pass giả. Có 1 warning deprecation AnyIO BlockingPortal từ Starlette TestClient.
Không thay đổi DB/PDF thật bằng thao tác của task này; không migrate, không maintenance apply trên kho thật; không dừng/khởi động dịch vụ thật. DB thật đang bị giữ nên không xác nhận hash bất biến; metadata/schema backup cũ không được coi là hiện trạng mới. Các fixture và báo cáo test chỉ ở thư mục tạm hoặc data/study-flow-tests đã ignore.


## 09/12/2026 — BE vị trí đọc theo phiên–PDF

Thêm GET/PUT /api/v1/sessions/{sid}/documents/{did}/position; page/zoom lưu riêng theo liên kết, không thay Document schema.
Dùng FK composite cascade nên giữ transaction/compensation xóa file hiện tại; không sửa Reports hoặc file storage.
Viewer native chưa tự đọc/gửi page/zoom; FE integration nằm ngoài thay đổi.
Hợp đồng, migration và kiểm thử: [pdf-reading-position-handoff.md](pdf-reading-position-handoff.md).
