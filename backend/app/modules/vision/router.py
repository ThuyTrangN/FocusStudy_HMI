from fastapi import APIRouter
from . import service
from .schemas import ModelsStatus

router = APIRouter(tags=["vision"])

@router.get("/models/status")
def model_status() -> ModelsStatus:
    """Public scaffold readiness only. No model or checkpoint is loaded."""
    return service.status()
