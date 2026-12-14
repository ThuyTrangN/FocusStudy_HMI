from sqlalchemy.orm import Session
from ...core.errors import ConflictError
from .models import SupportReceipt

class Repository:
    """support queries share the caller's transaction. The service owns commit/rollback."""

    def __init__(self, session: Session):
        self.session = session

    def lock(self):
        """Serialize SQLite reads with their updates, including concurrent retries."""
        connection = self.session.connection()
        if not connection.connection.driver_connection.in_transaction:
            connection.exec_driver_sql("BEGIN IMMEDIATE")

    def reserve(self, sid, event_id, **payload) -> bool:
        key = (str(sid), str(event_id))
        old = self.session.get(SupportReceipt, key)
        if old is not None:
            if old.payload != payload:
                raise ConflictError("Mã yêu cầu đã được dùng với nội dung khác.",
                                    code="SUPPORT_EVENT_MISMATCH")
            return False
        self.session.add(SupportReceipt(session_id=key[0], event_id=key[1], payload=payload))
        return True
