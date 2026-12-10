"""跨端共享快照（JSON v2）。

快照只包含展示所需字段，是父母端唯一的数据来源：
- 显示名与业务类别分开；
- 两个日期（投递日期 / 最新流程更新时间）都在；
- 招聘链接随快照一起同步，保证各端一致。
"""
from __future__ import annotations

import json
from datetime import date, datetime
from typing import Dict, Iterable, List, Optional

from .. import config
from ..domain import status as st
from ..domain.models import RecordView
from ..domain.waiting import is_long_wait, waiting_days

SNAPSHOT_VERSION = 2
SNAPSHOT_FILENAME = "internship.json"
LEGACY_XLSX_FILENAME = "internship.xlsx"


def build_snapshot(views: Iterable[RecordView], generated_at: Optional[datetime] = None) -> Dict:
    stamp = (generated_at or datetime.now()).strftime("%Y-%m-%d %H:%M:%S")
    records = []
    for view in views:
        if not view.is_present:
            continue
        category = view.status_category or st.category_for_code(view.status_code)
        records.append(
            {
                "uid": view.uid,
                "company": view.company,
                "position": view.position,
                "status_code": view.status_code or "custom",
                "status_label": view.status_label or st.display_label(view.status_code, view.status_raw),
                "status_category": category,
                "applied_date": view.applied_date.isoformat() if view.applied_date else None,
                "last_update_date": (
                    view.last_update_date.isoformat()
                    if view.last_update_date
                    else (view.status_start_date.isoformat() if view.status_start_date else None)
                ),
                "note": view.note or "",
                "link_url": view.link_url or "",
                "link_status": view.link_status or "",
                "link_page_type": view.link_page_type or "",
            }
        )
    return {
        "version": SNAPSHOT_VERSION,
        "generated_at": stamp,
        "app_version": config.VERSION,
        "records": records,
    }


def encode_snapshot(payload: Dict) -> bytes:
    return json.dumps(payload, ensure_ascii=False, indent=1).encode("utf-8")


def decode_snapshot(data: bytes) -> Dict:
    payload = json.loads(data.decode("utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("共享数据格式不正确")
    version = int(payload.get("version") or 0)
    if version < 2:
        raise ValueError("共享数据版本过旧，请升级本机程序")
    if not isinstance(payload.get("records"), list):
        raise ValueError("共享数据缺少记录列表")
    return payload


def views_from_snapshot(payload: Dict, today: Optional[date] = None) -> List[RecordView]:
    today = today or date.today()
    views: List[RecordView] = []
    for item in payload.get("records", []):
        category = str(item.get("status_category") or "")
        if category not in st.CATEGORY_LABEL:
            category = st.classify_label(item.get("status_label"))
        label_text = str(item.get("status_label") or "").strip()
        code = str(item.get("status_code") or "custom")
        applied = _date(item.get("applied_date"))
        last = _date(item.get("last_update_date")) or applied
        views.append(
            RecordView(
                uid=str(item.get("uid") or ""),
                company=str(item.get("company") or ""),
                position=str(item.get("position") or ""),
                status_code=code,
                status_raw=label_text,
                status_valid=True,
                status_start_date=last,
                status_date_known=True,
                applied_date=applied,
                waiting_days=waiting_days(last, today),
                long_wait=is_long_wait(start=last, today=today, category=category),
                note=str(item.get("note") or ""),
                link_url=str(item.get("link_url") or ""),
                link_status=str(item.get("link_status") or ""),
                link_page_type=str(item.get("link_page_type") or ""),
                is_present=True,
                status_label=label_text or st.display_label(code, label_text),
                status_category=category,
                last_update_date=last,
            )
        )
    return views


def _date(value) -> Optional[date]:
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None
