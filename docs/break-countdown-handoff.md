# Backend break countdown

`POST /api/v1/sessions/{sid}/break` accepts the existing command fields plus
`duration_ms` (strict integer, 60,000–86,400,000 milliseconds; default 300,000).
5 minutes = 300000; 10 minutes = 600000. Custom minutes must be converted to ms.

Session snapshots (detail/list/dashboard/lifecycle responses) expose:
- `break_duration_ms`: planned duration for the current break.
- `break_ends_at`: persisted UTC deadline, calculated using server time.
- `break_remaining_ms`: remaining time at `server_time`, clamped to zero.
- `break_expired`: true when the current planned break reaches its deadline.

FE should anchor the display to `server_time`/`break_remaining_ms`, then advance
using a monotonic clock and refresh on focus/reconnect. A command retry returns
its original cached response; GET the snapshot for fresh remaining time.

Expiry does not resume learning, enable camera, or stop recording actual break
time. The user explicitly resumes/finishes/cancels. These commands clear the
current countdown. Repeating the same break event_id does not extend its deadline;
changing its payload returns 409. A subsequent break gets a new deadline.

Migration `20261212_03` follows `20261212_02`. Existing breaks have null countdown
fields (unknown plan), not a fabricated deadline. Legacy cached responses also
have null countdown fields. Run migration before deploying the updated backend.
No existing user database was migrated as part of development.
