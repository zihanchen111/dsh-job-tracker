"""排序与筛选（纯函数，便于单测）。"""
from __future__ import annotations

from typing import Iterable, List, Optional

from . import status as st
from .models import RecordView

SORT_RECENT = "recent"
SORT_WAITING = "waiting"
SORT_COMPANY = "company"

SORT_LABELS = {
    SORT_RECENT: "最近更新",
    SORT_WAITING: "等待最久",
    SORT_COMPANY: "公司名称",
}


def _sort_key_recent(record: RecordView):
    # 长时等待优先，其次最近更新；无日期排最后
    start = record.status_start_date
    return (
        0 if record.long_wait else 1,
        -(start.toordinal()) if start else 10 ** 9,
        record.company,
    )


def _sort_key_waiting(record: RecordView):
    days = record.waiting_days
    return (-(days if days is not None else -1), record.company)


def _sort_key_company(record: RecordView):
    return (record.company, record.position)


_SORTS = {
    SORT_RECENT: _sort_key_recent,
    SORT_WAITING: _sort_key_waiting,
    SORT_COMPANY: _sort_key_company,
}


def apply_filters(
    records: Iterable[RecordView],
    status_filter: str = "全部",
    query: str = "",
    hide_ended: bool = False,
    long_wait_only: bool = False,
    include_removed: bool = False,
) -> List[RecordView]:
    text = (query or "").strip().lower()
    by_category = status_filter in st.CATEGORY_LABEL
    result = []
    for record in records:
        if not include_removed and not record.is_present:
            continue
        category = record.status_category or st.category_for_code(record.status_code)
        if hide_ended and st.is_terminal_category(category):
            continue
        if long_wait_only and not record.long_wait:
            continue
        if status_filter and status_filter not in ("全部", "", "all"):
            if by_category:
                if category != status_filter:
                    continue
            elif record.status_code != status_filter:
                continue
        if text:
            haystack = (record.company + " " + record.position).lower()
            if text not in haystack:
                continue
        result.append(record)
    return result


def sort_records(records: List[RecordView], sort_key: str = SORT_RECENT) -> List[RecordView]:
    key = _SORTS.get(sort_key, _sort_key_recent)
    return sorted(records, key=key)


def view(
    records: Iterable[RecordView],
    sort_key: str = SORT_RECENT,
    **filters,
) -> List[RecordView]:
    return sort_records(apply_filters(records, **filters), sort_key)
