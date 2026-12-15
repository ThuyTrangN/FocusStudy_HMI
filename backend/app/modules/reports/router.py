from uuid import UUID
from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session
from ...core.database import get_db
from ...core.dependencies import require_identity
from ...core.contracts import UTC
from ...core.errors import STUB_RESPONSES
from ..auth.models import UserModel
from .schemas import Report, TimelinePage
from .sources import get_sources
from . import service

router = APIRouter(tags=["reports"], responses=STUB_RESPONSES)

@router.get("/sessions/{sid}/report")
def report(sid: UUID, response: Response, user: UserModel = Depends(require_identity),
           db: Session = Depends(get_db), sources=Depends(get_sources)) -> Report:
    response.headers["Cache-Control"] = "private, no-store"
    return service.report(sid, user_id=user.id, db=db, sources=sources)

@router.get("/sessions/{sid}/events")
def events(sid: UUID, response: Response, cursor: str | None = Query(None, max_length=2048),
           limit: int = Query(20, ge=1, le=100), type: str | None = None,
           as_of: UTC | None = None, expected_state_version: int | None = Query(None, ge=0),
           user: UserModel = Depends(require_identity), db: Session = Depends(get_db),
           sources=Depends(get_sources)) -> TimelinePage:
    response.headers["Cache-Control"] = "private, no-store"
    return service.events(sid, cursor, limit, type, user_id=user.id, db=db, sources=sources,
                          as_of=as_of, expected_state_version=expected_state_version)

@router.get("/sessions/{sid}/export.csv", response_class=Response,
            responses={200: {"content": {"text/csv": {}}}})
def export_csv(sid: UUID, user: UserModel = Depends(require_identity),
               db: Session = Depends(get_db), sources=Depends(get_sources)):
    content = service.export_csv(sid, user_id=user.id, db=db, sources=sources)
    return Response(content, media_type="text/csv; charset=utf-8", headers={
        "Content-Disposition": f'attachment; filename="focusstudy-{sid}.csv"',
        "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})


@router.get("/sessions/{sid}/export.xlsx", response_class=Response,
            responses={200: {"content": {"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": {}}}})
def export_xlsx(sid: UUID, user: UserModel = Depends(require_identity),
                db: Session = Depends(get_db), sources=Depends(get_sources)):
    content = service.export_xlsx(sid, user_id=user.id, db=db, sources=sources)
    return Response(
        content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": f'attachment; filename="focusstudy-{sid}.xlsx"',
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
