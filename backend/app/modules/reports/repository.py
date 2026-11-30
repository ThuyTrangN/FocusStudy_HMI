from sqlalchemy import select
from sqlalchemy.orm import Session
from ..sessions.models import StudySessionModel, SessionIntervalModel, SessionDocumentModel
from ..documents.models import DocumentRecord
from ...core.errors import NotFoundError

class Repository:
    """Read-only queries; never commit the caller's transaction."""
    def __init__(self, session: Session):
        self.session = session
        connection = session.connection()
        if not connection.connection.driver_connection.in_transaction:
            connection.exec_driver_sql("BEGIN")

    def owned(self, sid, user_id):
        row = self.session.scalar(select(StudySessionModel).where(
            StudySessionModel.id == str(sid), StudySessionModel.owner_id == str(user_id)))
        if row is None:
            raise NotFoundError("Không tìm thấy phiên học.")
        return row

    def intervals(self, sid):
        return list(self.session.scalars(select(SessionIntervalModel).where(
            SessionIntervalModel.session_id == str(sid)).order_by(
            SessionIntervalModel.started_at, SessionIntervalModel.id)))

    def documents(self, sid, owner):
        return self.session.execute(select(DocumentRecord.id, DocumentRecord.filename,
            SessionDocumentModel.linked_at).join(SessionDocumentModel,
                SessionDocumentModel.document_id == DocumentRecord.id).where(
            SessionDocumentModel.session_id == str(sid), DocumentRecord.owner_id == str(owner))
            .order_by(SessionDocumentModel.linked_at, DocumentRecord.id)).all()
