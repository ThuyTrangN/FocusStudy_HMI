from datetime import datetime, timezone
from uuid import uuid4
from sqlalchemy import Computed, CheckConstraint, String, Text, ForeignKey, UniqueConstraint, Integer
from sqlalchemy.orm import Mapped, mapped_column
from ...core.database import Base

def key(): return str(uuid4())
def stamp(): return datetime.now(timezone.utc).isoformat()
class EvaluationRecord(Base):
    __tablename__ = "evaluations"
    __table_args__ = (UniqueConstraint("owner_id", "request_id", name="uq_evaluations_owner_request"),)
    request_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    participant_code: Mapped[str] = mapped_column(Text, Computed("json_extract(payload, '$.participant_code')"))
    order_code: Mapped[str] = mapped_column(Text, Computed("json_extract(payload, '$.order')"))
    document_codes_json: Mapped[str] = mapped_column(Text, Computed("json_extract(payload, '$.document_codes')"))
    protocol_version: Mapped[str] = mapped_column(Text, Computed("json_extract(payload, '$.protocol_version')"))
    phase: Mapped[str] = mapped_column(Text, Computed("json_extract(payload, '$.phase')"))
    id: Mapped[str] = mapped_column(String, primary_key=True, default=key)
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    payload: Mapped[str] = mapped_column(Text)
    created_at: Mapped[str] = mapped_column(String, default=stamp)
class SessionSurveyRecord(Base):
    __tablename__ = "session_surveys"
    questionnaire_version: Mapped[str] = mapped_column(Text, Computed("json_extract(payload, '$.questionnaire_version')"))
    answers_json: Mapped[str] = mapped_column(Text, Computed("json_extract(payload, '$.answers')"))
    session_id: Mapped[str] = mapped_column(ForeignKey("study_sessions.id", ondelete="CASCADE"), primary_key=True)
    payload: Mapped[str] = mapped_column(Text)
    submitted_at: Mapped[str] = mapped_column(String, default=stamp)
class FinalSurveyRecord(Base):
    __tablename__ = "evaluation_surveys"
    questionnaire_version: Mapped[str] = mapped_column(Text, Computed("json_extract(payload, '$.questionnaire_version')"))
    sus_answers_json: Mapped[str] = mapped_column(Text, Computed("json_extract(payload, '$.sus_answers')"))
    comments: Mapped[str | None] = mapped_column(Text, Computed("json_extract(payload, '$.comments')"))
    evaluation_id: Mapped[str] = mapped_column(ForeignKey("evaluations.id", ondelete="CASCADE"), primary_key=True)
    payload: Mapped[str] = mapped_column(Text)
    submitted_at: Mapped[str] = mapped_column(String, default=stamp)
class BatchRecord(Base):
    __tablename__ = "interaction_batches"
    received_at: Mapped[str] = mapped_column(String, default=stamp)
    id: Mapped[str] = mapped_column(String, primary_key=True, default=key)
    session_id: Mapped[str] = mapped_column(ForeignKey("study_sessions.id", ondelete="CASCADE"), index=True)
    batch_id: Mapped[str] = mapped_column(String)
    payload: Mapped[str] = mapped_column(Text)
    __table_args__ = (UniqueConstraint("session_id", "batch_id"),)
class InteractionRecord(Base):
    __tablename__ = "interaction_items"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=key)
    batch_id: Mapped[str] = mapped_column(ForeignKey("interaction_batches.id", ondelete="CASCADE"), index=True)
    type: Mapped[str] = mapped_column(String)
    at: Mapped[str] = mapped_column(String)
    __table_args__ = (CheckConstraint("count BETWEEN 0 AND 10000 AND type IN ('click','scroll','key')"),)
    count: Mapped[int] = mapped_column(Integer)
class AnnotationRecord(Base):
    __tablename__ = "annotations"
    created_at: Mapped[str] = mapped_column(String, default=stamp)
    label: Mapped[str] = mapped_column(Text, Computed("json_extract(payload, '$.label')"))
    start_ms: Mapped[int] = mapped_column(Integer, Computed("json_extract(payload, '$.start_ms')"))
    end_ms: Mapped[int] = mapped_column(Integer, Computed("json_extract(payload, '$.end_ms')"))
    scope: Mapped[str] = mapped_column(Text, Computed("json_extract(payload, '$.scope')"))
    protocol_version: Mapped[str] = mapped_column(Text, Computed("json_extract(payload, '$.protocol_version')"))
    id: Mapped[str] = mapped_column(String, primary_key=True, default=key)
    session_id: Mapped[str] = mapped_column(ForeignKey("study_sessions.id", ondelete="CASCADE"), index=True)
    author_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    event_id: Mapped[str] = mapped_column(String)
    payload: Mapped[str] = mapped_column(Text)
    __table_args__ = (UniqueConstraint("session_id", "event_id"), CheckConstraint("start_ms >= 0 AND end_ms >= start_ms"))
