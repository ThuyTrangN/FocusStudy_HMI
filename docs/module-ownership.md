# Phân công
| Người | Phạm vi | Việc tiếp theo |
|---|---|---|
| Trang | Documents, Reports, Evaluation, trang thử browser | Chốt metadata PDF và hợp đồng số liệu báo cáo. Ghép upload/list với kiểm tra owner. |
| Huy | Core, Auth, Sessions, Realtime, điều phối migration và Docker | Làm cookie/CSRF, ownership, lifecycle/version và auth WS. |
| Linh | Head adapter, Vision service/matching, Calibration, head behavior | Kiểm tra góc bằng frame thật, thống nhất matching và shape baseline với Kha. |
| Kha | Gaze adapter/calibrator, gaze detector, fusion, Support | Kiểm tra checkpoint/crop và chốt event, prompt, feedback với Linh/Huy. |

Từng chủ module viết schema, API, repository, migration và test phần mình. Huy điều phối thứ tự migration. Linh và Kha cùng review tín hiệu trước khi nối coordinator.
