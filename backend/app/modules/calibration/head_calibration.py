"""Head-only calibration core; no model, server, persistence or automatic clock.

Euler component offsets approximate relative pose near the reference; they are
not exact SO(3) relative rotations. Caller serializes operations and owns setup,
stream and session lifecycle. Thresholds are tunable engineering defaults.
"""
from collections import Counter, deque
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
import math
from statistics import median
from uuid import UUID, uuid4

from ..vision.schemas import Head, VisionSignal


class CalibrationInputError(ValueError):
    """Malformed configuration, metadata or regressing caller clock."""


class CalibrationStateError(RuntimeError):
    """Operation is not allowed in the current calibration state."""


class HeadCalibrationState(str, Enum):
    NOT_STARTED = "not_started"
    COLLECTING = "collecting"
    VALID = "valid"
    FAILED = "failed"
    INVALIDATED = "invalidated"
    CANCELLED = "cancelled"


class RecalibrationMode(str, Enum):
    SETUP_CHANGED = "setup_changed"
    SAME_SETUP_RECALIBRATION = "same_setup_recalibration"


def _integer(value: int, name: str, minimum: int = 0) -> None:
    if type(value) is not int or value < minimum:
        raise CalibrationInputError(f"{name} must be an integer >= {minimum}")


def _binding(session_id: UUID, stream_id: UUID, setup_token: str,
             state_version: int) -> tuple[UUID, UUID, str, int]:
    if not isinstance(session_id, UUID) or not isinstance(stream_id, UUID):
        raise CalibrationInputError("Session and stream must be UUID objects")
    if not isinstance(setup_token, str) or not setup_token.strip():
        raise CalibrationInputError("setup_token must be nonempty")
    _integer(state_version, "state_version")
    return session_id, stream_id, setup_token, state_version


def _wrap(angle: float) -> float:
    return (angle + 180.0) % 360.0 - 180.0


@dataclass(frozen=True)
class HeadCalibrationConfig:
    warmup_ms: int = 1000
    sample_interval_ms: int = 100
    min_samples: int = 30
    min_span_ms: int = 3000
    timeout_ms: int = 12000
    max_gap_ms: int = 1000
    max_buffer_samples: int = 120
    max_mad_deg: float = 2.0
    max_p90_abs_deg: float = 5.0
    max_half_shift_deg: float = 3.0
    outlier_abs_deg: float = 8.0
    min_inlier_fraction: float = 0.8
    max_abs_raw_yaw_deg: float = 75.0

    def __post_init__(self) -> None:
        for name in ("sample_interval_ms", "min_span_ms", "timeout_ms",
                     "max_gap_ms", "max_buffer_samples"):
            _integer(getattr(self, name), name, 1)
        _integer(self.warmup_ms, "warmup_ms")
        _integer(self.min_samples, "min_samples", 20)
        for name in ("max_mad_deg", "max_p90_abs_deg", "max_half_shift_deg",
                     "outlier_abs_deg", "min_inlier_fraction", "max_abs_raw_yaw_deg"):
            value = getattr(self, name)
            if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
                raise CalibrationInputError(f"{name} must be positive and finite")
        if self.min_inlier_fraction > 1 or self.max_abs_raw_yaw_deg >= 90:
            raise CalibrationInputError("Invalid inlier fraction or yaw limit")
        required_intervals = max(self.min_samples - 1,
                                 math.ceil(self.min_span_ms / self.sample_interval_ms))
        if (self.max_buffer_samples < required_intervals + 1
                or self.sample_interval_ms > self.max_gap_ms
                or self.warmup_ms + required_intervals * self.sample_interval_ms >= self.timeout_ms):
            raise CalibrationInputError("Count and span cannot both fit before deadline")


@dataclass(frozen=True)
class HeadQuality:
    accepted: int                     # candidates in the current bounded window
    rejected: int                     # rejected input attempts in this run
    inliers: int
    span_ms: int                      # inlier span on caller monotonic clock
    mad_deg: tuple[float, float, float]
    p90_abs_deg: tuple[float, float, float]
    half_shift_deg: tuple[float, float, float]


@dataclass(frozen=True)
class HeadCalibrationReadiness:
    """Read-only current candidate window assessment, never an activation token."""
    ready: bool
    reason: str
    samples: int
    span_ms: int                     # candidate span; quality.span_ms is inlier span
    quality: HeadQuality | None = None


@dataclass(frozen=True)
class HeadBaseline:
    id: UUID
    version: int                     # calibration generation, not session version
    session_id: UUID
    stream_id: UUID
    setup_token: str
    state_version: int                # pinned compatibility guard
    yaw_deg: float
    pitch_deg: float
    roll_deg: float
    created_at: datetime
    quality: HeadQuality
    config: HeadCalibrationConfig
    algorithm_version: str = "euler_offset_v1"


@dataclass(frozen=True)
class CalibratedHead:
    raw: Head                        # independent deep copy of input
    relative_deg: tuple[float, float, float] | None
    calibrated: bool
    baseline_id: UUID | None
    calibration_version: int | None
    reasons: tuple[str, ...]          # internal, not public wire literals


class HeadCalibrationSession:
    """One serialized caller-owned calibration session; no background work.

    tick() enforces deadlines without frames. SAME_SETUP suspends one baseline;
    failed/cancelled runs need explicit restore_fallback with exact binding.
    SETUP_CHANGED discards both active and suspended baselines immediately.
    """

    def __init__(self, config: HeadCalibrationConfig = HeadCalibrationConfig()) -> None:
        if not isinstance(config, HeadCalibrationConfig):
            raise CalibrationInputError("Expected HeadCalibrationConfig")
        self._config = config
        self._generation = 0
        self._last_now: int | None = None
        self.reset()

    @property
    def config(self) -> HeadCalibrationConfig:
        return self._config

    @property
    def state(self) -> HeadCalibrationState:
        return self._state

    @property
    def baseline(self) -> HeadBaseline | None:
        return self._baseline

    @property
    def buffered_samples(self) -> int:
        return len(self._samples)

    @property
    def rejection_counts(self) -> dict[str, int]:
        return dict(self._rejections)

    @property
    def last_reason(self) -> str | None:
        return self._last_reason

    def _clock(self, now_ms: int) -> None:
        _integer(now_ms, "now_ms")
        if self._last_now is not None and now_ms < self._last_now:
            raise CalibrationInputError("Caller monotonic clock regressed")
        self._last_now = now_ms

    def _collecting(self) -> None:
        if self.state != HeadCalibrationState.COLLECTING:
            raise CalibrationStateError("Operation requires collecting state")

    def _reject(self, reason: str) -> bool:
        self._rejections[reason] += 1
        self._last_reason = reason
        return False

    def begin_calibration(self, *, session_id: UUID, stream_id: UUID,
                          setup_token: str, state_version: int, now_ms: int,
                          mode: RecalibrationMode = RecalibrationMode.SETUP_CHANGED) -> UUID:
        if self.state == HeadCalibrationState.COLLECTING:
            raise CalibrationStateError("Calibration already collecting")
        binding = _binding(session_id, stream_id, setup_token, state_version)
        if not isinstance(mode, RecalibrationMode):
            raise CalibrationInputError("Expected RecalibrationMode")
        if mode == RecalibrationMode.SAME_SETUP_RECALIBRATION:
            if self.baseline is None or binding != self._baseline_binding(self.baseline):
                raise CalibrationInputError("Same-setup recalibration requires matching active baseline")
        self._clock(now_ms)
        self._fallback = self.baseline if mode == RecalibrationMode.SAME_SETUP_RECALIBRATION else None
        self._baseline = None
        self._bound = binding
        self._run_id = uuid4()
        self._start = now_ms
        self._last_frame = self._last_capture = -1
        self._samples.clear()
        self._rejections.clear()
        self._last_reason = None
        self._state = HeadCalibrationState.COLLECTING
        return self._run_id

    @staticmethod
    def _baseline_binding(baseline: HeadBaseline) -> tuple[UUID, UUID, str, int]:
        return (baseline.session_id, baseline.stream_id, baseline.setup_token, baseline.state_version)

    def tick(self, *, now_ms: int) -> bool:
        """Return True exactly when a collecting run expires; safe in all states."""
        self._clock(now_ms)
        if self.state == HeadCalibrationState.COLLECTING and now_ms - self._start >= self.config.timeout_ms:
            self._fail("timeout")
            return True
        return False

    def _fail(self, reason: str) -> None:
        self._state = HeadCalibrationState.FAILED
        self._last_reason = reason
        self._samples.clear()
        self._baseline = None

    def _angles(self, signal: VisionSignal) -> tuple[float, float, float] | None:
        head = signal.head
        values = (head.yaw_deg, head.pitch_deg, head.roll_deg)
        if (type(signal.face_count) is not int or signal.face_count != 1
                or not head.valid or head.calibrated
                or any(r != "uncalibrated" for r in head.reasons)
                or any(type(v) not in (int, float) or not math.isfinite(v) for v in values)):
            return None
        if abs(values[0]) > self.config.max_abs_raw_yaw_deg:
            return None
        return tuple(float(v) for v in values)

    def add_sample(self, signal: VisionSignal, *, now_ms: int) -> bool:
        self._collecting()
        if not isinstance(signal, VisionSignal):
            raise CalibrationInputError("Expected raw VisionSignal")
        if self.tick(now_ms=now_ms):
            return False
        binding = _binding(signal.session_id, signal.stream_id, self._bound[2], signal.state_version)
        if binding != self._bound:
            self.invalidate("binding_changed")
            return False
        _integer(signal.frame_id, "frame_id")
        _integer(signal.captured_at_ms, "captured_at_ms")
        if signal.frame_id <= self._last_frame or signal.captured_at_ms <= self._last_capture:
            return self._reject("out_of_order")
        self._last_frame, self._last_capture = signal.frame_id, signal.captured_at_ms
        if self._samples and now_ms - self._samples[-1][0] > self.config.max_gap_ms:
            self._samples.clear()
        if now_ms - self._start < self.config.warmup_ms:
            return self._reject("warmup")
        angles = self._angles(signal)
        if angles is None:
            return self._reject("invalid_measurement")
        if self._samples and now_ms - self._samples[-1][0] < self.config.sample_interval_ms:
            return self._reject("throttled")
        self._samples.append((now_ms, angles))
        self._last_reason = None
        return True

    def finalize_calibration(self, *, now_ms: int, now_utc: datetime) -> HeadBaseline | None:
        self._collecting()
        if not isinstance(now_utc, datetime) or now_utc.tzinfo is None or now_utc.utcoffset() is None:
            raise CalibrationInputError("Expected aware audit timestamp")
        if self.tick(now_ms=now_ms):
            return None
        readiness, angles = self._evaluate_window(now_ms)
        if not readiness.ready:
            self._fail(readiness.reason)
            return None
        quality = readiness.quality
        self._generation += 1
        sid, stream, setup, version = self._bound
        self._baseline = HeadBaseline(self._run_id, self._generation, sid, stream, setup, version,
                                      *angles, now_utc.astimezone(timezone.utc), quality, self.config)
        self._fallback = None
        self._samples.clear()
        self._state = HeadCalibrationState.VALID
        self._last_reason = None
        return self.baseline

    def check_readiness(self, *, now_ms: int) -> HeadCalibrationReadiness:
        """Inspect all finalize gates without changing state, clocks or samples.

        Caller must still tick for timeout and finalize to activate. A result is
        only valid for this window/time; finalize rechecks the same evaluator.
        """
        _integer(now_ms, "now_ms")
        if self._last_now is not None and now_ms < self._last_now:
            raise CalibrationInputError("Caller monotonic clock regressed")
        if self.state != HeadCalibrationState.COLLECTING:
            return HeadCalibrationReadiness(False, self.state.value, len(self._samples), 0)
        return self._evaluate_window(now_ms)[0]

    def _evaluate_window(self, now_ms: int) -> tuple[HeadCalibrationReadiness, tuple[float, float, float] | None]:
        """Single source of truth for readiness and finalization quality gates."""
        samples = list(self._samples)
        count = len(samples)
        candidate_span = samples[-1][0] - samples[0][0] if samples else 0

        def unavailable(reason):
            return HeadCalibrationReadiness(False, reason, count, candidate_span), None

        if now_ms - self._start >= self.config.timeout_ms:
            return unavailable("timeout")
        # Even without tick events during a gap, stale samples cannot finalize.
        if samples and now_ms - samples[-1][0] > self.config.max_gap_ms:
            return unavailable("gap")
        if len(samples) < self.config.min_samples:
            return unavailable("insufficient_samples")
        columns = [[row[1][axis] for row in samples] for axis in range(3)]
        unwrapped = [[col[0] + _wrap(v - col[0]) for v in col] for col in columns]
        if any(max(col) - min(col) >= 180 for col in unwrapped):
            return unavailable("angular_ambiguity")
        center = [median(col) for col in unwrapped]
        indices = [i for i in range(len(samples)) if all(
            abs(_wrap(columns[j][i] - center[j])) <= self.config.outlier_abs_deg for j in range(3))]
        if len(indices) / len(samples) < self.config.min_inlier_fraction:
            return unavailable("outliers")
        if len(indices) < self.config.min_samples:
            return unavailable("insufficient_samples")
        span = samples[indices[-1]][0] - samples[indices[0]][0]
        if span < self.config.min_span_ms:
            return unavailable("insufficient_span")
        clean = [[col[i] for i in indices] for col in unwrapped]
        angles = tuple(_wrap(median(col)) for col in clean)
        residuals = [sorted(abs(_wrap(v - angles[j])) for v in col) for j, col in enumerate(clean)]
        mad = tuple(median(col) for col in residuals)
        p90 = tuple(self._p90(col) for col in residuals)
        half = len(indices) // 2
        shifts = tuple(abs(_wrap(median(col[:half]) - median(col[half:]))) for col in clean)
        if (any(v > self.config.max_mad_deg for v in mad)
                or any(v > self.config.max_p90_abs_deg for v in p90)
                or any(v > self.config.max_half_shift_deg for v in shifts)):
            return unavailable("unstable")
        quality = HeadQuality(len(samples), sum(self._rejections.values()), len(indices), span, mad, p90, shifts)
        return HeadCalibrationReadiness(True, "ready", count, candidate_span, quality), angles

    @staticmethod
    def _p90(sorted_values: list[float]) -> float:
        index = (len(sorted_values) - 1) * 0.9
        lower = math.floor(index)
        upper = math.ceil(index)
        return sorted_values[lower] + (index - lower) * (sorted_values[upper] - sorted_values[lower])

    def cancel(self) -> None:
        if self.state == HeadCalibrationState.CANCELLED:
            return
        self._collecting()
        self._samples.clear()
        self._state = HeadCalibrationState.CANCELLED
        self._last_reason = "cancelled"

    def restore_fallback(self, *, session_id: UUID, stream_id: UUID,
                         setup_token: str, state_version: int) -> bool:
        """Explicit caller confirmation; compatibility means exact binding equality.

        A mismatched confirmation destroys the fallback rather than allowing a
        later accidental restore. No fallback is ever restored automatically.
        """
        if self.state not in (HeadCalibrationState.FAILED, HeadCalibrationState.CANCELLED):
            raise CalibrationStateError("Fallback restore requires a failed or cancelled run")
        binding = _binding(session_id, stream_id, setup_token, state_version)
        if self._fallback is None:
            return False
        if binding != self._baseline_binding(self._fallback):
            self.invalidate("fallback_binding_changed")
            return False
        self._baseline, self._fallback = self._fallback, None
        self._bound = binding
        self._state = HeadCalibrationState.VALID
        self._last_reason = None
        return True

    def invalidate(self, reason: str) -> None:
        if not isinstance(reason, str) or not reason.strip():
            raise CalibrationInputError("Invalidation reason required")
        active = self._baseline is not None or self._fallback is not None or self.state == HeadCalibrationState.COLLECTING
        self._baseline = self._fallback = None
        self._samples.clear()
        if active:
            self._state = HeadCalibrationState.INVALIDATED
            self._last_reason = reason

    def reset(self) -> None:
        self._baseline = self._fallback = None
        self._bound = self._run_id = None
        self._samples = deque(maxlen=self.config.max_buffer_samples)
        self._rejections = Counter()
        self._last_reason = None
        self._state = HeadCalibrationState.NOT_STARTED
        # Clock origin and generation intentionally survive reset.

    def apply_calibration(self, signal: VisionSignal, *, setup_token: str) -> CalibratedHead:
        if not isinstance(signal, VisionSignal):
            raise CalibrationInputError("Expected raw VisionSignal")
        binding = _binding(signal.session_id, signal.stream_id, setup_token, signal.state_version)
        raw = signal.head.model_copy(deep=True)
        baseline = self.baseline
        reason = "baseline_unavailable"
        relative = None
        if baseline is not None:
            if binding != self._baseline_binding(baseline):
                reason = "binding_changed"
            else:
                angles = self._angles(signal)
                if angles is None:
                    reason = "invalid_measurement"
                else:
                    relative = tuple(_wrap(a - b) for a, b in zip(
                        angles, (baseline.yaw_deg, baseline.pitch_deg, baseline.roll_deg)))
        return CalibratedHead(raw, relative, relative is not None,
                              baseline.id if relative is not None else None,
                              baseline.version if relative is not None else None,
                              () if relative is not None else (reason,))
