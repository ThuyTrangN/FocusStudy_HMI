# 📚 FocusStudy - Hệ thống hỗ trợ tự học

**FocusStudy** là ứng dụng web giúp người học quản lý phiên tự học, đọc tài liệu PDF và xem báo cáo. Webcam là tùy chọn: khi được bật, hệ thống xử lý tín hiệu hướng đầu/hướng mắt để đưa ra lời nhắc hỗ trợ.

📺  **Demo video:** [ThuyTrangN/FocusStudy_HMI](https://github.com/ThuyTrangN/FocusStudy_HMI)

## 🚀 Tổng quan

- **Người học:** đăng ký/đăng nhập, đặt mục tiêu và thời lượng, bắt đầu/tạm dừng/nghỉ/kết thúc phiên học, tải lên và đọc PDF, hiệu chỉnh camera, phản hồi lời nhắc, xem lịch sử và xuất báo cáo Excel.
- **Quản trị viên:** theo dõi buổi đánh giá A/B, xem khảo sát và góp ý, ghi nhận xử lý, xuất kết quả đánh giá.
- Có thể tự học mà không bật camera. Các tín hiệu nhận diện mang tính thử nghiệm, không phải kết luận chắc chắn về mức độ tập trung.

**Cả A và B đều có lời nhắc và xử lý phản hồi.** Riêng B, phản hồi **Đang ghi chép** hoãn nhóm nhắc cúi đầu/nhìn xuống trong **3 phút**; A chỉ ghi nhận phản hồi này và hoãn trong 60 giây.

## 🧩 Công nghệ sử dụng

| Thành phần | Công nghệ |
| --- | --- |
| Giao diện | React 18, Vite, CSS, Lucide React |
| Backend | Python, FastAPI, Uvicorn |
| Dữ liệu | SQLite, SQLAlchemy, Alembic |
| Camera và model | MediaPipe Face Landmarker, L2CS-Net, PyTorch, OpenCV |
| PDF và báo cáo | PDF.js, pypdf, openpyxl |
| Kiểm thử | pytest, Node.js test runner, Playwright |
| Container | Docker Compose, Nginx |

## 📦 Yêu cầu môi trường

Hướng dẫn local sử dụng **Windows PowerShell**.

- Git.
- Python **3.11 hoặc 3.12**, có lệnh `py`.
- Node.js **22** kèm npm.
- Chrome hoặc Microsoft Edge; webcam để thử nhận diện thực tế.
- Hai file model ở mục cài đặt để sử dụng AI.
- Internet khi cài thư viện lần đầu.

Luồng tự học và model local không yêu cầu API key.

## ⚙️ Cài đặt và chạy local

### 1. Lấy mã nguồn

```powershell
git clone --branch main https://github.com/ThuyTrangN/FocusStudy_HMI.git
cd FocusStudy_HMI
```

Các lệnh backend bên dưới chạy từ thư mục gốc này.

### 2. Chuẩn bị model

Tải hai model đã huấn luyện sẵn; không cần tự huấn luyện hoặc xin file từ nhóm.

| File | Nguồn và link tải |
| --- | --- |
| `face_landmarker.task` | [Tải trực tiếp từ Google MediaPipe](https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task), bản float16 v1. |
| `L2CSNet_gaze360.pkl` | [Tải bản Gaze360 ResNet50 trên Hugging Face](https://huggingface.co/tianfxc/l2cs/resolve/424a499580d1217b57f8f1f3c2a5582c30cd6610/L2CSNet_gaze360.pkl), cố định revision để tái lập cài đặt. Đây là bản lưu cộng đồng, không phải tài khoản của tác giả L2CS. |

Nguồn gốc: [MediaPipe Face Landmarker của Google](https://ai.google.dev/edge/mediapipe/solutions/vision/face_landmarker) và [L2CS-Net của Ahmednull](https://github.com/Ahmednull/L2CS-Net). Tác giả L2CS cung cấp [thư mục pretrained gốc trên Google Drive](https://drive.google.com/drive/folders/17p6ORr-JQJcw-eYtG2WGNiuS_qVKwdWd?usp=sharing); nếu dùng nguồn đó, chọn đúng `L2CSNet_gaze360.pkl` (Gaze360, ResNet50). Link Drive không truy cập được trong lần kiểm tra tài liệu này, nên lệnh dưới dùng bản Hugging Face.

**Tải tự động bằng PowerShell** tại thư mục gốc dự án:

```powershell
New-Item -ItemType Directory -Force models | Out-Null
$ProgressPreference = 'SilentlyContinue'
Invoke-WebRequest -Uri "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task" -OutFile "models/face_landmarker.task"
Invoke-WebRequest -Uri "https://huggingface.co/tianfxc/l2cs/resolve/424a499580d1217b57f8f1f3c2a5582c30cd6610/L2CSNet_gaze360.pkl" -OutFile "models/L2CSNet_gaze360.pkl"
```

Tổng dung lượng khoảng 100 MB. Nếu tải bằng trình duyệt, chuyển file vào thư mục `models/` và giữ đúng tên:

```text
models/
├── face_landmarker.task
└── L2CSNet_gaze360.pkl
```

Kiểm tra tính toàn vẹn sau khi tải:

```powershell
Get-FileHash models/face_landmarker.task, models/L2CSNet_gaze360.pkl -Algorithm SHA256
```

| File tải từ các link trên | SHA-256 |
| --- | --- |
| `face_landmarker.task` | `64184e229b263107bc2b804c6625db1341ff2bb731874b0bcc2fe6544e0bc9ff` |
| `L2CSNet_gaze360.pkl` | `8a7f3480d868dd48261e1d59f915b0ef0bb33ea12ea00938fb2168f212080665` |

Tiếp tục cài thư viện ở bước 3 và chạy backend. Xác nhận cả hai model `ready: true` ở bước 6 trước khi hiệu chỉnh webcam. File `.safetensors` không thay trực tiếp cho `.pkl` trong adapter hiện tại.

### 3. Cài backend

```powershell
py -3.11 -m venv .venv-vision
.\.venv-vision\Scripts\python.exe -m pip install --upgrade pip
.\.venv-vision\Scripts\python.exe -m pip install -r backend/requirements-vision.txt
.\.venv-vision\Scripts\python.exe -m pip install "git+https://github.com/Ahmednull/L2CS-Net.git@a4d8f7fa5436a2b2b9f088471623b552a85811bd"
```

> Nếu máy cài Python 3.12, thay `py -3.11` bằng `py -3.12`.

Nếu chỉ chạy web/API không có AI, thay hai lệnh cài requirements-vision và L2CS bằng:

```powershell
.\.venv-vision\Scripts\python.exe -m pip install -r backend/requirements.txt
```

### 4. Cấu hình môi trường

Có thể chạy ngay với mặc định:

| Biến | Mặc định | Ý nghĩa |
| --- | --- | --- |
| `FOCUSSTUDY_DB` | `data/study.sqlite3` | File SQLite |
| `FOCUSSTUDY_DOCS` | `data/documents` | Thư mục tài liệu |
| `FOCUSSTUDY_MODELS` | `models` | Thư mục model |
| `FOCUSSTUDY_ALLOWED_ORIGINS` | `http://localhost:8082` | Origin được phép |

Backend local đọc biến môi trường của tiến trình, **không tự nạp `.env`**. `.env.example` là mẫu tham khảo. Đặt biến trong cùng cửa sổ chạy backend nếu cần đổi cấu hình:

```powershell
$env:FOCUSSTUDY_MODELS = "D:/FocusStudy/models"
```

Đường dẫn tương đối được tính từ thư mục đang chạy lệnh.

### 5. Migration và chạy backend

```powershell
.\.venv-vision\Scripts\python.exe -m alembic -c backend/alembic.ini upgrade head
.\.venv-vision\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

Nếu DB đã có dữ liệu, dừng backend và tạo backup bằng SQLite backup API trước khi nâng migration; không chỉ copy file SQLite khi đang dùng WAL.

### 6. Chạy frontend

Mở **PowerShell thứ hai** tại thư mục gốc dự án:

```powershell
cd frontend
npm ci
npm run dev
```

Giữ cả hai cửa sổ chạy và mở **http://localhost:8082**.

| Địa chỉ | Chức năng |
| --- | --- |
| http://localhost:8082 | Giao diện web |
| http://localhost:8000/docs | Tài liệu API |
| http://localhost:8000/api/v1/health | Backend trả `status: "ok"` |
| http://localhost:8000/api/v1/models/status | AI sẵn sàng khi `head.ready` và `gaze.ready` đều `true` |

Chờ backend nạp model xong rồi kiểm tra. Có file model trên đĩa chưa đồng nghĩa model đã chạy được.

## 👤 Sử dụng ứng dụng

1. Đăng ký và đăng nhập. Tài khoản mới có vai trò **user**.
2. Tạo phiên với mục tiêu, thời lượng và thêm PDF nếu cần.
3. Bấm **Bắt đầu**; chọn **Bật camera** và cấp quyền nếu muốn sử dụng webcam.
4. Mở **Hiệu chỉnh camera**, thực hiện các bước cho đầu và hướng nhìn theo hướng dẫn. Timer học dừng trong quá trình hiệu chỉnh.
5. Đóng màn hiệu chỉnh rồi bấm **Tiếp tục học** khi sẵn sàng. Camera đang bật được giữ lại khi đóng màn hiệu chỉnh.
6. Phản hồi lời nhắc, hoàn tất phiên, xem báo cáo và xuất Excel.

Dùng `localhost` hoặc HTTPS để trình duyệt cho phép camera. Camera không tự bật lại sau khi đã tắt. Khi bật lại hoặc restart backend, kiểm tra baseline theo hướng dẫn giao diện. Khung hình được xử lý trong bộ nhớ, không lưu ảnh/video webcam.

### Cấp quyền admin local

Repo không tự tạo admin cho một lần cài mới. Đăng ký tài khoản qua giao diện trước, dừng backend, rồi chạy từ thư mục gốc trong cửa sổ có cùng cấu hình `FOCUSSTUDY_DB` với backend:

```powershell
.\.venv-vision\Scripts\python.exe -c "import os,sqlite3; from pathlib import Path; from datetime import datetime; p=Path(os.environ.get('FOCUSSTUDY_DB','data/study.sqlite3')); assert p.is_file(), 'Khong tim thay DB'; email=input('Email cap admin: ').strip().lower(); db=sqlite3.connect(p); assert db.execute('SELECT 1 FROM users WHERE email_normalized=?',(email,)).fetchone(), 'Tai khoan chua dang ky'; backup=p.with_name(p.name+'.before-admin-'+datetime.now().strftime('%Y%m%d-%H%M%S')+'.bak'); target=sqlite3.connect(backup); db.backup(target); target.close(); db.execute('UPDATE users SET role=? WHERE email_normalized=?',('admin',email)); db.commit(); db.close(); print('Da cap admin. Backup:',backup)"
```

Lệnh kiểm tra tài khoản tồn tại và backup DB trước khi cấp quyền. Khởi động backend và đăng nhập lại để mở khu vực quản trị.

`backend/tools/ensure_ui_demo_admin.py` chỉ dành cho một DB demo cố định, không dùng để khởi tạo admin cho DB mới.

## 🐳 Chạy bằng Docker

Cần Docker Engine/Docker Desktop và Compose v2. Từ thư mục gốc:

```powershell
docker compose config
docker compose up --build -d
docker compose ps
```

Mở http://localhost:8082. Backend tự chạy migration lúc khởi động. DB/PDF được lưu bằng named volume; `models/` được mount chỉ đọc.

**Docker hiện chỉ cài backend cơ bản, chưa cài thư viện vision và L2CS.** Mount model chưa đủ để chạy AI. Dùng hướng dẫn Windows local phía trên để thử webcam với model thật.

Dừng container:

```powershell
docker compose down
```

## 🧪 Kiểm thử

### Backend

Từ thư mục gốc:

```powershell
.\.venv-vision\Scripts\python.exe -m pip install -r backend/requirements-dev.txt
.\.venv-vision\Scripts\python.exe -m pytest backend/tests -q
```

### Frontend

```powershell
cd frontend
npm test
npm run build
```

### Browser test

Playwright hiện gọi Python ở **`.venv/Scripts/python.exe`**, khác môi trường AI `.venv-vision`. Chuẩn bị môi trường test riêng từ thư mục gốc:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements-dev.txt
cd frontend
npx playwright install msedge
npm run test:browser
```

> Nếu máy cài Python 3.12, thay `py -3.11` bằng `py -3.12`.

Test mặc định dùng cổng **8001/8083** và dữ liệu riêng; cần để các cổng này trống. Các bộ test chuyên biệt có cấu hình `playwright.*.config.js` riêng. Test webcam dùng camera giả, không xác nhận độ chính xác của model với webcam thật.

## 🛠️ Xử lý lỗi thường gặp

| Hiện tượng | Cách kiểm tra |
| --- | --- |
| Model chưa sẵn sàng | Đúng file/đường dẫn, đã cài requirements-vision và L2CS trong Python chạy backend; đọc lý do ở `/api/v1/models/status`. |
| Không mở được camera | Quyền trình duyệt, ứng dụng khác đang chiếm camera, truy cập qua localhost/HTTPS. |
| Frontend lỗi API | Backend đã nạp xong ở cổng 8000; xem log backend. Vite proxy `/api` tới `127.0.0.1:8000`. |
| Cổng 8082 bị chiếm | Dừng frontend/container cũ; Vite dùng cổng cố định. |
| Thiếu bảng/cột DB | Chạy migration bằng đúng Python và cấu hình DB đang dùng. |
| Browser test thiếu Python | Tạo `.venv` và cài requirements-dev như hướng dẫn. |

## 📁 Cấu trúc dự án

```text
FocusStudy_HMI/
├── backend/       # FastAPI, model adapters, migration, tests
├── frontend/      # React/Vite, giao diện và browser tests
├── docs/          # Thiết kế và bàn giao
├── models/        # Model local, không lưu trong Git
├── data/          # DB và dữ liệu local, không lưu trong Git
├── compose.yaml
└── README.md
```