from typing import Annotated
from uuid import UUID
from fastapi import APIRouter, Depends, Header, Query, Response
from sqlalchemy.orm import Session
from .schemas import Batch, Accepted, Annotation, Survey, EvaluationInput, Evaluation, FinalSurvey
from . import service, repository
from ..auth.models import UserModel
from ...core.database import get_db
from ...core.dependencies import require_identity, require_admin
from ...core.errors import STUB_RESPONSES

router = APIRouter(tags=["evaluation"], responses={k:v for k,v in STUB_RESPONSES.items() if k != 501})
User = Annotated[UserModel, Depends(require_identity)]
Database = Annotated[Session, Depends(get_db)]

@router.post("/evaluations", status_code=201)
def create(body: EvaluationInput, user: User, db: Database,
           request_id: UUID | None = Header(default=None, alias="X-Idempotency-Key")) -> Evaluation:
    return service.create(db, user.id, body, request_id)


@router.get("/evaluations")
def list_owned(user: User, db: Database) -> list[Evaluation]:
    return [service.describe(db, row) for row in repository.list_owned(db, user.id)]


@router.get("/evaluations/{eid}")
def evaluation(eid: UUID, user: User, db: Database) -> Evaluation:
    return service.evaluation(db, user.id, eid)


@router.get("/sessions/{sid}/survey")
def get_survey(sid: UUID, user: User, db: Database, response: Response) -> Survey:
    body = service.survey(db, user.id, sid)
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["ETag"] = repository.survey_etag(body)
    return body


@router.get("/evaluations/{eid}/survey")
def get_final_survey(eid: UUID, user: User, db: Database, response: Response) -> FinalSurvey:
    body = service.final_survey(db, user.id, eid)
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["ETag"] = repository.survey_etag(body)
    return body


@router.put("/sessions/{sid}/survey")
def put_survey(sid: UUID, body: Survey, user: User, db: Database, response: Response,
               expected: str | None = Header(default=None, alias="If-Match")) -> Survey:
    result = service.survey(db, user.id, sid, body, expected)
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["ETag"] = repository.survey_etag(result)
    return result


@router.put("/evaluations/{eid}/survey")
def put_final_survey(eid: UUID, body: FinalSurvey, user: User, db: Database, response: Response,
                     expected: str | None = Header(default=None, alias="If-Match")) -> FinalSurvey:
    result = service.final_survey(db, user.id, eid, body, expected)
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["ETag"] = repository.survey_etag(result)
    return result


@router.post("/sessions/{sid}/interactions")
def interactions(sid: UUID, body: Batch, user: User, db: Database) -> Accepted:
    return service.interactions(db, user.id, sid, body)


@router.post("/sessions/{sid}/annotations")
def annotate(sid: UUID, body: Annotation, user: User, db: Database) -> Annotation:
    return service.annotate(db, user.id, sid, body)


@router.get("/evaluation-questionnaires")
def questionnaires(user: User):
    from .questionnaires import CATALOG
    return CATALOG


Admin = Annotated[UserModel, Depends(require_admin)]

@router.get("/admin/sessions/{sid}/survey/history")
def session_history(sid: UUID, admin: Admin, db: Database, response: Response,
                    cursor: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=100)):
    response.headers["Cache-Control"] = "private, no-store"
    return service.history(db, "session", sid, cursor, limit)


@router.get("/admin/evaluations/{eid}/survey/history")
def final_history(eid: UUID, admin: Admin, db: Database, response: Response,
                  cursor: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=100)):
    response.headers["Cache-Control"] = "private, no-store"
    return service.history(db, "final", eid, cursor, limit)
