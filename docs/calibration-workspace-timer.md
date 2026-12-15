# Calibration workspace timer hold

Opening the calibration wizard confirms a backend-persisted timer hold before
showing preparation. Preparation/results time is paused time; sample collection
is calibration time. Neither consumes planned active study time. Completing,
cancelling, failing, or expiring a run retains the workspace hold. Closing the
wizard sends pause; explicit Resume starts active time again. The running state
is retained while inside the wizard to permit the existing camera/calibration
pipeline. New reminders are suppressed during the workspace hold.

Migration 20261214_02 adds calibration_hold with default 0; old runs keep their
existing behavior unless opened through the workspace endpoint. Reload retains
hold and offers explicit Resume. No automatic camera activation is added.

POST /sessions/{sid}/calibration-workspace accepts the versioned calibration
command; it checks ownership/current running version and reconciles elapsed study
deadlines before holding. Repeating the request does not open duplicate intervals.
No report UI work was overwritten. Backup the preview database before migration.
