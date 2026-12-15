"""FocusStudy Session Lifecycle and Transition Rules.

Validates session status state machines, concurrency state versions,
and calculates accumulated durations from active, paused, and break intervals.
"""

from datetime import datetime, timezone
import hashlib
import json
from typing import Any
from .models import SessionIntervalModel
from ...core.errors import ConflictError

# Permissible lifecycle state transitions
ALLOWED_TRANSITIONS: dict[str, dict[str, str]] = {
    "start": {"ready": "running"},
    "pause": {"running": "paused", "break": "paused"},
    "break": {"running": "break", "paused": "break"},
    "resume": {"paused": "running", "break": "running"},
    "finish": {"running": "completed", "paused": "completed", "break": "completed"},
    "cancel": {
        "ready": "cancelled",
        "running": "cancelled",
        "paused": "cancelled",
        "break": "cancelled",
    },
}


def validate_transition(current_status: str, action: str) -> str:
    """Validate lifecycle transition and return the next status."""
    transitions = ALLOWED_TRANSITIONS.get(action)
    if not transitions:
        raise ConflictError(
            code="UNKNOWN_ACTION",
            message=f"Hành động không xác định: {action}.",
        )

    next_status = transitions.get(current_status)
    if not next_status:
        raise ConflictError(
            code="INVALID_STATE_TRANSITION",
            message=f"Không thể thực hiện hành động '{action}' từ trạng thái '{current_status}'.",
            details={"current_status": current_status, "action": action},
        )
    return next_status


def validate_version(expected_version: int, current_version: int) -> None:
    """Validate optimistic concurrency control state version."""
    if expected_version != current_version:
        raise ConflictError(
            code="VERSION_MISMATCH",
            message=(
                f"Xung đột phiên bản: client mong đợi version {expected_version}, "
                f"nhưng server hiện tại là version {current_version}."
            ),
            details={
                "expected_state_version": expected_version,
                "current_state_version": current_version,
            },
        )


def compute_durations(
    intervals: list[SessionIntervalModel],
    now: datetime,
) -> tuple[int, int, int]:
    """Calculate (active_ms, paused_ms, break_ms) from session intervals."""
    active_ms = 0
    paused_ms = 0
    break_ms = 0

    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)

    for interval in intervals:
        start = interval.started_at
        end = interval.ended_at if interval.ended_at is not None else now

        # Normalize sqlite naive datetimes to UTC
        if start.tzinfo is None:
            start = start.replace(tzinfo=timezone.utc)
        if end.tzinfo is None:
            end = end.replace(tzinfo=timezone.utc)

        # Convert duration to milliseconds
        duration_ms = max(0, int((end - start).total_seconds() * 1000))

        if interval.kind == "active":
            active_ms += duration_ms
        elif interval.kind == "paused":
            paused_ms += duration_ms
        elif interval.kind == "break":
            break_ms += duration_ms

    return active_ms, paused_ms, break_ms


def compute_payload_hash(payload_data: dict[str, Any]) -> str:
    """Compute deterministic SHA-256 hash for command payload idempotency checks."""
    serialized = json.dumps(payload_data, sort_keys=True, default=str)
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()
