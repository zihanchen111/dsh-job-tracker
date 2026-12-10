"""挂件内的记录增删改（确定性逻辑，无模型参与）。

日期规则：
- 投递日期不随状态变化自动修改；
- 最新流程更新时间只在“真实状态名变化”时自动置为今天；
- 状态没变但用户手动改了日期，按手动校正处理；
- 两个日期都必须 ≤ 今天，且更新时间不得早于投递日期。
"""
from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from datetime import date
from typing import Optional, Tuple

from ..db.database import Database
from ..db.repositories import ApplicationRepo, CustomStatusRepo, HistoryRepo, now_iso, parse_date
from ..domain import status as st
from ..domain.models import Application, RecordInput

log = logging.getLogger(__name__)


class RecordError(Exception):
    def __init__(self, message: str, field: str = ""):
        super().__init__(message)
        self.message = message
        self.field = field


@dataclass
class ChangeResult:
    ok: bool
    status_changed: bool = False
    message: str = ""
    uid: str = ""


class RecordService:
    def __init__(self, db: Database):
        self.db = db
        self.apps = ApplicationRepo(db)
        self.history = HistoryRepo(db)
        self.custom = CustomStatusRepo(db)

    # ------------------------------------------------------------ 校验

    def _normalize(
        self, data: RecordInput, today: date
    ) -> Tuple[str, str, str, date, date]:
        company = (data.company or "").strip()
        position = (data.position or "").strip()
        if not company:
            raise RecordError("公司名称不能为空", "company")
        if not position:
            raise RecordError("岗位名称不能为空", "position")
        label = (data.status_label or "").strip()
        if not label:
            raise RecordError("请选择或填写当前状态", "status")

        code, known = st.normalize_status(label)
        category = data.status_category or self.custom.category_of(label) or st.classify_label(label)
        if category not in st.CATEGORY_LABEL:
            category = st.classify_label(label)
        if known and code in st.CATEGORY_OF_CODE:
            category = st.CATEGORY_OF_CODE[code]  # 预设状态以标准类别为准

        applied = data.applied_date
        if applied is None:
            raise RecordError("请选择投递日期", "applied_date")
        if applied > today:
            raise RecordError("投递日期不能晚于今天", "applied_date")

        last = data.last_update_date
        if last is None:
            last = applied if category == st.WAITING else today
        if last > today:
            raise RecordError("最新流程更新时间不能晚于今天", "last_update")
        if last < applied:
            raise RecordError("最新流程更新时间不能早于投递日期", "last_update")

        status_code = code if known else "custom"
        return status_code, label, category, applied, last

    # ------------------------------------------------------------ 新增

    def create(self, data: RecordInput, today: Optional[date] = None) -> str:
        today = today or date.today()
        status_code, label, category, applied, last = self._normalize(data, today)
        uid = "r_" + uuid.uuid4().hex
        with self.db.lock, self.db.conn:
            app_id = self.apps.insert_manual(
                uid=uid,
                company=data.company.strip(),
                company_norm=_norm_company(data.company),
                position=data.position.strip(),
                position_norm=_norm_position(data.position),
                status_code=status_code,
                status_label=label,
                status_category=category,
                applied_date=applied,
                last_update_date=last,
                note=data.note.strip(),
                now=now_iso(),
            )
            self.history.open_segment(
                app_id, status_code, last, confidence="exact", source="manual", status_label=label
            )
            if status_code == "custom":
                self.custom.remember(label, category)
        log.info("新增记录 %s %s/%s → %s", uid, data.company, data.position, label)
        return uid

    # ------------------------------------------------------------ 修改

    def update(self, uid: str, data: RecordInput, today: Optional[date] = None) -> ChangeResult:
        today = today or date.today()
        app = self.apps.get(uid)
        if app is None:
            raise RecordError("记录不存在，可能已被删除")
        status_code, label, category, applied, last = self._normalize(data, today)

        old_label = app.status_label or st.display_label(app.status_code, app.status_raw)
        status_changed = label != old_label
        old_start = app.status_start_date

        if status_changed:
            new_start = last
        elif data.date_was_edited and last != old_start:
            new_start = last
        else:
            new_start = old_start or applied

        if new_start is None:
            new_start = last

        with self.db.lock, self.db.conn:
            self.apps.save_manual(
                app.id,
                company=data.company.strip(),
                company_norm=_norm_company(data.company),
                position=data.position.strip(),
                position_norm=_norm_position(data.position),
                status_code=status_code,
                status_label=label,
                status_category=category,
                applied_date=applied,
                last_update_date=new_start,
                note=data.note.strip(),
                now=now_iso(),
            )
            if status_changed:
                self.history.close_open(app.id, new_start)
                self.history.open_segment(
                    app.id, status_code, new_start,
                    confidence="exact", source="manual", status_label=label,
                )
            elif new_start != old_start:
                self.history.set_open_start(app.id, new_start)
            if status_code == "custom":
                self.custom.remember(label, category)

        log.info(
            "更新记录 %s 状态=%s（%s）时间=%s 变化=%s",
            uid, label, category, new_start, status_changed,
        )
        return ChangeResult(ok=True, status_changed=status_changed, uid=uid,
                            message="状态已更新" if status_changed else "已保存")

    # ------------------------------------------------------------ 删除

    def delete(self, uid: str) -> None:
        app = self.apps.get(uid)
        if app is None:
            raise RecordError("记录不存在")
        self.db.backup()
        with self.db.lock, self.db.conn:
            self.apps.delete(app.id)
        log.info("删除记录 %s %s/%s", uid, app.company, app.position)

    # ------------------------------------------------------------ 读取

    def get(self, uid: str) -> Optional[Application]:
        return self.apps.get(uid)

    def custom_labels(self):
        return self.custom.list()


def _norm_company(text: str) -> str:
    from ..domain.identity import normalize_company

    return normalize_company(text)


def _norm_position(text: str) -> str:
    from ..domain.identity import normalize_position

    return normalize_position(text)
