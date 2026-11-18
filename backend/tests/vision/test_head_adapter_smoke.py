"""Opt in with FOCUSSTUDY_HEAD_SMOKE=1; no downloads or camera access."""
import os
from pathlib import Path

import pytest

from backend.app.modules.vision.head_adapter import MediaPipeHeadAdapter


@pytest.mark.skipif(os.getenv("FOCUSSTUDY_HEAD_SMOKE") != "1",
                    reason="Set FOCUSSTUDY_HEAD_SMOKE=1 to use the real local model")
def test_real_local_model():
    import numpy as np

    default = Path(__file__).resolve().parents[2] / "models" / "face_landmarker.task"
    path = Path(os.getenv("FOCUSSTUDY_HEAD_MODEL", str(default)))
    # Opt-in with missing asset fails clearly instead of silently skipping.
    assert path.is_file(), f"Local model not found: {path}"
    with MediaPipeHeadAdapter(path) as adapter:
        head = adapter.predict(np.zeros((256, 256, 3), np.uint8))
        assert not head.valid
        assert head.reasons == ["no_face"]
        assert head.yaw_deg is head.pitch_deg is head.roll_deg is None
