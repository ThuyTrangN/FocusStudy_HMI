# FocusStudy - Hoan thien Sessions nhieu PDF va Quyen Admin

Tai lieu ban giao ky thuat chi tiet tu Huy (phu trach Core, Auth, Sessions) danh cho nhom va Trang (Documents/Evaluations).
Pham vi trien khai tuan thu thoa thuan ngay 21/11/2026. Khong su dung emoji.

---

## 1. Tong quan thay doi

Nang cap he thong FocusStudy tu che do mot tai lieu duy nhat moi phien hoc sang ho tro danh sach nhieu PDF cho mot phien, dong thoi bo sung he thong phan quyen admin cho he thong quan tri khao sat va danh gia.

Cac phan viec chinh da hoan thanh:
1. Migration va Co so du lieu:
   - Tao bang lien ket `session_documents` (session_id, document_id, linked_at) voi primary key kep de chong trung lap.
   - Tu dong backfill du lieu cu: copy toan bo `document_id` hop le tu `study_sessions` sang `session_documents`.
   - Giu nguyen cot `study_sessions.document_id` dong vai tro la tai lieu dang doc (active document).
   - Bo sung cot `users.role` (varchar(16), mac dinh 'user', NOT NULL, server_default='user').
2. API Phien - PDF (Multi-document):
   - GET `/api/v1/sessions/{sid}/documents`: Liet ke toan bo PDF duoc lien ket kem theo ID tai lieu dang doc va `state_version`.
   - PUT `/api/v1/sessions/{sid}/documents/{did}`: Lien ket PDF vao phien. Thao tac idempotent (them lai khong nhan doi ban ghi).
   - DELETE `/api/v1/sessions/{sid}/documents/{did}`: Go PDF khoi phien. Neu PDF do dang doc, tu dong chuyen `document_id` ve null va tang `state_version`.
   - PUT `/api/v1/sessions/{sid}/active-document/{did}`: Chon PDF dang doc tu danh sach da lien ket.
   - PUT `/api/v1/sessions/{sid}/document`: Endpoint cu tiep tuc duoc ho tro cho backward compatibility.
   - Chan moi thao tac them, go hoac chon tai lieu neu phien da o trang thai ket thuc (`completed` hoac `cancelled`), tra ve loi 409 Conflict.
3. Ho tro quy trinh xoa thu vien tai lieu (Documents service integration):
   - Cung cap ham `count_sessions_using_document(db, document_id) -> int` de phuc vu endpoint `GET /api/v1/documents/{did}/usage`.
   - Cung cap ham `detach_document(db, user_id, document_id) -> None` chay trong transaction cua Documents: go sach toan bo lien ket tai lieu trong `session_documents`, dong thoi neu tai lieu dang la active document o bat ky phien nao cua user, set `document_id = None` va tang `state_version`. Khong commit de Documents quan ly boundary transaction.
4. Xac thuc va Phan quyen Admin:
   - Them truong `role` vao schema `User` trong response cua `POST /auth/register`, `POST /auth/login`, `GET /auth/me`.
   - Cung cap dependency `require_admin` trong `backend/app/core/dependencies.py`:
     - Tra ve 401 Unauthorized neu chua dang nhap.
     - Tra ve 403 Forbidden neu user co role khong phai 'admin' (code: FORBIDDEN, reason: admin_required).
   - Tai khoan moi dang ky mac dinh co role la 'user'. Quyen admin duoc cap thong qua co che tin cay phia backend / DB administration.
5. Kiem thu toan dien:
   - 45 test case chay qua pytest deu vuot qua thanh cong 100% (Auth, Sessions, Realtime, Documents, Multi-Doc, Scaffold).

---

## 2. Chi tiet Database va Migration

### 2.1. File migration moi: `backend/migrations/versions/0003_session_documents_and_admin_role.py`
- Revision ID: `0003_session_docs_admin`
- Down revision: `documents_001`
- Noi dung:
  - Tao bang `session_documents`:
    - `session_id`: VARCHAR(36), FK den `study_sessions.id` ON DELETE CASCADE.
    - `document_id`: VARCHAR(36), FK den `documents.id` ON DELETE CASCADE.
    - `linked_at`: DATETIME(timezone=True), NOT NULL.
    - Primary key: `(session_id, document_id)`.
    - Index: `ix_session_documents_document` tren `document_id`.
  - Backfill script:
    `INSERT INTO session_documents (session_id, document_id, linked_at) SELECT id, document_id, COALESCE(created_at, datetime('now')) FROM study_sessions WHERE document_id IS NOT NULL`
  - Alter table `users`:
    - Bo sung cot `role` VARCHAR(16) voi default 'user'.

---

## 3. Danh sach Endpoints va Schema Mau

### 3.1. Danh sach tai lieu cua phien
`GET /api/v1/sessions/{sid}/documents`
- Response 200 OK:
```json
{
  "items": [
    {
      "document_id": "848ba334-a148-4cb1-b845-a4b5adcd73c2",
      "linked_at": "2026-11-23T03:30:00Z"
    },
    {
      "document_id": "31b268f7-0873-4541-b0be-c8ff46241a4a",
      "linked_at": "2026-11-23T03:35:00Z"
    }
  ],
  "active_document_id": "848ba334-a148-4cb1-b845-a4b5adcd73c2",
  "state_version": 2
}
```

### 3.2. Them tai lieu vao phien
`PUT /api/v1/sessions/{sid}/documents/{did}`
- Dieu kien: `did` phai thuoc quyen so huu cua user hien tai. Phien phai chua ket thuc.
- Idempotent: Neu da lien ket tu truoc, response tra ve 200 voi danh sach hien tai ma khong tao ban ghi duplicate hay gay loi.
- Response 200 OK: Tra ve `SessionDocumentList` cap nhat.

### 3.3. Go tai lieu khoi phien
`DELETE /api/v1/sessions/{sid}/documents/{did}`
- Dieu kien: Phien chua ket thuc.
- Xu ly: Xoa ban ghi khoi `session_documents`. Neu `did` dang la active document cua phien, `document_id` duoc set ve `null`, `state_version` tang len 1.
- Response 200 OK: Tra ve `SessionDocumentList` cap nhat.

### 3.4. Chon tai lieu dang doc
`PUT /api/v1/sessions/{sid}/active-document/{did}`
- Dieu kien: `did` phai da duoc lien ket voi phien tu truoc. Neu chua lien ket, tra ve 404 Not Found.
- Xu ly: Cap nhat `study_sessions.document_id = did`, tang `state_version`.
- Response 200 OK: Tra ve `SessionDocumentList` cap nhat.

### 3.5. Kiem tra so luong phien su dung tai lieu
`GET /api/v1/documents/{did}/usage`
- Phuc vu popup canh bao xoa cua giao dien nguoi dung.
- Response 200 OK:
```json
{
  "document_id": "848ba334-a148-4cb1-b845-a4b5adcd73c2",
  "session_count": 3
}
```

### 3.6. Thong tin User va Role
`GET /api/v1/auth/me`
- Response 200 OK:
```json
{
  "id": "18f50c76-58c9-4a0b-87b4-c2c31e42f61a",
  "email": "user@example.com",
  "name": "Nguyen Van A",
  "role": "user"
}
```

---

## 4. Huong dan su dung dependency `require_admin` cho Trang

Trang co the su dung truc tiep dependency `require_admin` khi xay dung cac router quan tri trong module Evaluation va Reports:

```python
from fastapi import APIRouter, Depends
from backend.app.core.dependencies import require_admin
from backend.app.modules.auth.models import UserModel

admin_router = APIRouter(prefix="/admin", tags=["admin"])

@admin_router.get("/evaluations")
def list_all_evaluations(admin: UserModel = Depends(require_admin)):
    # Chi co user voi role == 'admin' moi co the vao day
    # Neu chua dang nhap -> 401 Unauthorized
    # Neu role == 'user' -> 403 Forbidden voi reason: admin_required
    return {"message": "Admin access granted"}
```

---

## 5. Danh gia kiem thu

File kiem thu moi: `backend/tests/sessions/test_multi_doc.py`
Bao phu toan bo cac tinh huong kiem thu:
1. `test_add_list_remove_documents`: Them 2 PDF khac nhau, kiem tra danh sach, go 1 PDF, kiem tra lai danh sach.
2. `test_duplicate_link_is_idempotent`: Them cung mot PDF 2 lan khong sinh duplication va khong doi version o lan thu 2.
3. `test_select_active_document`: Chon PDF dang doc, kiem tra loi 404 khi chon mot PDF chua lien ket.
4. `test_terminated_session_blocks_mutation`: Phien da cancel hoac finish bi tu choi 409 Conflict doi voi moi thao tac sua doi tai lieu.
5. `test_same_pdf_two_sessions`: Cung mot PDF duoc su dung hop le o 2 phien hoc khac nhau cua cung mot tai khoan.
6. `test_library_delete_detaches_from_all_sessions`: Xoa PDF o muc thu vien tu dong go toan bo khoi `session_documents`, dua `document_id` o cac phien ve null va tang `state_version`.
7. `test_usage_count_endpoint`: Endpoint usage tra ve chinh xac so luong phien dang lien ket truoc va sau khi add/remove.
8. `test_auth_me_returns_role`: Endpoint `/auth/me` tra ve dung truong role.
9. `test_require_admin_blocks_regular_user`: Chan user thuong voi ma loi 403 Forbidden, cho phep admin truy cap.
10. `test_admin_grant_via_db`: Cap quyen admin truc tiep qua SQL duoc phan anh ngay lap tuc len session va `/auth/me`.
11. `test_legacy_document_id_backfilled`: Khoi tao phien voi document_id theo kieu cu dong thoi tao ban ghi trong session_documents.

Ket qua chay kiem thu tong the:
45/45 test cases PASSED.
