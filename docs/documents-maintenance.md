# Đối soát và phục hồi kho PDF (local CLI)

## Phạm vi
`backend.app.modules.documents.maintenance` không có endpoint, không chạy khi khởi động backend, không ghi DB/schema, không xóa vĩnh viễn. Mặc định báo cáo JSON ra stdout. Phải chỉ rõ DB và kho thực tế; không tự lấy .env.example làm runtime.
SQLite mở URI mode=ro + query_only + BEGIN để đọc metadata nhất quán, đóng kết nối sau thao tác. Kho filesystem có thể thay đổi khi backend đang chạy: báo cáo online chỉ là gợi ý, cần chạy lại offline trước apply. Không lấy tuổi file hay query không thấy metadata làm bằng chứng đủ để xử lý online.

## Lựa chọn an toàn A: bảo trì offline
Trước apply, quản trị viên phải xác minh và dừng mềm tất cả backend worker, upload job, Docker service/supervisor/auto-reload ghi vào cùng DB/kho; giữ chúng dừng suốt thời gian thao tác. Ghi PID trước khi dừng, backup DB nhất quán và kho file trước sửa. Không kill mọi Python/Node. Với container/worker từ máy khác phải dừng ở nơi quản lý; PID host chỉ bổ trợ, không thể chứng minh không còn worker từ xa.
CLI bắt buộc `--confirm-all-writers-stopped`, một hoặc nhiều `--stopped-pid`, `--action` và `--key`. Kiểm tra PID Windows dùng OpenProcess SYNCHRONIZE + WaitForSingleObject(0), không terminate process; POSIX dùng kill(pid,0) chỉ kiểm tra tồn tại. PID còn sống hoặc không kiểm chứng được thì từ chối. PID tái sử dụng có thể gây từ chối an toàn. Cờ xác nhận là cam kết vận hành đã dừng **mọi** writer/upload, không phải khóa tự động. CLI không phát hiện toàn bộ dịch vụ và không ngăn dịch vụ khởi động lại: nếu chưa xác minh được điều kiện này, chỉ chạy dry-run.

## Lệnh
Tại `D:/Trang/HMI`, đặt `$dbPath`, `$pdfRoot` là đường dẫn đã xác minh, `$stoppedPid` là PID backend đã ghi nhận và đã dừng. Những lệnh dưới là hướng dẫn, chưa chạy trên dữ liệu thật trong task này.

```powershell
# Chỉ báo cáo, mặc định không thay đổi gì:
.\.venv\Scripts\python.exe -m backend.app.modules.documents.maintenance --db $dbPath --storage $pdfRoot

# Chỉ phục hồi key đã chọn; thêm --stopped-pid cho từng process đã dừng:
.\.venv\Scripts\python.exe -m backend.app.modules.documents.maintenance --db $dbPath --storage $pdfRoot --apply --action restore --key 'KEY32HEX.pdf' --confirm-all-writers-stopped --stopped-pid $stoppedPid

# Chỉ cách ly PDF mồ côi hoặc KEY32HEX.pdf.deleting không có metadata:
.\.venv\Scripts\python.exe -m backend.app.modules.documents.maintenance --db $dbPath --storage $pdfRoot --apply --action quarantine-orphans --key 'KEY32HEX.pdf.deleting' --confirm-all-writers-stopped --stopped-pid $stoppedPid

# Chỉ cách ly .part cũ đã chọn, mặc định 24 giờ (tối thiểu cho phép 1 giờ):
.\.venv\Scripts\python.exe -m backend.app.modules.documents.maintenance --db $dbPath --storage $pdfRoot --apply --action quarantine-parts --key 'KEY32HEX.part' --min-part-age-hours 24 --confirm-all-writers-stopped --stopped-pid $stoppedPid
```
`KEY32HEX` phải thay bằng key nội bộ thực trong report; không dùng tên file người dùng. Có thể lặp `--key`, nhưng không có chế độ sửa tất cả. Bỏ `--apply` luôn chỉ báo cáo. Lưu JSON stdout vào log ngoài Git nếu cần audit. Exit 0: hoàn thành report/thao tác; 1: có action error/refused; 2: điều kiện an toàn/cấu hình/đọc DB-kho không đạt. Xem result/error_type/reason; không in payload khảo sát, thông tin user, token hay đường dẫn DB trong lỗi.

## Loại vấn đề và hành động
- `restore_candidate`: còn metadata, mất main, còn .deleting. Restore kiểm tra SHA256 và size khớp metadata, đường dẫn hợp lệ, đích không tồn tại; đổi tên không ghi đè.
- `orphan_pdf` / `orphan_deleting`: không metadata; chỉ cách ly offline nếu chọn đúng key.
- `stale_part` / `recent_part`: chỉ stale đủ tuổi và đủ điều kiện offline mới được chọn cách ly; recent giữ nguyên.
- `missing`: mất cả main và .deleting; không tự dựng metadata/file. Tìm backup ngoài công cụ.
- `conflict`: main và .deleting cùng tồn tại; không tự chọn bản thắng hoặc ghi đè. Đối chiếu backup/hash khi bảo trì.
- `invalid_*`: key/path/symlink/non-file không hợp lệ; apply toàn bộ bị từ chối, không theo symlink. Key bất thường chỉ hiện mã hash rút gọn.
- `unknown_entry`: entry không thuộc quy ước tên; chỉ báo cáo mã hash, không tự chuyển/xóa.

Cách ly sang `.quarantine/<key>.<uuid>.quarantined` trong cùng kho, tên độc quyền; JSON log có key và destination. Nội dung giữ nguyên, không chỉnh DB. Chạy lại key đã xử lý trả no_candidate. Lỗi thao tác được ghi riêng, không báo thành công giả. POSIX cần filesystem hỗ trợ hard-link cho move không ghi đè; crash giữa tạo hard-link và bỏ tên nguồn có thể còn hai tên, không tự xóa một bản.

## Khôi phục từ cách ly
Giữ offline và backup. Dựa vào key/destination trong log, kiểm tra nội dung, SHA256, dung lượng với backup/metadata. Không chỉ đổi tên ngẫu nhiên để làm nó xuất hiện trong thư viện.
Nếu metadata còn và main thiếu, có thể đưa bản cách ly đã xác minh về `<key>.deleting` bằng thao tác không ghi đè, rồi chạy lại report và action restore (sẽ kiểm tra SHA/size). Nếu metadata đã bị xóa hợp lệ, CLI không dựng lại bản ghi: giữ bản cách ly và dùng luồng upload có owner đúng sau khi khởi động lại, hoặc phục hồi DB từ backup trong nhiệm vụ riêng. Nếu main hoặc .deleting đã tồn tại, dừng để xử lý conflict; không ghi đè. CLI không có lệnh purge/quarantine restore hàng loạt.

## Kiểm chứng và giới hạn
Test dùng tmp_path/SQLite riêng: dry-run bất biến bytes DB/file; restore hợp lệ/hash sai/conflict; cách ly giữ bytes và chạy lại; .part mới/đang có process sống bị từ chối; action/key/confirmation bắt buộc; PID Windows hiện hành và PID child đã thoát; CLI JSON/default/exit code. Không maintenance apply, rename, xóa hoặc restore trên kho thật. Không mô phỏng cắt điện thật hoặc dịch vụ từ xa tự khởi động lại.
