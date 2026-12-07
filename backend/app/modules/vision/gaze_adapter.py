"""L2CS gaze inference adapter.

The adapter accepts a face crop, rather than finding a face itself. This keeps
gaze inference on the same matched face/frame as the head-pose adapter.
"""
from __future__ import annotations

from pathlib import Path
from dataclasses import dataclass
from typing import Any, Protocol

import numpy as np

from .schemas import Branch, Head


class FaceContext(Protocol):
    """Structural view of Linh's FaceContext / HeadObservation contract."""
    bbox_xyxy: tuple[int, int, int, int]


class HeadObservationLike(Protocol):
    face_count: int | None
    face_context: FaceContext | None
    eyes_visible: bool | None


class Predictor(Protocol):
    def predict(self, rgb_face: np.ndarray) -> tuple[float, float]: ...


def invalid(reason: str) -> Branch:
    return Branch(valid=False, calibrated=False, reasons=[reason], yaw_deg=None, pitch_deg=None)


class L2CSGazeAdapter:
    """Validated wrapper around an injected L2CS predictor.

    Predictor contract: RGB uint8 face image in HWC layout; returns
    ``(yaw_degrees, pitch_degrees)``. ``from_l2cs`` loads the official ResNet50
    architecture and its crop preprocessing. Native L2CS axes/signs are preserved.
    """

    def __init__(self, predictor: Predictor, checkpoint: str | Path):
        self.checkpoint = Path(checkpoint)
        if not self.checkpoint.is_file():
            raise FileNotFoundError(f"L2CS checkpoint does not exist: {self.checkpoint}")
        self.predictor = predictor

    @classmethod
    def from_l2cs(cls, checkpoint: str | Path, device: str = "cpu") -> "L2CSGazeAdapter":
        """Load crop-level inference from the official PyTorch implementation."""
        try:
            import torch
            from l2cs.utils import getArch
        except ImportError as exc:
            raise RuntimeError("Install the optional vision dependencies (torch, l2cs)") from exc
        checkpoint = Path(checkpoint)
        if not checkpoint.is_file():
            raise FileNotFoundError(f"L2CS checkpoint does not exist: {checkpoint}")
        model = getArch("ResNet50", 90)
        state = torch.load(checkpoint, map_location=device, weights_only=False)
        if isinstance(state, dict) and "state_dict" in state:
            state = state["state_dict"]
        model.load_state_dict(state)
        model.to(torch.device(device)).eval()
        return cls(_OfficialCropPredictor(model, torch, device), checkpoint)

    def predict(self, frame_rgb: np.ndarray, observation: HeadObservationLike) -> Branch:
        """Predict from the RGB frame and Linh's observation for that same frame."""
        count = getattr(observation, "face_count", None)
        context = getattr(observation, "face_context", None)
        if count is None:
            return invalid("model_error")
        if count <= 0:
            return invalid("no_face")
        if count != 1:
            return invalid("multiple_faces")
        if getattr(observation, "eyes_visible", None) is False:
            return invalid("eyes_unavailable")
        if context is None:
            return invalid("unmatched_face")
        if not isinstance(frame_rgb, np.ndarray) or frame_rgb.ndim != 3 or frame_rgb.shape[2] != 3:
            return invalid("model_error")

        h, w = frame_rgb.shape[:2]
        # Linh's frame_context.FaceContext names the field bbox_xyxy.
        box = getattr(context, "bbox_xyxy", getattr(context, "box_xyxy", None))
        if box is None or len(box) != 4:
            return invalid("unmatched_face")
        x1, y1, x2, y2 = (int(v) for v in box)
        x1, x2 = max(0, x1), min(w, x2)
        y1, y2 = max(0, y1), min(h, y2)
        if x2 <= x1 or y2 <= y1:
            return invalid("model_error")

        # FaceLandmarker service contract is RGB; preserve original orientation/color.
        rgb_face = np.ascontiguousarray(frame_rgb[y1:y2, x1:x2])
        try:
            yaw, pitch = self.predictor.predict(rgb_face)
            yaw, pitch = float(yaw), float(pitch)
            if not np.isfinite([yaw, pitch]).all():
                return invalid("non_finite")
            return Branch(valid=True, calibrated=False, reasons=[], yaw_deg=yaw, pitch_deg=pitch)
        except Exception:
            return invalid("model_error")


@dataclass(frozen=True)
class HeadGazeObservation:
    """Both model results from a single original, unmirrored RGB frame."""
    head: Head
    gaze: Branch
    face_count: int | None
    face_context: FaceContext | None


class L2CSVisionAdapter:
    """Run FaceLandmarker once, then L2CS on its matched face crop.

    This small coordinator can be used before the shared VisionService is
    updated. It does not open/read the camera and owns neither adapter.
    """
    def __init__(self, head_adapter: Any, gaze_adapter: L2CSGazeAdapter | None):
        self.head_adapter, self.gaze_adapter = head_adapter, gaze_adapter

    def process_frame(self, frame_rgb: np.ndarray) -> HeadGazeObservation:
        head_observation = self.head_adapter.observe(frame_rgb)
        gaze = (self.gaze_adapter.predict(frame_rgb, head_observation)
                if self.gaze_adapter is not None else invalid("model_error"))
        return HeadGazeObservation(
            head=head_observation.head,
            gaze=gaze,
            face_count=head_observation.face_count,
            face_context=head_observation.face_context,
        )


class _OfficialCropPredictor:
    """Official L2CS preprocessing (448px resize) and yaw/pitch degree decoding."""

    def __init__(self, model: Any, torch: Any, device: str):
        self.model, self.torch, self.device = model, torch, device

    def predict(self, rgb_face: np.ndarray) -> tuple[float, float]:
        from l2cs.utils import prep_input_numpy

        tensor = prep_input_numpy(rgb_face[None, ...], self.device)
        with self.torch.inference_mode():
            yaw_logits, pitch_logits = self.model(tensor)
            bins = self.torch.arange(90, device=yaw_logits.device, dtype=yaw_logits.dtype)
            yaw = (self.torch.softmax(yaw_logits, dim=1) * bins).sum(dim=1) * 4 - 180
            pitch = (self.torch.softmax(pitch_logits, dim=1) * bins).sum(dim=1) * 4 - 180
        return float(yaw[0].item()), float(pitch[0].item())
