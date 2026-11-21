from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert
from ...core.errors import NotFoundError
from ..sessions.models import StudySessionModel
from .models import EvaluationRecord, SessionSurveyRecord


def begin_write(db):
    """Serialize SQLite state checks with the write they authorize."""
    connection = db.connection()
    if not connection.connection.driver_connection.in_transaction:
        connection.exec_driver_sql("BEGIN IMMEDIATE")


def owned(db, model, record_id, owner):
    row = db.get(model, str(record_id))
    if row is None or row.owner_id != owner:
        raise NotFoundError()
    return row


def list_owned(db, owner):
    return db.scalars(select(EvaluationRecord).where(EvaluationRecord.owner_id == owner)
                      .order_by(EvaluationRecord.created_at.desc(), EvaluationRecord.id)).all()


def sessions(db, evaluation):
    return db.execute(select(StudySessionModel, SessionSurveyRecord.session_id)
        .outerjoin(SessionSurveyRecord, SessionSurveyRecord.session_id == StudySessionModel.id)
        .where(StudySessionModel.evaluation_id == evaluation.id,
               StudySessionModel.owner_id == evaluation.owner_id)
        .order_by(StudySessionModel.created_at, StudySessionModel.id)).all()


def save_answers(db, model, key, payload):
    db.execute(insert(model).values(**key, payload=payload).on_conflict_do_update(
        index_elements=list(key), set_={"payload": payload}))


def reserve_event(db, model, keys, payload, **extra):
    result = db.execute(insert(model).values(**keys, **extra, payload=payload)
                        .on_conflict_do_nothing(index_elements=list(keys)))
    stored = db.scalar(select(model).filter_by(**keys))
    return stored, bool(result.rowcount)
