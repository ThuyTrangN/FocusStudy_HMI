from uuid import UUID
from fastapi import APIRouter, Depends, Query, UploadFile, Response
from sqlalchemy.orm import Session
from ...core.database import get_db
from ...core.dependencies import require_identity
from ...core.errors import STUB_RESPONSES
from ...core.contracts import Page, Model
from .schemas import Document,NumberedDocumentPage
from .dependencies import get_storage, get_detach, get_count_sessions
from . import service
from .response import OwnedPdfResponse

router = APIRouter(tags=["documents"], responses=STUB_RESPONSES)

@router.post("/documents", status_code=201)
def upload(file: UploadFile, user=Depends(require_identity), db: Session=Depends(get_db), storage=Depends(get_storage)) -> Document:
    return service.upload(db, user.id, file.file, file.filename, storage)

@router.get("/documents")
def list_documents(cursor: str | None=None, limit: int=Query(20, ge=1, le=100), query: str | None=None, page: int | None=Query(None,ge=1), user=Depends(require_identity), db: Session=Depends(get_db)) -> NumberedDocumentPage | Page[Document]:
    return service.list_documents(db, user.id, cursor, limit, query, page)

@router.get("/documents/{did}")
def metadata(did: UUID, user=Depends(require_identity), db: Session=Depends(get_db)) -> Document:
    return service.get_owned_document(db, user.id, did)

@router.get("/documents/{did}/file", response_class=Response, responses={200: {"content": {"application/pdf": {}}}})
def read_file(did: UUID, user=Depends(require_identity), db: Session=Depends(get_db), storage=Depends(get_storage)):
    path, filename, info = service.read_file(db, user.id, did, storage)
    return OwnedPdfResponse(path, filename=filename, stat_result=info)


class DocumentUsage(Model):
    """Number of sessions that reference this document."""
    document_id: UUID
    session_count: int


@router.get("/documents/{did}/usage")
def usage(did: UUID, user=Depends(require_identity), db: Session=Depends(get_db), count_fn=Depends(get_count_sessions)) -> DocumentUsage:
    """Return how many sessions reference this document (for pre-delete confirmation UI)."""
    # Verify ownership first
    service.get_owned_document(db, user.id, did)
    n = count_fn(db, str(did))
    return DocumentUsage(document_id=did, session_count=n)


@router.delete("/documents/{did}", status_code=204)
def delete_document(did: UUID, user=Depends(require_identity), db: Session=Depends(get_db), storage=Depends(get_storage), detach=Depends(get_detach)):
    service.delete_document(db, user.id, did, storage, detach)
    return Response(status_code=204)
