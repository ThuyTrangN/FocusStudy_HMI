from sqlalchemy import select
from sqlalchemy.orm import Session
from ..sessions.models import StudySessionModel, SessionIntervalModel
from ...core.errors import NotFoundError

class Repository:
    """Read-only queries; never commit the caller's transaction."""
    def __init__(self, session: Session):
        self.session = session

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
