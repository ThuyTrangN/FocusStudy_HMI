from typing import Annotated
from uuid import UUID
from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session
from ...core.database import get_db
from ...core.dependencies import require_admin
from .schemas import AdminFilters, AdminListFilters, AdminEvaluation, AdminEvaluationPage, AdminSummary, AdminEvaluationDetail, AdminExportFilters
from . import admin_service, service

router = APIRouter(tags=["admin-evaluation"], dependencies=[Depends(require_admin)])
Database = Annotated[Session, Depends(get_db)]
Filters = Annotated[AdminFilters, Query()]


def private(response):
    response.headers["Cache-Control"] = "private, no-store"


@router.get("/admin/evaluations", response_model=AdminEvaluationPage)
def listing(db: Database, response: Response, filters: Annotated[AdminListFilters, Query()]):
    private(response)
    return admin_service.listing(db, AdminFilters(**filters.model_dump(exclude={"cursor", "limit"})), filters.cursor, filters.limit)


@router.get("/admin/evaluations/summary", response_model=AdminSummary)
def summary(db: Database, response: Response, filters: Filters):
    private(response)
    return admin_service.summary(db, filters)


@router.get("/admin/evaluations/export.csv")
def export(db: Database, filters: Annotated[AdminExportFilters, Query()]):
    from . import selected_export
    base = AdminFilters(**filters.model_dump(exclude={"groups"}))
    content = (admin_service.export_csv(db, base) if filters.groups is None
               else selected_export.export_csv(db, base, filters.groups))
    return Response(content, media_type="text/csv; charset=utf-8",
                    headers={"Cache-Control":"private, no-store", "X-Content-Type-Options":"nosniff",
                             "Content-Disposition":'attachment; filename="focusstudy-evaluations.csv"'})


@router.get("/admin/evaluations/{eid}", response_model=AdminEvaluationDetail)
def detail(eid: UUID, db: Database, response: Response):
    private(response)
    result = admin_service.detail(db, eid)
    handling = []
    for item in result.sessions:
        if item.survey.status == "available":
            handling.append(reviews.current(db, "session", item.id).model_dump(mode="json"))
    if result.final_survey.status == "available":
        handling.append(reviews.current(db, "final", eid).model_dump(mode="json"))
    return AdminEvaluationDetail(**result.model_dump(), feedback_reviews=handling)


@router.get("/admin/sessions/{sid}/survey/history")
def session_history(sid: UUID, db: Database, response: Response,
                    cursor: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=100)):
    private(response)
    return service.history(db, "session", sid, cursor, limit)


@router.get("/admin/evaluations/{eid}/survey/history")
def final_history(eid: UUID, db: Database, response: Response,
                  cursor: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=100)):
    private(response)
    return service.history(db, "final", eid, cursor, limit)


# Handling metadata endpoints inherit require_admin and CSRF from this router.
from . import reviews


@router.get("/admin/sessions/{sid}/survey/review", response_model=reviews.ReviewView)
def session_review(sid: UUID, db: Database, response: Response):
    private(response)
    return reviews.current(db, "session", sid)


@router.patch("/admin/sessions/{sid}/survey/review", response_model=reviews.ReviewView)
def update_session_review(sid: UUID, body: reviews.ReviewPatch, db: Database,
                          response: Response, admin=Depends(require_admin)):
    private(response)
    return reviews.update(db, "session", sid, body, admin)


@router.get("/admin/evaluations/{eid}/survey/review", response_model=reviews.ReviewView)
def final_review(eid: UUID, db: Database, response: Response):
    private(response)
    return reviews.current(db, "final", eid)


@router.patch("/admin/evaluations/{eid}/survey/review", response_model=reviews.ReviewView)
def update_final_review(eid: UUID, body: reviews.ReviewPatch, db: Database,
                        response: Response, admin=Depends(require_admin)):
    private(response)
    return reviews.update(db, "final", eid, body, admin)


@router.get("/admin/sessions/{sid}/survey/review/history")
def session_review_history(sid: UUID, db: Database, response: Response,
                           offset: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=100)):
    private(response)
    return reviews.history(db, "session", sid, offset, limit)


@router.get("/admin/evaluations/{eid}/survey/review/history")
def final_review_history(eid: UUID, db: Database, response: Response,
                         offset: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=100)):
    private(response)
    return reviews.history(db, "final", eid, offset, limit)
