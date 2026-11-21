# FocusStudy
Khung backend và trang trạng thái cho nhóm HMI. Chạy các lệnh sau từ thư mục chứa compose.yaml.

## Docker
Cần Docker Engine và Compose v2.
```sh
docker compose config
docker compose up --build -d
docker compose ps
docker compose down
```
Mở http://localhost:8082 và http://localhost:8082/docs. Nginx dùng chung origin cho REST và WS. SQLite và PDF dùng hai named volume. Thư mục models trên host được mount chỉ đọc.

## Chạy local trên Windows
Cần Python 3.11 hoặc 3.12 và Node 22. Trong PowerShell:
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r backend/requirements-dev.txt
python -m alembic -c backend/alembic.ini upgrade head
python -m pytest backend/tests -q
python -m uvicorn backend.app.main:app --port 8000
```
Mở terminal thứ hai:
```powershell
cd frontend
npm ci
npm run build
npm run dev
```
Vite dùng cổng 8082 và proxy API đến 8000. Swagger local ở http://localhost:8000/docs. Biến môi trường local lấy mặc định như .env.example. Đặt qua $env: trong PowerShell khi cần override. Compose cố định đường dẫn trong container.

## Giới hạn
Health và trạng thái model dùng được. API nghiệp vụ trả 501, WS gửi lỗi rồi đóng. Xem docs/implementation-status.md, docs/contracts.md, docs/architecture.md và docs/module-ownership.md trước khi nối module.

## Chạy thử L2CS bằng webcam thật (Windows)
Tạo môi trường vision riêng để không cài PyTorch vào backend API. Tải checkpoint `L2CSNet_gaze360.pkl` theo hướng dẫn trong [repo L2CS-Net](https://github.com/Ahmednull/L2CS-Net) và đặt tại `models/L2CSNet_gaze360.pkl` (thư mục `models/` không commit vào Git).

```powershell
python -m venv .venv-vision
.\.venv-vision\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r backend/requirements-vision.txt
python -m pip install git+https://github.com/Ahmednull/L2CS-Net.git
python -m backend.scripts.run_l2cs_webcam --checkpoint models/L2CSNet_gaze360.pkl --camera 0 --device cpu
```

Nhấn `q` hoặc `Esc` để thoát cửa sổ. Nếu máy có GPU CUDA tương thích, đổi `--device cuda:0`; nếu không mở được camera mặc định, thử `--camera 1`. Demo này dùng OpenCV Haar face detector độc lập để chạy trước khi tích hợp với matching của Vision; khi phát hiện 0 hoặc nhiều hơn 1 mặt, nó không hiển thị góc gaze. Phép đo là yaw/pitch của model, chưa phải gaze đã calibration theo màn hình.
