import math
from pathlib import Path
from threading import Lock
from typing import Protocol
from .schemas import Head
from .frame_context import FaceContext, HeadObservation

MIN_EYE_OPENNESS_RATIO = 0.13

class HeadAdapter(Protocol):
    """Receive a decoded frame. Adapter implementations verify native axes before conversion."""
    def predict(self, frame: object) -> Head: ...


class HeadAdapterInitializationError(RuntimeError):
    """Local asset, dependency or MediaPipe initialization failure."""


def matrix_to_angles(matrix: object) -> tuple[float, float, float]:
    """Return (yaw Y, pitch X, roll Z), in degrees.

    M maps canonical to observed metric coordinates using column vectors:
    p_observed = M @ p_canonical. Translation is M[:3, 3]; no transpose is
    applied to the Python API's already decoded matrix. Right-handed axes:
    X right, Y up, Z toward camera (camera looks down -Z).
    R = Rz(roll) @ Ry(yaw) @ Rx(pitch), active extrinsic X then Y then Z.
    Principal yaw is [-90, 90]; pitch/roll are [-180, 180]. At gimbal lock
    roll is fixed to zero and the equivalent coupled pitch is returned.
    These are mathematical signs, NOT verified subject movement labels.

    Accept a rigid rotation with at most 1e-3 numeric drift, then project
    onto SO(3) with SVD. Reject scale, shear, reflection and invalid affine
    rows. Raises ValueError for malformed matrices, FloatingPointError for
    NaN/Inf. No invalid matrix is replaced with a neutral pose.
    """
    import numpy as np

    raw = np.asarray(matrix)
    if raw.shape != (4, 4) or raw.dtype.kind not in "fiu":
        raise ValueError("Expected a real numeric 4x4 transformation matrix")
    m = raw.astype(np.float64)
    if not np.isfinite(m).all():
        raise FloatingPointError("Non-finite transformation matrix")
    if not np.allclose(m[3], [0, 0, 0, 1], atol=1e-5, rtol=0):
        raise ValueError("Invalid homogeneous row")
    r = m[:3, :3]
    if (not np.allclose(r.T @ r, np.eye(3), atol=1e-3, rtol=0)
            or not math.isclose(float(np.linalg.det(r)), 1, abs_tol=1e-3)):
        raise ValueError("Expected a proper rigid rotation")
    u, _, vt = np.linalg.svd(r)
    r = u @ vt
    horizontal = math.hypot(r[0, 0], r[1, 0])
    yaw = math.atan2(-r[2, 0], horizontal)
    if horizontal > 1e-7:
        pitch = math.atan2(r[2, 1], r[2, 2])
        roll = math.atan2(r[1, 0], r[0, 0])
    else:
        pitch = math.atan2(-r[1, 2], r[1, 1])
        roll = 0.0
    return tuple(math.degrees(a) for a in (yaw, pitch, roll))


class MediaPipeHeadAdapter:
    """Synchronous CPU adapter; one owned landmarker, serialized predict/close.

    Input: decoded, unmirrored RGB numpy uint8 array (H, W, 3), H/W > 0.
    OpenCV callers must convert BGR to RGB. No image is persisted or logged.
    Invalid input raises ValueError; predict after close raises RuntimeError.
    Inference/result failures return invalid Head with null angles. A valid
    Head means usable raw orientation, never calibrated or face-matched.
    IMAGE mode deliberately requires no timestamp beyond the existing Protocol.
    num_faces=2 detects *up to* two faces; it cannot guarantee all are found.
    """

    def __init__(self, model_path: str | Path):
        self._lock = Lock()
        self._closed = False
        try:
            path = Path(model_path).resolve(strict=True)
            if not path.is_file():
                raise ValueError("Model path must be a local file")
            import mediapipe as mp
            from mediapipe.tasks import python
            from mediapipe.tasks.python import vision

            options = vision.FaceLandmarkerOptions(
                base_options=python.BaseOptions(
                    model_asset_path=str(path),
                    delegate=python.BaseOptions.Delegate.CPU),
                running_mode=vision.RunningMode.IMAGE,
                num_faces=2,
                output_facial_transformation_matrixes=True,
                output_face_blendshapes=False,
            )
            self._mp = mp
            self._landmarker = vision.FaceLandmarker.create_from_options(options)
        except Exception as exc:
            raise HeadAdapterInitializationError(
                "Cannot initialize CPU Face Landmarker from local model"
            ) from exc

    @staticmethod
    def _invalid(reason: str) -> Head:
        return Head(valid=False, calibrated=False, reasons=[reason],
                    yaw_deg=None, pitch_deg=None, roll_deg=None)

    @staticmethod
    def _context(landmarks, width, height):
        # Landmark coordinates can extend beyond the image. Intersect their
        # floor/ceil envelope with the image; never pad or invent a crop.
        try:
            points = [(float(p.x), float(p.y)) for p in landmarks]
            if not points or not all(math.isfinite(v) for p in points for v in p):
                return None
            xs, ys = zip(*points)
            if min(xs) >= max(xs) or min(ys) >= max(ys):
                return None
            box = FaceContext((max(0, math.floor(min(xs) * width)),
                               max(0, math.floor(min(ys) * height)),
                               min(width, math.ceil(max(xs) * width)),
                               min(height, math.ceil(max(ys) * height))))
            box.validate_bounds(width, height)
            return box
        except (AttributeError, TypeError, ValueError, OverflowError):
            return None

    @staticmethod
    def _eyes_visible(landmarks) -> bool | None:
        """Conservative blink/closed-eye check from the FaceLandmarker mesh."""
        try:
            # Eye corner and upper/lower eyelid landmarks from Face Mesh.
            pairs = ((33, 133, 159, 145), (362, 263, 386, 374))
            ratios = []
            for left, right, upper, lower in pairs:
                a, b, u, d = (landmarks[i] for i in (left, right, upper, lower))
                width = math.hypot(float(a.x) - float(b.x), float(a.y) - float(b.y))
                aperture = math.hypot(float(u.x) - float(d.x), float(u.y) - float(d.y))
                if not all(math.isfinite(v) for v in (width, aperture)) or width <= 1e-6:
                    return None
                ratios.append(aperture / width)
            # Closed/blinking eyes are treated as unavailable gaze input, never
            # as evidence that the learner looked away.
            return max(ratios) >= MIN_EYE_OPENNESS_RATIO
        except (AttributeError, IndexError, TypeError, ValueError, OverflowError):
            return None

    def predict(self, frame: object) -> Head:
        return self.observe(frame).head

    def observe(self, frame: object) -> HeadObservation:
        """One detect; unknown count on detector/inconsistent count failure.

        Pose or bbox errors after a reliable count preserve that count.
        Missing bbox does not imply unmatched identity or invalidate pose.
        """
        import numpy as np

        with self._lock:
            if self._closed:
                raise RuntimeError("Head adapter is closed")
            if (not isinstance(frame, np.ndarray) or frame.dtype != np.uint8
                    or frame.ndim != 3 or frame.shape[2] != 3
                    or frame.shape[0] == 0 or frame.shape[1] == 0):
                raise ValueError("Expected non-empty RGB uint8 array (H, W, 3)")
            try:
                image = self._mp.Image(image_format=self._mp.ImageFormat.SRGB,
                                       data=np.ascontiguousarray(frame))
                result = self._landmarker.detect(image)
                count = len(result.face_landmarks)
            except Exception:
                return HeadObservation(self._invalid("model_error"), None, None)
            if count > 1:
                return HeadObservation(self._invalid("multiple_faces"), count, None)
            if count == 0:
                try:
                    consistent = len(result.facial_transformation_matrixes) == 0
                except (AttributeError, TypeError):
                    consistent = False
                return HeadObservation(self._invalid("no_face" if consistent else "model_error"),
                                       0 if consistent else None, None)
            context = self._context(result.face_landmarks[0], frame.shape[1], frame.shape[0])
            eyes_visible = self._eyes_visible(result.face_landmarks[0])
            try:
                matrices = result.facial_transformation_matrixes
                if not result.face_landmarks[0] or len(matrices) != 1:
                    raise ValueError("Inconsistent pose result")
                yaw, pitch, roll = matrix_to_angles(matrices[0])
                head = Head(valid=True, calibrated=False, reasons=["uncalibrated"],
                            yaw_deg=yaw, pitch_deg=pitch, roll_deg=roll)
            except FloatingPointError:
                head = self._invalid("non_finite")
            except Exception:
                head = self._invalid("model_error")
            return HeadObservation(head, count, context, eyes_visible)

    def close(self) -> None:
        """Close once; a native cleanup failure propagates to the owner."""
        with self._lock:
            if not self._closed:
                self._closed = True
                self._landmarker.close()

    def __enter__(self) -> "MediaPipeHeadAdapter":
        return self

    def __exit__(self, exc_type, exc, traceback) -> None:
        self.close()
