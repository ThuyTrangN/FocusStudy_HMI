"""Isolated PDF scroll regression backend; never opens the user's preview DB."""
import os, sys
from pathlib import Path
from datetime import datetime
root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root))
os.chdir(root)
out = root / "data" / "pdf-scroll-tests" / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
out.mkdir(parents=True)
os.environ.update(FOCUSSTUDY_DB=str(out / "scroll.sqlite3"), FOCUSSTUDY_DOCS=str(out / "documents"), FOCUSSTUDY_MODELS=str(out / "models"), FOCUSSTUDY_ALLOWED_ORIGINS="http://127.0.0.1:8093")
from alembic.config import Config
from alembic import command
command.upgrade(Config("backend/alembic.ini"), "head")
import uvicorn
uvicorn.run("backend.app.main:app", host="127.0.0.1", port=8011)
