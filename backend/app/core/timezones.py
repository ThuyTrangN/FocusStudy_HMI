"""FocusStudy Unified Timezone and Date Boundary Utilities.

Provides consistent timezone resolution and UTC/local day-boundary calculations
across Dashboard statistics, Session History date filtering, and Reports.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone, tzinfo
import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .errors import AppError

DEFAULT_STATS_TIMEZONE = "Asia/Ho_Chi_Minh"

# Built-in fixed-offset fallbacks when OS/tzdata ZoneInfo database is absent (e.g. minimal Windows venvs)
_FALLBACK_ZONES: dict[str, tzinfo] = {
    "UTC": timezone.utc,
    "ETC/UTC": timezone.utc,
    "Z": timezone.utc,
    "GMT": timezone.utc,
    "ASIA/HO_CHI_MINH": timezone(timedelta(hours=7), name="Asia/Ho_Chi_Minh"),
    "ASIA/SAIGON": timezone(timedelta(hours=7), name="Asia/Ho_Chi_Minh"),
    "ASIA/BANGKOK": timezone(timedelta(hours=7), name="Asia/Bangkok"),
    "ASIA/JAKARTA": timezone(timedelta(hours=7), name="Asia/Jakarta"),
    "ASIA/SINGAPORE": timezone(timedelta(hours=8), name="Asia/Singapore"),
    "ASIA/TOKYO": timezone(timedelta(hours=9), name="Asia/Tokyo"),
    "ASIA/SEOUL": timezone(timedelta(hours=9), name="Asia/Seoul"),
}

_OFFSET_RE = re.compile(r"^(?:UTC|GMT)?([+-])(\d{1,2})(?::?(\d{2}))?$", re.IGNORECASE)
_DATE_ONLY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def resolve_timezone(
    tz_name: str | None = None,
    *,
    default: str = DEFAULT_STATS_TIMEZONE,
) -> tuple[str, tzinfo]:
    """Resolve an IANA timezone name or fixed offset string to (canonical_name, tzinfo).

    Raises 422 INVALID_TIMEZONE for unknown or malformed timezone identifiers.
    """
    raw = (tz_name or default).strip()
    if not raw:
        raw = default

    upper = raw.upper()
    if upper in ("UTC", "ETC/UTC", "Z", "GMT"):
        return "UTC", timezone.utc

    match = _OFFSET_RE.match(raw)
    if match:
        sign = 1 if match.group(1) == "+" else -1
        hours = int(match.group(2))
        minutes = int(match.group(3) or 0)
        if hours > 14 or minutes >= 60 or (hours == 14 and minutes > 0):
            raise AppError(
                code="INVALID_TIMEZONE",
                message="Múi giờ không hợp lệ.",
                status_code=422,
                details={"timezone": raw},
            )
        offset = timedelta(hours=hours, minutes=minutes) * sign
        label = f"{match.group(1)}{hours:02d}:{minutes:02d}"
        return label, timezone(offset, name=label)

    try:
        return raw, ZoneInfo(raw)
    except (ZoneInfoNotFoundError, ValueError, KeyError):
        fallback = _FALLBACK_ZONES.get(upper)
        if fallback is not None:
            return raw, fallback
        raise AppError(
            code="INVALID_TIMEZONE",
            message="Múi giờ không hợp lệ.",
            status_code=422,
            details={"timezone": raw},
        ) from None


def ensure_utc(dt: datetime) -> datetime:
    """Normalize a datetime (naive SQLite timestamp or aware) to UTC."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def utc_now() -> datetime:
    """Return current UTC-aware datetime."""
    return datetime.now(timezone.utc)


def local_date_for(dt: datetime, tz: tzinfo) -> date:
    """Return the calendar date in `tz` corresponding to `dt`."""
    return ensure_utc(dt).astimezone(tz).date()


def day_bounds_utc(local_day: date, tz: tzinfo) -> tuple[datetime, datetime]:
    """Return [start_utc, end_utc) covering the full local calendar day in `tz`."""
    local_start = datetime(local_day.year, local_day.month, local_day.day, 0, 0, 0, tzinfo=tz)
    next_day = local_day + timedelta(days=1)
    local_end = datetime(next_day.year, next_day.month, next_day.day, 0, 0, 0, tzinfo=tz)
    return local_start.astimezone(timezone.utc), local_end.astimezone(timezone.utc)


def week_bounds_utc(local_day: date, tz: tzinfo) -> tuple[date, date, datetime, datetime]:
    """Return (monday_date, sunday_date, week_start_utc, week_end_utc_exclusive) in `tz`."""
    monday = local_day - timedelta(days=local_day.weekday())
    sunday = monday + timedelta(days=6)
    start_utc, _ = day_bounds_utc(monday, tz)
    _, end_utc = day_bounds_utc(sunday, tz)
    return monday, sunday, start_utc, end_utc


def parse_filter_bound(raw: str, tz: tzinfo, *, is_upper: bool = False) -> tuple[datetime, bool]:
    """Parse a filter date (`YYYY-MM-DD`) or ISO datetime into `(utc_dt, is_exclusive)`.

    - Date-only `YYYY-MM-DD`: lower bound is inclusive `00:00` in `tz`; upper bound is
      exclusive `next_day 00:00` in `tz`.
    - Full ISO datetime: requires explicit timezone offset (or `Z`); returned as inclusive
      UTC bound (`is_exclusive=False`).
    """
    text_val = raw.strip()
    if _DATE_ONLY_RE.match(text_val):
        try:
            d = date.fromisoformat(text_val)
        except ValueError as exc:
            raise AppError(
                code="INVALID_FILTER",
                message="Ngày lọc không hợp lệ.",
                status_code=422,
                details={"value": raw},
            ) from exc
        start_utc, end_utc = day_bounds_utc(d, tz)
        return (end_utc, True) if is_upper else (start_utc, False)

    try:
        iso_text = text_val[:-1] + "+00:00" if text_val.endswith("Z") else text_val
        parsed = datetime.fromisoformat(iso_text)
    except ValueError as exc:
        raise AppError(
            code="INVALID_FILTER",
            message="Mốc thời gian lọc không hợp lệ.",
            status_code=422,
            details={"value": raw},
        ) from exc

    if parsed.tzinfo is None:
        raise AppError(
            code="INVALID_FILTER",
            message="Mốc thời gian phải có múi giờ (ví dụ Z hoặc +07:00).",
            status_code=422,
            details={"value": raw},
        )
    return parsed.astimezone(timezone.utc), False
