"""Trusted browser-test setup. Refuses every DB outside the isolated test root."""
import argparse
from pathlib import Path
import sqlite3

parser = argparse.ArgumentParser()
parser.add_argument("db")
parser.add_argument("operation", choices=("role", "legacy-survey"))
parser.add_argument("target")
parser.add_argument("--role", choices=("admin", "user"), default="admin")
args = parser.parse_args()
root = Path(__file__).resolve().parents[2] / "data" / "study-flow-tests"
db = Path(args.db).resolve(strict=True)
if not db.is_relative_to(root.resolve()) or db.name != "browser.sqlite3":
    raise SystemExit("Refusing non-browser-test database")
with sqlite3.connect(db) as conn:
    conn.execute("PRAGMA foreign_keys=ON")
    if args.operation == "role":
        changed = conn.execute("UPDATE users SET role=? WHERE email_normalized=?", (args.role,args.target)).rowcount
        if changed != 1: raise RuntimeError("Expected exactly one fixture user")
    else:
        # Simulate a survey written before history existed; the next API PUT
        # must capture its genuine previous payload as legacy_snapshot.
        if not conn.execute("SELECT 1 FROM session_surveys WHERE session_id=?",(args.target,)).fetchone():
            raise RuntimeError("Fixture survey missing")
        conn.execute("DELETE FROM session_survey_revisions WHERE session_id=?",(args.target,))
