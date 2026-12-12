"""Unit tests for unified timezone resolution and boundary calculations."""

from datetime import date, datetime, timezone
import pytest

from backend.app.core.errors import AppError
from backend.app.core.timezones import (
    day_bounds_utc,
    local_date_for,
    parse_filter_bound,
    resolve_timezone,
    week_bounds_utc,
)


def test_resolve_timezone_common_and_offsets():
    name, tz = resolve_timezone("Asia/Ho_Chi_Minh")
    assert name == "Asia/Ho_Chi_Minh"
    dt_utc = datetime(2026, 12, 10, 18, 0, tzinfo=timezone.utc)
    # 18:00 UTC is 01:00 next day in UTC+7
    assert local_date_for(dt_utc, tz) == date(2026, 12, 11)

    _, tz_utc = resolve_timezone("UTC")
    assert local_date_for(dt_utc, tz_utc) == date(2026, 12, 10)

    _, tz_off = resolve_timezone("+07:00")
    assert local_date_for(dt_utc, tz_off) == date(2026, 12, 11)


def test_resolve_timezone_invalid_raises_422():
    with pytest.raises(AppError) as exc:
        resolve_timezone("Invalid/Mars_City")
    assert exc.value.status_code == 422
    assert exc.value.code == "INVALID_TIMEZONE"


def test_day_and_week_bounds_utc():
    _, tz = resolve_timezone("Asia/Ho_Chi_Minh")
    start_utc, end_utc = day_bounds_utc(date(2026, 12, 11), tz)
    assert start_utc == datetime(2026, 12, 10, 17, 0, tzinfo=timezone.utc)
    assert end_utc == datetime(2026, 12, 11, 17, 0, tzinfo=timezone.utc)

    mon, sun, w_start, w_end = week_bounds_utc(date(2026, 12, 11), tz)  # Friday
    assert mon == date(2026, 12, 7)
    assert sun == date(2026, 12, 13)
    assert w_start == datetime(2026, 12, 6, 17, 0, tzinfo=timezone.utc)
    assert w_end == datetime(2026, 12, 13, 17, 0, tzinfo=timezone.utc)


def test_parse_filter_bound_date_vs_datetime():
    _, tz = resolve_timezone("Asia/Ho_Chi_Minh")
    lo, lo_ex = parse_filter_bound("2026-12-11", tz, is_upper=False)
    hi, hi_ex = parse_filter_bound("2026-12-11", tz, is_upper=True)
    assert lo == datetime(2026, 12, 10, 17, 0, tzinfo=timezone.utc) and lo_ex is False
    assert hi == datetime(2026, 12, 11, 17, 0, tzinfo=timezone.utc) and hi_ex is True

    with pytest.raises(AppError) as exc:
        parse_filter_bound("2026-12-11T10:00:00", tz)  # naive rejected
    assert exc.value.status_code == 422
