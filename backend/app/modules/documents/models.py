from sqlalchemy import String, Integer, ForeignKey, UniqueConstraint, CheckConstraint, Index
from sqlalchemy.orm import Mapped, mapped_column
from ...core.database import Base

class DocumentRecord(Base):
    __tablename__ = "documents"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    owner_id: Mapped[str] = mapped_column(String, ForeignKey("users.id", ondelete="RESTRICT"))
    filename: Mapped[str] = mapped_column(String)
    storage_key: Mapped[str] = mapped_column(String, unique=True)
    file_size: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    page_count: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[str] = mapped_column(String)
    __table_args__ = (UniqueConstraint("owner_id", "sha256", name="uq_documents_owner_sha256"), CheckConstraint("file_size > 0"), CheckConstraint("page_count > 0"), Index("ix_documents_owner_created", "owner_id", "created_at", "id"))
