# FocusStudy

Web app hỗ trợ tự học với webcam tùy chọn, tín hiệu hướng đầu/hướng mắt, thông báo hỗ trợ và báo cáo theo phiên.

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

Giữ hai cửa sổ PowerShell đang chạy. Mở http://localhost:8082, đăng nhập hoặc đăng ký, tạo phiên học, bấm **Bắt đầu**, rồi chọn **Bật webcam** và cấp quyền camera. Nhìn giữa màn hình và lần lượt chọn **Hiệu chỉnh hướng đầu** và **Hiệu chỉnh hướng mắt**. Bật nhắc nhở để thử thông báo và âm thanh. Hoàn tất phiên rồi mở **Báo cáo** để xem thời lượng, thông báo đã hiện, phản hồi và đánh giá.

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

Ngưỡng cảnh báo là cấu hình thử nghiệm, không phải phép đo chắc chắn mức độ tập trung. Calibration hiện được giữ trong bộ nhớ của tiến trình backend nên cần hiệu chỉnh lại sau khi khởi động lại backend. Báo cáo đã đọc được dữ liệu prompt/feedback/rating; coverage liên tục của tín hiệu đầu/mắt chưa được lưu vào DB chung.
