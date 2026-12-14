# Đối chiếu góp ý và kế hoạch hoàn thiện FocusStudy — 14/12/2026

## Phạm vi và mức kiểm chứng

Kiểm tra code `main` tại `fb5da97` của repo `ThuyTrangN/FocusStudy_HMI`, sau khi fetch ngày 14/12/2026. Đây là đánh giá tĩnh code, UI, test và tài liệu; không chạy lại suite, webcam hoặc thu dữ liệu người tham gia trong đợt này. Không dùng kết quả test lịch sử như kết quả vừa chạy.

Checkout `Trang` tại `c063f28` còn nhiều stub, nhưng không đại diện cho main hiện tại. Main đã có phần Linh (`af3e4c8`, qua PR #4), tích hợp Kha (`8e89616`, qua PR #7 ngày 12/12) và UI mới (PR #8 ngày 13/12). Không đồng nhất với demo tham chiếu `FocusStudy_source`; không chép đè các bản workspace.

## Đã có và cần bổ sung theo góp ý

| Góp ý | Đã có trên main | Cần bổ sung hoặc xác minh |
|---|---|---|
| Danh sách thành viên, phân công trực tiếp trong báo cáo | [module-ownership.md](module-ownership.md) ghi phạm vi từng người | Bảng họ tên/MSSV, đóng góp thực tế, sản phẩm bàn giao và người review trong chính báo cáo nộp; không chỉ dẫn link |
| Thu gọn tín hiệu webcam | MediaPipe head, L2CS gaze, hiệu chỉnh, validity, detector theo thời gian, fusion và coverage đã nối WebSocket | Xác định tín hiệu nào cần cho mục tiêu hỗ trợ; pilot head-only so với head+gaze trước khi quyết định giữ gaze làm điều kiện nhắc; không coi mọi tín hiệu model xuất ra đều cần dùng |
| Làm rõ input → rule → output sau phản hồi | Có luật thực thi, prompt/shown/feedback/rating, lưu DB, UI và dữ liệu Reports | Đưa bảng luật vào báo cáo, ghi cấu hình/phiên bản, phạm vi thích ứng và bằng chứng chạy thật; phản hồi thay chính sách trong phiên, không huấn luyện lại model |
| Chốt số người và protocol | Mã người tham gia, consent, A_FIRST/B_FIRST, hai bài đọc, khảo sát sau phiên và SUS; có version/history/admin/export | Chốt số người, tuyển chọn, thời lượng/nghỉ, phân bổ bài đọc/thứ tự, tiêu chí đủ dữ liệu, bỏ cuộc và cách phân tích; questionnaire hiện vẫn mang trạng thái đề xuất chưa duyệt nghiên cứu |
| Có baseline | Cả A/B có hỗ trợ nền; riêng B hoãn nhóm nhìn xuống sau taking_notes | Không cần viết lại A/B từ đầu. Kiểm chứng hai điều kiện cùng detector/model/ngưỡng/cooldown; báo đúng là so sánh thích ứng theo ghi chép với không thích ứng theo ghi chép |

### Thông tin nhóm để đối chiếu trước khi đưa vào báo cáo

Họ tên/MSSV chép từ ảnh góp ý, cần thành viên xác nhận chính tả và đóng góp thực tế.

| MSSV | Họ tên | Vai trò theo phân công hiện có |
|---|---|---|
| 24021548 | Vũ Thuỳ Linh | Head adapter, Vision, hiệu chỉnh head, kiểm chứng tín hiệu |
| 24021524 | Nguyễn Mạnh Kha | Gaze, fusion, Support và tích hợp báo cáo |
| 24021644 | Nguyễn Thuỳ Trang | Documents, Reports, Evaluation và UI |
| 24021516 | Lê Nam Huy | Core, Auth, Sessions, Realtime và migration |

## Bằng chứng triển khai

- [Vision service](../backend/app/modules/vision/service.py): nạp model, xử lý frame, head vẫn có thể hoạt động khi gaze không nạp được. `ready=false` có thể do checkpoint/dependency thiếu; không đồng nghĩa chưa triển khai.
- [Calibration service](../backend/app/modules/calibration/service.py): thu mẫu, kiểm tra ổn định, hoàn tất, lưu và xác minh lại baseline; API không còn chỉ là stub 501.
- [Coordinator](../backend/app/realtime/coordinator.py): inference → calibration → coverage → phân loại hành vi theo thời gian → lưu event → tạo prompt. Head detection hiện nằm ở đây, dù `head_detector.py` vẫn chỉ có docstring.
- [Gaze detector](../backend/app/modules/behavior/gaze_detector.py) và [fusion](../backend/app/modules/behavior/fusion.py): phân loại gaze theo baseline/vùng và xử lý quan hệ head/gaze.
- [Support policy](../backend/app/modules/support/policy.py), [service](../backend/app/modules/support/service.py), [router](../backend/app/modules/support/router.py): luật thực thi, quyền, ACK, phản hồi, rating và retry. Policy interface không phải toàn bộ phần triển khai.
- [Support nguồn Reports](../backend/app/modules/support/report_sources.py) và [bàn giao Support](../backend/app/modules/support/README.md): nguồn dữ liệu production, coverage, timeline và CSV.
- [WebcamSupport](../frontend/src/WebcamSupport.jsx), [CalibrationWizard](../frontend/src/CalibrationWizard.jsx), [SupportPrompts](../frontend/src/SupportPrompts.jsx): UI camera/hiệu chỉnh/nhắc/feedback/rating.
- [Evaluation schema](../backend/app/modules/evaluation/schemas.py), [questionnaires](../backend/app/modules/evaluation/questionnaires.json), [Evaluation UI](../frontend/src/EvaluationPanel.jsx): pilot-v1, form có version, quy trình hai lượt; hiện tạo lượt đọc 25 phút.

## Tập tín hiệu tối thiểu đề xuất để thử pilot

Giữ trạng thái camera/stream/frame hợp lệ, số mặt quan sát được, head yaw và pitch tương đối sau hiệu chỉnh. Không dùng roll để phát nhắc. Gaze đã có code nhưng giá trị bổ sung cần đánh giá ở tình huống đầu thẳng, mắt ra ngoài vùng đọc. Nếu chưa đạt, nhóm có thể giới hạn gaze ở thử kỹ thuật và công bố phạm vi nghiên cứu tương ứng, thay vì mặc định bỏ hoặc giữ.

Tách camera tắt/lỗi, stale frame, nhiều mặt và không thấy mặt. Thiếu dữ liệu không phải bằng chứng mất tập trung. Cúi đầu có thể là ghi chép; lời nhắc cần trung tính. Không thêm cảm xúc, nhận diện điện thoại hoặc điểm tập trung để đáp ứng góp ý này.

## Input → rule → output hiện có

Các con số dưới đây là cấu hình code, chưa phải ngưỡng tối ưu đã được kiểm chứng trên người.

| Input/ngữ cảnh | Rule hiện có | Output |
|---|---|---|
| Head quay khỏi baseline | Yaw lệch từ 25°, liên tục 8 giây | Sự kiện head_turned và có thể tạo prompt khi đủ điều kiện hỗ trợ |
| Head cúi | Pitch lệch từ 20°, 15 giây; exercise là 25 giây | Sự kiện looking_down và có thể tạo prompt |
| Gaze rời vùng/baseline hợp lệ | Quy tắc vùng hoặc lệch góc, kiểm ngữ cảnh head/fusion; liên tục 8 giây | gaze_away và có thể tạo prompt |
| Không thấy mặt | Quan sát no_face đủ 10 giây; tách lỗi model/frame | Prompt trung tính camera_no_face |
| taking_notes | A ghi nhận; B hoãn nhóm head-down/gaze-down 180 giây | Lưu feedback, cập nhật downward_until ở B; không chặn nhìn ngang chỉ vì đang ghi chép |
| snooze | Cả A/B hoãn 180 giây | snooze_until |
| studying_elsewhere | Cả A/B hoãn 300 giây | snooze_until và yêu cầu đóng camera |
| take_break | Nối vòng đời Sessions | Chuyển nghỉ, đóng camera |
| ACK shown | Cooldown 60 giây từ lần ACK đầu | Lưu shown_at; tránh tính prompt chỉ gửi nhưng chưa hiện |
| Prompt không trả lời đúng hạn | TTL 15 giây từ lúc tạo | Expired; không áp dụng feedback muộn như phản hồi hợp lệ |

Các cổng hỗ trợ còn gồm phiên đang chạy, hỗ trợ bật, không hoãn/cooldown và ngữ cảnh hiệu chỉnh hợp lệ cho lời nhắc góc. Thuật toán không đo trực tiếp sự tập trung.

## Kế hoạch chỉnh sửa và tiêu chí hoàn tất

| Ưu tiên | Công việc | Chủ trì đề xuất | Tiêu chí hoàn tất |
|---|---|---|---|
| P0 | Đồng bộ báo cáo với main; bổ sung bảng thành viên và bảng input–rule–output | Trang tổng hợp, cả nhóm xác nhận | Báo cáo không còn ghi Vision/Support chưa triển khai; phân biệt code, kiểm thử phần mềm và kết quả người dùng |
| P0 | Chạy hồi quy pipeline và kiểm tra trên máy có model | Linh/Kha; Huy hỗ trợ migration; Trang UI/Reports | Camera → hiệu chỉnh → event → prompt → ACK → feedback → Reports khớp cùng phiên; dữ liệu/DB test riêng |
| P0 | Chốt tập tín hiệu tối thiểu bằng pilot kỹ thuật | Linh/Kha | Đối chiếu head-only/head+gaze, ghi nhầm khi đọc/ghi chép, lỗi hiệu chỉnh và coverage; có quyết định giữ gaze hoặc giới hạn phạm vi dựa bằng chứng |
| P0 | Chốt protocol và phiên bản questionnaire/consent | Cả nhóm; Trang/Huy cập nhật Evaluation | Số người, thời lượng, thứ tự/bài đọc, loại dữ liệu và chỉ số thống nhất; bỏ trạng thái đề xuất chỉ sau khi thực sự được duyệt |
| P1 | Lưu/đối chiếu manifest thử nghiệm | Huy/Kha/Trang | Mỗi đợt xác định được commit, model, policy version, ngưỡng và protocol; kiểm tra trường nào đã có trước khi thêm schema |
| P1 | Rà soát số liệu và xuất nghiên cứu | Trang/Kha | Shown/answered/rated có mẫu số riêng; coverage phân biệt thiếu dữ liệu với 0; phân tích cặp B−A, không dùng active_ms làm điểm tập trung |
| P1 | Thu đánh giá chính thức và cập nhật báo cáo | Cả nhóm | Dữ liệu thật sau pilot, cấu hình khóa, giới hạn và đóng góp thực tế được ghi rõ |

Đây là đề xuất công việc, không phải bằng chứng đã phân công mới hoặc đã hoàn tất. Không cần xây lại Vision/Calibration/Support hay đổi hướng giao diện sản phẩm.

## Protocol cần chốt

- Mốc tham khảo từ demo nguồn là 4 người pilot và 8 người đánh giá riêng, 15 phút/lượt; main hiện tạo 25 phút/lượt. Đây là hai nguồn chưa thống nhất, không phải số người/thời lượng đã được phê duyệt. Không khẳng định cỡ mẫu đủ chứng minh hiệu quả khi chưa có căn cứ.
- Nếu chọn 8 người: bốn tổ hợp A-X/B-Y, A-Y/B-X, B-X/A-Y, B-Y/A-X có thể chia 2 người/tổ hợp. Chuẩn hóa độ khó bài đọc và kiểm ánh xạ mã bài–PDF.
- A/B giữ cùng model, detector, calibration, ngưỡng, cooldown và quyền nghỉ/tắt/nhắc sau. Khác biệt đang kiểm tra chỉ là thích ứng nhóm nhìn xuống sau taking_notes. Không cần thêm condition thứ ba trừ khi nhóm muốn nghiên cứu thêm lời nhắc định kỳ.
- Chốt điều kiện tham gia, hướng dẫn, nghỉ giữa lượt, tiêu chí đủ quan sát, camera lỗi/bỏ cuộc và xử lý dữ liệu thiếu trước thu; không loại người dựa trên kết quả thuận lợi.
- Dùng annoyance/helpfulness/control sau từng điều kiện; self_reported_focus là tự báo cáo. SUS cuối buổi đánh giá toàn web, không phải chênh lệch SUS A/B. Báo số prompt trên thời gian quan sát hợp lệ và không gộp feedback với rating hữu ích.
- Người/dữ liệu chọn ngưỡng phải tách đánh giá cuối. Test synthetic chứng minh phần mềm, không chứng minh độ chính xác model hoặc hiệu quả hỗ trợ.

## Kiểm chứng tiếp theo

Tái sử dụng các test Support A/B, notes xuống/ngang, biên thời gian/retry; Calibration ổn định/đổi camera/new stream; Reports coverage/cutoff/migration hiện có. Chạy có chọn lọc rồi toàn suite khi triển khai thay đổi thực tế; kiểm browser và webcam thật trên dữ liệu riêng. Lần cập nhật tài liệu này chỉ kiểm tra link nguồn và `git diff --check`.

Trước thử DB, xem [bàn giao ghép Kha](kha-main-merge-handoff.md): revision coverage cũ từng trùng `20261211_01`; không upgrade/stamp/xóa DB thật tự động để giải quyết.
