"""概览统计。

指标之间允许包含关系（面试阶段同时属于进行中），因此只做计数，不做互斥加总。
V2 起按业务类别统计，自定义状态也能正确计入。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from . import status as st
from .models import RecordView


@dataclass
class Stats:
    total: int = 0
    active: int = 0
    interview: int = 0
    offer: int = 0
    long_wait: int = 0


INTERVIEW_STATUSES = frozenset({st.FIRST, st.SECOND, st.THIRD})


def _category(record: RecordView) -> str:
    return record.status_category or st.category_for_code(record.status_code)


def compute(records: Iterable[RecordView]) -> Stats:
    stats = Stats()
    for record in records:
        if not record.is_present:
            continue
        stats.total += 1
        category = _category(record)
        if st.is_active_category(category):
            stats.active += 1
        if category == st.INTERVIEW:
            stats.interview += 1
        if category == st.OFFER_CAT:
            stats.offer += 1
        if record.long_wait:
            stats.long_wait += 1
    return stats
