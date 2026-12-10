"""Scope detector buffers to session and stream. Reset on pause, gap or disconnect."""
from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from threading import RLock
from uuid import UUID

from ..vision.schemas import VisionSignal

MAX_GAP = timedelta(seconds=2)
MAX_SESSIONS = 256


@dataclass
class SessionCoverageState:
    head_valid: int = 0
    head_total: int = 0
    gaze_valid: int = 0
    gaze_total: int = 0
    head_ranges: list[tuple[datetime, datetime]] = field(default_factory=list)
    gaze_ranges: list[tuple[datetime, datetime]] = field(default_factory=list)
    last_stream_id: UUID | None = None
    last_state_version: int = -1

    @property
    def head_coverage(self) -> float | None:
        return (self.head_valid / self.head_total) if self.head_total > 0 else None


_lock = RLock()
_coverage: OrderedDict[UUID, SessionCoverageState] = OrderedDict()


def _append_range(ranges: list[tuple[datetime, datetime]], ts: datetime) -> None:
    if ranges and timedelta(0) <= ts - ranges[-1][1] <= MAX_GAP:
        ranges[-1] = (ranges[-1][0], ts)
    elif not ranges or ts > ranges[-1][1]:
        ranges.append((ts, ts))


def record_signal(session_id: UUID, signal: VisionSignal) -> None:
    """Record per-session head/gaze frame counts and continuous UTC coverage ranges."""
    ts = datetime.fromtimestamp(signal.captured_at_ms / 1000, tz=timezone.utc)
    with _lock:
        state = _coverage.get(session_id)
        if state is None:
            state = SessionCoverageState()
            _coverage[session_id] = state
        _coverage.move_to_end(session_id)
        if len(_coverage) > MAX_SESSIONS:
            _coverage.popitem(last=False)
        state.last_stream_id = signal.stream_id
        state.last_state_version = max(state.last_state_version, signal.state_version)
        state.head_total += 1
        if signal.head.valid:
            state.head_valid += 1
            _append_range(state.head_ranges, ts)
        state.gaze_total += 1
        if signal.gaze.valid:
            state.gaze_valid += 1
            _append_range(state.gaze_ranges, ts)


def get_coverage(session_id: UUID, as_of: datetime | None = None) -> SessionCoverageState | None:
    """Return a snapshot of head/gaze coverage for reports, or None if not recorded."""
    with _lock:
        state = _coverage.get(session_id)
        if state is None or state.head_total == 0:
            return None
        if as_of is None:
            return SessionCoverageState(
                head_valid=state.head_valid,
                head_total=state.head_total,
                gaze_valid=state.gaze_valid,
                gaze_total=state.gaze_total,
                head_ranges=list(state.head_ranges),
                gaze_ranges=list(state.gaze_ranges),
                last_stream_id=state.last_stream_id,
                last_state_version=state.last_state_version,
            )
        head_ranges = [
            (start, min(end, as_of))
            for start, end in state.head_ranges
            if start <= as_of
        ]
        gaze_ranges = [
            (start, min(end, as_of))
            for start, end in state.gaze_ranges
            if start <= as_of
        ]
        return SessionCoverageState(
            head_valid=state.head_valid,
            head_total=state.head_total,
            gaze_valid=state.gaze_valid,
            gaze_total=state.gaze_total,
            head_ranges=head_ranges,
            gaze_ranges=gaze_ranges,
            last_stream_id=state.last_stream_id,
            last_state_version=state.last_state_version,
        )


def reset_session(session_id: UUID) -> None:
    with _lock:
        _coverage.pop(session_id, None)
