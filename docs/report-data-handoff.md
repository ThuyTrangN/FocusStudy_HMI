# Dữ liệu báo cáo — bàn giao 15/12/2026

Repo `D:\Trang\HMI`, giữ nhánh main và toàn bộ thay đổi có sẵn. Chưa commit/push/deploy. Các thay đổi hiệu chỉnh workspace/timer đã tồn tại khi bắt đầu được giữ nguyên.

## Nhóm 1 — cập nhật và kết thúc

- Báo cáo tạm thời cập nhật mỗi 10 giây khi đang mở và tab hiển thị; dừng khi đã kết thúc hoặc đang xem PDF. Request không chồng nhau, hủy khi rời màn. Giữ giao diện/focus/mục mở rộng; lỗi nền giữ báo cáo cũ kèm thông báo.
- Report và các trang sự kiện được thay nguyên bộ cùng as_of/state_version; không nối hai thế hệ dữ liệu. Tải lại đủ phạm vi chi tiết đã tải trước đó khi cập nhật nền.
- `study_sessions.end_reason`: `time_limit`, `user_finish`, `user_cancel`. Ghi tại chuyển trạng thái, giữ idempotency và kiểm tra version. Phiên cũ để null.
- Ngưỡng cảnh báo giao diện là 1000ms, phù hợp đơn vị giây đang trình bày. Giá trị unaccounted_ms gốc vẫn giữ trong report/CSV, không được cộng thành thời gian học.
- Chặn frame có captured_at vượt hạn hoạt động trước khi lưu coverage; phiên đã chốt/state_version khác cũng không nhận mẫu mới. Kiểm thử camera, prompt, feedback và mẫu quanh cutoff.

## Nhóm 2 — camera

- Trả `quality.head/gaze.valid_samples`, `total_samples` cùng tỷ lệ hiện có. Đếm trên các tín hiệu được server chấp nhận trong khoảng active và đến cutoff; không suy từ tỷ lệ hoặc thời gian bật camera.
- `observation_details`: phân rã độc lập không chồng nhau trong khoảng active chưa có quan sát. Dùng nguyên nhân của các mẫu liên tiếp cách nhau tối đa 2 giây, cùng quy tắc continuity; camera tắt chỉ khi có sự kiện off rõ ràng.
- Ưu tiên phân loại: camera_off → calibrating → uncalibrated → no_face → model_error → unusable_signal; phần còn lại unknown. Có quan sát ở đầu hoặc mắt thì không đưa vào tổng chưa quan sát.
- Lỗi model không được biến thành “không thấy mặt” chỉ vì face_count bằng 0.
- Chỉ hiển thị phân rã và bộ đếm trong phần nhận diện mở rộng. Không thêm card kỹ thuật trên màn chính.
- **Giới hạn:** chưa thu visibility, nên không gán nhãn tab ẩn; mất kết nối hoặc vắng frame mà không chứng minh được nguyên nhân vẫn là unknown. Phiên không có nguồn coverage không bị biến thành 0. Các khoảng nguyên nhân chưa có bằng chứng không được dựng lại.

## Nhóm 3 — quyết định và hoãn

- Bảng `report_audit`: lưu chuyển trạng thái quyết định gửi/chặn cùng reason, trigger, observation_ids, prompt_id, policy_version và thông số policy thực dùng. Quyết định giống hệt trạng thái gần nhất không tạo thêm hàng mỗi frame.
- Các nhánh chưa hiệu chỉnh, đang hiệu chỉnh, phiên không chạy/đổi trạng thái, tắt hỗ trợ, cooldown, snooze, ghi chép, học nơi khác và đã có prompt đều được ghi khi producer thực sự đi qua bước xét gửi lời nhắc. Không tạo quyết định giả khi không có lần đánh giá.
- Delay riêng: cooldown, snooze, studying_elsewhere, taking_notes (downward), disabled. Có bắt đầu, hạn dự kiến, kết thúc thực tế khi thay thế/tắt/kết thúc phiên. Dùng max/min cutoff để tính khoảng đã xảy ra.
- Tổng hoãn/giãn cách tính hợp các khoảng giao active; by_reason được giữ riêng, không cộng các lý do chồng nhau để tạo tổng. Đây không phải thời gian mất tập trung.
- `support_history.links`: prompt → sent/shown → feedback ID/choice/time → rating ID; quyết định nối prompt và một hoặc nhiều observation IDs. Các ID không xuất hiện trên UI người học.
- Phần lịch sử mở rộng đóng mặc định, câu tiếng Việt dễ đọc. Cooldown được gọi là giãn cách, không đồng nhất với người dùng chọn hoãn.
- **Giới hạn lịch sử:** chỉ có các chuyển trạng thái từ khi code mới thực sự được sử dụng. Không backfill các lần return trước nâng cấp. Phiên tạo trước nâng cấp có thể chỉ có một phần lịch sử; scope ghi rõ recorded_transitions_only. Số quyết định không phải số lần mất tập trung.

## Nhóm 4 — metadata và phiên bản

- `metadata`: activity_mode, self_study/evaluation, evaluation_id, condition, turn và mã tài liệu D1/D2 xác minh từ buổi thuộc cùng owner. Không lấy tên PDF làm mã tài liệu.
- `provenance.contexts`: cấu hình được ghi khi tạo phiên mới; model identity và phiên bản hiệu chỉnh thực dùng ghi khi nhận tín hiệu. Thay đổi identity tạo khoảng mới, không ghi đè lịch sử cũ.
- Model: adapter, phiên bản package khi có và SHA256 checkpoint. Hash một lần khi initialize, không hash mỗi frame. Không xuất đường dẫn máy chủ.
- `provenance.calibrations`: lịch sử run hoàn tất, tách riêng với calibration_versions thực được áp dụng trong model_context. Không coi run hoàn tất là bằng chứng mọi frame sau đó đều dùng baseline ấy.
- Policy_version đã có ở prompt được xuất trong trace; thông số cooldown/TTL/notes lấy từ SupportService ở từng quyết định.
- Các trường bổ sung vào JSON report và CSV phiên hiện có (CSV duyệt các trường của report). UI chính chỉ thêm chế độ học và lượt A/B; không thêm bảng version/ID cho người học.
- **Giới hạn:** phiên cũ chưa được ghi context giữ thiếu dữ liệu; không lấy model/config hiện tại gán ngược lịch sử. L2CS có thể không công bố package version; SHA256 file model vẫn là định danh. Chưa thêm bảng truy vết mới vào màn admin; truy vết chi tiết hiện dùng CSV report được cấp quyền hiện có.

## Migration và bản xem thử

- `20261215_01`: thêm end_reason nullable, không sửa lịch sử cũ.
- `20261215_02`: thêm report_audit với FK cascade theo phiên, không backfill.
- Kiểm thử upgrade/downgrade và giữ dữ liệu trên DB riêng đã đạt.
- Khi kiểm tra bản xem thử, DB đã ở `20261215_02`; không chạy migration lại. Đã sao lưu SQLite bằng backup API, integrity_check=ok tại `data/report-upgrade/backups/browser-20261215-001603.sqlite3` trước khi nạp lại backend.
- Giữ nguyên DB `data/study-flow-tests/20261212-194142-249608/browser.sqlite3`, thư mục documents đi kèm và `models`.
- Web http://127.0.0.1:8083, API 8001. Backend chạy bằng `.venv-vision`, head/gaze đều ready sau restart. Server test 8011/8093 dùng DB riêng và tự dừng.
- Log preview: `C:\Users\THINKBOOK\Documents\ChatGPT\HMI\tmp\report-upgrade\preview.err.log` và `.out.log`.

## Kiểm tra

- Build Vite và 24 unit FE đạt; còn cảnh báo kích thước bundle/Lucide có sẵn.
- Backend: đợt hồi quy sessions/reports/support/behavior/migration 151 ca đạt. Sau bổ sung provenance hiệu chỉnh, chạy lại calibration/behavior/report mới 20 ca đạt; reports mới + support 32 ca đạt, gồm frame sau deadline.
- Browser: lịch sử/báo cáo 16 ca đạt sau sửa phạm vi tải tự động; 2 ca mới xác minh polling giữ focus/details, lỗi nền, dừng khi final và lịch sử đóng mặc định; 3 ca Evaluation A_FIRST/B_FIRST/v1 đạt.
- Test rating snapshot dùng mốc thời gian xác định cho lần ghi thứ hai, tránh hai request rơi cùng một tick đồng hồ Windows làm kiểm tra cutoff không ổn định.
- Ảnh test: `data/report-upgrade/screenshots/01-default-desktop.png`, `02-default-mobile.png`, `03-history-expanded.png`. Ảnh dùng dữ liệu test, không hardcode vào sản phẩm.

## Checklist webcam thực tế chưa xác minh

Người dùng chủ động bật/cấp quyền camera rồi kiểm tra:

1. Bật, hiệu chỉnh và học; xem số mẫu, khoảng có dữ liệu.
2. Che mặt/ra khỏi khung; xem nguyên nhân chưa nhận diện, không nhầm thành lỗi model.
3. Tắt và bật lại camera; kiểm tra khoảng off có bằng chứng.
4. Đổi tab, mất mạng rồi quay về; khoảng chưa xác định không bị gán camera tắt.
5. Tắt lời nhắc/chọn nhắc sau/ghi chép ở B; kiểm tra phạm vi và thời lượng hoãn.
6. Hết giờ khi camera đang chạy; report và CSV không kéo dài quá deadline.

Chưa kiểm thử độ chính xác nhận diện bằng webcam thật. Không mở webcam tự động, không thu frame hoặc dữ liệu click/cuộn/phím. Ngoài phạm vi vẫn gồm chuỗi góc, điểm tập trung, chỉ số lời nhắc sai/giờ và xóa toàn bộ dữ liệu học.
