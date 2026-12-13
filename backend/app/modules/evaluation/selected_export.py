"""Selected export: one row per evaluation, no joins that multiply surveys."""
import csv
import io
import json
from datetime import datetime, timezone
from types import SimpleNamespace
from sqlalchemy import select

from . import admin_service, repository, reviews
from ..sessions.models import SessionIntervalModel
from ..sessions.session_rules import compute_durations
from ..reports.export import safe
from ...core.errors import AppError

GROUPS = ("sessions", "surveys", "feedback")
MAX_INTERVALS = 100000
FEEDBACK = ("difficulty_steps", "actual_experience", "expected_experience",
            "prompt_exposure", "prompt_timeliness", "prompt_clarity", "comments", "improvement_priority")


def survey(s):
    payload = s.payload or {}
    return {"status": s.status, "questionnaire_version": s.questionnaire_version,
            "submitted_at": s.submitted_at,
            "answers": payload.get("answers"), "sus_answers": payload.get("sus_answers")}


def feedback(db, kind, target, s, current_reviews=None):
    result = {"kind": kind, "target_id": str(target), "status": s.status,
              "questionnaire_version": s.questionnaire_version,
              "participant_feedback": {k: s.payload[k] for k in FEEDBACK if s.payload and k in s.payload},
              "admin_review": None}
    if s.status == "available":
        current = current_reviews[kind, str(target)] if current_reviews is not None else reviews.current(db, kind, target)
        result["admin_review"] = current.model_dump(mode="json", exclude={"source_payload", "source_token", "target_id", "kind"})
    return result


def export_csv(db, filters, groups, *, captured_at=None):
    items, as_of, *_ = admin_service.scope(db, filters)
    selected = [g for g in GROUPS if g in groups]
    # Use same read snapshot opened by scope, current data bounded by its caps.
    ids = [str(s.id) for item in items for s in item.sessions]
    intervals = {}
    if "sessions" in selected and ids:
        rows = list(db.scalars(select(SessionIntervalModel).where(SessionIntervalModel.session_id.in_(ids)).limit(MAX_INTERVALS + 1)))
        if len(rows) > MAX_INTERVALS:
            raise AppError("ADMIN_SCOPE_TOO_LARGE", "Phạm vi vượt 100.000 khoảng thời gian; hãy thu hẹp bộ lọc.", 422)
        for row in rows:
            intervals.setdefault(row.session_id, []).append(row)
    captured = captured_at or datetime.now(timezone.utc)
    header = ["evaluation_id", "participant_code", "created_at_utc", "order",
              "protocol_version", "status", "created_cutoff_utc", "exported_at_utc"]
    if "sessions" in selected: header += ["sessions_json"]
    if "surveys" in selected: header += ["current_session_surveys_json", "current_final_survey_json"]
    if "feedback" in selected: header += ["participant_feedback_json", "admin_feedback_reviews_json"]
    current_reviews = None
    if "feedback" in selected:
        from .review_batch import current_many
        entries = [("session", str(s.id), s.survey.payload) for item in items for s in item.sessions if s.survey.status == "available"]
        entries += [("final", str(item.id), item.final_survey.payload) for item in items if item.final_survey.status == "available"]
        current_reviews = current_many(db, entries)
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(header)
    for item in items:
        row = [item.id, item.participant_code, item.created_at, item.order,
               item.protocol_version, item.status, as_of.isoformat(), captured.isoformat()]
        if "sessions" in selected:
            sessions = []
            for s in item.sessions:
                records = intervals.get(str(s.id), [])
                cutoff = datetime.fromisoformat(s.ended_at) if s.ended_at else captured
                # Missing intervals in started/terminal legacy data are unknown, not planned time.
                bounded = []
                for interval in records:
                    start = interval.started_at
                    end = interval.ended_at or cutoff
                    if start.tzinfo is None: start = start.replace(tzinfo=timezone.utc)
                    if end.tzinfo is None: end = end.replace(tzinfo=timezone.utc)
                    end = min(end, cutoff)
                    if end >= start:
                        bounded.append(SimpleNamespace(kind=interval.kind, started_at=start, ended_at=end))
                durations = compute_durations(bounded, cutoff) if records else ((0,0,0) if s.status == "ready" else (None,None,None))
                sessions.append({"session_id": str(s.id), "condition": s.condition, "status": s.status,
                                 "started_at": s.started_at, "ended_at": s.ended_at,
                                 "planned_duration_ms": s.planned_duration_ms,
                                 "active_ms": durations[0], "paused_ms": durations[1], "break_ms": durations[2],
                                 "duration_source": "intervals" if records else "not_started" if s.status == "ready" else "missing"})
            row.append(json.dumps(sessions, ensure_ascii=False))
        if "surveys" in selected:
            row += [json.dumps([{"session_id": str(s.id), "condition": s.condition, **survey(s.survey)}
                                for s in item.sessions], ensure_ascii=False),
                    json.dumps(survey(item.final_survey), ensure_ascii=False)]
        if "feedback" in selected:
            entries = [feedback(db, "session", s.id, s.survey, current_reviews) for s in item.sessions]
            entries.append(feedback(db, "final", item.id, item.final_survey, current_reviews))
            participant = [{k: v for k, v in e.items() if k != "admin_review"} for e in entries]
            handling = [{"kind": e["kind"], "target_id": e["target_id"], "admin_review": e["admin_review"]} for e in entries]
            row += [json.dumps(participant, ensure_ascii=False), json.dumps(handling, ensure_ascii=False)]
        writer.writerow([safe(v) for v in row])
    return output.getvalue().encode("utf-8-sig")
