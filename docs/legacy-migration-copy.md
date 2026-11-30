# Đối soát graph 0003 cũ trên bản sao — 24/11/2026

## Vấn đề đã tái hiện

Commit 4d51c93 phát hành 0003_session_docs_admin với parent documents_001. Graph đã tích hợp tại738329d đổi parent thành evaluation_002. Vì vậy có DB mang revision0003, có users.role/session_documents nhưng không có Evaluation. Upgrade thông thường lên evaluation_003 thất bại `no such table: evaluations`. Không được stamp để che thiếu bảng hoặc chạy code hiện tại trên schema đó.

DB local kiểm tra đợt này KHÔNG thuộc biến thể lỗi: data/study.sqlite3 có Evaluation tại0003. Bản sao SQLite backup API của DB đó nâng head trực tiếp thành công, dữ liệu cũ giữ nguyên. Không chạy chuyển đổi này trên DB thật.

## Cơ chế chỉ tạo bản sao mới

`backend/migrations/legacy_copy.py` kiểm tra source read-only: revision đúng0003, không có bất kỳ bảng Evaluation/history nào, có role/link, mọi study_sessions.evaluation_id đều NULL, integrity/FK hợp lệ. Nếu thiếu/mơ hồ, dừng để kiểm tra thủ công. Không cố đoán owner của evaluation_id cũ. Không cho đích tồn tại, trùng nguồn hoặc ghi đè. Copy bằng SQLite backup API, bao gồm dữ liệu WAL đã commit; không copy riêng file chính.

Trên đích mới, trong transaction, thực hiện đúng upgrade evaluation_001/evaluation_002 đã phát hành để bổ sung phần graph từng bị bỏ qua. Giữ revision0003 đang phản ánh các thao tác0003 đã thực hiện; không stamp/đổi nhãn revision để giả đã migrate. Tiếp theo chạy Alembic upgrade head bình thường trên chính đích đó. Không sửa file migration cũ, không thêm head mới. Không dựng Evaluation/consent/câu trả lời/histories giả. Không đọc/ghi/xóa kho PDF. Nếu lỗi trong chuyển đổi, rollback đích; bản sao đích có thể còn và phải xem xét, không tự xóa/ghi đè để retry.

## Chạy chỉ trên bản thử được phép

Từ D:/Trang/HMI, trước tiên chuẩn bị bản sao nhất quán để đối soát. Ví dụ đường dẫn dưới data/acceptance-<run> đều là dữ liệu thử, không thay DB thật:

```powershell
.\.venv\Scripts\python.exe -m backend.migrations.legacy_copy --source data/acceptance-<run>/historical.sqlite3 --destination data/acceptance-<run>/reconciled.sqlite3
$env:FOCUSSTUDY_DB = 'D:/Trang/HMI/data/acceptance-<run>/reconciled.sqlite3'
$env:FOCUSSTUDY_DOCS = 'D:/Trang/HMI/data/acceptance-<run>/trial-documents'
$env:FOCUSSTUDY_MODELS = 'D:/Trang/HMI/data/acceptance-<run>/trial-models'
.\.venv\Scripts\python.exe -m alembic -c backend/alembic.ini upgrade head
```

Đối chiếu tài khoản, metadataPDF, phiên, liên kết, đáp án gốc, FK và integrity trước khi cân nhắc thay thế dữ liệu triển khai. **Không có tự thay thế nguồn, restore, apply trên nguồn hoặc nâng DB thật trong utility hay đợt nghiệm thu này.** DB đã có một phần Evaluation cần kế hoạch riêng; tool từ chối, không sửa tất cả.

## Bằng chứng

`backend/tests/evaluation/test_legacy_graph.py`: dựng fixture graph lịch sử (gán revision chỉ để mô phỏng DB lịch sử, không dùng như cách nâng cấp); tái hiện upgrade thất bại; chuyển đổi bản sao rồi upgrade head; giữ nguyên users/documents/session/link và role=user, không tạo Evaluation/history; integrity=ok/FK=[]; nguồn byte-identical; từ chối destination tồn tại, schema không khớp và legacy owner mơ hồ. Ca WAL giữ connection nguồn mở với hàng chỉ có trong WAL, backup vẫn giữ hàng đó. 3 tests passed trong lượt targeted cuối; 2 ca đầu cũng nằm trong146 regression backend passed. Không cộng số ca trùng thành tổng giả.

Hoàn tác code bằng git revert commit chứa utility/test/tài liệu này. Không downgrade schema, không xóa bản sao, không reset --hard. Commit không chứa DB/PDF hoặc evidence.
