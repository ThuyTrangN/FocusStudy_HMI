"""FocusStudy Sessions Repository.

Manages database persistence for study_sessions, session_documents,
session_intervals, commands (deduplication), and support_states
within the caller's transaction.
"""

from datetime import datetime
from sqlalchemy import delete, desc, func, select, text, update
from sqlalchemy.orm import Session

from .models import CommandModel, SessionDocumentModel, SessionIntervalModel, StudySessionModel
from ..support.models import SupportStateModel


def _escape_like(value: str) -> str:
    """Escape SQL LIKE wildcards (%, _, \\) for literal substring matching."""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class Repository:
    """Session repository sharing the caller's transaction."""

    def __init__(self, session: Session):
        self.session = session

    def begin_write(self) -> None:
        """Serialize SQLite write transactions before state-version/lifecycle checks."""
        connection = self.session.connection()
        if not connection.connection.driver_connection.in_transaction:
            connection.exec_driver_sql("BEGIN IMMEDIATE")

    # -- Study sessions -------------------------------------------------------

    def get_open_session_for_user(self, user_id: str) -> StudySessionModel | None:
        """Find an ongoing session for the user (status in ready/running/paused/break)."""
        stmt = (
            select(StudySessionModel)
            .where(
                StudySessionModel.owner_id == user_id,
                StudySessionModel.status.in_(["ready", "running", "paused", "break"]),
            )
        )
        return self.session.scalar(stmt)

    def get_session_by_id(self, session_id: str) -> StudySessionModel | None:
        """Find a study session by its ID."""
        stmt = select(StudySessionModel).where(StudySessionModel.id == session_id)
        return self.session.scalar(stmt)

    def list_sessions_filtered(
        self,
        user_id: str,
        *,
        statuses: list[str] | None = None,
        q: str | None = None,
        goal: str | None = None,
        date_field: str = "created_at",
        from_utc: datetime | None = None,
        to_utc: datetime | None = None,
        to_exclusive: bool = False,
        as_of: datetime | None = None,
    ) -> list[StudySessionModel]:
        """Fetch user's sessions matching search/status/date filters inside a read transaction."""
        connection = self.session.connection()
        if not connection.connection.driver_connection.in_transaction:
            connection.exec_driver_sql("BEGIN")

        query = select(StudySessionModel).where(StudySessionModel.owner_id == user_id)
        if as_of is not None:
            query = query.where(func.julianday(StudySessionModel.created_at) <= func.julianday(as_of.isoformat()))
        if statuses:
            query = query.where(StudySessionModel.status.in_(statuses))
        if q:
            pattern = q.strip()
            if pattern:
                from sqlalchemy import or_
                query = query.where(
                    or_(
                        StudySessionModel.goal.ilike(f"%{_escape_like(pattern)}%", escape="\\"),
                        StudySessionModel.id.ilike(f"%{_escape_like(pattern)}%", escape="\\"),
                    )
                )
        if goal:
            goal_pat = goal.strip()
            if goal_pat:
                query = query.where(
                    StudySessionModel.goal.ilike(f"%{_escape_like(goal_pat)}%", escape="\\")
                )

        col = getattr(StudySessionModel, date_field)
        if from_utc is not None:
            query = query.where(col.is_not(None), func.julianday(col) >= func.julianday(from_utc.isoformat()))
        if to_utc is not None:
            if to_exclusive:
                query = query.where(col.is_not(None), func.julianday(col) < func.julianday(to_utc.isoformat()))
            else:
                query = query.where(col.is_not(None), func.julianday(col) <= func.julianday(to_utc.isoformat()))

        query = query.order_by(desc(StudySessionModel.created_at), desc(StudySessionModel.id))
        return list(self.session.scalars(query).all())

    def get_intervals_for_sessions(self, session_ids: list[str]) -> dict[str, list[SessionIntervalModel]]:
        """Bulk-fetch intervals for a list of session IDs."""
        if not session_ids:
            return {}
        stmt = (
            select(SessionIntervalModel)
            .where(SessionIntervalModel.session_id.in_(session_ids))
            .order_by(SessionIntervalModel.started_at, SessionIntervalModel.id)
        )
        grouped: dict[str, list[SessionIntervalModel]] = {sid: [] for sid in session_ids}
        for row in self.session.scalars(stmt).all():
            grouped.setdefault(row.session_id, []).append(row)
        return grouped

    def get_support_states_for_sessions(self, session_ids: list[str]) -> dict[str, SupportStateModel]:
        """Bulk-fetch support states for a list of session IDs."""
        if not session_ids:
            return {}
        stmt = select(SupportStateModel).where(SupportStateModel.session_id.in_(session_ids))
        return {row.session_id: row for row in self.session.scalars(stmt).all()}

    def create_study_session(
        self,
        session_id: str,
        owner_id: str,
        goal: str,
        planned_duration_ms: int,
        activity_mode: str,
        condition: str,
        document_id: str | None = None,
        evaluation_id: str | None = None,
    ) -> StudySessionModel:
        """Create and persist a new study session."""
        session_obj = StudySessionModel(
            id=session_id,
            owner_id=owner_id,
            goal=goal,
            planned_duration_ms=planned_duration_ms,
            activity_mode=activity_mode,
            condition=condition,
            document_id=document_id,
            evaluation_id=evaluation_id,
            status="ready",
            state_version=0,
        )
        self.session.add(session_obj)
        self.session.flush()
        return session_obj

    # -- Session-document links -----------------------------------------------

    def _has_session_documents_table(self) -> bool:
        """Check whether session_documents table exists (for backward compatibility during migration tests)."""
        stmt = text("SELECT 1 FROM sqlite_master WHERE type='table' AND name='session_documents'")
        return bool(self.session.execute(stmt).scalar())

    def get_session_document_link(self, session_id: str, document_id: str) -> SessionDocumentModel | None:
        """Check whether a specific PDF is already linked to the session."""
        if not self._has_session_documents_table():
            return None
        stmt = select(SessionDocumentModel).where(
            SessionDocumentModel.session_id == session_id,
            SessionDocumentModel.document_id == document_id,
        )
        return self.session.scalar(stmt)

    def link_document(self, session_id: str, document_id: str, linked_at: datetime) -> SessionDocumentModel | None:
        """Create a session-document link row. Caller ensures no duplicate."""
        if not self._has_session_documents_table():
            return None
        link = SessionDocumentModel(session_id=session_id, document_id=document_id, linked_at=linked_at)
        self.session.add(link)
        self.session.flush()
        return link

    def unlink_document(self, session_id: str, document_id: str) -> bool:
        """Remove a session-document link. Returns True if a row was deleted."""
        if not self._has_session_documents_table():
            return False
        stmt = delete(SessionDocumentModel).where(
            SessionDocumentModel.session_id == session_id,
            SessionDocumentModel.document_id == document_id,
        )
        result = self.session.execute(stmt)
        self.session.flush()
        return result.rowcount > 0  # type: ignore[union-attr]

    def list_linked_documents(self, session_id: str) -> list[SessionDocumentModel]:
        """Return all document links for a session ordered by linked_at."""
        if not self._has_session_documents_table():
            return []
        stmt = (
            select(SessionDocumentModel)
            .where(SessionDocumentModel.session_id == session_id)
            .order_by(SessionDocumentModel.linked_at)
        )
        return list(self.session.scalars(stmt).all())

    def count_sessions_using_document(self, document_id: str) -> int:
        """Count how many sessions reference this document (via junction table)."""
        if not self._has_session_documents_table():
            return 0
        stmt = select(func.count()).where(SessionDocumentModel.document_id == document_id)
        return self.session.scalar(stmt) or 0

    def unlink_document_from_all_sessions(self, document_id: str) -> list[str]:
        """Remove all session links for a document. Returns affected session_ids."""
        if not self._has_session_documents_table():
            return []
        # Fetch affected session IDs before deleting
        affected_stmt = select(SessionDocumentModel.session_id).where(
            SessionDocumentModel.document_id == document_id,
        )
        affected_ids = list(self.session.scalars(affected_stmt).all())

        del_stmt = delete(SessionDocumentModel).where(
            SessionDocumentModel.document_id == document_id,
        )
        self.session.execute(del_stmt)
        self.session.flush()
        return affected_ids

    # -- Timer intervals ------------------------------------------------------

    def get_open_interval(self, session_id: str) -> SessionIntervalModel | None:
        """Retrieve the currently open timer interval (ended_at IS NULL)."""
        stmt = (
            select(SessionIntervalModel)
            .where(
                SessionIntervalModel.session_id == session_id,
                SessionIntervalModel.ended_at.is_(None),
            )
        )
        return self.session.scalar(stmt)

    def close_open_interval(self, session_id: str, ended_at: datetime) -> SessionIntervalModel | None:
        """Close the currently active timer interval if one exists."""
        interval = self.get_open_interval(session_id)
        if interval:
            interval.ended_at = ended_at
            self.session.flush()
        return interval

    def create_interval(self, session_id: str, kind: str, started_at: datetime) -> SessionIntervalModel:
        """Create a new timer interval segment."""
        interval = SessionIntervalModel(
            session_id=session_id,
            kind=kind,
            started_at=started_at,
            ended_at=None,
        )
        self.session.add(interval)
        self.session.flush()
        return interval

    def get_intervals(self, session_id: str) -> list[SessionIntervalModel]:
        """Fetch all intervals for a session ordered by started_at."""
        stmt = (
            select(SessionIntervalModel)
            .where(SessionIntervalModel.session_id == session_id)
            .order_by(SessionIntervalModel.started_at)
        )
        return list(self.session.scalars(stmt).all())

    # -- Command deduplication ------------------------------------------------

    def get_command(self, session_id: str, event_id: str) -> CommandModel | None:
        """Look up a previous command by (session_id, event_id) for idempotency deduplication."""
        stmt = (
            select(CommandModel)
            .where(
                CommandModel.session_id == session_id,
                CommandModel.event_id == event_id,
            )
        )
        return self.session.scalar(stmt)

    def record_command(
        self,
        session_id: str,
        event_id: str,
        action: str,
        payload_hash: str,
        result_json: str,
        client_at: datetime,
    ) -> CommandModel:
        """Save a processed command for deduplication caching."""
        cmd = CommandModel(
            session_id=session_id,
            event_id=event_id,
            action=action,
            payload_hash=payload_hash,
            result_json=result_json,
            client_at=client_at,
        )
        self.session.add(cmd)
        self.session.flush()
        return cmd

    # -- Support state --------------------------------------------------------

    def get_or_create_support_state(
        self,
        session_id: str,
        enabled: int = 1,
    ) -> SupportStateModel:
        """Get or initialize the support state record for a study session."""
        stmt = select(SupportStateModel).where(SupportStateModel.session_id == session_id)
        state = self.session.scalar(stmt)
        if not state:
            state = SupportStateModel(session_id=session_id, enabled=enabled)
            self.session.add(state)
            self.session.flush()
        return state

    def get_support_state(self, session_id: str) -> SupportStateModel | None:
        """Retrieve support state record by session ID."""
        stmt = select(SupportStateModel).where(SupportStateModel.session_id == session_id)
        return self.session.scalar(stmt)

    # -- Cleanup --------------------------------------------------------------

    def delete_session(self, session: StudySessionModel) -> None:
        """Cascade delete a study session (intervals, commands, support_state, links via FK cascade)."""
        self.session.delete(session)
        self.session.flush()

    def delete_all_study_data_for_user(self, user_id: str) -> None:
        """Delete all study sessions and associated data for a user in a single transaction."""
        sessions_stmt = select(StudySessionModel.id).where(StudySessionModel.owner_id == user_id)
        session_ids = list(self.session.scalars(sessions_stmt).all())

        if session_ids:
            del_stmt = delete(StudySessionModel).where(StudySessionModel.id.in_(session_ids))
            self.session.execute(del_stmt)
            self.session.flush()
