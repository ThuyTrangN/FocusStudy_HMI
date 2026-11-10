from uuid import UUID
from fastapi import APIRouter, Depends, Query, UploadFile, Response
from ...core.contracts import Page
from .schemas import Document
from . import service
from ...core.dependencies import require_identity
from ...core.errors import STUB_RESPONSES

router = APIRouter(tags=["documents"], responses=STUB_RESPONSES)


@router.post("/documents", status_code=201, dependencies=[Depends(require_identity)])
def upload(file: UploadFile) -> Document:
    return service.upload(file.file)


@router.get("/documents", status_code=200, dependencies=[Depends(require_identity)])
def list_documents(cursor: str | None = None, limit: int = Query(20, ge=1, le=100), query: str | None = None) -> Page[Document]:
    return service.list_documents(cursor, limit, query)


@router.get("/documents/{did}", status_code=200, dependencies=[Depends(require_identity)])
def metadata(did: UUID) -> Document:
    return service.metadata(did)


@router.get("/documents/{did}/file", status_code=200, response_class=Response, responses={200: {"content": {"application/pdf": {}}}}, dependencies=[Depends(require_identity)])
def read_file(did: UUID) -> Response:
    return Response(service.read_file(did), media_type="application/pdf")


@router.delete("/documents/{did}", status_code=204, dependencies=[Depends(require_identity)])
def delete_document(did: UUID) -> None:
    return service.delete_document(did)
