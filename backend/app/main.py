from contextlib import asynccontextmanager
from fastapi import FastAPI, APIRouter
from .core.config import Settings
from .core.database import open_engine
from .core.errors import install_errors
from .core.contracts import Model
from .modules.auth.router import router as auth
from .modules.sessions.router import router as sessions
from .modules.documents.router import router as documents
from .modules.vision.router import router as vision
from .modules.vision import service as vision_service
from .modules.calibration.router import router as calibration
from .modules.support.router import router as support
from .modules.reports.router import router as reports
from .modules.evaluation.router import router as evaluation
from .realtime.endpoint import router as realtime

@asynccontextmanager
async def lifespan(app):
    settings = Settings.load()
    settings.docs.mkdir(parents=True, exist_ok=True)
    app.state.settings = settings
    app.state.engine = open_engine(settings.db)
    app.state.vision_service, app.state.models_status = vision_service.initialize(settings)
    try:
        yield
    finally:
        vision_service.close()
        app.state.engine.dispose()

app = FastAPI(title="FocusStudy", version="0.1.0", lifespan=lifespan,
              description="Business routes describe target contracts and currently return 501.")
install_errors(app)
api = APIRouter(prefix="/api/v1")

class Health(Model):
    status: str

@api.get("/health", tags=["system"])
def health() -> Health:
    return Health(status="ok")

for router in (auth, sessions, documents, calibration, vision, support, reports, evaluation, realtime):
    api.include_router(router)
app.include_router(api)
