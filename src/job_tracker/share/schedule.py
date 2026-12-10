"""订阅端的时间计算：每天 19:00 拉一次，启动补拉，失败重试。

全部是纯函数，方便单测。
"""
from __future__ import annotations

from datetime import datetime, time, timedelta
from typing import Optional, Tuple

DEFAULT_TARGET = "19:00"


def parse_time(text: str) -> Tuple[int, int]:
    try:
        hour_text, minute_text = str(text).strip().split(":")
        hour, minute = int(hour_text), int(minute_text)
    except (ValueError, AttributeError):
        return 19, 0
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        return 19, 0
    return hour, minute


def today_target(now: datetime, target: str = DEFAULT_TARGET) -> datetime:
    hour, minute = parse_time(target)
    return now.replace(hour=hour, minute=minute, second=0, microsecond=0)


def is_due(now: datetime, last_fetch: Optional[datetime], target: str = DEFAULT_TARGET) -> bool:
    """到点未拉取返回 True。

    - 从没拉过 → True
    - 今天的目标时刻已过，且最后一次拉取早于它 → True
    - 今天的目标时刻还没到，但最后一次是昨天或更早 → True（启动补拉）
    """
    if last_fetch is None:
        return True
    target_today = today_target(now, target)
    if last_fetch >= target_today:
        return False
    if now >= target_today:
        return True
    return last_fetch.date() < now.date()


def next_due(now: datetime, last_fetch: Optional[datetime], target: str = DEFAULT_TARGET) -> datetime:
    target_today = today_target(now, target)
    if last_fetch is not None and last_fetch >= target_today:
        return target_today + timedelta(days=1)
    if now < target_today:
        return target_today
    if last_fetch is None or last_fetch < target_today:
        return now
    return target_today + timedelta(days=1)


def should_fetch_on_start(
    now: datetime, last_fetch: Optional[datetime], target: str = DEFAULT_TARGET
) -> bool:
    return is_due(now, last_fetch, target)


def parse_stamp(value: str) -> Optional[datetime]:
    if not value:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(str(value)[:19], fmt)
        except ValueError:
            continue
    return None
