"""日期解析：Excel 里既有真日期，也有 `2026.12.03` 这类文本，必须都能吃。"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from typing import Optional, Tuple

_EXCEL_EPOCH = date(1899, 12, 30)

_SEP_RE = re.compile(r"(\d{2,4})\s*[年./\-_,\s]\s*(\d{1,2})\s*[月./\-_,\s]\s*(\d{1,2})\s*日?")
_COMPACT_RE = re.compile(r"^(\d{4})(\d{2})(\d{2})$")
_MONTH_DAY_RE = re.compile(r"^(\d{1,2})\s*[./\-月]\s*(\d{1,2})\s*日?$")
_TIME_SUFFIX_RE = re.compile(r"[T\s]+\d{1,2}:\d{2}(:\d{2})?.*$")
_WEEKDAY_RE = re.compile(r"[（(]?周[一二三四五六日天][)）]?")

MIN_YEAR = 1990
MAX_YEAR = 2100


def _valid(year: int, month: int, day: int) -> Optional[date]:
    if not (MIN_YEAR <= year <= MAX_YEAR):
        return None
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _from_serial(value: float) -> Optional[date]:
    if 20000 <= value <= 80000:  # 1954 ~ 2119
        return _EXCEL_EPOCH + timedelta(days=int(value))
    return None


def parse_date_value(value: object) -> Tuple[Optional[date], bool]:
    """返回 (日期, 是否非法)。

    (None, False) 表示空值；(None, True) 表示有内容但无法解析。
    """
    if value is None:
        return None, False
    if isinstance(value, datetime):
        return value.date(), False
    if isinstance(value, date):
        return value, False
    if isinstance(value, bool):
        return None, True
    if isinstance(value, (int, float)):
        serial = _from_serial(float(value))
        if serial:
            return serial, False
        text = str(int(value))
        compact = _COMPACT_RE.match(text)
        if compact:
            return _valid(int(compact.group(1)), int(compact.group(2)), int(compact.group(3))), True
        return None, True

    text = str(value).strip()
    if not text:
        return None, False
    text = _WEEKDAY_RE.sub("", text)
    text = _TIME_SUFFIX_RE.sub("", text).strip()

    match = _SEP_RE.search(text)
    if match:
        year, month, day = (int(match.group(i)) for i in (1, 2, 3))
        if year < 100:
            year += 2000
        parsed = _valid(year, month, day)
        return parsed, parsed is None
    compact = _COMPACT_RE.match(text)
    if compact:
        parsed = _valid(int(compact.group(1)), int(compact.group(2)), int(compact.group(3)))
        return parsed, parsed is None
    month_day = _MONTH_DAY_RE.match(text)
    if month_day:
        today = date.today()
        parsed = _valid(today.year, int(month_day.group(1)), int(month_day.group(2)))
        return parsed, parsed is None
    try:
        return datetime.fromisoformat(text).date(), False
    except ValueError:
        return None, True


def format_date(value: Optional[date]) -> str:
    return value.strftime("%Y-%m-%d") if value else ""


def human_date(value: Optional[date]) -> str:
    if not value:
        return "—"
    return "%d月%d日" % (value.month, value.day)
