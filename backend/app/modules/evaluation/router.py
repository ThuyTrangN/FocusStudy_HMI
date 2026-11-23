from typing import Annotated
from uuid import UUID
from fastapi import APIRouter, Depends, Header
from sqlalchemy.orm import Session
from .schemas import Batch, Accepted, Annotation, Survey, EvaluationInput, Evaluation, FinalSurvey
from . import service, repository
from ..auth.models import UserModel
from ...core.database import get_db
from ...core.dependencies import require_identity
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
def get_survey(sid: UUID, user: User, db: Database) -> Survey:
    return service.survey(db, user.id, sid)


@router.get("/evaluations/{eid}/survey")
def get_final_survey(eid: UUID, user: User, db: Database) -> FinalSurvey:
    return service.final_survey(db, user.id, eid)


@router.put("/sessions/{sid}/survey")
def put_survey(sid: UUID, body: Survey, user: User, db: Database) -> Survey:
    return service.survey(db, user.id, sid, body)


@router.put("/evaluations/{eid}/survey")
def put_final_survey(eid: UUID, body: FinalSurvey, user: User, db: Database) -> FinalSurvey:
    return service.final_survey(db, user.id, eid, body)


@router.post("/sessions/{sid}/interactions")
def interactions(sid: UUID, body: Batch, user: User, db: Database) -> Accepted:
    return service.interactions(db, user.id, sid, body)


@router.post("/sessions/{sid}/annotations")
def annotate(sid: UUID, body: Annotation, user: User, db: Database) -> Annotation:
    return service.annotate(db, user.id, sid, body)
