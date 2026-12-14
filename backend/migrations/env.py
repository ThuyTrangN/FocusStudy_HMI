import backend.app.modules.reports.audit  # register audit mapping
"""Alembic Migration Environment.

Registers all core ORM models with Base.metadata to enable schema management.
"""

from alembic import context
from backend.app.core.config import Settings
from backend.app.core.database import Base, open_engine
# Import support mappings so their tables are included in autogeneration.
from backend.app.modules.support import models as support_models  # noqa: F401

# Import models so Base.metadata is fully populated
import backend.app.modules.auth.models  # noqa: F401
import backend.app.modules.sessions.models  # noqa: F401
import backend.app.modules.support.models  # noqa: F401
import backend.app.modules.behavior.models  # noqa: F401
import backend.app.modules.calibration.models  # noqa: F401
import backend.app.modules.evaluation.models  # noqa: F401
import backend.app.modules.documents.models  # noqa: F401

engine = open_engine(Settings.load().db)
try:
    if context.is_offline_mode():
        context.configure(url=engine.url, target_metadata=Base.metadata, literal_binds=True)
        with context.begin_transaction():
            context.run_migrations()
    else:
        with engine.connect() as connection:
            context.configure(
                connection=connection,
                target_metadata=Base.metadata,
                render_as_batch=True,
            )
            with context.begin_transaction():
                context.run_migrations()
finally:
    engine.dispose()
