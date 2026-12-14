"""Read-only admin views. Call only after require_admin; never impersonate owner."""
import base64
import csv
import hashlib
import io
import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from uuid import UUID
from pydantic import TypeAdapter, ValidationError
from . import repository as repo
from .questionnaires import CATALOG
from .schemas import AdminEvaluation, AdminFilters, Survey, FinalSurvey, LinkedSession
from .service import progress
from .calculations import sus_score
from ..reports.export import safe
from ...core.errors import AppError, ConflictError, NotFoundError


def survey_view(row, final=False):
    if row is None: return dict(status="not_submitted", questionnaire_version=None, payload=None, submitted_at=None)
    try:
        payload = json.loads(row.payload)
        version = payload.get("questionnaire_version") if isinstance(payload, dict) else None
    except (ValueError, TypeError):
        payload, version = None, None
    if version is not None and not isinstance(version, str): version = None
    versions = ("sus-vi-pilot-v1", "sus-vi-pilot-v2") if final else ("session-pilot-v1", "session-pilot-v2")
    status = "unsupported_version" if version not in versions else "available"
    if not isinstance(payload, dict): status = "invalid_payload"; payload = None
    if status == "available":
        try: TypeAdapter(FinalSurvey if final else Survey).validate_python(payload)
        except ValidationError: status = "invalid_payload"
    return dict(status=status, questionnaire_version=version, payload=payload, submitted_at=row.submitted_at)


def stamp(value):
    parsed = value if isinstance(value, datetime) else datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    # SQLite DateTime columns lose tzinfo, but the session service stores UTC.
    if parsed.tzinfo is None: parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).isoformat()


def describe_bundle(rows, sessions, finals):
    grouped = defaultdict(list)
    for s, survey in sessions: grouped[s.evaluation_id].append((s, survey))
    final_by_id = {r.evaluation_id:r for r in finals}
    result = []
    for row in rows:
        metadata = json.loads(row.payload)
        own = [(s,q) for s,q in grouped[row.id] if s.owner_id == row.owner_id]
        links = [LinkedSession(id=s.id, condition=s.condition, status=s.status,
                               state_version=s.state_version, surveyed=q is not None) for s,q in own]
        next_condition, pair_complete = progress(metadata["order"], links)
        final = survey_view(final_by_id.get(row.id), True)
        submitted = final["status"] != "not_submitted"
        status = ("complete" if submitted else "awaiting_final") if pair_complete else (
            "not_started" if not own else "in_progress" if any(s.status in ("ready","running","paused","break") for s,_ in own) else "incomplete")
        sus = dict(status="not_submitted", score=None)
        if submitted:
            sus = sus_score(final["questionnaire_version"], (final["payload"] or {}).get("sus_answers"))
            if final["status"] == "invalid_payload": sus = dict(status="invalid_answers", score=None)
        consent = metadata.get("consent")
        result.append(AdminEvaluation(id=row.id, participant_code=metadata["participant_code"],
            order=metadata["order"], protocol_version=metadata.get("protocol_version", "unknown"),
            created_at=stamp(row.created_at), consent=consent, consent_version=row.consent_version,
            consented_at=stamp(row.consented_at) if row.consented_at else None, consent_status="versioned" if consent and row.consent_version and row.consented_at else "legacy" if consent else "not_recorded",
            status=status, pair_complete=pair_complete, final_submitted=submitted, next_condition=next_condition,
            sessions=[dict(id=s.id,condition=s.condition,status=s.status,state_version=s.state_version,
                created_at=stamp(s.created_at),started_at=stamp(s.started_at) if s.started_at else None,
                ended_at=stamp(s.ended_at) if s.ended_at else None,planned_duration_ms=s.planned_duration_ms,
                survey=survey_view(q)) for s,q in own], final_survey=final, sus=sus))
    return sorted(result, key=lambda r: (r.created_at, str(r.id)))


def signature(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


def scope(db, filters, cursor=None):
    now = datetime.now(timezone.utc)
    as_of = filters.as_of or now
    fingerprint = signature(filters.model_dump(mode="json", exclude={"as_of"}))
    token = None
    if cursor:
        try:
            token = json.loads(base64.urlsafe_b64decode(cursor.encode()).decode())
            if set(token) != {"filter","as_of","after","digest"} or token["filter"] != fingerprint: raise ValueError()
            as_of = datetime.fromisoformat(token["as_of"])
            if as_of.tzinfo is None or (filters.as_of and filters.as_of != as_of): raise ValueError()
            if not isinstance(token["after"], list) or len(token["after"]) != 2: raise ValueError()
            if not all(isinstance(value, str) for value in token["after"]): raise ValueError()
            UUID(token["after"][1])
            datetime.fromisoformat(token["after"][0])
            if not isinstance(token["digest"],str) or len(token["digest"]) != 64: raise ValueError()
        except (ValueError, TypeError, KeyError, UnicodeError):
            raise AppError("INVALID_CURSOR", "Cursor không hợp lệ hoặc không khớp bộ lọc; tải lại từ đầu.", 422) from None
    if as_of > now: raise AppError("INVALID_FILTER", "as_of không được nằm trong tương lai.", 422)
    items = describe_bundle(*repo.admin_bundle(db, filters, as_of))
    if filters.status: items = [r for r in items if r.status == filters.status]
    digest = signature([r.model_dump(mode="json") for r in items])
    if token and token["digest"] != digest:
        raise ConflictError("Dữ liệu trong phạm vi đã thay đổi. Tải lại danh sách từ đầu.")
    if token and not any([r.created_at,str(r.id)] == token["after"] for r in items):
        raise AppError("INVALID_CURSOR", "Mốc phân trang không hợp lệ.", 422)
    return items, as_of, fingerprint, digest, token


def listing(db, filters, cursor=None, limit=20):
    items, as_of, fingerprint, digest, token = scope(db, filters, cursor)
    total = len(items)
    if token: items = [r for r in items if (r.created_at,str(r.id)) > tuple(token["after"])]
    page = items[:limit]
    next_cursor = None
    if len(items) > limit:
        token = dict(filter=fingerprint, as_of=as_of.isoformat(), after=[page[-1].created_at,str(page[-1].id)], digest=digest)
        next_cursor = base64.urlsafe_b64encode(json.dumps(token).encode()).decode()
    return dict(items=page,next_cursor=next_cursor,as_of=as_of,total_evaluations=total)


def detail(db, eid):
    bundle = repo.admin_bundle(db, AdminFilters(), datetime.now(timezone.utc), eid)
    if not bundle[0]: raise NotFoundError()
    return describe_bundle(*bundle)[0]


def summary(db, filters):
    items,as_of,*_ = scope(db, filters)
    session_versions, final_versions = Counter(), Counter()
    groups = defaultdict(list)
    for item in items:
        for session in item.sessions:
            if session.survey.status != "not_submitted": session_versions[session.survey.questionnaire_version or "unknown"] += 1
        if item.final_submitted:
            version = item.final_survey.questionnaire_version or "unknown"
            final_versions[version] += 1
            groups[version].append(item.sus.score if item.sus.status == "available" else None)
    sus_groups = []
    for version, scores in sorted(groups.items()):
        valid = [s for s in scores if s is not None]
        sus_groups.append(dict(version=version,submitted=len(scores),sample_size=len(valid),
            not_calculable=len(scores)-len(valid),mean_score=sum(valid)/len(valid) if valid else None))
    complete = sum(r.pair_complete for r in items)
    submitted = sum(r.final_submitted for r in items)
    return dict(as_of=as_of,total_evaluations=len(items),pair_complete=complete,pair_incomplete=len(items)-complete,
        final_submitted=submitted,final_not_submitted=len(items)-submitted,status_counts=dict(Counter(r.status for r in items)),
        session_surveys_by_version=dict(session_versions),final_surveys_by_version=dict(final_versions),sus_by_version=sus_groups)


_STATUS_LABELS = {
    "not_started": "Chưa bắt đầu",
    "in_progress": "Đang thực hiện",
    "incomplete": "Thiếu phiên hoặc khảo sát",
    "awaiting_final": "Chờ khảo sát cuối buổi",
    "complete": "Đủ cặp và đã nộp cuối buổi",
}
_SESSION_STATUS_LABELS = {
    "ready": "Chờ bắt đầu",
    "running": "Đang học",
    "paused": "Tạm dừng",
    "break": "Nghỉ",
    "completed": "Hoàn tất",
    "cancelled": "Đã hủy",
}
_ORDER_LABELS = {"A_FIRST": "A rồi B", "B_FIRST": "B rồi A"}
_DIFFICULTY_LABELS = dict(CATALOG["difficulty_steps"])
_PRIORITY_LABELS = dict(CATALOG["improvement_priority"])
_EXPOSURE_LABELS = dict(CATALOG["prompt_exposure"])


def _map_labels(value, mapping):
    if isinstance(value, list):
        return "; ".join(mapping.get(str(v), str(v)) for v in value)
    if value is None:
        return None
    return mapping.get(str(value), str(value))


def _session_csv_headers(cond_label):
    p = f"[Điều kiện {cond_label}] "
    session_qs = [label for _, label in CATALOG["session_questions"]]
    fb = CATALOG["feedback_labels"]
    return [
        p + "Trạng thái phiên",
        p + "Bắt đầu (UTC)",
        p + "Kết thúc (UTC)",
        p + "Kế hoạch (phút)",
        p + "Phiên bản khảo sát",
        p + "Thời gian nộp khảo sát (UTC)",
        *(p + q for q in session_qs),
        p + "Bước gặp khó khăn (tối đa 3)",
        p + fb["actual_experience"],
        p + fb["expected_experience"],
        p + fb["prompt_exposure"],
        p + fb["prompt_timeliness"],
        p + fb["prompt_clarity"],
    ]


def _session_csv_cells(session):
    if session is None:
        return [None] * (12 + len(CATALOG["session_questions"]))
    payload = session.survey.payload if isinstance(session.survey.payload, dict) else {}
    answers = payload.get("answers") if isinstance(payload.get("answers"), dict) else {}
    duration_min = (
        round(session.planned_duration_ms / 60000, 2)
        if isinstance(session.planned_duration_ms, (int, float))
        else None
    )
    return [
        _SESSION_STATUS_LABELS.get(session.status, session.status),
        session.started_at,
        session.ended_at,
        duration_min,
        session.survey.questionnaire_version,
        session.survey.submitted_at,
        *(answers.get(key) for key, _ in CATALOG["session_questions"]),
        _map_labels(payload.get("difficulty_steps"), _DIFFICULTY_LABELS),
        payload.get("actual_experience"),
        payload.get("expected_experience"),
        _map_labels(payload.get("prompt_exposure"), _EXPOSURE_LABELS),
        payload.get("prompt_timeliness"),
        payload.get("prompt_clarity"),
    ]


def export_csv(db, filters):
    # scope() materializes bounded current rows under one SQLite read transaction.
    items, as_of, *_ = scope(db, filters)
    out = io.StringIO(newline="")
    writer = csv.writer(out)
    sus_headers = [f"[Cuối buổi] SUS {i + 1}: {q}" for i, q in enumerate(CATALOG["sus_questions"])]
    headers = [
        "Mã buổi thử",
        "Mã người tham gia",
        "Thời gian tạo (UTC)",
        "Thứ tự A/B",
        "Protocol",
        "Trạng thái buổi",
        "Đủ cặp phiên",
        "Đã nộp cuối buổi",
        "Trạng thái đồng ý",
        "Phiên bản đồng ý",
        "Thời gian đồng ý (UTC)",
        *_session_csv_headers("A"),
        *_session_csv_headers("B"),
        "[Cuối buổi] Trạng thái khảo sát",
        "[Cuối buổi] Phiên bản khảo sát",
        "[Cuối buổi] Thời gian nộp (UTC)",
        "[Cuối buổi] Trạng thái điểm SUS",
        "[Cuối buổi] Điểm SUS (0–100)",
        *sus_headers,
        "[Cuối buổi] Ưu tiên cải thiện demo (tối đa 3)",
        "[Cuối buổi] Nhận xét",
        "Mốc thời gian xuất (UTC)",
    ]
    writer.writerow(headers)
    for item in items:
        final = item.final_survey
        final_payload = final.payload if isinstance(final.payload, dict) else {}
        sus_raw = final_payload.get("sus_answers")
        sus_items = sus_raw if isinstance(sus_raw, list) and len(sus_raw) == 10 else [None] * 10
        by_cond = {s.condition: s for s in item.sessions}
        fields = [
            item.id,
            item.participant_code,
            item.created_at,
            _ORDER_LABELS.get(item.order, item.order),
            item.protocol_version,
            _STATUS_LABELS.get(item.status, item.status),
            "Có" if item.pair_complete else "Chưa",
            "Đã nộp" if item.final_submitted else "Chưa nộp",
            item.consent_status,
            item.consent_version,
            item.consented_at,
            *_session_csv_cells(by_cond.get("A")),
            *_session_csv_cells(by_cond.get("B")),
            final.status,
            final.questionnaire_version,
            final.submitted_at,
            item.sus.status,
            item.sus.score,
            *sus_items,
            _map_labels(final_payload.get("improvement_priority"), _PRIORITY_LABELS),
            final_payload.get("comments"),
            as_of.isoformat(),
        ]
        writer.writerow([safe(value) for value in fields])
    return out.getvalue().encode("utf-8-sig")
