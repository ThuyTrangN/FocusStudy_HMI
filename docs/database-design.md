# Thiết kế database cho mốc 11/11/2026

Bản đề xuất để nhóm review và triển khai migration. Một SQLite dùng chung cho toàn backend. Dựa trên mục 12 và các hợp đồng API của đặc tả FocusStudy. Các bảng nối và trường truy vết dưới đây là lựa chọn thiết kế đề xuất.

## Quy ước

- PK id dùng UUID dạng TEXT. Session FK gọi session_id, API gọi sid.
- Timestamp lưu UTC ISO8601 có định dạng thống nhất. Duration và offset dùng INTEGER ms. Góc dùng REAL độ, thiếu dùng NULL.
- JSON lưu TEXT, validate bằng Pydantic trước khi ghi. Không lưu ảnh/frame/video trong các bảng này.
- Bật PRAGMA foreign_keys=ON trên mọi kết nối.
- Cột có dấu ? được NULL. Các cột còn lại NOT NULL, trừ khi mô tả riêng.
- created_at có giá trị do ứng dụng cấp. updated_at cập nhật khi thay đổi.
- Các thao tác nhiều bảng nằm trong transaction do Service điều phối.

## Bảng và người phụ trách

| Bảng | Chủ trì | Các cột chính |
|---|---|---|
| users | Huy | id PK, email_normalized UNIQUE, name, password_hash, created_at |
| auth_sessions | Huy | id PK, user_id FK, token_hash UNIQUE, expires_at, revoked_at?, created_at |
| documents | Trang | id PK, owner_id FK, filename, storage_key UNIQUE, file_size, sha256, page_count, created_at |
| evaluations | Trang | id PK, owner_id FK, participant_code, order_code, document_codes_json, protocol_version, phase, created_at |
| study_sessions | Huy | id PK, owner_id FK, document_id? FK, evaluation_id? FK, goal, planned_duration_ms, activity_mode, condition, status, state_version, started_at?, ended_at?, config_version, model_versions_json, created_at |
| session_intervals | Huy | id PK, session_id FK, kind, started_at, ended_at? |
| commands | Huy | id PK, session_id FK, event_id, action, payload_hash, result_json, client_at, received_at |
| calibration_runs | Linh | id PK, session_id FK, branch, status, version, target_progress_json, baseline_json?, quality_json?, reasons_json, started_at, ended_at? |
| signal_summaries | Linh, Kha hỗ trợ | id PK, session_id FK, bucket_start, bucket_duration_ms, head_stats_json, gaze_stats_json, observed_ms, unknown_ms |
| behavior_events | Linh, Kha hỗ trợ | id PK, session_id FK, type, category, source, started_at, ended_at?, quality_json?, calibration_versions_json |
| prompts | Kha | id PK, session_id FK, kind, reason, message_key, choices_json, status, eligible_at, sent_at?, shown_at?, shown_client_at?, expires_at, closed_at?, policy_version |
| prompt_events | Kha | prompt_id FK, event_id FK, session_id FK; PK(prompt_id,event_id) |
| feedbacks | Kha | id PK, prompt_id FK UNIQUE, event_id, choice, effects_json, created_at |
| ratings | Kha | id PK, prompt_id FK UNIQUE, helpful, created_at, updated_at |
| support_states | Kha | session_id PK/FK, enabled, cooldown_until?, snooze_until?, downward_until?, outside_until?, updated_at |
| interaction_batches | Trang | id PK, session_id FK, batch_id, received_at |
| interaction_items | Trang | id PK, batch_id FK vers interaction_batches.id, type, at, count |
| session_surveys | Trang | id PK, session_id FK UNIQUE, questionnaire_version, answers_json, submitted_at |
| evaluation_surveys | Trang | id PK, evaluation_id FK UNIQUE, questionnaire_version, sus_answers_json, comments?, submitted_at |
| annotations | Trang | id PK, session_id FK, author_id FK, event_id, label, start_ms, end_ms, scope, protocol_version, created_at |

Trong interaction_items, batch_id là ID nội bộ của batch. Tên client_batch_id được khuyến nghị thay cho interaction_batches.batch_id khi triển khai để tránh nhầm.

## Quan hệ và chính sách khóa ngoại

| Bảng con.cột | Tham chiếu | Khi xóa bản ghi cha |
|---|---|---|
| auth_sessions.user_id | users.id | CASCADE |
| documents.owner_id | users.id | RESTRICT |
| evaluations.owner_id | users.id | RESTRICT |
| study_sessions.owner_id | users.id | RESTRICT |
| study_sessions.document_id | documents.id | SET NULL |
| study_sessions.evaluation_id | evaluations.id | SET NULL |
| session_intervals.session_id | study_sessions.id | CASCADE |
| commands.session_id | study_sessions.id | CASCADE |
| calibration_runs.session_id | study_sessions.id | CASCADE |
| signal_summaries.session_id | study_sessions.id | CASCADE |
| behavior_events.session_id | study_sessions.id | CASCADE |
| prompts.session_id | study_sessions.id | CASCADE |
| prompt_events.prompt_id | prompts.id | CASCADE |
| prompt_events.event_id | behavior_events.id | CASCADE |
| prompt_events.session_id | study_sessions.id | CASCADE |
| feedbacks.prompt_id | prompts.id | CASCADE |
| ratings.prompt_id | prompts.id | CASCADE |
| support_states.session_id | study_sessions.id | CASCADE |
| interaction_batches.session_id | study_sessions.id | CASCADE |
| interaction_items.batch_id | interaction_batches.id | CASCADE |
| session_surveys.session_id | study_sessions.id | CASCADE |
| evaluation_surveys.evaluation_id | evaluations.id | CASCADE |
| annotations.session_id | study_sessions.id | CASCADE |
| annotations.author_id | users.id | RESTRICT |

feedbacks.event_id và annotations.event_id là mã yêu cầu client để chống trùng, không phải FK đến behavior_events.

RESTRICT ở users là lựa chọn đề xuất vì chưa có API xóa account. Xóa study-data xóa các phiên và evaluation/survey liên quan trong một transaction, giữ account và documents.

## Sơ đồ quan hệ

```mermaid
erDiagram
    users ||--o{ auth_sessions : authenticates
    users ||--o{ documents : owns
    users ||--o{ evaluations : owns
    users ||--o{ study_sessions : owns
    documents o|--o{ study_sessions : current_document
    evaluations o|--o{ study_sessions : study
    study_sessions ||--o{ session_intervals : time
    study_sessions ||--o{ commands : deduplicates
    study_sessions ||--o{ calibration_runs : calibrates
    study_sessions ||--o{ signal_summaries : summarizes
    study_sessions ||--o{ behavior_events : observes
    study_sessions ||--o{ prompts : prompts
    study_sessions ||--o| support_states : support
    behavior_events ||--o{ prompt_events : explains
    prompts ||--o{ prompt_events : links
    prompts ||--o| feedbacks : receives
    prompts ||--o| ratings : rated
    study_sessions ||--o{ interaction_batches : tracks
    interaction_batches ||--o{ interaction_items : contains
    study_sessions ||--o| session_surveys : surveyed
    evaluations ||--o| evaluation_surveys : surveyed
    study_sessions ||--o{ annotations : labeled
    users ||--o{ annotations : authors
```

## Constraint và index cần triển khai

- documents UNIQUE(owner_id,sha256), CHECK(file_size>0), CHECK(page_count>0).
- study_sessions CHECK(planned_duration_ms>0), CHECK(state_version>=0).
- study_sessions status thuộc ready/running/paused/break/completed/cancelled.
- activity_mode thuộc reading/exercise/watching. condition thuộc A/B.
- Partial UNIQUE(owner_id) WHERE status IN ('ready','running','paused','break') bảo đảm một phiên mở mỗi user.
- Partial UNIQUE(evaluation_id,condition) WHERE evaluation_id IS NOT NULL, tối đa một phiên A và một phiên B trong mỗi evaluation. Việc retry phiên đánh giá cần nhóm chốt trước khi áp dụng constraint này.
- session_intervals kind thuộc active/paused/break. CHECK(ended_at IS NULL OR ended_at>=started_at). Partial UNIQUE(session_id) WHERE ended_at IS NULL.
- commands UNIQUE(session_id,event_id). Kiểm tra payload_hash khi request lặp.
- calibration_runs branch thuộc head/gaze. UNIQUE(session_id,branch,version). Partial UNIQUE(session_id,branch) WHERE status='collecting'.
- signal_summaries UNIQUE(session_id,bucket_start), CHECK(bucket_duration_ms>0), CHECK(observed_ms>=0 AND unknown_ms>=0).
- behavior_events CHECK(ended_at IS NULL OR ended_at>=started_at), category thuộc observation/system.
- prompts status thuộc pending/shown/answered/expired/cancelled. Partial UNIQUE(session_id) WHERE status IN ('pending','shown').
- prompt_events phải cùng session. Tạo UNIQUE(id,session_id) ở prompts và behavior_events, dùng composite FK(prompt_id,session_id) và FK(event_id,session_id).
- feedbacks choice thuộc return_to_study/taking_notes/studying_elsewhere/snooze/take_break.
- ratings.helpful và support_states.enabled dùng CHECK(value IN (0,1)).
- interaction_batches UNIQUE(session_id,batch_id). interaction_items CHECK(count>=0).
- annotations UNIQUE(session_id,event_id), CHECK(start_ms>=0 AND end_ms>=start_ms).
- Thêm index cho FK, danh sách owner/created_at và timeline session_id/started_at. Bỏ index dư nếu đã có UNIQUE cùng prefix.

## Quy tắc Service cần giữ

FK đơn chỉ chứng minh bản ghi tồn tại. Sessions service phải kiểm tra document/evaluation cùng owner trước khi gắn. Evaluation service kiểm tra user, thứ tự và hai phiên theo protocol.

Không chồng interval là kiểm tra giao khoảng trong transaction, kết hợp unique interval đang mở. Không tự kết luận unique interval đang mở đã ngăn mọi khoảng lịch sử chồng nhau.

Xóa PDF phải clear liên kết và tăng state_version của các phiên liên quan. ON DELETE SET NULL là lớp bảo vệ FK; Service vẫn phải cập nhật version và xử lý file/DB bằng cleanup hoặc compensation.

Xóa session cascade dữ liệu phiên và giữ PDF. Nếu phiên thuộc evaluation, giữ evaluation có liên kết thiếu và báo chưa hoàn tất; không xuất kết luận cặp A/B đầy đủ.

Feedback take_break phải ghi feedback/effects, đổi trạng thái, đóng/mở interval và cập nhật support/prompt trong cùng transaction. Dùng chung database session giữa các service.

Support capabilities tính từ model readiness/calibration/runtime. Không persist capabilities như một giá trị luôn đúng sau restart.

## Dữ liệu mẫu và kiểm tra DB

Dùng script seed riêng trên DB phát triển, tên và mật khẩu mẫu được ghi rõ. Script phải gọi cơ chế hash của Auth. Không tự seed khi app khởi động.

Bộ mẫu tối thiểu:
1. Hai user để thử quyền và một tài liệu PDF hợp lệ có metadata khớp file trên đĩa.
2. Một user có một phiên mở để kiểm tra unique, user còn lại có các phiên đã kết thúc.
3. Một evaluation có hai phiên A/B đã kết thúc cùng owner.
4. Interval active/paused/break có tổng thời gian biết trước.
5. Calibration hợp lệ/thất bại, signal bucket có khoảng unknown và behavior event.
6. Prompt shown/answered/expired, feedback, rating và support state.
7. Interaction batches/items, session survey, evaluation survey và annotation.

Dữ liệu tín hiệu seed mang nhãn fixture; kiểm tra model dùng webcam/replay riêng.

Kiểm tra bắt buộc:
- Alembic tạo được DB mới, PRAGMA foreign_key_check không trả dòng lỗi.
- FK sai bị từ chối, partial unique chặn hai phiên mở và hai prompt đang chờ.
- Hai request command trùng không tạo thêm interval.
- Owner khác không đọc/gắn/xóa được tài liệu hoặc phiên.
- Xóa session xóa con, giữ PDF; xóa PDF giữ phiên và tăng version.
- Report/CSV khớp bộ mẫu; không có mẫu trả NULL đúng định nghĩa.
- Seed chạy lại không sinh bản ghi trùng, DB test được tạo trong thư mục tạm.

## Những điểm nhóm cần chốt

Đề xuất tách session_surveys/evaluation_surveys, interaction_batches/items và dùng prompt_events làm bảng nối. Đặc tả yêu cầu dữ liệu này nhưng chưa cố định cách tách bảng.

baseline_json, quality_json, effects_json, phiên bản cấu hình/model, taxonomy event, retention và đơn vị coverage theo từng nhánh cần chốt chi tiết khi triển khai. Không điền góc native, ngưỡng model hoặc clock origin khi chưa kiểm chứng.

Chưa đề xuất bảng reports vì báo cáo có thể tổng hợp từ các bảng nguồn. Calibration time cần query riêng với quy tắc giao khoảng pause/ready, tránh cộng vào active hoặc cộng trùng elapsed.

Bản này là thiết kế để review. Chưa tạo ORM/migration nghiệp vụ hoặc seed vào ứng dụng.
## Mở rộng Trang–Huy cho nhiều PDF, admin và góp ý

Đây là thiết kế tiếp theo, chưa đại diện schema đã triển khai. Huy điều phối revision mới sau migration head thực tế trên nhánh tích hợp; giữ nguyên revision đã áp dụng.

| Dữ liệu đề xuất | Ràng buộc và chuyển đổi |
|---|---|
| session_documents | session_id FK, document_id FK, added_at, position; UNIQUE(session_id,document_id). Nhiều phiên có thể cùng liên kết một PDF thuộc owner của chúng |
| Tài liệu đang đọc | Giữ document_id của study_sessions cho tương thích như tài liệu hiện tại; backfill mỗi giá trị cũ hợp lệ thành một liên kết. Owner và membership phải được kiểm tra trong transaction |
| Quyền user/admin | Huy chọn cột role hoặc bảng quyền chung. User cũ mặc định user; cấp quyền quản trị qua cơ chế tin cậy phía server |
| Đồng ý tham gia | evaluation có consent_version và consented_at, ghi nội dung phiên bản thông báo mục đích dùng dữ liệu. Bản cũ giữ trạng thái chưa ghi nhận version |
| Khảo sát mở rộng | Lưu questionnaire_version và các đáp án góp ý được validate; giữ khả năng đọc payload cũ và các cột generated hiện có |
| Theo dõi góp ý | Dữ liệu admin_review riêng chứa evaluation_id, reviewer_id, status, updated_at và ghi chú nội bộ nếu cần |
| Nhật ký quản trị | Đề xuất ghi thao tác xuất dữ liệu và thay đổi quyền với actor/action/time/scope; Huy và Trang chốt retention |

Xóa phiên cascade liên kết session_documents và giữ file Documents. Gỡ tài liệu khỏi một phiên chỉ xóa liên kết đó, giữ file và các liên kết của phiên khác. Xóa PDF khỏi thư viện gỡ toàn bộ liên kết ở mọi phiên cùng owner, xóa metadata và file trong quy trình cleanup của Documents. Nếu PDF đang được chọn ở phiên bị ảnh hưởng, đặt `study_sessions.document_id=NULL` và tăng `state_version` trong cùng transaction. Nếu Reports cần giữ tên tài liệu sau khi xóa, chốt trường snapshot lịch sử riêng trước khi triển khai.

Lịch sử mở/chuyển PDF và thời lượng theo tài liệu là phần có thể mở rộng sau. Đợt cơ bản lưu được tập tài liệu đã thêm vào phiên; tránh suy thời lượng đọc từ thời điểm thêm. Kiểm tra backfill, FK, xóa, retry và cạnh tranh thêm/gỡ trên DB tạm có dữ liệu phiên cũ.


## Schema thực tế Evaluation head evaluation_003 — 24/11/2026
Parent 0003_session_docs_admin, migration mới evaluation_003_feedback_history.py; không sửa migration đã phát hành.
- evaluations thêm consent_version VARCHAR(64) nullable, consented_at nullable UTC text; không default/backfill; payload cũ nguyên vẹn.
- session_survey_revisions: FK session_id → session_surveys.session_id CASCADE, PK(session_id,revision).
- evaluation_survey_revisions: FK evaluation_id → evaluation_surveys.evaluation_id CASCADE, PK(evaluation_id,revision).
- Cả hai: revision >=1; payload TEXT, questionnaire_version khớp JSON; editor_id users FK RESTRICT nullable; edited_at nullable; captured_at bắt buộc; original_submitted_at nullable; provenance observed yêu cầu editor/time, legacy_snapshot yêu cầu cả hai null.
Không rebuild bảng generated columns; không có CHECK khóa version v1 trong schema cũ. SQLite BEGIN IMMEDIATE serialize max(revision)+1 và current upsert; mỗi thay đổi atomic, no-op không tăng revision. History chỉ append qua ứng dụng; không có endpoint sửa/xóa trực tiếp, nhưng cascade theo quyền xóa dữ liệu nghiên cứu hiện có. Snapshot legacy chỉ trước lần ghi đè đầu tiên, không trong migration, không giả lịch sử đã mất. Xem [evaluation-versioning.md](evaluation-versioning.md) cho provenance và test nâng bản sao fixture v1/fresh.


## Bổ sung 09/12/2026 — Vị trí đọc PDF theo phiên

Migration 20261209_01 sau 20261206_01 tạo session_document_positions:
PK(session_id,document_id), page_number INTEGER NOT NULL CHECK>=1,
zoom INTEGER NOT NULL CHECK25..400, updated_at DATETIME NOT NULL.
Composite FK(session_id,document_id) tham chiếu session_documents ON DELETE CASCADE.
Không backfill row hoặc timestamp; GET thiếu dữ liệu dùng mặc định.
Upper bound trang và owner kiểm tra tại service. Xóa liên kết/phiên/PDF dọn vị trí theo FK.
Chi tiết: [pdf-reading-position-handoff.md](pdf-reading-position-handoff.md).
