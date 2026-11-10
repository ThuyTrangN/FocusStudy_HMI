from alembic import context
from backend.app.core.config import Settings
from backend.app.core.database import Base, open_engine

engine = open_engine(Settings.load().db)
try:
    if context.is_offline_mode():
        context.configure(url=engine.url, target_metadata=Base.metadata, literal_binds=True)
        with context.begin_transaction():
            context.run_migrations()
    else:
        with engine.connect() as connection:
            context.configure(connection=connection, target_metadata=Base.metadata, render_as_batch=True)
            with context.begin_transaction():
                context.run_migrations()
finally:
    engine.dispose()
