"""把数据库行合并成界面视图（等待天数、链接状态、待确认标记）。"""
from __future__ import annotations

from datetime import date
from typing import Dict, Iterable, List, Optional

from ..db.repositories import parse_date
from ..domain import status as st
from ..domain.models import Application, RecordView
from ..domain.waiting import is_long_wait, waiting_days


def build_views(
    applications: Iterable[Application],
    links: Optional[Dict[str, Dict[str, object]]] = None,
    overrides: Optional[Dict[int, Dict[str, str]]] = None,
    today: Optional[date] = None,
) -> List[RecordView]:
    today = today or date.today()
    links = links or {}
    overrides = overrides or {}
    views: List[RecordView] = []
    for app in applications:
        override = overrides.get(app.id, {})
        applied_date = parse_date(override.get("applied_date")) or app.applied_date
        last_update = parse_date(override.get("status_start_date")) or app.status_start_date
        cached = links.get(app.company_norm, {})
        link_url = override.get("link_url") or (
            cached.get("url") if cached.get("status") == "verified" else ""
        )
        link_status = ""
        if override.get("link_url"):
            link_status = "verified"
        elif cached:
            link_status = str(cached.get("status") or "")
        elif app.excel_link:
            link_url = app.excel_link
            link_status = "verified"

        category = app.status_category or st.category_of(app.status_label, app.status_code)
        label_text = app.status_label or st.display_label(app.status_code, app.status_raw)
        days = waiting_days(last_update, today)
        views.append(
            RecordView(
                uid=app.uid,
                company=app.company,
                position=app.position,
                status_code=app.status_code,
                status_raw=app.status_raw,
                status_valid=app.status_valid,
                status_start_date=last_update,
                status_date_known=app.status_date_known,
                applied_date=applied_date,
                waiting_days=days,
                long_wait=is_long_wait(start=last_update, today=today, category=category),
                note=app.note,
                link_url=link_url or "",
                link_status=link_status,
                link_page_type=str(cached.get("page_type") or ""),
                is_present=app.is_present,
                status_label=label_text,
                status_category=category,
                last_update_date=last_update,
            )
        )
    return views
