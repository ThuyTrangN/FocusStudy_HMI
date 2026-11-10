from typing import Protocol
from .schemas import Head

class HeadAdapter(Protocol):
    """Receive a decoded frame. Adapter implementations verify native axes before conversion."""
    def predict(self, frame: object) -> Head: ...
