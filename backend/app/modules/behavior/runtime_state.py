"""Shared head/gaze coverage. Realtime calls record_signal once per accepted frame."""
from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from threading import RLock
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from ...core.config import Settings
from ..calibration.models import SignalSummaryRow
from ..calibration.repository import Repository, _runtime_engine
from ..sessions.models import SessionIntervalModel, StudySessionModel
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
        return self.head_valid / self.head_total if self.head_total else None

    @property
    def gaze_coverage(self) -> float | None:
        return self.gaze_valid / self.gaze_total if self.gaze_total else None


_lock = RLock()
# Standalone use without a persisted study session retains the same bucket format.
_local: OrderedDict[UUID, list[SignalSummaryRow]] = OrderedDict()
_epochs: OrderedDict[UUID, str] = OrderedDict()


def break_continuity(sid: UUID) -> None:
    """A camera toggle can reuse the same socket and state version."""
    with _lock:
        _epochs[sid] = str(uuid4())
        _epochs.move_to_end(sid)
        if len(_epochs) > MAX_SESSIONS:
            _epochs.popitem(last=False)


def _utc(value):
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def _reason(branch, require_calibration):
    if not branch.valid or branch.yaw_deg is None or branch.pitch_deg is None:
        return next(iter(branch.reasons), "model_error")
    if require_calibration and not branch.calibrated:
        return next(iter(branch.reasons), "uncalibrated")
    return None


def _append(last, signal, at, context, head, gaze):
    bucket = at.replace(microsecond=0)
    offset = at.microsecond // 1000
    if last is not None:
        start = _utc(last.bucket_start)
        if (bucket < start or (bucket == start and offset <= last.samples_json[-1][0])
                or signal.state_version < last.last_context[1]
                or (context[0] == last.last_context[0] and signal.frame_id <= last.last_frame_id)):
            return None
    cut = last is None or context != last.last_context
    if last is None or _utc(last.bucket_start) != bucket:
        last = SignalSummaryRow(session_id=str(signal.session_id), bucket_start=bucket, samples_json=[])
    # No camera data or angles. Offsets preserve exact counts at a historical cutoff.
    last.samples_json = [*last.samples_json, [offset, head, gaze, cut]]
    last.last_context = context
    last.last_frame_id = signal.frame_id
    return last


def record_signal(session_id: UUID, signal: VisionSignal) -> None:
    from ..calibration import service

    if signal.session_id != session_id:
        return
    if "stale" in signal.head.reasons or "stale" in signal.gaze.reasons:
        break_continuity(session_id)
        return
    at = datetime.fromtimestamp(signal.captured_at_ms / 1000, timezone.utc)
    head = _reason(signal.head, False)  # Linh's valid head measurement contract
    gaze = _reason(signal.gaze, True)
    if signal.face_count != 1 and (signal.face_count > 1 or "no_face" in signal.head.reasons):
        head = gaze = "no_face" if not signal.face_count else "multiple_faces"
    elif head is not None:
        gaze = "outside_verified_posture"
    if service.is_collecting(session_id, signal.state_version):
        head = gaze = "calibrating"
    with _lock:
        epoch = _epochs.get(session_id)
    context = [str(signal.stream_id), signal.state_version, epoch]
    versions=service.applied_versions(session_id)
    versions={branch:versions[branch] if getattr(signal,branch).calibrated else None for branch in ("head","gaze")}
    path = Settings.load().db.resolve()
    if path.is_file():
        with Session(_runtime_engine(path)) as db:
            study = db.get(StudySessionModel, str(session_id))
            if study is not None:
                Repository(db).lock_for_write()
                db.refresh(study)
                from ..sessions.auto_finish import finish_due
                if finish_due(db,study,at):
                    db.commit()
                    return
                if study.status != "running" or study.state_version != signal.state_version:
                    return
                interval = db.scalar(select(SessionIntervalModel.id).where(
                    SessionIntervalModel.session_id == study.id, SessionIntervalModel.kind == "active",
                    SessionIntervalModel.started_at <= at, SessionIntervalModel.ended_at.is_(None)))
                if interval is None:
                    return
                last = db.scalar(select(SignalSummaryRow).where(
                    SignalSummaryRow.session_id == study.id
                ).order_by(SignalSummaryRow.bucket_start.desc()).limit(1))
                row = _append(last, signal, at, [*context, interval], head, gaze)
                if row is not None:
                    db.add(row)
                    from ..reports.provenance import capture_runtime
                    capture_runtime(db,study,at,versions)
                    db.commit()
                return
    with _lock:
        rows = _local.setdefault(session_id, [])
        _local.move_to_end(session_id)
        if len(_local) > MAX_SESSIONS:
            _local.popitem(last=False)
        last = rows[-1] if rows else None
        row = _append(last, signal, at, context, head, gaze)
        if row is not None and row is not last:
            rows.append(row)


def _extend(ranges, at, contiguous):
    if contiguous:
        ranges[-1] = (ranges[-1][0], at)
    else:
        ranges.append((at, at))


def _summarize(rows, as_of):
    result = SessionCoverageState()
    previous = None
    for row in rows:
        start = _utc(row.bucket_start)
        for offset, head, gaze, cut in row.samples_json:
            at = start + timedelta(milliseconds=offset)
            if as_of is not None and at > as_of:
                break
            adjacent = (not cut and previous is not None
                        and timedelta(0) < at - previous[0] <= MAX_GAP)
            result.head_total += 1
            result.gaze_total += 1
            if head is None:
                result.head_valid += 1
                _extend(result.head_ranges, at, adjacent and previous[1] is None)
            if gaze is None:
                result.gaze_valid += 1
                _extend(result.gaze_ranges, at, adjacent and previous[2] is None)
            previous = (at, head, gaze)
            result.last_stream_id = UUID(row.last_context[0])
            result.last_state_version = row.last_context[1]
    return result if result.head_total else None


def get_coverage(session_id: UUID, as_of: datetime | None = None, *,
                 db: Session | None = None) -> SessionCoverageState | None:
    """Reports supplies its read transaction. Counts and ranges use the same cutoff."""
    cutoff = _utc(as_of) if as_of else None
    if db is None:
        with _lock:
            if session_id in _local:
                return _summarize(_local[session_id], cutoff)
        path = Settings.load().db.resolve()
        if not path.is_file():
            return None
        with Session(_runtime_engine(path)) as reader:
            return get_coverage(session_id, cutoff, db=reader)
    query = select(SignalSummaryRow).where(SignalSummaryRow.session_id == str(session_id))
    if cutoff:
        query = query.where(SignalSummaryRow.bucket_start <= cutoff)
    return _summarize(db.scalars(query.order_by(SignalSummaryRow.bucket_start)), cutoff)


def reset_session(session_id: UUID) -> None:
    """Clear live state. Persisted measurements follow the session FK lifetime."""
    with _lock:
        _local.pop(session_id, None)
        _epochs.pop(session_id, None)
