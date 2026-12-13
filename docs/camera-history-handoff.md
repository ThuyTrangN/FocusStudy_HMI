# Camera usage history for report UI (image 05)

`GET /api/v1/sessions/{sid}/report` returns `camera`:
- `status`: `complete` for sessions created after this feature; `partial` for
  older sessions with new recorded intervals; `unknown` for older sessions with
  no recorded intervals. Never infer non-use from legacy missing records.
- `used`: true if an on interval exists, false only for complete tracking with no
  intervals, null when unknown.
- `total_on_ms`: union duration of recorded camera-on intervals, or null when
  unknown. This is server-observed, client-reported camera state, NOT validated
  face visibility, signal coverage, or a concentration score.
- `intervals`: id, stream_id, started_at, ended_at, counted_until, duration_ms,
  end_reason. Times are UTC. `counted_until` caps a live interval at report cutoff
  or the last contact plus `timeout_seconds` (30). An orphan may have null
  ended_at and reason connection_timeout; render it as timed out, not live.

Existing WebSocket camera_status on/off messages record transitions. Duplicate
on is a no-op except refreshing contact. Frames/control/heartbeat messages while
on refresh contact. New camera-on streams replace old intervals. Old stream
cleanup cannot close a newer interval. Disconnect, pause, break, finish and cancel
close intervals. No message for 30 seconds closes the socket. If the backend
crashes, reports cap the orphan interval at last contact +30 seconds. Unexpected
disconnect timing is an estimate, not proof the physical camera remained on.
FE already emits camera_status; no new protocol fields required. A silent FE
must send heartbeat more often than 30 seconds if not sending frames. A client
that lets its camera lease expire must send camera_status on again.

CSV includes camera history automatically. Only the session owner can read it.
Session deletion cascades history. No images or video are stored. PDF report scope
is unchanged: currently linked documents only.

Migration 20261212_04 follows 20261212_03. Old rows keep tracking start null;
no historical on/off events are fabricated. Apply migrations before running the
updated app. Development/tests have not migrated the user's existing database.
