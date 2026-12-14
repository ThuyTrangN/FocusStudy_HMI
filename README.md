# FocusStudy

Web app hỗ trợ tự học với webcam tùy chọn, tín hiệu hướng đầu/hướng mắt, thông báo hỗ trợ và báo cáo theo phiên.

Đánh giá hiện trạng theo góp ý giảng viên và kế hoạch hoàn thiện: [đối chiếu code main ngày 14/12/2026](docs/review-plan-feedback-20261214.md).

## Chạy web với webcam trên Windows

Cần Git, Python 3.11, Node.js 22 kèm npm và webcam. Lấy hai file model từ nhóm và đặt chúng tại `models/L2CSNet_gaze360.pkl` và `models/face_landmarker.task` trong thư mục gốc dự án.

Mở PowerShell ở thư mục gốc dự án:

```powershell
py -3.11 -m venv .venv-vision
.\.venv-vision\Scripts\python.exe -m pip install -r backend/requirements-vision.txt
.\.venv-vision\Scripts\python.exe -m pip install 'git+https://github.com/Ahmednull/L2CS-Net.git@a4d8f7fa5436a2b2b9f088471623b552a85811bd'
.\.venv-vision\Scripts\python.exe -m alembic -c backend/alembic.ini upgrade head
.\.venv-vision\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

Mở PowerShell thứ hai ở thư mục `frontend`:

```powershell
npm ci
npm run dev
```

Giữ hai cửa sổ PowerShell đang chạy. Mở http://localhost:8082, đăng nhập hoặc đăng ký, tạo phiên học, bấm **Bắt đầu**, rồi chọn **Bật webcam** và cấp quyền camera. Chọn **Hiệu chỉnh hướng đầu**, giữ đầu ổn định tại điểm giữa. Sau đó chọn **Hiệu chỉnh hướng mắt**: giữ đầu ổn định và nhìn lần lượt các chấm giữa, trái, phải, trên, dưới và điểm kiểm tra. Giao diện chỉ chuyển bước khi backend báo đủ mẫu hợp lệ; có thể hủy và thử lại. Bật nhắc nhở để thử thông báo và âm thanh. Hoàn tất phiên rồi mở **Báo cáo** để xem thời lượng, thông báo đã hiện, phản hồi và đánh giá.

Webcam chỉ bật sau khi người học cho phép. Khung hình chỉ được xử lý trong bộ nhớ, không lưu ảnh/video. Nếu model chưa sẵn sàng, giao diện hiển thị lý do; trạng thái model cũng có tại `http://localhost:8000/api/v1/models/status`. Dùng `localhost` hoặc HTTPS để trình duyệt cho phép truy cập webcam.

## Docker

```sh
docker compose config
docker compose up --build -d
docker compose ps
docker compose down
```

Compose mở web tại http://localhost:8082 và mount thư mục `models/` chỉ đọc. Cần cung cấp checkpoint và FaceLandmarker asset trong các đường dẫn trên.

## Giới hạn hiện tại

Ngưỡng cảnh báo là cấu hình thử nghiệm, không phải phép đo chắc chắn mức độ tập trung. Kết quả calibration được lưu trong SQLite theo phiên qua migration `20261206_01`. Khi bật lại webcam hoặc restart backend, cần nhìn giữa màn hình để kiểm tra lại baseline trên luồng mới; camera không tự mở. Các mẫu của lượt đang thu nằm trong RAM, không khôi phục lượt dở sau restart. Báo cáo đã đọc được dữ liệu prompt/feedback/rating; coverage liên tục của tín hiệu đầu/mắt chưa được lưu vào DB chung.


## Kiểm thử và bàn giao calibration/camera

Xem `docs/webcam-lifecycle-handoff.md` cho các thay đổi, cách thử và giới hạn.
Chạy migration trước khi dùng calibration. Với DB đang có dữ liệu, dừng backend rồi
tạo backup nhất quán bằng SQLite backup API trước khi chạy `alembic upgrade head`;
không copy riêng file SQLite khi DB có thể đang dùng WAL.

```powershell
.\.venv-vision\Scripts\python.exe -m pip install -r backend/requirements-dev.txt
.\.venv-vision\Scripts\python.exe -m pytest backend/tests -q
cd frontend
npm test
npm run build
npm run test:browser
```

Browser tests dùng DB/PDF riêng ở cổng 8001/8083. Test webcam dùng camera giả,
không yêu cầu hoặc mở webcam thật. Docker hiện chỉ cài runtime backend cơ bản;
dùng môi trường Windows có requirements-vision và L2CS ở trên để thử AI thật.
