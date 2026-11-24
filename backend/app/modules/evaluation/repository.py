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



def survey_etag(body):
    import hashlib, json
    canonical = json.dumps(body.model_dump(mode="json"), sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return '"' + hashlib.sha256(canonical.encode()).hexdigest() + '"'


def history(db, kind, target_id, cursor, limit):
    from .models import SessionSurveyRevision, FinalSurveyRevision
    model = SessionSurveyRevision if kind == "session" else FinalSurveyRevision
    key = model.session_id if kind == "session" else model.evaluation_id
    return db.scalars(select(model).where(key == target_id, model.revision > cursor)
                      .order_by(model.revision).limit(limit)).all()


def save_versioned_answers(db, model, keys, body, editor, expected=None):
    """Caller holds BEGIN IMMEDIATE; current + revisions commit together.

    Legacy clients may omit If-Match: serialized last-write-wins, with history.
    New clients supply the ETag read with the form. Identical PUT is a no-op,
    even after a lost success response; no client-generated revision numbers.
    """
    from pydantic import TypeAdapter
    from sqlalchemy import func
    from .schemas import Survey, FinalSurvey
    from .models import SessionSurveyRevision, FinalSurveyRevision, stamp
    from ...core.errors import ConflictError
    revision_model = SessionSurveyRevision if model is SessionSurveyRecord else FinalSurveyRevision
    schema = Survey if model is SessionSurveyRecord else FinalSurvey
    row = db.get(model, next(iter(keys.values())))
    previous = TypeAdapter(schema).validate_json(row.payload) if row else None
    if previous is not None and survey_etag(previous) == survey_etag(body):
        return
    actual = survey_etag(previous) if previous else '"none"'
    if expected is not None and expected != actual:
        raise ConflictError("Khảo sát đã thay đổi. Mở lại bản đã lưu trước khi sửa tiếp.")
    revision = db.scalar(select(func.max(revision_model.revision)).filter_by(**keys)) or 0
    now = stamp()
    if row is not None and revision == 0:
        revision = 1
        db.add(revision_model(**keys, revision=revision, payload=row.payload,
            questionnaire_version=previous.questionnaire_version, editor_id=None, edited_at=None,
            captured_at=now, original_submitted_at=row.submitted_at, provenance="legacy_snapshot"))
        db.flush()
    save_answers(db, model, keys, body.model_dump_json())
    db.add(revision_model(**keys, revision=revision+1, payload=body.model_dump_json(),
        questionnaire_version=body.questionnaire_version, editor_id=editor, edited_at=now,
        captured_at=now, original_submitted_at=None, provenance="observed"))
    db.flush()


ADMIN_MAX_EVALUATIONS = 1000
ADMIN_MAX_SESSIONS = 5000


def admin_bundle(db, filters, as_of, eid=None):
    """Three bulk SELECTs in one read snapshot; no owner impersonation or N+1."""
    from sqlalchemy import func
    from .models import FinalSurveyRecord
    from ...core.errors import AppError
    connection = db.connection()
    if not connection.connection.driver_connection.in_transaction:
        connection.exec_driver_sql("BEGIN")
    query = select(EvaluationRecord)
    if eid is not None:
        query = query.where(EvaluationRecord.id == str(eid))
    else:
        query = query.where(func.julianday(EvaluationRecord.created_at) <= func.julianday(as_of.isoformat()))
        for key in ("participant_code", "order", "protocol_version"):
            value = getattr(filters, key)
            column = EvaluationRecord.order_code if key == "order" else getattr(EvaluationRecord, key)
            if value is not None: query = query.where(column == value)
        for value, lower in ((filters.created_from, True), (filters.created_to, False)):
            if value is not None:
                expr = func.julianday(EvaluationRecord.created_at)
                query = query.where(expr >= func.julianday(value.isoformat()) if lower else expr <= func.julianday(value.isoformat()))
        if filters.questionnaire_version:
            if filters.questionnaire_scope == "final":
                exists = select(FinalSurveyRecord.evaluation_id).where(
                    FinalSurveyRecord.evaluation_id == EvaluationRecord.id,
                    FinalSurveyRecord.questionnaire_version == filters.questionnaire_version).exists()
            else:
                exists = select(StudySessionModel.id).join(SessionSurveyRecord, SessionSurveyRecord.session_id == StudySessionModel.id).where(
                    StudySessionModel.evaluation_id == EvaluationRecord.id,
                    StudySessionModel.owner_id == EvaluationRecord.owner_id,
                    SessionSurveyRecord.questionnaire_version == filters.questionnaire_version).exists()
            query = query.where(exists)
    rows = db.scalars(query.order_by(EvaluationRecord.created_at, EvaluationRecord.id).limit(ADMIN_MAX_EVALUATIONS+1)).all()
    if len(rows) > ADMIN_MAX_EVALUATIONS:
        raise AppError("ADMIN_SCOPE_TOO_LARGE", "Phạm vi vượt 1.000 buổi; hãy thu hẹp bộ lọc.", 422)
    if not rows: return [], [], []
    ids = [r.id for r in rows]
    sessions = db.execute(select(StudySessionModel, SessionSurveyRecord).outerjoin(
        SessionSurveyRecord, SessionSurveyRecord.session_id == StudySessionModel.id).where(
        StudySessionModel.evaluation_id.in_(ids)).order_by(StudySessionModel.created_at, StudySessionModel.id)
        .limit(ADMIN_MAX_SESSIONS+1)).all()
    if len(sessions) > ADMIN_MAX_SESSIONS:
        raise AppError("ADMIN_SCOPE_TOO_LARGE", "Phạm vi vượt 5.000 phiên; hãy thu hẹp bộ lọc.", 422)
    finals = db.scalars(select(FinalSurveyRecord).where(FinalSurveyRecord.evaluation_id.in_(ids))).all()
    return rows, sessions, finals
