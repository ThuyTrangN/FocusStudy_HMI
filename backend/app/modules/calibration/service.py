"""Collect live calibration samples and validate persisted baselines per stream."""
from __future__ import annotations

import time
from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from threading import RLock
from uuid import UUID, uuid4

from sqlalchemy.orm import Session

from ...core.errors import ConflictError, NotFoundError
from ..behavior.gaze_detector import GazeBaseline, GazeBounds, classify_gaze
from ..vision.schemas import Branch, VisionSignal
from .gaze_calibrator import GazeCalibrator
from .head_calibrator import HeadCalibrator
from .repository import Repository, read_for_stream
from .schemas import Begin, BranchName, CalibrationResult, Current, Progress, Run, SCREEN_TARGETS, Target

REQUIRED = 5
TARGET_SETTLE_MS = 350
GAZE_SETTLE_MS = 1200
MAX_FRAME_AGE_MS = 2_000
RECHECK_FRAMES = 3
RUN_TTL = timedelta(minutes=5)


@dataclass
class _Collection:
    branch: BranchName
    started_at: datetime
    event_id: UUID
    state_version: int
    targets: tuple[str, ...]
    target_started_ms: int | None = None
    stream_id: UUID | None = None
    last_frame_id: int = -1
    samples: dict[str, list[VisionSignal]] = field(default_factory=dict)
    stream_changed: bool = False
    last_capture_ms: int = -1
    stability_resets: int = 0

    @property
    def target(self) -> str | None:
        return next(reversed(self.samples), None)


@dataclass
class _Verification:
    stream_id: UUID
    result_id: UUID
    consecutive: int = 0
    last_capture_ms: int = -1
    last_frame_id: int = -1
    verified: bool = False
    usable: bool = False
    gaze_down: bool = False
    baseline: dict = field(default_factory=dict)
    version: int = 0


_runs: dict[tuple[UUID, UUID], _Collection] = {}
_streams: OrderedDict[tuple[UUID, BranchName], _Verification] = OrderedDict()
_lock = RLock()


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _missing_run() -> NotFoundError:
    return NotFoundError("Không tìm thấy lượt hiệu chỉnh đang chạy.")


def _active(sid: UUID, cid: UUID) -> _Collection:
    run = _runs.get((sid, cid))
    if not run:
        raise _missing_run()
    if _now() - run.started_at > RUN_TTL:
        del _runs[(sid, cid)]
        raise _missing_run()
    return run


def _check_run(run: _Collection, state_version: int) -> None:
    if run.state_version != state_version or run.stream_changed:
        raise ConflictError(
            "Phiên học hoặc webcam đã thay đổi. Hãy bắt đầu lượt hiệu chỉnh mới.",
            code="CALIBRATION_CONTEXT_CHANGED",
        )


def begin(sid: UUID, body: Begin, db: Session | None = None) -> Run:
    if body.profile == "screen" and body.branch != "gaze":
        raise ConflictError("Chế độ hiệu chỉnh theo biên chỉ áp dụng cho hướng mắt.",
                            code="CALIBRATION_PROFILE_UNSUPPORTED")
    targets = tuple(SCREEN_TARGETS) if body.profile == "screen" else ("center",)
    with _lock:
        now = _now()
        if db is not None:
            Repository(db).lock_for_write()
            from ..sessions.repository import Repository as SessionRepository
            current = SessionRepository(db).get_open_interval(str(sid))
            if current and current.kind == 'calibration':
                existing = _runs.get((sid, UUID(current.id)))
                if existing is None or existing.event_id != body.event_id or existing.branch != body.branch:
                    raise ConflictError('Đang có lượt hiệu chỉnh khác. Hủy lượt đó trước khi bắt đầu.',code='CALIBRATION_ALREADY_RUNNING')
        for key, run in list(_runs.items()):
            if now - run.started_at > RUN_TTL:
                del _runs[key]
            elif key[0] == sid and run.branch == body.branch:
                if run.event_id == body.event_id:
                    _check_run(run, body.expected_state_version)
                    if run.targets != targets:
                        raise ConflictError("Mã yêu cầu đã dùng cho chế độ hiệu chỉnh khác.")
                    if db is not None: db.commit()
                    return _run_view(key[1], run.targets)
                del _runs[key]
        cid = uuid4()
        _runs[(sid, cid)] = _Collection(body.branch, now, body.event_id,
                                         body.expected_state_version, targets)
        if db is not None:
            from . import timing
            try: timing.begin(db,sid,cid,body.expected_state_version)
            except Exception:
                _runs.pop((sid,cid),None)
                raise
        return _run_view(cid, targets)


def _run_view(cid: UUID, targets: tuple[str, ...]) -> Run:
    return Run(id=cid, status="collecting", steps=list(targets),
               positions={name: SCREEN_TARGETS[name] for name in targets})


def target(sid: UUID, cid: UUID, body: Target, state_version: int) -> Progress:
    with _lock:
        run = _active(sid, cid)
        _check_run(run, state_version)
        name = body.target_id
        if name != run.target:
            next_index = len(run.samples)
            if next_index >= len(run.targets) or name != run.targets[next_index]:
                raise ConflictError("Chọn điểm hiệu chỉnh theo thứ tự trong lượt.",
                                    code="CALIBRATION_TARGET_ORDER")
            if run.target and len(run.samples[run.target]) < REQUIRED:
                raise ConflictError("Giữ mắt hoặc đầu ở điểm hiện tại để thu đủ mẫu.",
                                    code="CALIBRATION_TARGET_INCOMPLETE")
            run.samples[name] = []
            run.target_started_ms = int(time.time() * 1000)
        counts = {label: len(samples) for label, samples in run.samples.items()}
        return Progress(cid=cid, branch=run.branch, target=name,
                        samples=counts[name], required=REQUIRED,
                        quality={"samples_by_target": counts, "stability_resets": run.stability_resets})


def _has_angles(value: Branch) -> bool:
    return value.valid and value.yaw_deg is not None and value.pitch_deg is not None


def record_frame(sid: UUID, signal: VisionSignal) -> None:
    """Keep only fresh measurements from the selected target and a single camera stream."""
    now_ms = int(time.time() * 1000)
    if signal.session_id != sid or not 0 <= now_ms - signal.captured_at_ms <= MAX_FRAME_AGE_MS:
        return
    with _lock:
        for (session_id, _), run in _runs.items():
            if session_id != sid or run.target_started_ms is None or run.stream_changed:
                continue
            if run.state_version != signal.state_version or signal.captured_at_ms <= run.last_capture_ms:
                continue
            if run.stream_id is not None and run.stream_id != signal.stream_id:
                run.stream_changed = True
                continue
            # Freeze each completed target; further frames belong to its dwell,
            # not to the next target. Collect five stable gaze samples, rather
            # than accepting the first five frames after the target changes.
            samples = run.samples[run.target]
            if run.branch == "gaze" and len(samples) >= REQUIRED:
                continue
            settle_ms = GAZE_SETTLE_MS if run.branch == "gaze" else TARGET_SETTLE_MS
            if (signal.captured_at_ms < run.target_started_ms + settle_ms
                    or signal.frame_id <= run.last_frame_id
                    or signal.face_count != 1
                    or not _has_angles(signal.head)
                    or not _has_angles(getattr(signal, run.branch))):
                if run.branch == "gaze" and signal.captured_at_ms >= run.target_started_ms + settle_ms:
                    samples.clear()
                    run.stability_resets += 1
                continue
            if run.branch == "gaze" and samples and signal.captured_at_ms - run.last_capture_ms > MAX_FRAME_AGE_MS:
                samples.clear()
                run.stability_resets += 1
            run.stream_id = signal.stream_id
            run.last_frame_id = signal.frame_id
            run.last_capture_ms = signal.captured_at_ms
            if len(samples) < REQUIRED * 3:
                samples.append(signal)
            if run.branch == "gaze":
                # Preserve the existing quality thresholds. Remove transition
                # frames until the consecutive window is stable, then keep
                # collecting. Instability never advances a target.
                while len(samples) > 1:
                    values = [item.gaze for item in samples]
                    span = max(max(v.yaw_deg for v in values) - min(v.yaw_deg for v in values),
                               max(v.pitch_deg for v in values) - min(v.pitch_deg for v in values))
                    if span <= 12:
                        break
                    samples.pop(0)
                    run.stability_resets += 1


def finish(sid: UUID, cid: UUID, db: Session, state_version: int) -> CalibrationResult:
    with _lock:
        repo = Repository(db)
        repo.lock_for_write()
        saved = repo.find(sid, cid)
        if saved is not None:
            db.rollback()
            return saved
        run = _active(sid, cid)
        _check_run(run, state_version)
        repo.check_running(sid, state_version)
        previous = repo.latest(sid, run.branch)
        version = (previous.version if previous else 0) + 1
        samples = [sample for group in run.samples.values() for sample in group]
        if run.branch == "head":
            result = HeadCalibrator(REQUIRED, version).finish(samples)
        else:
            labels = [label for label, group in run.samples.items() for _ in group]
            screen = len(run.targets) > 1
            result = GazeCalibrator(
                min_samples=REQUIRED * len(run.targets), min_targets=len(run.targets),
                version=version, screen=screen, samples_per_target=REQUIRED,
            ).finish(samples, labels)
        result.id = cid
        result.quality = {**(result.quality or {}), "profile": "screen" if len(run.targets) > 1 else "center"}
        repo.add(sid, result, run.started_at, _now())
        from . import timing
        timing.end(db,sid,cid)
        db.commit()
        del _runs[(sid, cid)]
        if result.status == "valid" and run.stream_id is not None:
            _remember(sid, run.branch, _Verification(
                stream_id=run.stream_id, result_id=result.id, verified=True,
            ))
        return result


def cancel(sid: UUID, cid: UUID, db: Session) -> CalibrationResult:
    with _lock:
        repo = Repository(db)
        repo.lock_for_write()
        saved = repo.find(sid, cid)
        if saved is not None:
            db.rollback()
            return saved
        run = _active(sid, cid)
        result = CalibrationResult(
            id=cid, branch=run.branch, status="cancelled", baseline=None,
            quality={"valid_samples": sum(map(len, run.samples.values()))},
            reasons=["cancelled_by_user"], version=0,
        )
        repo.add(sid, result, run.started_at, _now())
        from . import timing
        timing.end(db,sid,cid)
        db.commit()
        del _runs[(sid, cid)]
        return result


def current(sid: UUID, db: Session) -> Current:
    return Repository(db).current(sid)


def _remember(sid: UUID, branch: BranchName, state: _Verification) -> None:
    key = (sid, branch)
    _streams[key] = state
    _streams.move_to_end(key)
    if len(_streams) > 512:
        _streams.popitem(last=False)


def _within(value: Branch, yaw: float, pitch: float, margin: float) -> bool:
    return (_has_angles(value)
            and abs(value.yaw_deg - yaw) <= margin
            and abs(value.pitch_deg - pitch) <= margin)


def _verify(sid: UUID, branch: BranchName, result: CalibrationResult | None,
            signal: VisionSignal) -> Branch:
    measured = getattr(signal, branch)
    key = (sid, branch)
    if result is None or not result.baseline:
        _streams.pop(key, None)
        return measured.model_copy(update={"calibrated": False})
    state = _streams.get(key)
    if state is not None and signal.captured_at_ms < state.last_capture_ms:
        return measured
    if state is None or state.stream_id != signal.stream_id or state.result_id != result.id:
        state = _Verification(signal.stream_id, result.id)
    b = result.baseline
    head_in_range = branch == "head" or (
        _within(signal.head, float(b["head_yaw_deg"]), float(b["head_pitch_deg"]), 12)
        and ("head_roll_deg" not in b or (signal.head.roll_deg is not None
             and abs(signal.head.roll_deg - float(b["head_roll_deg"])) <= 12)))
    if not state.verified and signal.frame_id > state.last_frame_id:
        if (signal.face_count != 1 or not head_in_range or not _within(
                measured, float(b["yaw_deg"]), float(b["pitch_deg"]), 12)):
            state.consecutive = 0
        elif not 0 < signal.captured_at_ms - state.last_capture_ms <= MAX_FRAME_AGE_MS:
            state.consecutive = 1
        else:
            state.consecutive += 1
        state.verified = state.consecutive >= RECHECK_FRAMES
    state.last_capture_ms = signal.captured_at_ms
    state.last_frame_id = signal.frame_id
    state.usable = signal.face_count == 1 and _has_angles(measured) and head_in_range and state.verified
    state.baseline, state.version = b, result.version
    if branch == "gaze":
        state.gaze_down = state.usable and classify_gaze(
            float(measured.yaw_deg), float(measured.pitch_deg), GazeBaseline(*_gaze_values(state)),
        )[1]
    _remember(sid, branch, state)
    if not measured.valid:
        return measured
    return measured.model_copy(update={
        "calibrated": state.usable,
        "reasons": [] if state.usable else ["uncalibrated" if head_in_range else "outside_verified_posture"],
    })


def invalidate_stream(sid: UUID) -> None:
    """Force baseline re-verification after camera off/on or reconnect."""
    from ..behavior import runtime_state
    runtime_state.break_continuity(sid)
    with _lock:
        _streams.pop((sid, "head"), None)
        _streams.pop((sid, "gaze"), None)


def is_collecting(sid: UUID, version: int) -> bool:
    with _lock:
        return any(key[0] == sid and run.state_version == version and not run.stream_changed
                   and _now() - run.started_at <= RUN_TTL for key, run in _runs.items())


def apply_calibration(sid: UUID, signal: VisionSignal) -> VisionSignal:
    age_ms = int(time.time() * 1000) - signal.captured_at_ms
    if signal.session_id != sid or not 0 <= age_ms <= MAX_FRAME_AGE_MS:
        return signal
    with _lock:
        for branch in ("head", "gaze"):
            last = _streams.get((sid, branch))
            if last and (signal.captured_at_ms <= last.last_capture_ms or (
                    last.stream_id == signal.stream_id and signal.frame_id <= last.last_frame_id)):
                invalid = dict(valid=False, calibrated=False, reasons=["stale"], yaw_deg=None, pitch_deg=None)
                return signal.model_copy(update={
                    "head": signal.head.model_copy(update=dict(invalid, roll_deg=None)),
                    "gaze": signal.gaze.model_copy(update=invalid)})
        saved = read_for_stream(sid)
        head = _verify(sid, "head", saved.head, signal)
        gaze = _verify(sid, "gaze", saved.gaze, signal)
        return signal.model_copy(update={"head": head, "gaze": gaze})


def _usable(sid: UUID, branch: BranchName) -> _Verification | None:
    state = _streams.get((sid, branch))
    if not state or not state.usable or not 0 <= int(time.time() * 1000) - state.last_capture_ms <= MAX_FRAME_AGE_MS:
        return None
    return state


def head_baseline(sid: UUID) -> tuple[float, float] | None:
    with _lock:
        state = _usable(sid, "head")
        if state is None:
            return None
        return float(state.baseline["yaw_deg"]), float(state.baseline["pitch_deg"])


def gaze_baseline(sid: UUID) -> tuple[float, float, int] | tuple[float, float, int, GazeBounds] | None:
    with _lock:
        state = _usable(sid, "gaze")
        return _gaze_values(state) if state is not None else None


def gaze_is_down(sid: UUID) -> bool:
    with _lock:
        state = _usable(sid, "gaze")
        return bool(state and state.gaze_down)


def _gaze_values(state: _Verification) -> tuple[float, float, int] | tuple[float, float, int, GazeBounds]:
    b = state.baseline
    center = float(b["yaw_deg"]), float(b["pitch_deg"]), state.version
    if "left_yaw_deg" not in b:
        return center
    return (*center, GazeBounds(float(b["left_yaw_deg"]), float(b["right_yaw_deg"]),
                                float(b["down_pitch_deg"]), float(b["up_pitch_deg"])))


def applied_versions(sid: UUID) -> dict[str,int | None]:
    """Identity only; no biometric baseline. Read before acquiring a DB writer."""
    with _lock:
        return {branch:state.version if (state:=_usable(sid,branch)) else None for branch in ('head','gaze')}
