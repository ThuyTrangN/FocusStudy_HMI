# Cập nhật nghiệm thu — 24/11/2026

Luồng cùng phiên A/B → PDF → khảo sát → SUS → admin/Reports đã chạy trên fixture; giới hạn native viewer còn mở.

Nguồn trạng thái hiện tại: [Nghiệm thu tích hợp cuối](final-acceptance.md), gồm kết quả thực chạy, DB thật giữ nguyên, commit và giới hạn. Các mục bên dưới là **nhật ký bàn giao theo mốc lịch sử**; nhận định chưa có admin, read_bytes hoặc chưa commit chỉ áp dụng tại mốc tương ứng, không thay thế bảng nghiệm thu mới.

---

# Bàn giao luồng học chung — 24/11/2026

## Phạm vi và nền
Repo D:/Trang/HMI, nhánh Trang, nền 738329d. Đã đọc AGENTS.md, bàn giao nhiều PDF/Auth, Evaluation/Reports và demo local FocusStudy_source trên ổ D. Không thay schema/backend hoặc DB thật; không commit/push/deploy.

## File
- api.js: helper JSON/FormData, cookie same-origin, CSRF, 204/blob/raw response, lỗi có status/kind/code/details, AbortSignal; không retry tự động.
- useApiScope.js: AbortController theo vòng đời panel.
- main.jsx/AuthMenu.jsx: /auth/me sau login, user/role, logout, 401, điều hướng và session_id gợi ý đã xác minh.
- StudyPanel.jsx/sessionView.js: snapshot canonical, list/create explicit, commands, timer, PDF và callbacks Evaluation/Reports.
- DocumentsPanel.jsx: cùng thư viện cho trang học và tab riêng, pagination, upload/link riêng, retry liên kết. Xóa thư viện lấy usage rồi xác nhận; trang học chỉ gỡ liên kết.
- PdfViewer.jsx: native iframe PDF từ blob tải có auth, cleanup object URL/request, mở tab riêng; chưa có viewer nâng cao.
- EvaluationPanel.jsx: giữ khảo sát v1/SUS và rule backend; bỏ điều khiển phiên trùng, mở StudyPanel bằng response id; survey đúng sid khi trở lại từ completed.
- ReportsPanel.jsx: helper chung, initialSessionId, cleanup và báo cáo đúng phiên. reportView.js/reportView.test.js chỉ định dạng code.
- style.css/study-flow-design.md: ivory/teal/mint theo demo, card và reading surface responsive, focus/disabled/loading/error.
- playwright.config.js/tests/start_backend.py/tests/study-flow.spec.js: server/DB test độc lập; package/lock thêm Playwright. vite.config.js hỗ trợ FOCUSSTUDY_API_PROXY cho test, mặc định localhost:8000 giữ nguyên.

## Luồng
Auth → danh sách hoặc tạo phiên → StudyPanel(sid) → Documents upload/link/select → đọc → finish → nếu có evaluation_id: callback mở Evaluation đúng buổi và khảo sát sid → backend mở lượt tiếp theo → đủ cặp và hai khảo sát mới mở SUS. Phiên thường không có yêu cầu khảo sát.
Chuyển tab/remount không POST tạo phiên. sessionStorage chỉ chứa ID phiên, không token/cookie/câu trả lời. Logout/401 unmount panel, abort requests và clear ID.
Snapshot và danh sách tài liệu đọc cùng state_version; nếu thay đổi liên tục, báo conflict. Timer cộng monotonic elapsed vào active_ms khi running, không tự ghi thời lượng/chuyển trạng thái. Poll 15s và focus đồng bộ; cleanup timer/listener khi rời trang.
Lệnh mới GET snapshot trước, tạo event_id; mất response thì hiển thị retry dùng cùng ID/body/action. 409 refresh rồi báo, không tự thực hiện lệnh với version mới.

## Hợp đồng dùng thực tế
- CSRF mặc định csrf_token / X-CSRF-Token theo Settings. Nếu deployment đổi tên, build frontend với VITE_CSRF_COOKIE_NAME/VITE_CSRF_HEADER_NAME tương ứng.
- GET /sessions/{sid}/documents trả items[{document_id,linked_at}], active_document_id, state_version; metadata tên file lấy /documents/{did}.
- PUT/DELETE /sessions/{sid}/documents/{did}, PUT /sessions/{sid}/active-document/{did}: không body, không invent command/version fields. Terminal khóa sửa tài liệu.
- /documents/{did}/usage trả session_count, không dùng linked_session_count trong đề xuất cũ.
- GET /auth/me giữ role nhưng admin không có quyền PDF khác owner theo suy đoán frontend.
- Chưa có API/UI admin Evaluation mới trong đợt này; câu hỏi/consent cũ giữ nguyên.

## Chạy kiểm thử trên Windows
Từ D:/Trang/HMI, dùng Node/npm và .venv đã có dependencies backend:
```powershell
npm --prefix frontend test
npm --prefix frontend run build
npm --prefix frontend run test:browser
```
Browser suite yêu cầu Microsoft Edge đã cài. Tự khởi tạo DB mới bằng migration head tại data/study-flow-tests/<timestamp>, kho documents/models riêng, backend 8001, Vite 8083; không reuse dịch vụ có sẵn. Playwright dừng server do suite khởi động sau chạy. Báo cáo JSON, XML backend và screenshots nằm trong data/study-flow-tests, được ignore.
Test cố ý chặn response ở client để kiểm tra 403/409/network và request bị trì hoãn; không giả dữ liệu AI. Luồng A/B và PDF dùng API/DB thật trong môi trường thử.
Backend regression đã chạy với FOCUSSTUDY_DB/FOCUSSTUDY_DOCS/FOCUSSTUDY_MODELS trỏ thư mục test và pytest --basetemp riêng.

## Kết quả và giới hạn
56 backend tests, 7 frontend unit tests, 6 browser tests pass. Build phải chạy lại sau thay đổi; kết quả cuối ghi implementation-status.md. Browser có keyboard Enter, focus và layout 375/1440. Native iframe PDF đã kiểm tra request/auth, mount, đổi tài liệu/cleanup và fallback; không khẳng định native PDF toolbar/rendering đồng nhất trên mọi browser. Vẫn cần viewer có kiểm soát trang/zoom và tối ưu streaming.
DB thật còn evaluation_001; muốn chạy app mới với dữ liệu thật cần bước migration được cho phép riêng. Đợt này không sửa dữ liệu thật, không làm admin/góp ý version mới.


## Nối tiếp PDF/xóa — 24/11/2026
Đường backend PDF đã chuyển sang FileResponse 64 KiB và kiểm chứng Range; viewer vẫn blob toàn bộ ở client. Thư viện xác nhận số phiên tại thời điểm GET usage và xử lý deletion_committed riêng. Trang học refresh focus/15s/nút cập nhật, unmount viewer khi PDF bị xóa; không có thông báo realtime giữa tab. Xem documents-handoff.md về transaction, phục hồi và giới hạn đồng thời.
Ghi chú dữ liệu: thông tin revision evaluation_001 ở bàn giao trước là kết quả thời điểm trước, không phải xác nhận schema hiện tại. Đợt này DB thật đang được sử dụng và kho đã có PDF; không migrate, không chạy maintenance trên kho thật.

Maintenance đã có CLI riêng; xem documents-maintenance.md. Nó không chạy từ UI, không tự sửa khi startup, không thay quy tắc A/B/khảo sát. Kết quả cuối và giới hạn được ghi tại implementation-status.md. Viewer vẫn dùng blob; gỡ khỏi phiên giữ thư viện, xóa toàn thư viện xử lý mọi liên kết hiện có.


## Khảo sát mới, consent và lịch sử — 24/11/2026
Luồng StudyPanel → Evaluation vẫn dùng đúng session/evaluation và backend pair_complete. Chỉ phần form thay đổi: bản đã lưu mở theo version thực, mới dùng v2 đề xuất; v1 chỉ nâng khi bấm nút. Bốn câu cũ/mười SUS giữ nguyên. Không áp khảo sát cho phiên thường.
EvaluationPanel nhận catalogue authenticated từ backend, consent chủ động có version/thời điểm server. Legacy không backfill và hiển thị đúng thông tin thiếu. useApiScope bổ sung tùy chọn raw Response để đọc ETag, vẫn dùng api.js cookie/CSRF/AbortSignal chung. Reopen form GET bản DB; save If-Match chống ghi đè, no-op/retry không tạo revision thừa. Khi đổi buổi, form cũ bị bỏ; request muộn không thay bản buổi mới. Không tự thu interaction/camera.
History hiện chỉ có API admin được require_admin bảo vệ, chưa có dashboard. Xem evaluation-versioning.md về migration evaluation_003, snapshot legacy, phạm vi cascade và đề xuất câu hỏi chưa được nhóm duyệt. Kết quả: 107 backend / 7 unit / 11 browser pass và build pass; mobile/desktop/focus đã kiểm chứng, dữ liệu thật không bị task này ghi.


## 24/11/2026 — Reports cùng cutoff; tracker chưa bật

StudyPanel → Reports vẫn cùng session_id. ReportsPanel lấy report trước, truyền as_of/state_version sang events; pages sau giữ cursor cutoff,409 yêu cầu tải lại. Đổi phiên hủy request/bỏ response cũ. Thêm mục “Tài liệu hiện còn liên kết” theo DB tại truy vấn, không phải lịch sử đọc. CSV final có cùng ended_at, nhưng danh sách PDF có thể đổi khi tải sau. Availability nguồn chưa tích hợp không giả0; dưới1giây hiển thị rõ.

StudyPanel thêm visibilitychange: khi tab visible đồng bộ snapshot theo cơ chế hiện có, không tự đổi lifecycle. useInteractionTracking chỉ trạng thái tắt, không lắng nghe thao tác/batch hay lưu dữ liệu; thông báo giới hạn iframe/tab riêng. Cả Evaluation legacy/versioned và phiên thường không thu tự động; điều kiện chờ trong interaction-tracking-scope.md. Không thay điều khiển phiên/khảo sát. Tests dùng fixture riêng, toàn15 browser pass +1 ca Reports bổ sung pass; không thu người dùng thật.
