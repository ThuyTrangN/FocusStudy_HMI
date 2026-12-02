from fastapi import APIRouter
from . import service
from .schemas import ModelsStatus

router = APIRouter(tags=["vision"])

@router.get("/models/status")
def model_status() -> ModelsStatus:
    """Readiness of the locally configured head and gaze models."""
    return service.status()
