# Ghép Kha vào main — 12/12/2026

Nền main 65a3460, nhánh Kha df831a6. Giữ receipt/retry của Kha và guards terminal/owner của main tại Support router. Không sửa UI camera hay dữ liệu thật.

Migration Kha trước đây trùng ID 20261211_01 với index lịch sử của Huy. File coverage được đổi thành 20261212_02, nối sau head main 20261212_01; các migration main/Trang không thay đổi.

Chỉ migrate DB fixture. Nếu máy đã áp dụng migration coverage cũ của Kha dưới ID 20261211_01, KHÔNG upgrade trực tiếp vì cùng ID có hai ý nghĩa. Cần backup nhất quán, kiểm tra schema/bảng signal_summaries, support_receipts, ratings.history_json và lập kế hoạch chuyển revision riêng; không stamp/downgrade/xóa DB thật tự động. DB main ở 20261211_01 (history indexes) hoặc 20261212_01 đi theo chain bình thường.

Coverage lưu SQLite; không lưu frame/video. Test mô hình giả không chứng minh độ chính xác camera thật. Chưa merge main hoặc deploy.

Kết quả kiểm thử bản ghép: toàn backend 291 passed, không skip (132.10s); thêm test guards terminal/receipt mới 1 passed riêng. Alembic một head 20261212_02. Các test gồm HTTP/WS synthetic calibration→Support→Reports/CSV, A/B, restart/coverage và migration fixture. Chưa chứng nhận model/camera thật.
