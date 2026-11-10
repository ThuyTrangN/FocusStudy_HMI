from uuid import UUID
from fastapi import APIRouter, Depends
from ...core.contracts import Event
from .schemas import Begin, Run, Current, Target, Progress, CalibrationResult
from . import service
from ...core.dependencies import require_identity
from ...core.errors import STUB_RESPONSES

router = APIRouter(tags=["calibration"], responses=STUB_RESPONSES)


@router.post("/sessions/{sid}/calibrations", status_code=201, dependencies=[Depends(require_identity)])
def begin(sid: UUID, body: Begin) -> Run:
    return service.begin(sid, body)


@router.get("/sessions/{sid}/calibrations/current", status_code=200, dependencies=[Depends(require_identity)])
def current(sid: UUID) -> Current:
    return service.current(sid)


@router.post("/sessions/{sid}/calibrations/{cid}/target", status_code=200, dependencies=[Depends(require_identity)])
def target(sid: UUID, cid: UUID, body: Target) -> Progress:
    return service.target(sid, cid, body)


@router.post("/sessions/{sid}/calibrations/{cid}/finish", status_code=200, dependencies=[Depends(require_identity)])
def finish(sid: UUID, cid: UUID, body: Event) -> CalibrationResult:
    return service.finish(sid, cid, body)


@router.post("/sessions/{sid}/calibrations/{cid}/cancel", status_code=200, dependencies=[Depends(require_identity)])
def cancel(sid: UUID, cid: UUID, body: Event) -> CalibrationResult:
    return service.cancel(sid, cid, body)
