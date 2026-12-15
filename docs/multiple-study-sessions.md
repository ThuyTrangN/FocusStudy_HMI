# Multiple unfinished study sessions

Users may create multiple ready sessions and keep multiple paused sessions.
One account may have only one running/break session at a time. Start/resume/break
checks are serialized by the existing SQLite writer transaction and backed by a
partial unique index. Other running sessions that have reached their deadline
are reconciled before the check. Other active timers cause ACTIVE_SESSION_EXISTS
with the conflicting session ID, without changing either session.

Existing application navigation pauses a running/break session before leaving.
Opening another paused session does not resume it automatically. Camera cleanup,
calibration holds, auto completion, PDF state, reports and A/B order validation
remain in place. A/B sessions remain ordered within their evaluation.

Migration 20261215_03 replaces the one-open-session index with an engaged-session
index; it does not delete or modify existing session rows. Downgrade refuses if
multiple unfinished sessions exist for one owner. It never cancels them silently.
Back up the persistent preview database before upgrading. No commit/push by this task.
