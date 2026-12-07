from functools import lru_cache
from pathlib import Path
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from ...core.config import Settings
from ...core.database import open_engine
from ...core.errors import ConflictError
from ..sessions.models import StudySessionModel
from .models import CalibrationRunRow
from .schemas import BranchName, CalibrationResult, Current


class Repository:
    """calibration queries share the caller's transaction. The service owns commit/rollback."""

    def __init__(self, session: Session):
        self.session = session

    def lock_for_write(self) -> None:
        connection = self.session.connection()
        if not connection.connection.driver_connection.in_transaction:
            connection.exec_driver_sql("BEGIN IMMEDIATE")

    def check_running(self, sid: UUID, state_version: int) -> None:
        row = self.session.get(StudySessionModel, str(sid), populate_existing=True)
        if row is None or row.status != "running" or row.state_version != state_version:
            raise ConflictError("Phiên học đã thay đổi trong lúc hiệu chỉnh.",
                                code="CALIBRATION_CONTEXT_CHANGED")

    def find(self, sid: UUID, cid: UUID) -> CalibrationResult | None:
        row = self.session.get(CalibrationRunRow, str(cid))
        return self._result(row) if row is not None and row.session_id == str(sid) else None

    def latest(self, sid: UUID, branch: BranchName) -> CalibrationResult | None:
        row = self.session.scalar(select(CalibrationRunRow).where(
            CalibrationRunRow.session_id == str(sid), CalibrationRunRow.branch == branch,
            CalibrationRunRow.status == "valid",
        ).order_by(CalibrationRunRow.version.desc()).limit(1))
        return self._result(row) if row is not None else None

    def current(self, sid: UUID) -> Current:
        return Current(head=self.latest(sid, "head"), gaze=self.latest(sid, "gaze"))

    def add(self, sid, result, started_at, ended_at) -> None:
        row = CalibrationRunRow(**result.model_dump(mode="json"), session_id=str(sid),
                                started_at=started_at, ended_at=ended_at)
        self.session.add(row)

    @staticmethod
    def _result(row: CalibrationRunRow) -> CalibrationResult:
        return CalibrationResult(id=UUID(row.id), branch=row.branch, status=row.status,
                                 baseline=row.baseline, quality=row.quality,
                                 reasons=row.reasons, version=row.version)


@lru_cache(maxsize=1)
def _runtime_engine(path: Path):
    return open_engine(path)


def read_for_stream(sid: UUID) -> Current:
    """The realtime caller has no request DB session. Use the configured shared DB."""
    path = Settings.load().db.resolve()
    if not path.is_file():
        return Current(head=None, gaze=None)
    with Session(_runtime_engine(path)) as db:
        try:
            return Repository(db).current(sid)
        except OperationalError as exc:
            if "no such table: calibration_runs" not in str(exc.orig):
                raise
            return Current(head=None, gaze=None)
