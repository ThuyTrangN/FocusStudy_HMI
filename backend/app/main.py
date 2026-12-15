import backend.app.modules.reports.audit  # register audit mapping
"""FocusStudy Backend Application Entrypoint.

Configures FastAPI lifespan, database engine, error handlers, and includes
all modular REST and WebSocket routers under /api/v1 prefix.
"""

import asyncio
from contextlib import asynccontextmanager, suppress
from fastapi import APIRouter, FastAPI
from .core.config import Settings
from .core.contracts import Model
from .core.database import open_engine
from .core.errors import install_errors
from .modules.auth.router import router as auth
from .modules.sessions.router import router as sessions
from .modules.documents.router import router as documents
from .modules.vision.router import router as vision
from .modules.calibration.router import router as calibration
from .modules.support.router import router as support
from .modules.reports.router import router as reports
from .modules.evaluation.router import router as evaluation
from .modules.evaluation.admin_router import router as admin_evaluation
from .realtime.endpoint import router as realtime


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage application startup and shutdown lifecycle."""
    settings = Settings.load()
    settings.docs.mkdir(parents=True, exist_ok=True)
    try:
        settings.models.mkdir(parents=True, exist_ok=True)
    except Exception:
        # Ignore if models directory is mounted read-only
        pass

    app.state.settings = settings
    app.state.engine = open_engine(settings.db)
    # Load the local vision models once per API process. A missing optional
    # checkpoint keeps the rest of the application available and is exposed by
    # /models/status, instead of silently pretending frames were processed.
    from .modules.vision import service as vision_service
    vision_service.initialize(settings)
    from .modules.sessions.auto_finish import watch
    deadline_task = asyncio.create_task(watch(app.state.engine))
    try:
        yield
    finally:
        deadline_task.cancel()
        with suppress(asyncio.CancelledError):
            await deadline_task
        vision_service.close()
        app.state.engine.dispose()


app = FastAPI(
    title="FocusStudy",
    version="0.1.0",
    lifespan=lifespan,
    description="FocusStudy HMI Backend API and Realtime Stream Service.",
)

# Install standard error handlers and request ID tracing
install_errors(app)

api = APIRouter(prefix="/api/v1")


class Health(Model):
    """Liveness probe response."""

    status: str


@api.get("/health", tags=["system"])
def health() -> Health:
    """Service liveness probe endpoint."""
    return Health(status="ok")


# Register all sub-routers
for router in (
    auth,
    sessions,
    documents,
    calibration,
    vision,
    support,
    reports,
    evaluation,
    admin_evaluation,
    realtime,
):
    api.include_router(router)

app.include_router(api)
