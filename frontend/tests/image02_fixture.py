"""Expiry fixture restricted to the isolated browser-test database."""
import sys, sqlite3
from pathlib import Path
from datetime import datetime, timezone, timedelta
root = Path(__file__).resolve().parents[2] / "data" / "study-flow-tests"
db = Path(sys.argv[1]).resolve(strict=True)
if db.name != "browser.sqlite3" or not db.is_relative_to(root.resolve()):
    raise SystemExit("Refusing non-browser-test database")
with sqlite3.connect(db) as conn:
    changed = conn.execute("UPDATE study_sessions SET break_ends_at=? WHERE id=? AND status='break'", ((datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat(), sys.argv[2])).rowcount
    if changed != 1:
        raise SystemExit("Expected one break session")
