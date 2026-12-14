"""Robust gaze baseline calibration, independent of the session service."""
from __future__ import annotations

from statistics import median
from uuid import uuid4

from ..vision.schemas import VisionSignal
from .schemas import CalibrationResult, SCREEN_TARGETS


class GazeCalibrator:
    def __init__(self, *, min_samples: int = 20, min_targets: int = 3,
                 version: int = 1, screen: bool = False, samples_per_target: int = 5):
        if min_samples < 1 or min_targets < 1 or samples_per_target < 1:
            raise ValueError("sample and target requirements must be positive")
        self.min_samples, self.min_targets, self.version = min_samples, min_targets, version
        self.screen = screen
        self.samples_per_target = samples_per_target

    def finish(self, samples: list[VisionSignal], target_ids: list[str] | None = None) -> CalibrationResult:
        labels = target_ids if target_ids is not None else ["center"] * len(samples)
        if len(labels) != len(samples):
            raise ValueError("target_ids must align one-to-one with samples")

        groups: dict[str, list[VisionSignal]] = {}
        for label, s in zip(labels, samples, strict=True):
            if (s.face_count == 1 and s.gaze.valid and s.head.valid
                    and s.gaze.yaw_deg is not None and s.gaze.pitch_deg is not None
                    and s.head.yaw_deg is not None and s.head.pitch_deg is not None):
                groups.setdefault(label, []).append(s)
        counts = {label: len(group) for label, group in groups.items()}
        count = sum(counts.values())
        reasons: list[str] = []
        if count < self.min_samples:
            reasons.append("insufficient_samples")
        if len(counts) < self.min_targets:
            reasons.append("insufficient_targets")
        if len(groups.get("center", [])) < self.samples_per_target:
            reasons.append("insufficient_center_samples")
        if self.screen and any(counts.get(label, 0) < self.samples_per_target for label in SCREEN_TARGETS):
            reasons.append("insufficient_samples_per_target")
        quality = {"valid_samples": count, "target_count": len(counts), "samples_by_target": counts}
        baseline = None
        if not reasons:
            center = groups["center"]
            head_yaw, head_pitch = _median_angles(center, "head")
            yaw, pitch = _median_angles(center, "gaze")
            quality["yaw_mad_deg"] = median(abs(s.gaze.yaw_deg - yaw) for s in center)
            quality["pitch_mad_deg"] = median(abs(s.gaze.pitch_deg - pitch) for s in center)
            baseline = {"yaw_deg": yaw, "pitch_deg": pitch,
                        "head_yaw_deg": head_yaw, "head_pitch_deg": head_pitch}
            rolls = [s.head.roll_deg for s in center if s.head.roll_deg is not None]
            if rolls:
                baseline["head_roll_deg"] = median(rolls)
                if any(s.head.roll_deg is None or abs(s.head.roll_deg - baseline["head_roll_deg"]) > 12
                       for group in groups.values() for s in group):
                    reasons.append("head_roll_unstable")
            if any(abs(s.head.yaw_deg - head_yaw) > 10 or abs(s.head.pitch_deg - head_pitch) > 10
                   for group in groups.values() for s in group):
                reasons.append("head_unstable")
            if any(_gaze_span(group) > 12 for group in groups.values()):
                reasons.append("gaze_unstable")
            if self.screen and not reasons:
                reasons.extend(_screen_region(groups, baseline, quality))

        return CalibrationResult(
            id=uuid4(), branch="gaze", status="failed" if reasons else "valid",
            baseline=None if reasons else baseline, quality=quality,
            reasons=reasons, version=self.version,
        )


def _median_angles(samples: list[VisionSignal], branch: str) -> tuple[float, float]:
    values = [getattr(s, branch) for s in samples]
    return median(v.yaw_deg for v in values), median(v.pitch_deg for v in values)


def _gaze_span(samples: list[VisionSignal]) -> float:
    yaw = [s.gaze.yaw_deg for s in samples]
    pitch = [s.gaze.pitch_deg for s in samples]
    return max(max(yaw) - min(yaw), max(pitch) - min(pitch))


def _screen_region(groups, baseline, quality) -> list[str]:
    left, _ = _median_angles(groups["left"], "gaze")
    right, _ = _median_angles(groups["right"], "gaze")
    _, up = _median_angles(groups["up"], "gaze")
    _, down = _median_angles(groups["down"], "gaze")
    yaw, pitch = baseline["yaw_deg"], baseline["pitch_deg"]
    # Persist compact diagnostics even on failure; raw frames/samples remain transient.
    margins = {"left": yaw - left, "right": right - yaw,
               "down": pitch - down, "up": up - pitch}
    quality.update(
        target_medians_deg={name: {"yaw": _median_angles(group, "gaze")[0],
                                  "pitch": _median_angles(group, "gaze")[1]}
                            for name, group in groups.items()},
        edge_margins_deg=margins, min_edge_margin_deg=5,
        failed_edges=[name for name, margin in margins.items() if margin < 5],
    )
    if quality["failed_edges"]:
        return ["screen_edges_not_separated"]

    # The independent target is halfway from the center toward the upper right.
    verify_yaw, verify_pitch = _median_angles(groups["verify"], "gaze")
    yaw_error = abs(verify_yaw - (yaw + right) / 2)
    pitch_error = abs(verify_pitch - (pitch + up) / 2)
    quality.update(verify_yaw_error_deg=yaw_error, verify_pitch_error_deg=pitch_error,
                   verify_yaw_tolerance_deg=max(3, (right - yaw) / 4),
                   verify_pitch_tolerance_deg=max(3, (up - pitch) / 4))
    if (not yaw < verify_yaw < right or not pitch < verify_pitch < up
            or yaw_error > max(3, (right - yaw) / 4) or pitch_error > max(3, (up - pitch) / 4)):
        return ["verification_target_missed"]
    baseline.update(left_yaw_deg=left, right_yaw_deg=right, down_pitch_deg=down, up_pitch_deg=up)
    return []
