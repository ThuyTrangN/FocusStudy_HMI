"""Internal observations in original unmirrored RGB pixel coordinates."""
from dataclasses import dataclass
from .schemas import Head


@dataclass(frozen=True)
class FaceContext:
    bbox_xyxy: tuple[int, int, int, int]

    def __post_init__(self):
        box = self.bbox_xyxy
        if (not isinstance(box, tuple) or len(box) != 4
                or any(type(v) is not int for v in box)
                or not (0 <= box[0] < box[2] and 0 <= box[1] < box[3])):
            raise ValueError("Expected nonempty half-open integer pixel box")

    def validate_bounds(self, width: int, height: int) -> None:
        if self.bbox_xyxy[2] > width or self.bbox_xyxy[3] > height:
            raise ValueError("Face box exceeds original frame bounds")


@dataclass(frozen=True)
class HeadObservation:
    head: Head
    face_count: int | None
    face_context: FaceContext | None
    eyes_visible: bool | None = None

    def __post_init__(self):
        if self.face_count is not None and (type(self.face_count) is not int or self.face_count < 0):
            raise ValueError("Invalid face count")
        if self.face_context is not None and self.face_count != 1:
            raise ValueError("Context requires exactly one face")
