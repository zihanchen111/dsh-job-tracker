"""等待天数与「长时等待」判定。

全部是纯函数，日期计算不允许有任何模型或网络参与。
"""
from __future__ import annotations

from datetime import date
from typing import Optional

from ..config import LONG_WAIT_THRESHOLD
from . import status as st


def resolve_today(today: Optional[date] = None) -> date:
    return today or date.today()


def waiting_days(start: Optional[date], today: Optional[date] = None) -> Optional[int]:
    """状态已持续的自然日天数；起点为空时返回 None。"""
    if start is None:
        return None
    return (resolve_today(today) - start).days


def is_long_wait(
    status_code: str = "",
    start: Optional[date] = None,
    today: Optional[date] = None,
    threshold: int = LONG_WAIT_THRESHOLD,
    category: str = "",
) -> bool:
    """按业务类别判断：已结束 / 已获 Offer 永不触发长时等待。"""
    if category:
        if st.is_terminal_category(category):
            return False
    elif status_code:
        if st.is_terminal(status_code) or st.is_terminal_category(st.category_for_code(status_code)):
            return False
    days = waiting_days(start, today)
    return days is not None and days >= threshold


def human_recency(start: Optional[date], today: Optional[date] = None) -> str:
    """「更新于 N 天前」这类展示文案。"""
    days = waiting_days(start, today)
    if days is None:
        return "更新日期未知"
    if days <= 0:
        return "今天更新"
    if days == 1:
        return "昨天更新"
    return "更新于 %d 天前" % days
