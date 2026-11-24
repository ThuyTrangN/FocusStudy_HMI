import os
from pydantic import TypeAdapter
from datetime import datetime, timezone
from . import repository as repo
from .models import (EvaluationRecord, SessionSurveyRecord, FinalSurveyRecord, BatchRecord,
                     InteractionRecord, AnnotationRecord)
from .schemas import Evaluation, EvaluationInput, Survey, FinalSurvey, Accepted, LinkedSession
from ..sessions.models import StudySessionModel
from ...core.errors import ConflictError, ForbiddenError, NotFoundError


def progress(order_code, links):
    """Shared owner/admin A/B rule; links retain created_at/id order."""
    next_condition = None
    pair_complete = True
    order = ("A", "B") if order_code == "A_FIRST" else ("B", "A")
    for condition in order:
        current = next((s for s in links if s.condition == condition and s.status != "cancelled"), None)
        if current is None or current.status != "completed" or not current.surveyed:
            pair_complete = False
            later_attempt_exists = condition == order[0] and any(s.condition == order[1] for s in links)
            if current is None and not later_attempt_exists:
                next_condition = condition
            break
    return next_condition, pair_complete


def describe(db, row):
    metadata = EvaluationInput.model_validate_json(row.payload)
    links = [LinkedSession(id=s.id, condition=s.condition, status=s.status,
                           state_version=s.state_version, surveyed=survey is not None)
             for s, survey in repo.sessions(db, row)]
    next_condition, pair_complete = progress(metadata.order, links)
    return Evaluation(**metadata.model_dump(exclude={"consent_version"}), consent_version=row.consent_version,
                      consented_at=row.consented_at, id=row.id, sessions=links,
                      session_ids=[s.id for s in links], next_condition=next_condition,
                      pair_complete=pair_complete, final_submitted=db.get(FinalSurveyRecord, row.id) is not None)


def evaluation(db, owner, eid):
    return describe(db, repo.owned(db, EvaluationRecord, eid, owner))


def validate_link(db, owner, eid, condition):
    repo.begin_write(db)
    if evaluation(db, owner, eid).next_condition != condition:
        raise ConflictError("Thứ tự phiên chưa phù hợp hoặc còn thiếu khảo sát.")


def create(db, owner, body, request_id=None):
    repo.begin_write(db)
    payload = body.model_dump_json()
    if request_id is not None:
        from sqlalchemy import select
        row = db.scalar(select(EvaluationRecord).where(
            EvaluationRecord.owner_id == owner,
            EvaluationRecord.request_id == str(request_id)))
        if row is not None:
            if EvaluationInput.model_validate_json(row.payload) != body:
                raise ConflictError("Mã yêu cầu đã được dùng cho buổi đánh giá khác.")
            return describe(db, row)
    row = EvaluationRecord(owner_id=owner, request_id=str(request_id) if request_id else None,
                           payload=payload, consent_version=body.consent_version,
                           consented_at=datetime.now(timezone.utc).isoformat() if body.consent_version else None)
    db.add(row)
    db.flush()
    result = describe(db, row)
    db.commit()
    return result


def linked(db, owner, sid):
    session = repo.owned(db, StudySessionModel, sid, owner)
    if not session.evaluation_id:
        raise ConflictError("Phiên này chưa thuộc buổi đánh giá.")
    repo.owned(db, EvaluationRecord, session.evaluation_id, owner)
    return session


def survey(db, owner, sid, body=None, expected=None):
    if body is not None:
        repo.begin_write(db)
    session = linked(db, owner, sid)
    if body is None:
        return read_answers(db, SessionSurveyRecord, session.id, Survey)
    if session.status != "completed":
        raise ConflictError("Hãy hoàn tất phiên trước khi gửi khảo sát.")
    repo.save_versioned_answers(db, SessionSurveyRecord, {"session_id": session.id}, body, owner, expected)
    db.commit()
    return body


def read_answers(db, model, key, schema):
    row = db.get(model, key)
    if row is None:
        raise NotFoundError("Chưa có câu trả lời.")
    return TypeAdapter(schema).validate_json(row.payload)


def final_survey(db, owner, eid, body=None, expected=None):
    if body is not None:
        repo.begin_write(db)
    progress = evaluation(db, owner, eid)
    if body is None:
        return read_answers(db, FinalSurveyRecord, str(eid), FinalSurvey)
    if not progress.pair_complete:
        raise ConflictError("Cần hoàn thành hai phiên và hai khảo sát sau phiên.")
    repo.save_versioned_answers(db, FinalSurveyRecord, {"evaluation_id": str(eid)}, body, owner, expected)
    db.commit()
    return body


def utc(value):
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def interactions(db, owner, sid, body):
    repo.begin_write(db)
    session = linked(db, owner, sid)
    payload = body.model_dump_json()
    row, fresh = repo.reserve_event(db, BatchRecord, {"session_id":session.id, "batch_id":str(body.batch_id)}, payload)
    if row.payload != payload:
        raise ConflictError("Mã lô đã được dùng cho dữ liệu khác.")
    if fresh:
        end = utc(session.ended_at) if session.ended_at else datetime.now(timezone.utc)
        if not session.started_at or any(not utc(session.started_at) <= item.at <= end for item in body.items):
            raise ConflictError("Thời điểm tương tác nằm ngoài phiên.")
        db.add_all([InteractionRecord(batch_id=row.id, type=i.type, count=i.count, at=i.at.isoformat())
                    for i in body.items])
    db.commit()
    return Accepted(accepted=True)


def annotate(db, owner, sid, body):
    repo.begin_write(db)
    session = linked(db, owner, sid)
    allowed = os.environ.get("FOCUSSTUDY_TECHNICAL_ANNOTATORS", "").split(",")
    test_sessions = os.environ.get("FOCUSSTUDY_TECHNICAL_SESSIONS", "").split(",")
    if owner not in [value.strip() for value in allowed] or str(sid) not in [value.strip() for value in test_sessions]:
        raise ForbiddenError()
    end = utc(session.ended_at) if session.ended_at else datetime.now(timezone.utc)
    if not session.started_at or body.end_ms > (end - utc(session.started_at)).total_seconds() * 1000:
        raise ConflictError("Khoảng gán nhãn nằm ngoài phiên.")
    payload = body.model_dump_json()
    row, _ = repo.reserve_event(db, AnnotationRecord, {"session_id":session.id, "event_id":str(body.event_id)},
                                payload, author_id=owner)
    if row.payload != payload:
        raise ConflictError("Mã yêu cầu đã được dùng cho nhãn khác.")
    db.commit()
    return body


def history(db, kind, target_id, cursor=0, limit=20):
    """Admin-only router calls this directly; never impersonates participant owner."""
    target = StudySessionModel if kind == "session" else EvaluationRecord
    if db.get(target, str(target_id)) is None:
        raise NotFoundError()
    rows = repo.history(db, kind, str(target_id), cursor, limit+1)
    import json
    items = [dict(revision=r.revision, questionnaire_version=r.questionnaire_version,
                  payload=json.loads(r.payload), editor_id=r.editor_id, edited_at=r.edited_at,
                  captured_at=r.captured_at, original_submitted_at=r.original_submitted_at,
                  provenance=r.provenance) for r in rows[:limit]]
    return {"kind": kind, "target_id": str(target_id), "items": items,
            "next_cursor": str(items[-1]["revision"]) if len(rows)>limit else None}
