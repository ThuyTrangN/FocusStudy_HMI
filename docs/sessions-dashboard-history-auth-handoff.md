# FocusStudy - Dashboard, Session History, Profile Update, Lifecycle Audit, and Migration Coordination

Summary of changes implemented on branch `be1` (based on `origin/main` at `67cb01f`).

---

## 1. Unified Timezone Utility and Display Name Update (`core`, `auth`)

- Added `backend/app/core/timezones.py`:
  - `resolve_timezone(tz_name, default="Asia/Ho_Chi_Minh")` resolves IANA timezone names (via `zoneinfo.ZoneInfo` when `tzdata` is available, with built-in fixed-offset fallbacks for `Asia/Ho_Chi_Minh`, `Asia/Bangkok`, `Asia/Jakarta`, `Asia/Singapore`, `Asia/Tokyo`, `Asia/Seoul`, and `UTC`) and `+/-HH:MM` offset strings. Invalid timezones return HTTP 422 with code `INVALID_TIMEZONE`.
  - Shared helpers `ensure_utc`, `utc_now`, `local_date_for`, `day_bounds_utc`, `week_bounds_utc`, and `parse_filter_bound` ensure Dashboard statistics and Session History date filters use the exact same local-day boundary logic.
- Added `stats_timezone: str = "Asia/Ho_Chi_Minh"` (env `FOCUSSTUDY_STATS_TIMEZONE`) in `backend/app/core/config.py`.
- Added `PATCH /api/v1/auth/me`:
  - Schema `UpdateProfile` (`extra="forbid"`) in `backend/app/modules/auth/schemas.py`.
  - Protected by `require_identity` (returns 401 if unauthenticated, 403 if CSRF token is missing/invalid).
  - Shared `validate_display_name` helper (used by both `register` and `update_profile`) trims and collapses whitespace, rejects empty strings, control characters, and names over 100 characters with HTTP 422 `INVALID_NAME`.

---

## 2. Session Timestamps and Lifecycle / Permission Audit (`sessions`, `reports`, `support`, `realtime`)

- Added `created_at: UTC`, `started_at: UTC | None`, `ended_at: UTC | None` to `SessionSnapshot` (`backend/app/modules/sessions/schemas.py`) and `Report` (`backend/app/modules/reports/schemas.py`), populated in `build_snapshot` and `reports.service.load`.
- Added backward-compatible timestamp fallback when replaying legacy cached `CommandModel.result_json` records.
- Terminal sessions (`completed`, `cancelled`) cap duration calculation at `ended_at` instead of live `now`.
- Added `Repository.begin_write()` (`BEGIN IMMEDIATE`) across session write operations (`create`, `execute_lifecycle_command`, `attach_document`, `add_session_document`, `remove_session_document`, `select_active_document`, `delete_session`, `delete_study_data`) and handled concurrent `uix_study_sessions_owner_open` conflicts cleanly with HTTP 409 `ACTIVE_SESSION_EXISTS`.
- Invalidated in-memory calibration stream state when sessions pause, break, finish, cancel, or are deleted.
- Audited `backend/app/modules/support/router.py`: blocked `PUT /sessions/{sid}/support`, `POST /sessions/{sid}/prompts/{pid}/shown`, and `POST /sessions/{sid}/prompts/{pid}/feedback` on terminated sessions (`completed` / `cancelled`) with HTTP 409 `SESSION_TERMINATED`.
- Audited `backend/app/realtime/endpoint.py`: rejected WebSocket connections to terminated sessions with close code `1008` (`Session terminated`).

---

## 3. Session History Search, Filtering, Sorting, and Stable Pagination (`sessions`)

- Extended `GET /api/v1/sessions` (`backend/app/modules/sessions/router.py`, `service.py`, `repository.py`):
  - `q`: case-insensitive literal substring search on `goal` and `id` (with SQL LIKE wildcard escaping).
  - `goal`: case-insensitive substring filter on `goal`.
  - `status`: supports single or repeated query values (e.g. `?status=completed&status=cancelled`).
  - `date_from`, `date_to`, `date_field` (`created_at`, `started_at`, `ended_at`), and `tz`: date-only `YYYY-MM-DD` bounds resolve to full local calendar days in `tz`; aware ISO datetimes convert to UTC; inverted ranges or naive datetimes return HTTP 422 `INVALID_FILTER`.
  - SQLite timestamp comparisons use `func.julianday(...)` so `'T'` vs `' '` ISO formatting differences never skew range checks.
  - `sort_by` (`created_at`, `started_at`, `ended_at`, `planned_duration_ms`, `active_ms`, `goal`, `status`) and `sort_order` (`asc`, `desc`), placing NULL values consistently last with `id` as tie-breaker.
  - Stable base64url cursor pagination pins `as_of`, encodes a filter/sort SHA-256 fingerprint and `(is_null, sort_value, id)` marker, and rejects mismatched filters or malformed cursors with HTTP 422 `INVALID_CURSOR`.

---

## 4. Study Dashboard API (`sessions`)

- Added `GET /api/v1/sessions/dashboard` (declared before `/sessions/{sid}`):
  - Query parameters: `tz` (optional), `days` (1..90, default 7), `recent_limit` (1..20, default 5), `as_of` (optional UTC cutoff; future values return 422 `INVALID_AS_OF`).
  - Returns `DashboardResponse`:
    - `timezone`, `as_of`, `local_date`, `week_start`, `week_end`
    - `today_active_ms`, `week_active_ms`, `rolling_7d_active_ms`
    - `today` and `this_week` (`active_ms`, `paused_ms`, `break_ms`, `session_count`, `completed_count`)
    - `daily_stats`: continuous chronological list for the requested `days` window
    - `total_sessions`, `counts_by_status`, `total_active_ms`
    - `recent_sessions` and `resumable_session` / `resumable_sessions` (sessions in `ready`, `running`, `paused`, `break`)
  - All study durations are computed strictly from persisted `session_intervals` rows split across local calendar midnight boundaries in `tz` (never derived from page-open time or `ended_at - created_at`). Unstarted `ready` sessions contribute 0 active_ms.

---

## 5. Shared Migration Coordination (`migrations`)

- Registered `backend.app.modules.calibration.models` in `backend/migrations/env.py` so `Base.metadata` reflects all 7 modules' ORM tables.
- Added `backend/migrations/versions/20261211_01_session_history_indexes.py` (`down_revision = "20261206_01"`, `revision = "20261211_01"`), adding query performance indexes on `study_sessions` and `session_intervals`.
- Current unified Alembic chain on `be1` (single head `20261211_01`):
  `0001_core_auth_sessions -> documents_001 -> evaluation_001 -> evaluation_002 -> 0003_session_docs_admin -> evaluation_003 -> 20261121_01 -> 20261202_01 -> 20261206_01 -> 20261211_01`.
- Coordination note: `origin/trang-backend-completion` contains unmerged revisions `20261209_01` and `20261210_01` branching from `20261206_01`. When merging that branch, rebase `20261209_01.down_revision = "20261211_01"` (or vice versa) to keep a single head.

---

## 6. Verification

- Added unit and integration tests in:
  - `backend/tests/auth/test_auth.py`
  - `backend/tests/auth/test_timezones.py`
  - `backend/tests/sessions/test_sessions.py`
  - `backend/tests/sessions/test_sessions_history.py`
  - `backend/tests/sessions/test_dashboard.py`
  - `backend/tests/realtime/test_realtime.py`
  - `backend/tests/test_migrations_chain.py`
- Full backend suite verified via `.\.venv\Scripts\python.exe -m pytest backend/tests -q --tb=short`.
