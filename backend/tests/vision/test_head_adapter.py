from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pytest

from backend.app.modules.vision.head_adapter import (
    HeadAdapterInitializationError, MediaPipeHeadAdapter, matrix_to_angles,
)
from backend.app.modules.vision.schemas import Head


def rotation(yaw=0, pitch=0, roll=0):
    y, x, z = np.radians([yaw, pitch, roll])
    rx = np.array([[1, 0, 0], [0, np.cos(x), -np.sin(x)],
                   [0, np.sin(x), np.cos(x)]])
    ry = np.array([[np.cos(y), 0, np.sin(y)], [0, 1, 0],
                   [-np.sin(y), 0, np.cos(y)]])
    rz = np.array([[np.cos(z), -np.sin(z), 0],
                   [np.sin(z), np.cos(z), 0], [0, 0, 1]])
    m = np.eye(4)
    m[:3, :3] = rz @ ry @ rx
    m[:3, 3] = [5, -7, -50]
    return m


@pytest.fixture
def adapter(tmp_path, monkeypatch):
    # Patch the factory before constructing: no real .task is needed.
    import mediapipe as mp
    native = Mock()
    native.detect.return_value = SimpleNamespace(
        face_landmarks=[[object()]], facial_transformation_matrixes=[rotation()])
    factory = Mock(return_value=native)
    monkeypatch.setattr(mp.tasks.vision.FaceLandmarker, "create_from_options", factory)
    model = tmp_path / "fake.task"
    model.write_bytes(b"fake")
    with MediaPipeHeadAdapter(model) as instance:
        yield instance, native, factory


@pytest.mark.parametrize("angles", [
    (0, 0, 0), (30, 0, 0), (-30, 0, 0), (0, 25, 0), (0, -25, 0),
    (0, 0, 40), (0, 0, -40), (35, -20, 15), (-65, 80, -120),
])
def test_known_rotations(angles):
    assert matrix_to_angles(rotation(*angles)) == pytest.approx(angles, abs=1e-8)


@pytest.mark.parametrize("yaw", [-90, 90])
def test_gimbal_lock_reconstructs(yaw):
    original = rotation(yaw, 20, 35)
    angles = matrix_to_angles(original)
    assert angles[2] == 0
    np.testing.assert_allclose(rotation(*angles), original, atol=1e-8)


def test_matrix_interpretation():
    m = rotation(30, 20, 10)
    # Column-vector rotation: +Y maps canonical +Z toward +X.
    np.testing.assert_allclose(rotation(30)[:3, :3] @ [0, 0, 1],
                               [0.5, 0, np.sqrt(3) / 2], atol=1e-8)
    assert matrix_to_angles(m) == pytest.approx((30, 20, 10))
    with pytest.raises(ValueError):
        matrix_to_angles(m.T)  # Translation must not become the bottom row.


def test_valid_head_and_options(adapter):
    instance, native, factory = adapter
    native.detect.return_value.facial_transformation_matrixes = [rotation(15, -20, 5)]
    head = instance.predict(np.zeros((32, 32, 3), np.uint8))
    assert isinstance(head, Head)
    assert head.model_dump() == dict(valid=True, calibrated=False,
        reasons=["uncalibrated"], yaw_deg=pytest.approx(15),
        pitch_deg=pytest.approx(-20), roll_deg=pytest.approx(5))
    opts = factory.call_args.args[0]
    assert opts.num_faces == 2
    assert opts.output_facial_transformation_matrixes
    assert opts.running_mode.name == "IMAGE"
    assert opts.base_options.delegate.name == "CPU"


@pytest.mark.parametrize("count,reason", [(0, "no_face"), (2, "multiple_faces"),
                                         (3, "multiple_faces")])
def test_face_count(adapter, count, reason):
    instance, native, _ = adapter
    native.detect.return_value = SimpleNamespace(face_landmarks=[[object()]] * count,
        facial_transformation_matrixes=[rotation()] * count)
    assert_invalid(instance.predict(np.zeros((8, 8, 3), np.uint8)), reason)


def assert_invalid(head, reason):
    assert not head.valid and not head.calibrated
    assert head.reasons == [reason]
    assert head.yaw_deg is head.pitch_deg is head.roll_deg is None


@pytest.mark.parametrize("matrix", [None, np.eye(3), np.ones((4, 4)),
    np.diag([-1, 1, 1, 1]), np.diag([2, 2, 2, 1]),
    [["x"] * 4] * 4, np.eye(4, dtype=complex)])
def test_malformed_matrix(adapter, matrix):
    instance, native, _ = adapter
    native.detect.return_value.facial_transformation_matrixes = [matrix]
    assert_invalid(instance.predict(np.zeros((8, 8, 3), np.uint8)), "model_error")


@pytest.mark.parametrize("value", [np.nan, np.inf, -np.inf])
def test_nonfinite(adapter, value):
    instance, native, _ = adapter
    m = rotation()
    m[0, 3] = value
    native.detect.return_value.facial_transformation_matrixes = [m]
    assert_invalid(instance.predict(np.zeros((8, 8, 3), np.uint8)), "non_finite")


@pytest.mark.parametrize("result", [None,
    SimpleNamespace(face_landmarks=[[]], facial_transformation_matrixes=[rotation()]),
    SimpleNamespace(face_landmarks=[[object()]], facial_transformation_matrixes=[]),
    SimpleNamespace(face_landmarks=[], facial_transformation_matrixes=[rotation()]),
    SimpleNamespace(face_landmarks=[[object()]], facial_transformation_matrixes=[rotation()] * 2)])
def test_inconsistent_result(adapter, result):
    instance, native, _ = adapter
    native.detect.return_value = result
    assert_invalid(instance.predict(np.zeros((8, 8, 3), np.uint8)), "model_error")


def test_native_error(adapter):
    instance, native, _ = adapter
    native.detect.side_effect = RuntimeError("native inference failed")
    assert_invalid(instance.predict(np.zeros((8, 8, 3), np.uint8)), "model_error")


@pytest.mark.parametrize("frame", [None, b"jpeg", [], np.zeros((0, 3, 3), np.uint8),
    np.zeros((8, 8), np.uint8), np.zeros((8, 8, 4), np.uint8), np.zeros((8, 8, 3))])
def test_bad_input(adapter, frame):
    instance, native, _ = adapter
    with pytest.raises(ValueError):
        instance.predict(frame)
    native.detect.assert_not_called()


def test_noncontiguous_input(adapter):
    instance, native, _ = adapter
    assert instance.predict(np.zeros((8, 8, 3), np.uint8)[:, ::-1]).valid
    native.detect.assert_called_once()


def test_close_and_context_failure(adapter):
    instance, native, _ = adapter
    with pytest.raises(RuntimeError, match="caller failed"):
        with instance:
            raise RuntimeError("caller failed")
    instance.close()
    native.close.assert_called_once()
    with pytest.raises(RuntimeError, match="closed"):
        instance.predict(np.zeros((8, 8, 3), np.uint8))


def test_native_close_error(adapter):
    instance, native, _ = adapter
    native.close.side_effect = RuntimeError("cleanup failed")
    with pytest.raises(RuntimeError, match="cleanup failed"):
        instance.close()
    instance.close()
    native.close.assert_called_once()


def test_initialization_failure(tmp_path, monkeypatch):
    import mediapipe as mp
    factory = Mock(side_effect=RuntimeError("bad model"))
    monkeypatch.setattr(mp.tasks.vision.FaceLandmarker, "create_from_options", factory)
    with pytest.raises(HeadAdapterInitializationError):
        MediaPipeHeadAdapter(tmp_path / "missing.task")
    factory.assert_not_called()
    path = tmp_path / "bad.task"
    path.write_bytes(b"bad")
    with pytest.raises(HeadAdapterInitializationError) as exc:
        MediaPipeHeadAdapter(path)
    assert isinstance(exc.value.__cause__, RuntimeError)
