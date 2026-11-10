from uuid import UUID
from pydantic import PositiveInt, NonNegativeInt
from ...core.contracts import UTC, Model

class Document(Model):
    id: UUID
    filename: str
    file_size: NonNegativeInt
    page_count: PositiveInt
    created_at: UTC
