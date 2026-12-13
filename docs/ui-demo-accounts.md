# Fixed UI demo accounts (local development only)

UI preview database:
`data/study-flow-tests/20261212-194142-249608/browser.sqlite3`.
Use its sibling `documents` folder. Do not replace this with the newest automated
test database, or recreate it on each run: these manual demo accounts are persistent.

- User: `ui.v4.demo@example.test` (existing; password unchanged).
- Admin: `ui.admin.demo@example.test` / `FocusStudyAdmin123!`.

Use both accounts against the SAME preview backend/database (usual UI port8083,
API port8001). A separate admin-preview database/account from an earlier task is
not this environment. The default `data/study.sqlite3` database is also different.

To ensure the admin exists, explicitly run from repo root:
`.venv/Scripts/python.exe backend/tools/ensure_ui_demo_admin.py`.
This helper only operates on the pinned demo DB, verifies the user demo is there,
backs up SQLite before first creation and is a no-op on repeat runs. It does not
reset passwords or grant roles on an existing conflicting account. Missing DB or
unexpected account state stops setup rather than modifying another environment.

These credentials are intentionally shared for LOCAL UI testing. They are not
production defaults. No public role-grant endpoint or startup auto-seeding added.
Changing the admin password in Settings changes its actual password; the helper
will not undo that change automatically.
