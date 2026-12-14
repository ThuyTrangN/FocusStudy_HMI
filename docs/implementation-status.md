# Trạng thái code main — 14/12/2026

Đã đối chiếu main `fb5da97`: Vision head/gaze, Calibration API, nhận biết hành vi theo thời gian, Support prompt/shown/feedback/rating, UI camera/hiệu chỉnh và nguồn Reports đã được tích hợp. Cả A/B có lời nhắc nền; chỉ B hoãn nhóm nhìn xuống 3 phút sau taking_notes. Không dùng các mô tả stub/501/not_integrated lịch sử bên dưới làm kết luận cho main hiện tại.

Xem [đối chiếu góp ý và kế hoạch hoàn thiện](review-plan-feedback-20261214.md) để biết phần đã có, phần còn cần kiểm chứng/bổ sung, nguồn code và phân công đề xuất. Lần rà soát này không chạy lại test/webcam và không chứng nhận hiệu quả nghiên cứu. Những bảng nghiệm thu dưới đây chỉ có giá trị tại mốc ghi nhận của chúng.

---

# Cập nhật nghiệm thu — 24/11/2026

Nền tích hợp và admin đã có; xem bảng kiểm chứng thay vì suy từ ghi chú stub ở các mốc cũ.

Nguồn trạng thái hiện tại: [Nghiệm thu tích hợp cuối](final-acceptance.md), gồm kết quả thực chạy, DB thật giữ nguyên, commit và giới hạn. Các mục bên dưới là **nhật ký bàn giao theo mốc lịch sử**; nhận định chưa có admin, read_bytes hoặc chưa commit chỉ áp dụng tại mốc tương ứng, không thay thế bảng nghiệm thu mới.

---

# Luồng học chung — 24/11/2026

Mốc nền đã kiểm tra: nhánh Trang, commit 738329d (đã tích hợp be1). Working tree triển khai frontend chưa commit. Backend/schema không thay đổi trong đợt này.

- Đăng nhập/khôi phục qua /auth/me giữ user và role; logout/401 xóa phiên và state UI. sessionStorage chỉ giữ gợi ý session_id, xác minh lại qua backend khi refresh.
- StudyPanel dùng cùng session_id với Evaluation, snapshot backend điều khiển vòng đời/timer. Tạo phiên thường là thao tác explicit, condition A; phiên Evaluation giữ evaluation_id/condition từ API.
- Evaluation mở đúng phiên sau tạo hoặc mở lại; kết thúc chuyển đến khảo sát đúng phiên. pair_complete/final_submitted do backend quyết định. Reports mở đúng phiên từ trang học.
- Gắn/gỡ/chọn nhiều PDF qua API Huy; DocumentsPanel tái sử dụng trong trang học. Upload thành công/gắn thất bại giữ PDF và cho thử lại. Xóa toàn thư viện chỉ ở tab thư viện, đọc session_count và xác nhận trước.
- Vùng đọc tối thiểu dùng blob có kiểm tra quyền + iframe native PDF, trạng thái tải/lỗi, retry và tab riêng. Điều khiển trang/zoom tùy trình duyệt; viewer nâng cao chưa làm. Backend vẫn read_bytes và client giữ toàn bộ blob; streaming/range là bước sau.
- Chưa có admin UI ở bản nền nên chưa tạo API/nav admin mới. Có role từ Auth, không suy ra quyền đọc PDF của người khác. Không mở camera/AI.

## Kiểm chứng thực chạy
- 56 backend tests pass trên DB/kho file tạm; 1 deprecation warning Starlette/AnyIO.
- Vite production build cuối đợt pass (31 modules); git diff --check không có lỗi whitespace.
- 7 frontend unit tests pass: JSON/multipart/CSRF/204, lỗi HTTP/non-JSON/AbortSignal, timer và formatter Reports.
- 6 Edge browser tests pass: A→B→SUS; phiên thường; upload-link failure/retry; command response lost và retry giữ payload; 409/401/403; sai owner; B-first hủy/thử lại; đổi nhanh tài liệu/phiên và bỏ response cũ.
- Browser kiểm tra 375×812 và 1440×1000 không tràn ngang, keyboard Enter/focus mở lệnh. Screenshot được xem trực tiếp. Chưa kiểm thử screen reader hoặc mọi trình duyệt/mobile native PDF renderer; screenshot iframe trong headless chưa chứng minh nội dung PDF native đã vẽ đầy đủ.
- Evidence: data/study-flow-tests/browser-results.json, backend-results.xml, study-375.png, study-1440.png. Thư mục này được Git bỏ qua, chỉ dùng dữ liệu test.
- DB thật data/study.sqlite3 giữ revision evaluation_001, SHA256 DC37B5D10BE9890C54DE49C532ED73CCA1DDDC33649ED038A13E71D0C84F15F3 như trước sửa. Không migrate DB thật. Kho PDF thật vẫn trống.

## Giới hạn backend cần giữ rõ
API PUT/DELETE nhiều PDF không nhận expected_state_version hoặc command ID; frontend dùng đúng API, khóa thao tác lặp và đọc lại snapshot/danh sách cùng version. Chưa bảo đảm optimistic concurrency giữa nhiều client cho các endpoint này. POST tạo phiên không có idempotency key; khi chưa rõ kết quả, UI yêu cầu tải lại thay vì tự retry. Cơ chế command của backend cũ chưa phân biệt action trong hash; frontend tạo ID riêng từng hành động và chỉ retry đúng payload/action.

Chi tiết và cách chạy test: [study-flow-handoff.md](study-flow-handoff.md).

---
Các mục dưới đây là lịch sử trước đợt này, không thay thế trạng thái 24/11 ở trên.

# Evaluation pilot trên nhánh Trang

Đã triển khai API, migration, kiểm thử và giao diện cho buổi A/B, khảo sát phiên và SUS. Hợp đồng technical-test, trạng thái pilot và giới hạn tích hợp được ghi trong [bàn giao Evaluation](evaluation-handoff.md).

# Cập nhật Reports ngày 21/11/2026

Reports đã triển khai trên nhánh Trang sau be1: thời gian/timeline Sessions thật, owner qua Auth, CSV và giao diện tiếng Việt. AI/Support có adapter contract và fixture test; nguồn production vẫn báo not_integrated. Evaluation đã có API, migration và giao diện pilot ở mục trên. Xem reports-handoff.md và evaluation-handoff.md để biết hợp đồng và giới hạn.

Nhánh origin/linh tại commit f7a3000 (bản local kiểm tra ngày 21/11/2026) đã có head adapter, VisionService head-only, lõi head calibration, demo webcam và test. Calibration REST service vẫn trả 501; VisionService chưa nối vào server để chạy xuyên suốt phiên học. Support policy còn là interface, các API prompt/shown/feedback/rating vẫn trả 501 trên bản đã kiểm tra. Phân công và đầu vào/đầu ra của luồng thông báo nằm trong module-ownership.md và contracts.md. Trạng thái này chỉ phản ánh commit đã kiểm tra; đối chiếu lại khi nhánh Linh/Kha cập nhật.

Bảng bên dưới là bản ghi trạng thái khung ban đầu, không phản ánh đầy đủ code hiện tại. Nhận định Auth/Sessions/Documents còn là stub đã lỗi thời; không dùng bảng này để kết luận tất cả module đã hoặc chưa nghiệm thu.

# Trạng thái khung
| Thành phần | Hiện tại |
|---|---|
| FastAPI, Swagger, SQLite, Alembic | Khởi động không cần model. Migration environment sẵn sàng, chưa có bảng nghiệp vụ. |
| GET /api/v1/health | Liveness. |
| GET /api/v1/models/status | Công khai trong giai đoạn khung, hai nhánh trả ready=false và reason=not_integrated. Khi Auth hoàn tất, áp dụng quyền như đặc tả. |
| REST nghiệp vụ | Swagger mô tả schema đích. Request hợp lệ trả 501 NOT_IMPLEMENTED. Request sai định dạng có thể trả 422. Auth dependency dừng thao tác, kể cả khi có cookie. |
| WebSocket | Origin được phép nhận error và close 1000. Origin khác bị từ chối trước accept. Chưa nhận frame, xác thực user hay phát signal. |
| Frontend | Trang trạng thái đọc health. Chưa có camera, timer hoặc màn hình nghiệp vụ. |
| Lưu trữ và AI | Chưa có thao tác dữ liệu người dùng, model, threshold hoặc kết quả suy luận. |

Thay placeholder theo từng use case sau khi có authorization, transaction và test tương ứng.
## Mốc chuẩn bị mở rộng Trang–Huy

| Phần | Đã xác minh trong code hiện tại | Việc tiếp theo |
|---|---|---|
| Documents | Thư viện theo owner, upload/list/search/read/delete; giao diện mở PDF ở tab riêng | Viewer trong trang học; chọn PDF cũ/tải mới cho phiên |
| Sessions–PDF | Một document_id hiện tại | Quan hệ nhiều PDF–phiên, migration và API liên kết do Huy chủ trì |
| Reports | Thời gian Sessions, timeline, CSV; sự kiện end vượt cutoff được cắt; nguồn AI/Support có availability | Bổ sung danh sách tài liệu và đường đọc admin khi hợp đồng sẵn sàng |
| Evaluation | Buổi A/B, khảo sát sau phiên, SUS và nhận xét cuối buổi; tạo buổi có idempotency qua evaluation_002 | Góp ý mở rộng theo questionnaire mới, API và UI admin |
| Auth/admin | Auth thật và kiểm tra owner; UI khôi phục cookie qua /auth/me | Vai trò admin và dependency quyền phía server |
| Tích hợp UI | Build đã đạt sau sửa ba lỗi; 45 test backend đạt trong lần kiểm tra trước | Chưa chạy browser regression chuỗi lưu → sửa chưa lưu → mở lại sau bản sửa form; cần bổ sung kiểm chứng |
| LLM | Chưa tích hợp | Tạm hoãn theo quyết định người dùng |

Hợp đồng mới ở contracts.md và database-design.md là đề xuất triển khai. Các chức năng nhiều PDF, viewer và admin ở bảng này vẫn đang ở bước thiết kế. Phân công đợt mở rộng chỉ giao Trang/Huy. Các nhận định về nhánh AI bên dưới giới hạn ở commit đã kiểm tra. Sau mỗi lần triển khai, cập nhật trạng thái theo test thực chạy, ghi phần còn chờ và migration head.


## 24/11/2026 — PDF streaming và xóa/phục hồi (đợt nối tiếp)
- Nền be1 738329d đã nằm trong Trang; tách commit nền shared-study 89d8787 sau 56 backend / 7 unit / 6 browser pass và build pass. Không đưa AGENTS.md hay dữ liệu vào commit.
- PDF: FileResponse 64 KiB, owner/404 giữ nguyên, inline UTF-8 và private/no-store/nosniff. Range đúng byte đã thử ASGI và HTTP socket, không nâng dependency. Không dùng read_bytes trong GET production; client vẫn blob nên chưa giảm RAM trình duyệt.
- Xóa: usage sampled + confirm, detach transaction hiện có, không overwrite .deleting, compensation kiểm tra outcome commit; UI nhận deletion_committed và refresh viewer theo snapshot. Không thay schema hay API Evaluation/admin.
- Regression toàn backend hiện chạy 79 pass (gồm 7 test maintenance đang hoàn thiện), 1 warning deprecation AnyIO/Starlette; frontend unit 7 pass; browser toàn bộ 8 pass. Các test lỗi file/DB dùng injection, không thử phá kho thật. Kết quả chốt maintenance ghi bổ sung bên dưới.
- Không sửa DB/PDF thật, migrate, dừng dịch vụ thật, push hoặc deploy. DB thật đang được dùng; không khẳng định hash/schema hiện tại giống backup cũ.


### Chốt bước kho PDF
- Maintenance local đã hoàn thiện; tài liệu documents-maintenance.md ghi rõ offline operator confirmation + kiểm tra PID, không tự phát hiện mọi worker, không dùng lock giả. Report mặc định; restore hash/size; quarantine không xóa vĩnh viễn; phát hiện missing/conflict/invalid/old part.
- Toàn backend: **82 pass** (báo cáo data/study-flow-tests/pdf-storage-backend.xml). Sau sửa header 416 và thêm Windows live-reader test: **37 test Documents/maintenance pass**, không skip. Không chạy lại toàn bộ 83 ca sau chỉnh sửa nhỏ cuối; phần còn lại đã pass trong lượt 82.
- Frontend: **7 unit pass**, **8 browser pass** toàn suite; sau thêm 403/409 chạy lại **2 browser pass**, sau chuẩn hóa 416 chạy lại **1 browser pass**. Build frontend pass. Browser dùng Edge headless, DB/PDF riêng, kiểm tra viewer mount/unmount và request bytes; không khẳng định nội dung render native PDF pixel-perfect trên mọi browser.
- Backend GET có chứng cứ read size <=64 KiB, không đo/khẳng định số MB RAM tiết kiệm; browser blob vẫn full file. Windows reader/delete được kiểm tra thật; lỗi commit/rename/restore/unlink khác dùng injection. POSIX helper có thiết kế nhưng chưa chạy OS POSIX; crash mất điện thực chưa thử.
- Commit nền 89d8787; streaming 334e133; xóa 274a774; maintenance/edge cases ở commit kế tiếp. Không commit dữ liệu, cấu hình cá nhân hoặc AGENTS.md; không push/deploy.


## 24/11/2026 — Khảo sát mới, consent và lịch sử sửa
**Đã triển khai và kiểm thử trên dữ liệu riêng; chưa nâng DB thật.** Nền Git bắt đầu 485146a, nhánh Trang, remote ThuyTrangN/FocusStudy_HMI; working tree trước task chỉ có AGENTS.md local, giữ nguyên ngoài commit.

- V1 giữ schema/payload/nhãn/thứ tự cũ. Thêm session-pilot-v2 (góp ý sau phiên) và sus-vi-pilot-v2 (ưu tiên cuối buổi), enum/null/limits/conditional được backend validate. Nội dung là đề xuất chưa nhóm duyệt nghiên cứu chính thức; frontend lấy chung questionnaires.json qua API, không tự sao nhãn khác.
- Consent participation-demo-v1: explicit checkbox, timestamp UTC server, hỗ trợ payload cũ không version và không backfill. Giữ protocol_version. Không có re-consent tự động, camera hoặc interaction producer mới.
- Current survey + revision atomic, BEGIN IMMEDIATE và PK theo target/revision. GET payload hiện tại + ETag; If-Match khác/không khớp →409; cùng nội dung no-op. Client cũ thiếu header vẫn LWW tuần tự, giữ lịch sử. Snapshot legacy trước lần ghi đè đầu tiên giữ raw payload, edited_at/editor null, captured_at riêng.
- Admin history tối thiểu /admin/sessions/{sid}/survey/history và /admin/evaluations/{eid}/survey/history, require_admin 401/403, cursor revision/limit. Không mở PDF admin hay dashboard. Cascade theo xóa study-data/session/SUS hiện có, giữ owner khác.
- Head mới evaluation_003 sau 0003_session_docs_admin. Migration additive nullable consent + hai bảng revision; không sửa revision cũ/generated columns, không stamp. Fresh và bản sao fixture v1 giữ dữ liệu/consent nguyên vẹn; integrity_check=ok, foreign_key_check=[]; không thử trên DB thật.
- Backend **107 passed**, 1 warning AnyIO BlockingPortal từ Starlette; báo cáo `data/study-flow-tests/evaluation-versioned-backend.xml` (ignored). Test mới 24 ca schema/API/concurrency/rollback/migration. Frontend **7 unit passed**, **11 browser passed**, **build passed**. Edge dùng server 8001/Vite 8083 và kho test tự tạo; không reuse dịch vụ thật. JSON/screenshot ở data/study-flow-tests, không commit.
- Đã xem ảnh v2 375px/1440px và kiểm tra không tràn ngang/focus Enter. Browser kiểm tra v1→v2 explicit, legacy/new consent, conditional scores, không lưu/mở lại, ETag conflict, committed-response-lost retry, 422/catalogue retry và response buổi cũ; toàn A/B→hai survey→SUS vẫn pass.
- Chưa kiểm chứng tải cao, nhiều backend host/DB engine khác SQLite, crash mất điện hoặc thử người tham gia thật. Chưa có UI admin history/re-consent. Client cũ không If-Match chưa có chống lost update ở UI (revision giữ nội dung thay thế).
- File backend: evaluation/{schemas,models,repository,service,router}.py; mới questionnaires.py/json, migration evaluation_003_feedback_history.py và test_versioned_surveys.py. Frontend: EvaluationPanel.jsx/useApiScope.js, mới Questionnaire.jsx, mở rộng study-flow.spec.js. Docs: evaluation-versioning, evaluation-handoff, contracts, database-design, study-flow-handoff và file này.
- Commit backend 556b01d; UI/test/docs ở commit kế tiếp. Không sửa/commit AGENTS.md, cấu hình cá nhân, DB/PDF, backup, screenshot hay log. Không migrate thật, push/deploy hoặc khởi động lại dịch vụ thật.


## 24/11/2026 — Admin Evaluation và SUS: backend
Nền 13dadae, đúng Trang tại D:/Trang/HMI và remote ThuyTrangN/FocusStudy_HMI; ban đầu chỉ AGENTS.md local untracked. Đã thêm admin read API, filter/cursor/snapshot giới hạn, tiến độ chung, SUS và CSV an toàn; tái sử dụng history v1/v2/consent. Toàn backend 138 passed, 1 warning AnyIO/Starlette. Không đổi schema (evaluation_003), DB/PDF thật, không migrate/push/deploy. Hợp đồng và giới hạn: [admin-evaluation-handoff.md](admin-evaluation-handoff.md).


### Chốt UI admin/SUS
- Có trang Quản trị buổi thử theo /auth/me.role, danh sách/filter/trang tiếp, tiến độ và lần hủy/thử lại, v1/v2/consent/history, SUS theo version và CSV. Không có quyền PDF riêng tư, grant API hoặc thao tác sửa câu trả lời.
- 138 backend pass; 7 frontend unit pass; 13 browser Edge pass toàn suite; build pass. Đã xem mobile375/desktop1440, keyboard, HTMLtext, SUS0, legacy snapshot và thu hồi quyền. Lượt browser đầu có lỗi fixture trùng mã, đã sửa fixture và chạy lại toàn bộ pass.
- Poll summary15s/focus kiểm tra quyền; chi tiết/history tải lại explicit, không realtime. 1.000 buổi/5.000 phiên tối đa, vượt cap trả422; cursor đổi dữ liệu trả409. Các giới hạn snapshot và nội dung v2 chưa duyệt ghi trong admin-evaluation-handoff.md.
- File backend: main.py, evaluation/{admin_router,admin_service,calculations,repository,schemas,service,router}.py, reports/export.py, test_admin.py. Frontend: AdminEvaluationPanel.jsx, main.jsx, style.css, study-flow.spec.js và admin_fixture.py. Docs: admin-evaluation-handoff, evaluation-handoff, contracts và implementation-status.
- DB/PDF thật giữ nguyên; không migration, cấp role thật, push/deploy. AGENTS.md giữ local không commit. Một commit tính năng đồng bộ API/UI/test/docs, hash bàn giao cuối; revert commit để hoàn tác code, không downgrade DB.

Kiểm tra cuối: sau siết cursor sai kiểu, 31 test admin/SUS pass lại; sau chỉnh nhãn helpfulness null, 2 browser admin pass lại và build pass. Toàn regression trước đó 138 backend/13 browser pass. Hai server test 8001/8083 đã dừng sau runner.


## 24/11/2026 — Reports và thu tương tác đúng phạm vi

Nền f452812, D:/Trang/HMI, nhánh Trang, remote ThuyTrangN/FocusStudy_HMI. Trước sửa chỉ AGENTS.md untracked; giữ nguyên ngoài commit. Các bước admin/v1-v2/consent/history đã có trong code; PDF có liên kết hiện tại, chưa có lịch sử đọc.

- Đã sửa lỗi cursor Reports có as_of nhưng không truyền vào load. Trang đầu report→events dùng chung cutoff/state_version; trang sau giữ mốc trong cursor. Phiên đổi trả409 và UI tải lại. Final/CSV dùng ended_at. Event end vượt cutoff giữ cắt đúng; nguồn còn mở chiếu end=cutoff với source_end_open. Validation producer sai và union/intersection giữ nguyên.
- Reports/API/UI/CSV có PDF hiện còn liên kết, owner đúng, documents_queried_at riêng; không giả lịch sử/thời lượng từng PDF. Xóa PDF không mất thời gian/khảo sát. Availability/null/0 và CSV sanitizer giữ nguyên. Formatter dưới1giây phân biệt0 thật.
- useInteractionTracking **tắt production**, không listener/buffer/request/storage; có trạng thái UI và giới hạn iframe. participation-demo-v1 là thông báo có điều kiện, chưa chốt phép đo/đường xác nhận lại-rút consent. Không sửa văn bản/version/protocol cũ. Chi tiết đã xác minh và thiết kế đề xuất (chưa bật) trong interaction-tracking-scope.md. Không tuyên bố batching/retry collector đã triển khai.
- Kiểm thử: 144 backend pass (16 Reports, tăng6 ca), 1 warning dependency AnyIO/Starlette; 9 frontend unit pass; build pass. Browser Edge: toàn15 ca pass, sau bổ sung ca response Reports cũ/409 chạy riêng1 pass (16 ca khác nhau đã pass). Sau chỉnh formatter chạy lại browser Reports; kết quả bổ sung dưới. Đã xem ảnh375/1440, keyboard/focus, CSV download, list PDF sau xóa, tracker tắt cả legacy/versioned Evaluation và phiên thường. Lượt đầu test mới dùng sai label upload, sửa locator rồi chạy toàn15 pass; không đổi sản phẩm để né test.
- Backend files: reports/{service,repository,schemas,router}.py, tests/reports/{test_reports,test_linked_documents}.py. Frontend: ReportsPanel.jsx, reportView.js/test, StudyPanel.jsx, useInteractionTracking.js/test, tests/study-flow.spec.js. Docs: reports-handoff, interaction-tracking-scope, evaluation-handoff, study-flow-handoff, contracts và file này.
- Không có migration (head evaluation_003), không sửa DB/PDF thật, cấp role thật, thu người dùng thật, push/deploy. Dữ liệu/screenshot/log test ignored, không commit. Chưa test collector active/retry/bufferfull vì đang tắt; chưa nối AI/Support hay lịch sử PDF; provider đến muộn chưa có snapshot lịch sử bất biến. Không benchmark log rất lớn.

Chốt kiểm tra: browser Reports sau sửa formatter pass1/1; unit9/9 và build pass. Đóng một commit nhất quán gồm Reports, trạng thái tracking tắt, test/docs. Hash xem bàn giao cuối hoặc git log. Hoàn tác code bằng git revert <hash-reports-tracking-off> trên working tree an toàn; không downgrade schema và không reset/clean.
