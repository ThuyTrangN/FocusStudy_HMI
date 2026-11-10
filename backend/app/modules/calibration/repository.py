from sqlalchemy.orm import Session

class Repository:
    """calibration queries share the caller's transaction. The service owns commit/rollback."""

    def __init__(self, session: Session):
        self.session = session
