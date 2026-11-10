from uuid import UUID
from fastapi import APIRouter, Depends
from .schemas import Batch, Accepted, Annotation, Survey, EvaluationInput, Evaluation, FinalSurvey
from . import service
from ...core.dependencies import require_identity
from ...core.errors import STUB_RESPONSES

router = APIRouter(tags=["evaluation"], responses=STUB_RESPONSES)


@router.post("/sessions/{sid}/interactions", status_code=200, dependencies=[Depends(require_identity)])
def interactions(sid: UUID, body: Batch) -> Accepted:
    return service.interactions(sid, body)


@router.post("/sessions/{sid}/annotations", status_code=200, dependencies=[Depends(require_identity)])
def annotate(sid: UUID, body: Annotation) -> Annotation:
    return service.annotate(sid, body)


@router.put("/sessions/{sid}/survey", status_code=200, dependencies=[Depends(require_identity)])
def session_survey(sid: UUID, body: Survey) -> Survey:
    return service.session_survey(sid, body)


@router.post("/evaluations", status_code=201, dependencies=[Depends(require_identity)])
def create(body: EvaluationInput) -> Evaluation:
    return service.create(body)


@router.get("/evaluations/{eid}", status_code=200, dependencies=[Depends(require_identity)])
def evaluation(eid: UUID) -> Evaluation:
    return service.evaluation(eid)


@router.put("/evaluations/{eid}/survey", status_code=200, dependencies=[Depends(require_identity)])
def final_survey(eid: UUID, body: FinalSurvey) -> FinalSurvey:
    return service.final_survey(eid, body)
