# Nghiệm thu tích hợp FocusStudy — 24/11/2026

## Phạm vi và kết luận

Đúng D:/Trang/HMI, nhánh Trang, origin https://github.com/ThuyTrangN/FocusStudy_HMI.git. Nền cb4025a; ancestor 738329d đã tích hợp be1 được kiểm tra bằng Git, không fetch/merge. AGENTS.md local giữ nguyên, không stage. Không thao tác project C:, không push/deploy.

**Sẵn sàng demo có kiểm soát trên DB thử đã nâng head; chưa nghiệm thu toàn bộ yêu cầu viewer và chưa sẵn sàng thu nghiên cứu chính thức.** Không chạy code hiện tại với DB thật còn revision0003 trước một đợt nâng cấp riêng được cho phép.

| Nhóm | Có trong code / bằng chứng thực chạy | Chưa hoàn thành hoặc bị chặn |
|---|---|---|
| Backend be1, migration | Ancestry đã kiểm tra; DB rỗng, bản sao DB local, fixture v1 nâng head; integrity/FK và giữ dữ liệu đạt | DB thật giữ nguyên0003, chưa nâng cấp |
| Thư viện/nhiều PDF/viewer | Phân trang, owner, FileResponse, Range đúng byte; upload/gắn/chọn/retry; PDF chữ3trang, tab riêng và terminal khóa sửa | Viewer native/blob; chưa có điều khiển trang/zoom riêng. Mobile375px crop nội dung PDF; invalid page/zoom/selection và race page/zoom chưa nghiệm thu |
| Gỡ/xóa/phục hồi | Tests transaction/compensation, detach/active/version, usage snapshot; browser xóa/retry; maintenance dry-run/apply fixture | Không chạy maintenance apply trên kho thật; giới hạn race Windows theo documents handoff vẫn áp dụng |
| Questionnaire/consent/history | V1/v2, consent server/legacy, atomic revisions/provenance; owner và A/B khảo sát được kiểm thử | Nội dung mới là demo, không tuyên bố nhóm đã duyệt để thu chính thức |
| Admin/SUS/CSV | require_admin,401/403, filter/detail/history, SUS, CSV; A/B tạo bằng UI tới admin cùng Evaluation thực chạy | Không cấp quyền đọc PDF khác owner; không đánh đồng lượt Evaluation với người duy nhất |
| Reports/tương tác | Cutoff/as_of, availability, PDF hiện còn liên kết; regression và browser đạt | Tracker chủ động tắt do phạm vi consent/định nghĩa đo chưa được chốt; AI/Support chưa tích hợp, không giả dữ liệu |

Viewer nâng cao là tiêu chí bắt buộc còn thiếu. Tracker chỉ được bật khi có hợp đồng consent/đo được duyệt; đây không phải lỗi để chữa bằng tự mở thu. Lịch sử đã có và đã thử, không dựng lịch sử đã mất.

## Dữ liệu thật và migration

Không thấy backend Python/listener project đang chạy ở đầu kiểm tra; Docker không có container. Không có override FOCUSSTUDY_DB/DOCS/MODELS của shell. Kho local được đối chiếu là data/study.sqlite3 và data/documents theo cấu hình mặc định. Compose định nghĩa volume riêng nhưng không có container đang dùng để xác nhận một runtime live. Không dừng dịch vụ project nào.

DB thật:225280bytes, revision0003_session_docs_admin, đã có Evaluation;2users,1document,1study_session,1evaluation,1session_document, chưa có surveys. integrity_check=ok, foreign_key_check=0. Kho PDF:1file/171158bytes. SHA256 DB trước/sau `28c5fb9d22bf72294262023fc41bc17f53e2926b0cc40a0adc742330b9f2ecd3`. Hash/mtime file DB, manifest hash/size/mtime PDF, schema, revision, counts và hash cấu hình đều giữ nguyên. Không in nội dung cá nhân hoặc bí mật.

SQLite backup API tạo source-copy.sqlite3 nhất quán (không copy bỏ WAL). Bản nâng cấp riêng trỏ trial-documents/trial-models, không ghi/xóa kho thật. fresh.sqlite3 và upgraded-copy.sqlite3 lên evaluation_003: integrity=ok/FK=0; mọi cột/hàng cũ được đối chiếu giữ nguyên, consent legacy không backfill version/time, không tạo history giả. Fixture migration v1 trong regression bảo toàn đáp án và generated columns. Head không đổi:

`0001_core_auth_sessions → documents_001 → evaluation_001 → evaluation_002 → 0003_session_docs_admin → evaluation_003`.

Tái hiện DB lịch sử0003 có parent documents_001 nhưng thiếu Evaluation: upgrade thông thường lỗi `no such table: evaluations`. Bổ sung công cụ **chỉ tạo bản sao mới**, kiểm tra schema/owner ambiguity, bổ sung đúng migration bị thiếu rồi upgrade head trên bản sao; không stamp hoặc sửa migration đã phát hành. Test WAL chứng minh giữ hàng đã commit trong WAL. Xem [quy trình và giới hạn](legacy-migration-copy.md). DB local hiện tại không thuộc biến thể thiếu Evaluation này.

## Kiểm thử thực chạy

Môi trường Windows/Edge qua Playwright; Python venv; FastAPI0.115.12,Starlette0.46.2,SQLAlchemy2.0.40,Alembic1.15.2,Pydantic2.11.4,pypdf7.1.0,pytest8.3.5; Node24.22.1/npm11.19.1.

| Lượt | Kết quả |
|---|---|
| Backend toàn bộ |146pass,0fail,0skip;39.694s;1warning StarletteTestClient/anyio BlockingPortal deprecated |
| Migration historical graph targeted sau bổ sung WAL |3pass,0fail,0skip;1.864s. Hai ca trùng trong lượt146; không cộng thành149 hoặc tuyên bố147 full |
| Frontend unit |9pass,0fail,0skip |
| Build Vite |Pass,34modules |
| Edge headless toàn bộ browser |17pass,0fail,0skip,0flaky;53.539s |
| Edge headed quan sát native |Một test multi-page chạy lại để quan sát, pass transport/luồng; không cộng các lượt lặp thành thêm ca độc lập |

Các lượt backend dùng env DB/docs/models tạm và pytest basetemp riêng. Lệnh từ repo (đặt FOCUSSTUDY_DB/DOCS/MODELS vào thư mục evidence thử trước):

```powershell
.\.venv\Scripts\python.exe -m pytest backend/tests -q --junitxml=<evidence>/backend.xml --basetemp=<evidence>/pytest
.\.venv\Scripts\python.exe -m pytest backend/tests/evaluation/test_legacy_graph.py -q --junitxml=<evidence>/legacy-copy.xml
# Từ frontend:
npm test
npm run build
npm run test:browser
# Quan sát native riêng, không phải bộ nghiệm thu native hoàn chỉnh:
$env:FOCUSSTUDY_NATIVE_OBSERVE='1'
npm run test:browser -- --headed -g 'multi-page PDF'
```

Browser config reuseExistingServer=false, backend8001/frontend8083; launcher tự tạo DB/docs/models/PDF fixture riêng và migrate chính DB thử. Cấp role admin bằng helper server test trên DB fixture, không có public grant API. Không dùng tài khoản/PDF thật. Sau chạy không còn listener8000/8001/8082/8083; Docker vẫn không có container. Không cần khôi phục dịch vụ project.

Browser mở rộng kiểm tra **cùng Evaluation** tạo qua UI: A/B → hai khảo sát → SUS → Reports → cấp role fixture → refresh/auth/me → admin lọc/xem SUS50 và CSV. Test khác bao phủ quyền, lỗi/race, phiên thường, refresh không tạo phiên, upload thành công/gắn thất bại giữ PDF, chọn lỗi chỉ retry chọn, xóa viewer active, consent/v1/v2 và admin history. HTTPRange được đối chiếu byte, EOF416 và If-Range cũ200; regression backend bao phủ owner/Range/headers và không read_bytes toàn bộ production.

## Bằng chứng hình ảnh và giới hạn

Layout375/768/1440 được chạy với assertions không tràn ngang app và screenshots. Đã mở xem ảnh native375/1440, admin768, Reports768, tab riêng và ảnh trang cuối. Headless native PDF chỉ hiện vùng xám dù HTTP/iframe pass. Edge headed có chữ trang đầu; một lần quan sát trang3 thành công. Native UI opaque; các thử nhập trang sai/zoom theo tọa độ không ổn định và có lần kích hoạt Read Aloud, **không dùng làm bằng chứng đạt**. Test lưu lại không chứa assertion dựa tọa độ cho native toolbar.

Chưa kiểm chứng đầy đủ nhập trang sai, zoom, chọn chữ bình thường, race đổi trang/zoom, screen reader hoặc browser khác. Không coi Read Aloud tình cờ là test screen reader.375px không tràn cả app nhưng PDF native bị crop ở mức zoom mặc định. Không bổ sung custom viewer lớn trong đợt nghiệm thu này. Backend giảm buffering không đồng nghĩa giảm RAM client: viewer vẫn fetch toàn bộ blob.

Evidence được Git bỏ qua tại `D:/Trang/HMI/data/acceptance-20261124T044719Z` và `data/study-flow-tests`: before/after/comparison.json, backend.xml, legacy-copy.xml, browser-full.json, browser-native-final.json, schema/upgrade results, copies và PNG. Không commit DB/PDF/log/screenshot. Một số ảnh probe native không đạt chỉ là chẩn đoán, không phải chứng nhận.

## Thay đổi, commit và quay lại

- `fd17415`: backend/migrations/legacy_copy.py, backend/tests/evaluation/test_legacy_graph.py, docs/legacy-migration-copy.md. Chỉ đối soát bản sao mới, không đổi schema DB thật.
- Commit nghiệm thu tiếp theo (nhận diện bằng subject `test(focusstudy): record integrated acceptance and remaining viewer limits`): frontend/tests/pdf_fixture.py, start_backend.py, study-flow.spec.js; tài liệu này và năm handoff/status. Hash được ghi trong bàn giao chat/Git log sau commit, tránh tự tham chiếu hash trong nội dung commit.

Hoàn tác theo thứ tự mới nhất trước: `git revert <hash-commit-nghiem-thu>` rồi `git revert fd17415` nếu muốn bỏ utility. Không reset --hard/downgrade/restore DB. Revert code không nâng/hạ schema và không xóa evidence.

Trước demo: dùng DB thử đã migrate đúng head, kiểm tra native PDF trên máy/browser trình diễn; nếu cần demo đầy đủ viewer thì hoàn thiện và nghiệm thu các mục thiếu trước. Trước thu chính thức: nhóm duyệt câu hỏi/consent/phạm vi đo, hoàn thiện viewer, chốt các nguồn chưa tích hợp; nâng DB triển khai chỉ trong đợt được phép có backup và kiểm tra riêng. Đợt này không migrate DB thật, không push/deploy.
