"""FocusStudy Sessions Service.

Implements study session creation, listing, snapshots, lifecycle transitions,
concurrency state versioning, command idempotency, timer intervals,
multi-document linking (session_documents), and library-delete hooks.
"""

from datetime import datetime, timedelta, timezone
import base64
import hashlib
import json
from uuid import UUID, uuid4

from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .models import SessionDocumentModel, SessionIntervalModel, StudySessionModel
from .repository import Repository
from .schemas import (
    Capabilities,
    BreakCommand,
    CreateSession,
    DailyStudyStat,
    DashboardResponse,
    DateField,
    DocumentCommand,
    PeriodSummary,
    SessionDocumentItem,
    SessionDocumentList,
    SessionSnapshot,
    NumberedSessionPage,
    SessionSortBy,
    SortOrder,
    Status,
    SupportState,
)
from .session_rules import (
    compute_durations,
    compute_payload_hash,
    validate_transition,
    validate_version,
)
from ..auth.models import UserModel
from ..support.models import SupportStateModel
from ...core.contracts import Command, Page
from ...core.errors import AppError, ConflictError, ForbiddenError, NotFoundError
from ...core.timezones import (
    day_bounds_utc,
    ensure_utc,
    local_date_for,
    parse_filter_bound,
    resolve_timezone,
    week_bounds_utc,
)
from ..documents import service as documents_service


# -- helpers ------------------------------------------------------------------

TERMINAL_STATUSES = ("completed", "cancelled")


def _require_session(repo: Repository, sid: UUID, user: UserModel) -> StudySessionModel:
    """Load a session owned by user or raise 404."""
    session = repo.get_session_by_id(str(sid))
    if not session or session.owner_id != user.id:
        raise NotFoundError(message="Khong tim thay phien hoc.")
    return session


def _require_mutable(session: StudySessionModel) -> None:
    """Raise 409 if session is in a terminal state (completed/cancelled)."""
    if session.status in TERMINAL_STATUSES:
        raise ConflictError(
            code="SESSION_TERMINATED",
            message="Phien hoc da ket thuc; khong the thay doi.",
            details={"status": session.status},
        )


def build_snapshot(
    session: StudySessionModel,
    intervals: list[SessionIntervalModel],
    support_record: SupportStateModel | None,
    now: datetime,
) -> SessionSnapshot:
    """Build a complete SessionSnapshot adhering to contracts and calculating live durations."""
    effective_now = (
        ensure_utc(session.ended_at)
        if session.status in TERMINAL_STATUSES and session.ended_at is not None
        else now
    )
    active_ms, paused_ms, break_ms = compute_durations(intervals, effective_now)

    from ..vision.service import status as vision_status
    readiness = vision_status()
    capabilities = Capabilities(head=readiness.head.ready, gaze=readiness.gaze.ready)

    def to_utc(dt: datetime | None) -> datetime | None:
        return ensure_utc(dt) if dt is not None else None

    support = SupportState(
        enabled=bool(support_record.enabled) if support_record else True,
        capabilities=capabilities,
        cooldown_until=to_utc(support_record.cooldown_until) if support_record else None,
        snooze_until=to_utc(support_record.snooze_until) if support_record else None,
        downward_until=to_utc(support_record.downward_until) if support_record else None,
        outside_until=to_utc(support_record.outside_until) if support_record else None,
    )

    break_end = to_utc(session.break_ends_at) if session.status == "break" else None
    remaining = max(0, int((break_end - ensure_utc(now)).total_seconds() * 1000)) if break_end else None

    return SessionSnapshot(
        id=UUID(session.id),
        goal=session.goal,
        planned_duration_ms=session.planned_duration_ms,
        activity_mode=session.activity_mode,  # type: ignore
        condition=session.condition,  # type: ignore
        document_id=UUID(session.document_id) if session.document_id else None,
        evaluation_id=UUID(session.evaluation_id) if session.evaluation_id else None,
        status=session.status,  # type: ignore
        state_version=session.state_version,
        calibration_active=(bool(session.calibration_hold) or any(iv.kind == "calibration" and iv.ended_at is None for iv in intervals)) and session.status == "running",
        active_ms=active_ms,
        paused_ms=paused_ms,
        break_ms=break_ms,
        created_at=ensure_utc(session.created_at),
        started_at=to_utc(session.started_at),
        ended_at=to_utc(session.ended_at),
        break_duration_ms=session.break_duration_ms if break_end else None,
        break_ends_at=break_end,
        break_remaining_ms=remaining,
        break_expired=remaining == 0 if remaining is not None else False,
        server_time=now,
        support=support,
    )


def _fill_snapshot_timestamps(data: dict, session: StudySessionModel) -> dict:
    """Backfill created_at/started_at/ended_at for legacy cached command snapshots."""
    data.setdefault("created_at", ensure_utc(session.created_at).isoformat())
    data.setdefault("started_at", ensure_utc(session.started_at).isoformat() if session.started_at else None)
    data.setdefault("ended_at", ensure_utc(session.ended_at).isoformat() if session.ended_at else None)
    return data


# -- CRUD ---------------------------------------------------------------------

def create(body: CreateSession, user: UserModel, db: Session) -> SessionSnapshot:
    """Create a new study session, ensuring at most one active session per user."""
    repo = Repository(db)
    repo.begin_write()

    if body.evaluation_id:
        from ..evaluation.service import validate_link
        validate_link(db, user.id, body.evaluation_id, body.condition)

    # Validate document owner if initial document_id is provided
    if body.document_id:
        documents_service.get_owned_document(db, user.id, body.document_id)

    now = datetime.now(timezone.utc)
    session_id = str(uuid4())

    try:
        study_session = repo.create_study_session(
            session_id=session_id,
            owner_id=user.id,
            goal=body.goal,
            planned_duration_ms=body.planned_duration_ms,
            activity_mode=body.activity_mode,
            condition=body.condition,
            document_id=str(body.document_id) if body.document_id else None,
            evaluation_id=str(body.evaluation_id) if body.evaluation_id else None,
        )

        # Also create the junction link when creating with a document
        if body.document_id:
            repo.link_document(session_id, str(body.document_id), now)

        # A/B controls contextual adaptation only; both conditions can receive
        # the same baseline support prompts.
        support_enabled = 1
        support_record = repo.get_or_create_support_state(session_id, enabled=support_enabled)
        from ..reports.provenance import capture_config
        capture_config(db,study_session,now)

        db.commit()
    except IntegrityError:
        db.rollback()
        raise ConflictError(
            code="SESSION_CREATE_CONFLICT",
            message="Chưa tạo được phiên do dữ liệu thay đổi. Hãy kiểm tra danh sách phiên trước khi thử lại.",
        ) from None
    db.refresh(study_session)

    return build_snapshot(study_session, [], support_record, now)


def _history_fingerprint(payload: dict) -> str:
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _sort_value(snap: SessionSnapshot, sort_by: SessionSortBy):
    """Extract comparable (is_null, value, id) key components for deterministic sorting."""
    if sort_by in ("created_at", "started_at", "ended_at"):
        dt = getattr(snap, sort_by)
        return (dt is None, ensure_utc(dt).isoformat() if dt is not None else "", str(snap.id))
    if sort_by in ("planned_duration_ms", "active_ms"):
        return (False, int(getattr(snap, sort_by)), str(snap.id))
    if sort_by == "goal":
        return (False, snap.goal.lower(), str(snap.id))
    return (False, snap.status, str(snap.id))


def _is_after_cursor(
    snap: SessionSnapshot,
    after_key: list,
    sort_by: SessionSortBy,
    sort_order: SortOrder,
) -> bool:
    """Return True if `snap` strictly follows `after_key = [is_null, val, id]` in sort order."""
    is_null, val, sid = _sort_value(snap, sort_by)
    c_null, c_val, c_id = after_key[0], after_key[1], after_key[2]
    if is_null != c_null:
        # Nulls are always placed at the end regardless of asc/desc
        return is_null and not c_null
    if is_null and c_null:
        return sid > c_id if sort_order == "asc" else sid < c_id
    if val != c_val:
        return val > c_val if sort_order == "asc" else val < c_val
    return sid > c_id if sort_order == "asc" else sid < c_id


def _sort_snapshots(
    snapshots: list[SessionSnapshot],
    sort_by: SessionSortBy,
    sort_order: SortOrder,
) -> list[SessionSnapshot]:
    """Sort snapshots deterministically with NULLs last and `id` tie-breaker."""
    non_null = [s for s in snapshots if not _sort_value(s, sort_by)[0]]
    nulls = [s for s in snapshots if _sort_value(s, sort_by)[0]]
    reverse = sort_order == "desc"
    non_null.sort(key=lambda s: (_sort_value(s, sort_by)[1], str(s.id)), reverse=reverse)
    nulls.sort(key=lambda s: str(s.id), reverse=reverse)
    return non_null + nulls


def list_sessions(
    cursor: str | None = None,
    limit: int = 20,
    status: list[Status] | Status | None = None,
    *,
    page: int | None = None,
    page_as_of: datetime | None = None,
    q: str | None = None,
    goal: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    date_field: DateField = "created_at",
    tz: str | None = None,
    sort_by: SessionSortBy = "created_at",
    sort_order: SortOrder = "desc",
    default_timezone: str = "Asia/Ho_Chi_Minh",
    user: UserModel,
    db: Session,
) -> Page[SessionSnapshot] | NumberedSessionPage:
    """List sessions owned by current user with search, filters, sorting, and stable cursor pagination."""
    if not 1 <= limit <= 100:
        raise AppError("INVALID_FILTER", "Giới hạn trang phải từ 1 đến 100.", 422)

    if page is not None and (page < 1 or cursor is not None):
        raise AppError("INVALID_PAGINATION", "Trang phải từ 1 và không được dùng cùng cursor.", 422)
    if page_as_of is not None and page is None:
        raise AppError("INVALID_PAGINATION", "as_of chỉ dùng với phân trang theo số trang.", 422)

    if isinstance(status, str):
        statuses = [status]
    elif status:
        statuses = sorted(set(status))
    else:
        statuses = None

    tz_label, tz_info = resolve_timezone(tz, default=default_timezone)
    from_utc = parse_filter_bound(date_from, tz_info, is_upper=False)[0] if date_from else None
    to_utc, to_exclusive = (
        parse_filter_bound(date_to, tz_info, is_upper=True) if date_to else (None, False)
    )
    if from_utc is not None and to_utc is not None:
        if (to_exclusive and from_utc >= to_utc) or (not to_exclusive and from_utc > to_utc):
            raise AppError("INVALID_FILTER", "Khoảng ngày lọc không hợp lệ (từ ngày lớn hơn đến ngày).", 422)

    fingerprint = _history_fingerprint({
        "statuses": statuses,
        "q": q.strip() if q else None,
        "goal": goal.strip() if goal else None,
        "date_from": date_from.strip() if date_from else None,
        "date_to": date_to.strip() if date_to else None,
        "date_field": date_field,
        "tz": tz_label,
        "sort_by": sort_by,
        "sort_order": sort_order,
    })

    queried_at = datetime.now(timezone.utc)
    as_of = queried_at
    if page_as_of is not None:
        if page_as_of.tzinfo is None or page_as_of > queried_at:
            raise AppError("INVALID_AS_OF", "Mốc phân trang phải có múi giờ và không ở tương lai.", 422)
        as_of = ensure_utc(page_as_of)
    after_key: list | None = None

    if cursor:
        try:
            payload = json.loads(base64.urlsafe_b64decode(cursor.encode("ascii")).decode("utf-8"))
            if set(payload) != {"filter", "as_of", "after"}:
                raise ValueError()
            if payload["filter"] != fingerprint:
                raise ValueError()
            as_of = datetime.fromisoformat(payload["as_of"])
            if as_of.tzinfo is None or as_of > queried_at:
                raise ValueError()
            after = payload["after"]
            if not isinstance(after, list) or len(after) != 3 or not isinstance(after[0], bool):
                raise ValueError()
            UUID(str(after[2]))
            after_key = after
        except (ValueError, TypeError, KeyError, UnicodeError):
            raise AppError(
                code="INVALID_CURSOR",
                message="Mã phân trang không hợp lệ hoặc bộ lọc đã thay đổi.",
                status_code=422,
            ) from None

    repo = Repository(db)
    sessions = repo.list_sessions_filtered(
        user_id=user.id,
        statuses=statuses,
        q=q,
        goal=goal,
        date_field=date_field,
        from_utc=from_utc,
        to_utc=to_utc,
        to_exclusive=to_exclusive,
        as_of=as_of,
    )

    sids = [s.id for s in sessions]
    intervals_map = repo.get_intervals_for_sessions(sids)
    support_map = repo.get_support_states_for_sessions(sids)

    snapshots = [
        build_snapshot(s, intervals_map.get(s.id, []), support_map.get(s.id), as_of)
        for s in sessions
    ]
    ordered = _sort_snapshots(snapshots, sort_by, sort_order)

    if page is not None:
        total = len(ordered)
        offset = (page - 1) * limit
        pages = (total + limit - 1) // limit
        return NumberedSessionPage(
            items=ordered[offset:offset + limit], page=page, limit=limit,
            total_items=total, total_pages=pages, as_of=as_of,
            total_active_ms=sum(s.active_ms for s in snapshots),
            has_previous=page > 1 and pages > 0, has_next=page < pages,
        )

    if after_key is not None:
        ordered = [s for s in ordered if _is_after_cursor(s, after_key, sort_by, sort_order)]

    page_items = ordered[:limit]
    next_cursor: str | None = None
    if len(ordered) > limit and page_items:
        last = page_items[-1]
        is_null, val, sid_str = _sort_value(last, sort_by)
        token_payload = {
            "filter": fingerprint,
            "as_of": as_of.isoformat(),
            "after": [is_null, val, sid_str],
        }
        next_cursor = base64.urlsafe_b64encode(
            json.dumps(token_payload, separators=(",", ":")).encode("utf-8")
        ).decode("ascii")

    return Page[SessionSnapshot](items=page_items, next_cursor=next_cursor)


def dashboard(
    *,
    tz: str | None = None,
    days: int = 7,
    recent_limit: int = 5,
    as_of: datetime | None = None,
    default_timezone: str = "Asia/Ho_Chi_Minh",
    user: UserModel,
    db: Session,
) -> DashboardResponse:
    """Compute user study dashboard strictly from persisted session and interval records."""
    now = datetime.now(timezone.utc)
    cutoff = ensure_utc(as_of) if as_of is not None else now
    if cutoff > now:
        raise AppError("INVALID_AS_OF", "Mốc thống kê không được ở tương lai.", 422)

    tz_label, tz_info = resolve_timezone(tz, default=default_timezone)
    local_today = local_date_for(cutoff, tz_info)
    week_start_date, week_end_date, _, _ = week_bounds_utc(local_today, tz_info)

    repo = Repository(db)
    sessions = repo.list_sessions_filtered(user_id=user.id, as_of=cutoff)
    sids = [s.id for s in sessions]
    intervals_map = repo.get_intervals_for_sessions(sids)
    support_map = repo.get_support_states_for_sessions(sids)

    all_statuses = ("ready", "running", "paused", "break", "completed", "cancelled")
    counts_by_status: dict[str, int] = {st: 0 for st in all_statuses}

    # Per-local-day accumulators keyed by `date`
    day_ms: dict = {}
    day_sessions: dict = {}
    day_completed: dict = {}
    total_active_ms = 0

    def _bucket(d):
        if d not in day_ms:
            day_ms[d] = {"active": 0, "paused": 0, "break": 0}
            day_sessions[d] = set()
            day_completed[d] = set()

    for s in sessions:
        counts_by_status[s.status] = counts_by_status.get(s.status, 0) + 1
        cap = (
            min(cutoff, ensure_utc(s.ended_at))
            if s.status in TERMINAL_STATUSES and s.ended_at is not None
            else cutoff
        )
        ivs = intervals_map.get(s.id, [])
        had_interval = False
        for iv in ivs:
            iv_start = ensure_utc(iv.started_at)
            iv_end = ensure_utc(iv.ended_at) if iv.ended_at is not None else cap
            iv_end = min(iv_end, cap)
            if iv_end <= iv_start or iv.kind not in ("active", "paused", "break"):
                continue
            had_interval = True
            if iv.kind == "active":
                total_active_ms += max(0, int((iv_end - iv_start).total_seconds() * 1000))

            # Split across local calendar day boundaries in tz_info
            cur_day = local_date_for(iv_start, tz_info)
            end_day = local_date_for(iv_end - timedelta(microseconds=1), tz_info)
            while cur_day <= end_day:
                d_start_utc, d_end_utc = day_bounds_utc(cur_day, tz_info)
                seg_start = max(iv_start, d_start_utc)
                seg_end = min(iv_end, d_end_utc)
                if seg_end > seg_start:
                    _bucket(cur_day)
                    seg_ms = max(0, int((seg_end - seg_start).total_seconds() * 1000))
                    day_ms[cur_day][iv.kind] += seg_ms
                    day_sessions[cur_day].add(s.id)
                cur_day += timedelta(days=1)

        if not had_interval:
            created_day = local_date_for(ensure_utc(s.created_at), tz_info)
            _bucket(created_day)
            day_sessions[created_day].add(s.id)

        if s.status == "completed" and s.ended_at is not None:
            comp_day = local_date_for(ensure_utc(s.ended_at), tz_info)
            _bucket(comp_day)
            day_completed[comp_day].add(s.id)

    def _period_summary(target_days: list) -> PeriodSummary:
        a = sum(day_ms[d]["active"] for d in target_days if d in day_ms)
        p = sum(day_ms[d]["paused"] for d in target_days if d in day_ms)
        b = sum(day_ms[d]["break"] for d in target_days if d in day_ms)
        s_ids: set[str] = set()
        c_ids: set[str] = set()
        for d in target_days:
            if d in day_sessions:
                s_ids.update(day_sessions[d])
            if d in day_completed:
                c_ids.update(day_completed[d])
        return PeriodSummary(
            active_ms=a,
            paused_ms=p,
            break_ms=b,
            session_count=len(s_ids),
            completed_count=len(c_ids),
        )

    today_summary = _period_summary([local_today])
    week_days = [
        week_start_date + timedelta(days=i)
        for i in range((local_today - week_start_date).days + 1)
    ]
    week_summary = _period_summary(week_days)
    rolling_7d_days = [local_today - timedelta(days=i) for i in range(6, -1, -1)]
    rolling_7d_active_ms = sum(day_ms[d]["active"] for d in rolling_7d_days if d in day_ms)

    chart_days = [local_today - timedelta(days=i) for i in range(days - 1, -1, -1)]
    daily_stats = [
        DailyStudyStat(
            date=d.isoformat(),
            active_ms=day_ms[d]["active"] if d in day_ms else 0,
            paused_ms=day_ms[d]["paused"] if d in day_ms else 0,
            break_ms=day_ms[d]["break"] if d in day_ms else 0,
            session_count=len(day_sessions[d]) if d in day_sessions else 0,
            completed_count=len(day_completed[d]) if d in day_completed else 0,
        )
        for d in chart_days
    ]

    snapshots = [
        build_snapshot(s, intervals_map.get(s.id, []), support_map.get(s.id), cutoff)
        for s in sessions
    ]
    recent_sessions = snapshots[:recent_limit]
    resumable_sessions = [
        snap for snap in snapshots if snap.status in ("ready", "running", "paused", "break")
    ]

    return DashboardResponse(
        timezone=tz_label,
        as_of=cutoff,
        local_date=local_today.isoformat(),
        week_start=week_start_date.isoformat(),
        week_end=week_end_date.isoformat(),
        today_active_ms=today_summary.active_ms,
        week_active_ms=week_summary.active_ms,
        rolling_7d_active_ms=rolling_7d_active_ms,
        today=today_summary,
        this_week=week_summary,
        daily_stats=daily_stats,
        total_sessions=len(sessions),
        counts_by_status=counts_by_status,
        total_active_ms=total_active_ms,
        recent_sessions=recent_sessions,
        resumable_session=resumable_sessions[0] if resumable_sessions else None,
        resumable_sessions=resumable_sessions,
    )


def snapshot(sid: UUID, user: UserModel, db: Session) -> SessionSnapshot:
    """Retrieve full detail snapshot for a session."""
    repo = Repository(db)
    repo.begin_write()
    session = _require_session(repo, sid, user)
    from .auto_finish import finish_due
    if finish_due(db, session):
        db.commit()

    now = datetime.now(timezone.utc)
    intervals = repo.get_intervals(session.id)
    support = repo.get_support_state(session.id)
    return build_snapshot(session, intervals, support, now)


# -- Lifecycle commands -------------------------------------------------------

def execute_lifecycle_command(
    sid: UUID,
    action: str,
    body: Command,
    user: UserModel,
    db: Session,
) -> SessionSnapshot:
    """Execute lifecycle transition command with deduplication and state version check."""
    repo = Repository(db)
    repo.begin_write()
    session = _require_session(repo, sid, user)

    # 1. Command deduplication check
    payload_dict = body.model_dump()
    # Preserve hashes for retries of legacy break commands without a duration.
    if action == "break" and "duration_ms" not in body.model_fields_set:
        payload_dict.pop("duration_ms", None)
    payload_hash = compute_payload_hash(payload_dict)
    existing_cmd = repo.get_command(session.id, str(body.event_id))

    if existing_cmd:
        if existing_cmd.payload_hash == payload_hash:
            data = _fill_snapshot_timestamps(json.loads(existing_cmd.result_json), session)
            return SessionSnapshot.model_validate(data)
        raise ConflictError(
            code="COMMAND_PAYLOAD_MISMATCH",
            message="event_id da ton tai nhung noi dung payload khac.",
        )

    from .auto_finish import finish_due
    if finish_due(db, session):
        db.commit()
        return snapshot(sid, user, db)

    # 2. Version check (optimistic concurrency control)
    validate_version(body.expected_state_version, session.state_version)

    # 3. State transition rule check
    next_status = "running" if action == "resume" and session.status == "running" and session.calibration_hold else validate_transition(session.status, action)

    # Ready/paused sessions may coexist; only one study/break timer may run.
    if next_status in ("running", "break"):
        other = db.scalar(select(StudySessionModel).where(
            StudySessionModel.owner_id == user.id,
            StudySessionModel.id != session.id,
            StudySessionModel.status.in_(("running", "break")),
        ))
        if other is not None and not finish_due(db, other):
            raise ConflictError(code="ACTIVE_SESSION_EXISTS",
                message="Một phiên khác đang học hoặc đang nghỉ. Tạm dừng phiên đó trước khi bắt đầu phiên này.",
                details={"active_session_id": other.id})

    # 4. Timer interval handling
    now = datetime.now(timezone.utc)
    if action == "start":
        session.started_at = now
        repo.close_open_interval(session.id, now)
        repo.create_interval(session.id, "active", now)
    elif action == "pause":
        repo.close_open_interval(session.id, now)
        repo.create_interval(session.id, "paused", now)
    elif action == "break":
        repo.close_open_interval(session.id, now)
        repo.create_interval(session.id, "break", now)
        session.break_duration_ms = getattr(body, "duration_ms", 300000)
        session.break_ends_at = now + timedelta(milliseconds=session.break_duration_ms)
    elif action == "resume":
        repo.close_open_interval(session.id, now)
        repo.create_interval(session.id, "active", now)
    elif action in ("finish", "cancel"):
        session.ended_at = now
        session.end_reason = "user_finish" if action == "finish" else "user_cancel"
        from ..reports.audit import close_session
        close_session(db,session.id,now)
        repo.close_open_interval(session.id, now)

    if next_status != "break":
        session.break_duration_ms = None
        session.break_ends_at = None

    if action in ("pause", "break", "finish", "cancel"):
        from . import camera_history
        camera_history.close(db, session.id, action, now=now)

    # Lifecycle commands end a calibration workspace hold explicitly.
    session.calibration_hold = 0
    # 5. Apply state changes
    session.status = next_status
    session.state_version += 1

    # 6. Build updated snapshot
    intervals = repo.get_intervals(session.id)
    support = repo.get_support_state(session.id)
    result_snapshot = build_snapshot(session, intervals, support, now)

    # 7. Record command for idempotent retry
    repo.record_command(
        session_id=session.id,
        event_id=str(body.event_id),
        action=action,
        payload_hash=payload_hash,
        result_json=result_snapshot.model_dump_json(),
        client_at=body.client_at,
    )

    db.commit()
    if action in ("pause", "break", "finish", "cancel"):
        from ..calibration import service as calibration_service
        calibration_service.invalidate_stream(sid)
    return result_snapshot


def start_session(sid: UUID, body: Command, user: UserModel, db: Session) -> SessionSnapshot:
    return execute_lifecycle_command(sid, "start", body, user, db)

def pause_session(sid: UUID, body: Command, user: UserModel, db: Session) -> SessionSnapshot:
    return execute_lifecycle_command(sid, "pause", body, user, db)

def break_session(sid: UUID, body: BreakCommand, user: UserModel, db: Session) -> SessionSnapshot:
    return execute_lifecycle_command(sid, "break", body, user, db)

def resume_session(sid: UUID, body: Command, user: UserModel, db: Session) -> SessionSnapshot:
    return execute_lifecycle_command(sid, "resume", body, user, db)

def finish_session(sid: UUID, body: Command, user: UserModel, db: Session) -> SessionSnapshot:
    return execute_lifecycle_command(sid, "finish", body, user, db)

def cancel_session(sid: UUID, body: Command, user: UserModel, db: Session) -> SessionSnapshot:
    return execute_lifecycle_command(sid, "cancel", body, user, db)


# -- Legacy single-document attach (backward-compatible) ----------------------

def attach_document(
    sid: UUID,
    body: DocumentCommand,
    user: UserModel,
    db: Session,
) -> SessionSnapshot:
    """Set or clear the active document_id on a session. Also creates the junction link."""
    repo = Repository(db)
    repo.begin_write()
    session = _require_session(repo, sid, user)
    _require_mutable(session)

    payload_dict = body.model_dump()
    payload_hash = compute_payload_hash(payload_dict)
    existing_cmd = repo.get_command(session.id, str(body.event_id))

    if existing_cmd:
        if existing_cmd.payload_hash == payload_hash:
            data = _fill_snapshot_timestamps(json.loads(existing_cmd.result_json), session)
            return SessionSnapshot.model_validate(data)
        raise ConflictError(
            code="COMMAND_PAYLOAD_MISMATCH",
            message="event_id da ton tai nhung noi dung payload khac.",
        )

    validate_version(body.expected_state_version, session.state_version)

    if body.document_id:
        documents_service.get_owned_document(db, user.id, body.document_id)
        # Ensure junction link exists (idempotent)
        if not repo.get_session_document_link(session.id, str(body.document_id)):
            repo.link_document(session.id, str(body.document_id), datetime.now(timezone.utc))

    session.document_id = str(body.document_id) if body.document_id else None
    session.state_version += 1

    now = datetime.now(timezone.utc)
    intervals = repo.get_intervals(session.id)
    support = repo.get_support_state(session.id)
    result_snapshot = build_snapshot(session, intervals, support, now)

    repo.record_command(
        session_id=session.id,
        event_id=str(body.event_id),
        action="attach_document",
        payload_hash=payload_hash,
        result_json=result_snapshot.model_dump_json(),
        client_at=body.client_at,
    )

    db.commit()
    return result_snapshot


# -- Multi-document session-PDF API ------------------------------------------

def list_session_documents(sid: UUID, user: UserModel, db: Session) -> SessionDocumentList:
    """List all PDFs linked to a session with the active document_id."""
    repo = Repository(db)
    session = _require_session(repo, sid, user)
    links = repo.list_linked_documents(session.id)

    def to_utc(dt: datetime) -> datetime:
        return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt

    items = [
        SessionDocumentItem(document_id=UUID(lk.document_id), linked_at=to_utc(lk.linked_at))
        for lk in links
    ]
    return SessionDocumentList(
        items=items,
        active_document_id=UUID(session.document_id) if session.document_id else None,
        state_version=session.state_version,
    )


def add_session_document(sid: UUID, did: UUID, user: UserModel, db: Session) -> SessionDocumentList:
    """Link a PDF to a session. No-op if already linked. Session must be mutable."""
    repo = Repository(db)
    repo.begin_write()
    session = _require_session(repo, sid, user)
    _require_mutable(session)

    # Verify document exists and belongs to this user
    documents_service.get_owned_document(db, user.id, did)

    did_str = str(did)
    if not repo.get_session_document_link(session.id, did_str):
        repo.link_document(session.id, did_str, datetime.now(timezone.utc))
        session.state_version += 1
        db.commit()
    else:
        db.rollback()

    return list_session_documents(sid, user, db)


def remove_session_document(sid: UUID, did: UUID, user: UserModel, db: Session) -> SessionDocumentList:
    """Unlink a PDF from a session. If it was the active doc, clear document_id."""
    repo = Repository(db)
    repo.begin_write()
    session = _require_session(repo, sid, user)
    _require_mutable(session)

    did_str = str(did)
    removed = repo.unlink_document(session.id, did_str)
    if removed:
        # If the removed doc was the actively-read document, clear it
        if session.document_id == did_str:
            session.document_id = None
        session.state_version += 1
        db.commit()
    else:
        db.rollback()

    return list_session_documents(sid, user, db)


def select_active_document(sid: UUID, did: UUID, user: UserModel, db: Session) -> SessionDocumentList:
    """Set the actively-read PDF for a session. The PDF must be linked already."""
    repo = Repository(db)
    repo.begin_write()
    session = _require_session(repo, sid, user)
    _require_mutable(session)

    documents_service.get_owned_document(db, user.id, did)
    did_str = str(did)
    if not repo.get_session_document_link(session.id, did_str):
        raise NotFoundError(message="Tai lieu chua duoc lien ket voi phien hoc nay.")

    if session.document_id != did_str:
        session.document_id = did_str
        session.state_version += 1
        db.commit()
    else:
        db.rollback()

    return list_session_documents(sid, user, db)


# -- Library-delete hooks (called by Documents service) -----------------------

def count_sessions_using_document(db: Session, document_id: str | UUID) -> int:
    """Return the number of sessions that reference this document via the junction table."""
    repo = Repository(db)
    return repo.count_sessions_using_document(str(document_id))


def detach_document(db: Session, user_id: str | UUID, document_id: str | UUID) -> None:
    """Remove a document from all sessions belonging to user_id.

    Called by the Documents service *within its own delete transaction*. Must NOT commit.
    - Deletes all session_documents rows for this document.
    - Clears document_id on any session where it was the active doc and bumps state_version.
    """
    repo = Repository(db)
    uid_str = str(user_id)
    did_str = str(document_id)

    # 1. Remove junction links (all sessions, not just this user, since FK will cascade anyway)
    affected_session_ids = repo.unlink_document_from_all_sessions(did_str)

    # 2. Clear document_id on sessions where this was the active document
    stmt = select(StudySessionModel).where(
        StudySessionModel.owner_id == uid_str,
        StudySessionModel.document_id == did_str,
    )
    sessions = list(db.scalars(stmt).all())
    for s in sessions:
        s.document_id = None
        s.state_version += 1
    db.flush()


# -- Cleanup ------------------------------------------------------------------

def delete_session(sid: UUID, user: UserModel, db: Session) -> None:
    """Delete a single session (cascade), preserving documents."""
    repo = Repository(db)
    repo.begin_write()
    session = _require_session(repo, sid, user)

    if session.evaluation_id and session.status == "completed":
        from ..evaluation.models import FinalSurveyRecord
        final = db.get(FinalSurveyRecord, session.evaluation_id)
        if final:
            db.delete(final)
    repo.delete_session(session)
    db.commit()
    from ..calibration import service as calibration_service
    calibration_service.invalidate_stream(sid)


def delete_study_data(user: UserModel, db: Session) -> None:
    """Delete all study sessions and evaluation data for user, keeping account and documents."""
    repo = Repository(db)
    repo.begin_write()
    session_ids = list(
        db.scalars(select(StudySessionModel.id).where(StudySessionModel.owner_id == user.id)).all()
    )
    repo.delete_all_study_data_for_user(user.id)

    has_eval = db.execute(
        text("SELECT 1 FROM sqlite_master WHERE type='table' AND name='evaluations'")
    ).scalar()
    if has_eval:
        db.execute(text("DELETE FROM evaluations WHERE owner_id = :owner_id"), {"owner_id": user.id})
    db.commit()
    from ..calibration import service as calibration_service
    for raw_sid in session_ids:
        calibration_service.invalidate_stream(UUID(raw_sid))



# -- Reading position --------------------------------------------------------

def _position_context(sid, did, user, db):
    repo = Repository(db)
    session = _require_session(repo, sid, user)
    document = documents_service.get_owned_document(db, user.id, did)
    if not repo.get_session_document_link(str(sid), str(did)):
        raise NotFoundError(message="Tài liệu chưa được liên kết với phiên học này.")
    return session, document


def _position_response(sid, did, row):
    from .schemas import ReadingPosition
    updated = row.updated_at if row else None
    if updated is not None and updated.tzinfo is None:
        updated = updated.replace(tzinfo=timezone.utc)
    return ReadingPosition(
        session_id=sid, document_id=did,
        page_number=row.page_number if row else 1,
        zoom=row.zoom if row else 100,
        updated_at=updated,
    )


def get_reading_position(sid, did, user, db):
    from . import positions
    _position_context(sid, did, user, db)
    return _position_response(sid, did, positions.get(db, str(sid), str(did)))


def save_reading_position(sid, did, body, user, db):
    from . import positions
    from ...core.errors import AppError

    # Acquire the SQLite writer lock before checking link/state. A concurrent
    # unlink/delete/finish cannot commit between this check and the write.
    positions.begin_write(db)
    session, document = _position_context(sid, did, user, db)
    _require_mutable(session)
    if body.page_number > document.page_count:
        raise AppError(
            code="VALIDATION_ERROR", status_code=422,
            message="Trang đọc vượt quá số trang của tài liệu.",
            details={"field": "page_number", "page_count": document.page_count},
        )
    row = positions.upsert(
        db, str(sid), str(did), body.page_number, body.zoom,
        datetime.now(timezone.utc),
    )
    result = _position_response(sid, did, row)
    db.commit()
    return result
