from collections import Counter
from builtins import type as type_builtin
from datetime import datetime, timezone
import base64
import json
from uuid import UUID, uuid5, NAMESPACE_URL
from ...core.errors import AppError, ConflictError
from .repository import Repository
from .schemas import Report, TimelineItem, TimelinePage
from .sources import PendingSources
from .calculations import utc, time_summary, bounded, intersect, duration, ratio, invalid


def load(sid, user_id, db, sources=None, now=None, expected_state_version=None):
    repo = Repository(db)
    session = repo.owned(sid, user_id)
    queried_at = datetime.now(timezone.utc)
    if expected_state_version is not None and session.state_version != expected_state_version:
        raise ConflictError("Phiên đã thay đổi. Hãy cập nhật báo cáo từ đầu.")
    now = utc(now or queried_at)
    if now > queried_at:
        raise AppError("INVALID_AS_OF", "Mốc báo cáo không được ở tương lai.", 422)
    stored_intervals = repo.intervals(sid)
    summary, intervals, cutoff, start = time_summary(session, stored_intervals, now)
    data = (sources or PendingSources()).load(db, UUID(str(sid)), cutoff)
    active = [(i.started_at, i.ended_at) for i in intervals if i.kind == "active"]
    availability = {name: "available" if value is not None else "not_integrated" for name, value in (
        ("events", data.events), ("coverage", data.coverage),
        ("calibration", data.calibration_ranges), ("support", data.prompts))}
    quality = {}
    if data.coverage is not None:
        cov = data.coverage
        ranges = []
        for branch in ("head", "gaze"):
            observed = intersect(bounded(getattr(cov, branch), start, cutoff), active)
            ranges.extend(observed)
            ms = duration(observed)
            quality[branch] = {"observed_ms": ms, "unknown_ms": summary["active_ms"]-ms,
                "valid_ratio": ratio(getattr(cov, branch+"_valid"), getattr(cov, branch+"_total")),
                "valid_samples": getattr(cov, branch+"_valid"), "total_samples": getattr(cov, branch+"_total")}
        summary["observed_ms"] = duration(ranges)
        summary["unknown_ms"] = summary["active_ms"] - summary["observed_ms"]
    if data.calibration_ranges is not None and summary["calibration_ms"] is None:
        # Includes pre-start calibration; separate metric, never added to elapsed.
        ranges = []
        for a, b in data.calibration_ranges:
            a, b = utc(a), utc(b)
            if b < a or b > cutoff:
                invalid()
            ranges.append((a, b))
        summary["calibration_ms"] = duration(ranges)
    timeline = []
    for original, item in zip(stored_intervals, intervals):
        timeline.append(TimelineItem(id=uuid5(NAMESPACE_URL, "interval:"+original.id),
            type="session_"+item.kind, source="sessions", category="system",
            start=item.started_at, end=item.ended_at, quality=None, calibration_version=None))
    if session.ended_at:
        timeline.append(TimelineItem(id=uuid5(NAMESPACE_URL, "end:"+str(sid)),
            type="session_"+session.status, source="sessions", category="system",
            start=cutoff, end=cutoff, quality=None, calibration_version=None))
    totals = []
    if data.events is not None:
        by_type = {}
        seen = set()
        for event in data.events:
            if event.id in seen or event.start > cutoff or (event.end and event.end < event.start):
                invalid()
            seen.add(event.id)
            visible_event = event.model_copy(update={"end": min(event.end or cutoff, cutoff), "source_end_open": event.end is None})
            timeline.append(visible_event)
            if event.category == "observation":
                by_type.setdefault(event.type, []).append(visible_event)
        all_ranges = []
        for kind, records in sorted(by_type.items()):
            ranges = intersect(bounded([(r.start, r.end or cutoff) for r in records], start, cutoff), active)
            all_ranges.extend(ranges)
            totals.append({"type": kind, "count": len(records), "duration_ms": duration(ranges)})
        quality["any_event_ms"] = duration(all_ranges)
    prompt_stats, feedback_counts, rating_stats = {}, {}, {}
    response_rate = None
    if data.prompts is not None:
        prompts = data.prompts
        if len({p.id for p in prompts}) != len(prompts):
            invalid()
        statuses = ("pending", "shown", "answered", "expired", "cancelled")
        for p in prompts:
            if (p.status not in statuses or utc(p.eligible_at) > cutoff
                    or (p.shown_at and (utc(p.shown_at) > cutoff or utc(p.shown_at) < utc(p.eligible_at)))
                    or (p.sent_at and (utc(p.sent_at) > cutoff or utc(p.sent_at) < utc(p.eligible_at)))
                    or (p.feedback is not None and p.shown_at is None)
                    or (p.feedback is not None and p.feedback not in ("return_to_study", "taking_notes", "studying_elsewhere", "snooze", "take_break"))
                    or (p.helpful is not None and (type(p.helpful) is not bool or p.shown_at is None))):
                invalid()
        prompt_stats = {"eligible": len(prompts), "sent": sum(p.sent_at is not None for p in prompts),
            "shown": sum(p.shown_at is not None for p in prompts),
            "answered": sum(p.feedback is not None for p in prompts)}
        prompt_stats.update({"status_"+s: sum(p.status == s for p in prompts) for s in statuses})
        feedback_counts = dict(Counter(p.feedback for p in prompts if p.feedback is not None))
        rated = [p for p in prompts if p.helpful is not None]
        helpful = sum(p.helpful for p in rated)
        rating_stats = {"rated": len(rated), "helpful": helpful, "helpful_ratio": ratio(helpful, len(rated))}
        response_rate = ratio(prompt_stats["answered"], prompt_stats["shown"])
    from ..sessions import camera_history
    camera = camera_history.report(db, session, cutoff)
    from .observation import observation_details
    observed_ranges = intersect(bounded([*data.coverage.head,*data.coverage.gaze],start,cutoff),active) if data.coverage else []
    observation = observation_details(db,session,cutoff,active,observed_ranges) if data.coverage else None
    from .history import support_history
    history=support_history(db,session,cutoff,active)
    from .provenance import metadata,history as version_history
    result = Report(metadata=metadata(db,session),provenance=version_history(db,session,cutoff),support_history=history,observation_details=observation,end_reason=session.end_reason, camera=camera, session_id=sid, goal=session.goal, status=session.status,
        created_at=utc(session.created_at),
        started_at=utc(session.started_at) if session.started_at else None,
        ended_at=utc(session.ended_at) if session.ended_at else None,
        as_of=cutoff,
        state_version=session.state_version, documents_queried_at=queried_at,
        linked_documents=[dict(document_id=did, filename=name, linked_at=utc(linked_at))
                          for did, name, linked_at in repo.documents(sid, user_id)],
        is_final=session.status in ("completed", "cancelled"), summary=summary, quality=quality,
        event_totals=totals, prompt_stats=prompt_stats, feedback_counts=feedback_counts,
        rating_stats=rating_stats, availability=availability, response_rate=response_rate,
        warnings=["interval_gaps"] if summary["unaccounted_ms"] else [])
    return result, sorted(timeline, key=lambda e: (e.start, str(e.id)))


def report(sid, *, user_id, db, sources=None, now=None):
    return load(sid, user_id, db, sources, now)[0]


def events(sid, cursor=None, limit=20, type=None, *, user_id, db, sources=None, as_of=None, expected_state_version=None):
    if not 1 <= limit <= 100:
        raise AppError("INVALID_CURSOR", "Phân trang không hợp lệ.", 422)
    marker = None
    if cursor:
        try:
            payload = json.loads(base64.urlsafe_b64decode(cursor.encode()))
            if payload["sid"] != str(sid) or payload["type"] != type:
                raise ValueError()
            token_as_of = datetime.fromisoformat(payload["as_of"])
            version = payload["state_version"]
            if type_builtin(version) is not int or version < 0 or not isinstance(payload["id"], str):
                raise ValueError()
            if (as_of is not None and as_of != token_as_of) or (expected_state_version is not None and expected_state_version != version):
                raise ValueError()
            as_of, expected_state_version = token_as_of, version
            stamp = datetime.fromisoformat(payload["at"])
            if as_of.tzinfo is None or stamp.tzinfo is None or as_of > datetime.now(timezone.utc):
                raise ValueError()
            marker = (stamp, str(UUID(payload["id"])))
        except (ValueError, KeyError, TypeError, UnicodeError):
            raise AppError("INVALID_CURSOR", "Mã phân trang không hợp lệ.", 422)
    result, rows = load(sid, user_id, db, sources, now=as_of, expected_state_version=expected_state_version)
    rows = [r for r in rows if (type is None or r.type == type) and
            (marker is None or (r.start, str(r.id)) > marker)]
    page = rows[:limit]
    next_cursor = None
    if len(rows) > limit:
        last = page[-1]
        next_cursor = base64.urlsafe_b64encode(json.dumps(dict(sid=str(sid), type=type,
            as_of=result.as_of.isoformat(), state_version=result.state_version, at=last.start.isoformat(), id=str(last.id))).encode()).decode()
    return TimelinePage(items=page, next_cursor=next_cursor, as_of=result.as_of, state_version=result.state_version)


def export_csv(sid, *, user_id, db, sources=None):
    from .export import encode_csv
    result, timeline = load(sid, user_id, db, sources)
    if not result.is_final:
        raise ConflictError("Chỉ tải CSV khi phiên đã kết thúc hoặc bị hủy.")
    return encode_csv(result, timeline)


def export_xlsx(sid, *, user_id, db, sources=None):
    from .excel_export import encode_xlsx
    result, timeline = load(sid, user_id, db, sources)
    if not result.is_final:
        raise ConflictError("Chỉ tải báo cáo Excel khi phiên đã kết thúc hoặc bị hủy.")
    return encode_xlsx(result, timeline)
