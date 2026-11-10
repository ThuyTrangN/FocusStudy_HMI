from uuid import UUID
from fastapi import APIRouter, Depends, Query
from ...core.contracts import Page
from ..sessions.schemas import SessionSnapshot, SupportState
from .schemas import Toggle, Prompt, Shown, Feedback, FeedbackResult, Rating
from . import service
from ...core.dependencies import require_identity
from ...core.errors import STUB_RESPONSES

router = APIRouter(tags=["support"], responses=STUB_RESPONSES)


@router.put("/sessions/{sid}/support", status_code=200, dependencies=[Depends(require_identity)])
def toggle(sid: UUID, body: Toggle) -> SessionSnapshot:
    return service.toggle(sid, body)


@router.get("/sessions/{sid}/support", status_code=200, dependencies=[Depends(require_identity)])
def state(sid: UUID) -> SupportState:
    return service.state(sid)


@router.get("/sessions/{sid}/prompts", status_code=200, dependencies=[Depends(require_identity)])
def prompts(sid: UUID, cursor: str | None = None, limit: int = Query(20, ge=1, le=100)) -> Page[Prompt]:
    return service.prompts(sid, cursor, limit)


@router.post("/sessions/{sid}/prompts/{pid}/shown", status_code=200, dependencies=[Depends(require_identity)])
def shown(sid: UUID, pid: UUID, body: Shown) -> Prompt:
    return service.shown(sid, pid, body)


@router.post("/sessions/{sid}/prompts/{pid}/feedback", status_code=201, dependencies=[Depends(require_identity)])
def feedback(sid: UUID, pid: UUID, body: Feedback) -> FeedbackResult:
    return service.feedback(sid, pid, body)


@router.put("/sessions/{sid}/prompts/{pid}/rating", status_code=200, dependencies=[Depends(require_identity)])
def rate(sid: UUID, pid: UUID, body: Rating) -> Rating:
    return service.rate(sid, pid, body)
