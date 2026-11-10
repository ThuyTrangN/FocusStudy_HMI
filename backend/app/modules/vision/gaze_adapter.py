from typing import Protocol
from .schemas import Branch

class GazeAdapter(Protocol):
    """Receive a decoded frame. Adapter implementations verify native axes before conversion."""
    def predict(self, frame: object, face_context: object) -> Branch: ...
