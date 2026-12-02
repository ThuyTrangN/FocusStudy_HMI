"""Local per-process calibration runs fed by the realtime frame pipeline."""
from __future__ import annotations

from statistics import median
from datetime import datetime, timezone
from uuid import UUID, uuid4

from ...core.errors import ConflictError, NotFoundError
from ..vision.schemas import VisionSignal
from .gaze_calibrator import GazeCalibrator
from .schemas import Begin, CalibrationResult, Current, Progress, Run, Target

_runs: dict[tuple[str, str], dict] = {}
_current: dict[str, dict[str, CalibrationResult]] = {}
_calibrator = GazeCalibrator(min_samples=5, min_targets=1)


def begin(sid: UUID, body: Begin) -> Run:
    cid = uuid4()
    _runs[(str(sid), str(cid))] = {
        "branch": body.branch, "target": "center", "samples": [], "labels": [],
    }
    return Run(id=cid, status="collecting", steps=["center"])


def target(sid: UUID, cid: UUID, body: Target) -> Progress:
    run = _runs.get((str(sid), str(cid)))
    if run is None:
        raise NotFoundError("Không tìm thấy lượt hiệu chỉnh đang chạy.")
    run["target"] = body.target_id.strip() or "center"
    return Progress(cid=cid, branch=run["branch"], target=run["target"],
                    samples=len(run["samples"]), required=5,
                    quality={"target_count": len(set(run["labels"]))})


def record_frame(sid: UUID, signal: VisionSignal) -> None:
    """Collect only valid model outputs from the active session calibration."""
    for (session_id, _), run in list(_runs.items()):
        if session_id != str(sid):
            continue
        branch = getattr(signal, run["branch"])
        if signal.face_count == 1 and branch.valid and branch.yaw_deg is not None and branch.pitch_deg is not None:
            run["samples"].append(signal)
            run["labels"].append(run["target"])


def finish(sid: UUID, cid: UUID, body) -> CalibrationResult:
    run = _runs.pop((str(sid), str(cid)), None)
    if run is None:
        raise NotFoundError("Không tìm thấy lượt hiệu chỉnh đang chạy.")
    samples = run["samples"]
    branch_name = run["branch"]
    previous = _current.get(str(sid), {}).get(branch_name)
    version = (previous.version + 1) if previous else 1
    if branch_name == "gaze":
        result = GazeCalibrator(min_samples=5, min_targets=1, version=version).finish(samples, run["labels"])
    else:
        valid = [s for s in samples if s.head.valid and s.head.yaw_deg is not None and s.head.pitch_deg is not None]
        reasons = [] if len(valid) >= 5 else ["insufficient_samples"]
        yaw = [float(s.head.yaw_deg) for s in valid]
        pitch = [float(s.head.pitch_deg) for s in valid]
        baseline = {"yaw_deg": median(yaw), "pitch_deg": median(pitch)} if valid and not reasons else None
        result = CalibrationResult(
            id=uuid4(), branch="head", status="valid" if not reasons else "failed",
            baseline=baseline, quality={"valid_samples": len(valid)}, reasons=reasons, version=version,
        )
    if result.status == "valid":
        _current.setdefault(str(sid), {})[branch_name] = result
    return result


def cancel(sid: UUID, cid: UUID, body) -> CalibrationResult:
    run = _runs.pop((str(sid), str(cid)), None)
    if run is None:
        raise NotFoundError("Không tìm thấy lượt hiệu chỉnh đang chạy.")
    return CalibrationResult(id=uuid4(), branch=run["branch"], status="cancelled",
                             baseline=None, quality={"valid_samples": len(run["samples"])},
                             reasons=["cancelled_by_user"], version=1)


def current(sid: UUID) -> Current:
    values = _current.get(str(sid), {})
    return Current(head=values.get("head"), gaze=values.get("gaze"))


def gaze_baseline(sid: UUID) -> tuple[float, float, int] | None:
    result = _current.get(str(sid), {}).get("gaze")
    if not result or result.status != "valid" or not result.baseline:
        return None
    return float(result.baseline["yaw_deg"]), float(result.baseline["pitch_deg"]), result.version


def head_baseline(sid: UUID) -> tuple[float, float] | None:
    result = _current.get(str(sid), {}).get("head")
    if not result or result.status != "valid" or not result.baseline:
        return None
    return float(result.baseline["yaw_deg"]), float(result.baseline["pitch_deg"])


def apply_calibration(sid: UUID, signal: VisionSignal) -> VisionSignal:
    current_results = _current.get(str(sid), {})
    head, gaze = signal.head, signal.gaze
    head_result = current_results.get("head")
    gaze_result = current_results.get("gaze")
    if head_result and head_result.status == "valid" and head.valid and head_result.baseline:
        head = head.model_copy(update={"calibrated": True, "reasons": []})
    if gaze_result and gaze_result.status == "valid" and gaze.valid and gaze_result.baseline:
        gaze = gaze.model_copy(update={"calibrated": True, "reasons": []})
    return signal.model_copy(update={"head": head, "gaze": gaze})
