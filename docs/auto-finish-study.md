# Automatic study completion

Running sessions complete when accumulated active time reaches planned duration.
Paused and break intervals do not consume the study budget. A backend task checks
once per second; it closes the active interval at the exact calculated deadline,
not at the time the task runs. Restarting the backend reconciles overdue running
sessions. No browser, webcam or finish-button action is required for this worker.
Snapshot reads and lifecycle commands also reconcile a due running session.
The FE stops camera at zero and reads the backend-confirmed terminal state.
No migration. Previously completed sessions remain unchanged. Previously running
overdue sessions are completed when the new backend starts.
