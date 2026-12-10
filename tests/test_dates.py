from datetime import date

import pytest

from job_tracker.excel.dates import parse_date_value


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("2026.12.03", date(2026, 12, 3)),
        ("2026-12-3", date(2026, 12, 3)),
        ("2026/12/03", date(2026, 12, 3)),
        ("2026年12月3日", date(2026, 12, 3)),
        ("20261203", date(2026, 12, 3)),
        ("26.12.3", date(2026, 12, 3)),
        ("2026-12-03 18:30", date(2026, 12, 3)),
        ("2026-12-03T18:30:00", date(2026, 12, 3)),
        ("2026-12-03（周四）", date(2026, 12, 3)),
        (46023, date(2026, 1, 1)),
    ],
)
def test_parse_common_formats(raw, expected):
    parsed, invalid = parse_date_value(raw)
    assert invalid is False
    assert parsed == expected


def test_parse_datetime_objects():
    from datetime import datetime

    assert parse_date_value(datetime(2026, 3, 5, 9, 30)) == (date(2026, 3, 5), False)
    assert parse_date_value(date(2026, 3, 5)) == (date(2026, 3, 5), False)


@pytest.mark.parametrize("raw", ["2026.13.45", "2026-02-30", "abc", "2026年", "13/45"])
def test_parse_invalid_marks_flag(raw):
    parsed, invalid = parse_date_value(raw)
    assert parsed is None
    assert invalid is True


def test_parse_empty_is_not_invalid():
    assert parse_date_value(None) == (None, False)
    assert parse_date_value("") == (None, False)
    assert parse_date_value("   ") == (None, False)


def test_parse_out_of_range_year():
    parsed, invalid = parse_date_value("1899-01-01")
    assert parsed is None
    assert invalid is True


def test_month_day_uses_current_year():
    parsed, invalid = parse_date_value("3/5")
    assert invalid is False
    assert parsed.year == date.today().year
