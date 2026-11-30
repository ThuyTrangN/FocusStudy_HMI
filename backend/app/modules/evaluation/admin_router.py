from typing import Annotated
from uuid import UUID
from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session
from ...core.database import get_db
from ...core.dependencies import require_admin
from .schemas import AdminFilters, AdminListFilters, AdminEvaluation, AdminEvaluationPage, AdminSummary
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
def export(db: Database, filters: Filters):
    return Response(admin_service.export_csv(db, filters), media_type="text/csv; charset=utf-8",
                    headers={"Cache-Control":"private, no-store", "X-Content-Type-Options":"nosniff",
                             "Content-Disposition":'attachment; filename="focusstudy-evaluations.csv"'})


@router.get("/admin/evaluations/{eid}", response_model=AdminEvaluation)
def detail(eid: UUID, db: Database, response: Response):
    private(response)
    return admin_service.detail(db, eid)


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
