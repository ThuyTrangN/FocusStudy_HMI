from uuid import UUID
from fastapi import APIRouter, Depends, Query, Response
from ...core.contracts import Page
from ..behavior.schemas import BehaviorEvent
from .schemas import Report
from . import service
from ...core.dependencies import require_identity
from ...core.errors import STUB_RESPONSES

router = APIRouter(tags=["reports"], responses=STUB_RESPONSES)


@router.get("/sessions/{sid}/report", status_code=200, dependencies=[Depends(require_identity)])
def report(sid: UUID) -> Report:
    return service.report(sid)


@router.get("/sessions/{sid}/events", status_code=200, dependencies=[Depends(require_identity)])
def events(sid: UUID, cursor: str | None = None, limit: int = Query(20, ge=1, le=100), type: str | None = None) -> Page[BehaviorEvent]:
    return service.events(sid, cursor, limit, type)


@router.get("/sessions/{sid}/export.csv", status_code=200, response_class=Response, responses={200: {"content": {"text/csv": {}}}}, dependencies=[Depends(require_identity)])
def export_csv(sid: UUID) -> Response:
    return Response(service.export_csv(sid), media_type="text/csv")
