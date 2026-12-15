from datetime import timezone
from types import SimpleNamespace
from ..sessions.session_rules import compute_durations
from ...core.errors import AppError

def invalid():
    raise AppError("REPORT_DATA_INVALID", "Dữ liệu phiên chưa nhất quán để lập báo cáo.", 409)

def utc(value):
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)

def millis(start, end):
    return int((end - start).total_seconds() * 1000)

def union(ranges):
    merged = []
    for start, end in sorted(ranges):
        if end < start:
            invalid()
        if end == start:
            continue
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        else:
            merged.append((start, end))
    return merged

def duration(ranges):
    return sum(millis(a, b) for a, b in union(ranges))

def intersect(left, right):
    return union([(max(a, c), min(b, d)) for a, b in left for c, d in right
                  if max(a, c) < min(b, d)])

def bounded(ranges, start, end):
    cleaned = []
    for a, b in ranges:
        a, b = utc(a), utc(b)
        if b < a:
            invalid()
        if start is not None and max(a, start) < min(b, end):
            cleaned.append((max(a, start), min(b, end)))
    return union(cleaned)

def time_summary(session, intervals, now):
    now = utc(now)
    start = utc(session.started_at) if session.started_at else None
    final = session.status in ("completed", "cancelled")
    end = utc(session.ended_at) if session.ended_at else now
    if (final and session.ended_at is None) or end > now or (start and end < start):
        invalid()
    if not final and session.ended_at is not None:
        invalid()
    normalized = []
    previous = None
    for item in sorted(intervals, key=lambda i: utc(i.started_at)):
        a = utc(item.started_at)
        b = utc(item.ended_at) if item.ended_at else end
        if (start is None or a < start or b < a or b > end or a > end
                or item.kind not in ("active", "paused", "break", "calibration")
                or (previous is not None and a < previous)):
            invalid()
        normalized.append(SimpleNamespace(kind=item.kind, started_at=a, ended_at=b))
        previous = b
    active, paused, rest = compute_durations(normalized, end)
    elapsed = millis(start, end) if start else 0
    calibration=sum(millis(i.started_at,i.ended_at) for i in normalized if i.kind=="calibration")
    summary = dict(elapsed_ms=elapsed, active_ms=active, paused_ms=paused, break_ms=rest,
                   unaccounted_ms=elapsed-active-paused-rest-calibration, calibration_ms=calibration if any(i.kind=="calibration" for i in normalized) else None,
                   observed_ms=None, unknown_ms=None)
    return summary, normalized, end, start

def ratio(n, d):
    if n < 0 or d < 0 or n > d:
        invalid()
    return n / d if d else None
