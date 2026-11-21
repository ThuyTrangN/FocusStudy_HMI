"""L2CS gaze inference adapter.

The adapter accepts a face crop, rather than finding a face itself. This keeps
gaze inference on the same matched face/frame as the head-pose adapter.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Protocol

import numpy as np

from .schemas import Branch


class FaceContext(Protocol):
    face_count: int
    matched: bool
    box_xyxy: tuple[int, int, int, int]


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

    def predict(self, frame_bgr: np.ndarray, face_context: FaceContext) -> Branch:
        if face_context.face_count <= 0:
            return invalid("no_face")
        if face_context.face_count != 1:
            return invalid("multiple_faces")
        if not face_context.matched:
            return invalid("unmatched_face")
        if not isinstance(frame_bgr, np.ndarray) or frame_bgr.ndim != 3 or frame_bgr.shape[2] != 3:
            return invalid("model_error")

        h, w = frame_bgr.shape[:2]
        x1, y1, x2, y2 = (int(v) for v in face_context.box_xyxy)
        x1, x2 = max(0, x1), min(w, x2)
        y1, y2 = max(0, y1), min(h, y2)
        if x2 <= x1 or y2 <= y1:
            return invalid("model_error")

        # OpenCV frames are BGR; L2CS pipeline training/inference expects RGB.
        rgb_face = np.ascontiguousarray(frame_bgr[y1:y2, x1:x2, ::-1])
        try:
            yaw, pitch = self.predictor.predict(rgb_face)
            yaw, pitch = float(yaw), float(pitch)
            if not np.isfinite([yaw, pitch]).all():
                return invalid("non_finite")
            return Branch(valid=True, calibrated=False, reasons=[], yaw_deg=yaw, pitch_deg=pitch)
        except Exception:
            return invalid("model_error")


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
