from uuid import UUID
from typing import BinaryIO
from ...core.contracts import Page
from .schemas import Document
from ...core.errors import unavailable


def upload(file: BinaryIO) -> Document:
    raise unavailable("documents.upload")


def list_documents(cursor: str | None, limit: int, query: str | None) -> Page[Document]:
    raise unavailable("documents.list_documents")


def metadata(did: UUID) -> Document:
    raise unavailable("documents.metadata")


def read_file(did: UUID) -> bytes:
    raise unavailable("documents.read_file")


def delete_document(did: UUID) -> None:
    raise unavailable("documents.delete_document")
