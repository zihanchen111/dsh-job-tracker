"""数据模型：解析结果、数据库记录、界面视图。"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import List, Optional


@dataclass
class ParsedRecord:
    """Excel 单行解析结果（尚未合并进数据库）。"""

    uid: str
    company: str
    company_norm: str
    position: str
    position_norm: str
    status_code: str
    status_raw: str
    status_category: str = ""
    status_valid: bool = True
    applied_date: Optional[date] = None
    status_date: Optional[date] = None
    applied_date_invalid: bool = False
    status_date_invalid: bool = False
    row_index: int = 0
    excel_link: str = ""
    note: str = ""
    warnings: List[str] = field(default_factory=list)


@dataclass
class ParsedSheet:
    path: str
    sheet_title: str
    columns: dict
    records: List[ParsedRecord]
    warnings: List[str] = field(default_factory=list)
    empty_rows: int = 0


@dataclass
class Application:
    """applications 表的一行。"""

    id: int
    uid: str
    company: str
    company_norm: str
    position: str
    position_norm: str
    status_code: str
    status_raw: str
    status_label: str
    status_category: str
    status_valid: bool
    applied_date: Optional[date]
    status_start_date: Optional[date]
    status_date_known: bool
    row_index: int
    excel_link: str
    note: str
    first_seen_at: str
    last_synced_at: str
    is_present: bool
    created_at: str = ""
    updated_at: str = ""


@dataclass
class RecordInput:
    """挂件内新增/编辑记录时的表单数据。"""

    company: str
    position: str
    status_label: str
    status_category: str
    applied_date: Optional[date]
    last_update_date: Optional[date]
    note: str = ""
    uid: Optional[str] = None
    status_was_edited: bool = False      # 用户在表单里动过状态
    date_was_edited: bool = False        # 用户手动改过“最新流程更新时间”


@dataclass
class RecordView:
    """界面渲染用的合并视图。"""

    uid: str
    company: str
    position: str
    status_code: str
    status_raw: str
    status_valid: bool
    status_start_date: Optional[date]
    status_date_known: bool
    applied_date: Optional[date]
    waiting_days: Optional[int]
    long_wait: bool
    note: str
    link_url: str = ""
    link_status: str = ""      # verified / pending_confirm / resolving / none
    link_page_type: str = ""
    is_present: bool = True
    status_label: str = ""
    status_category: str = "other"
    last_update_date: Optional[date] = None


@dataclass
class SyncResult:
    ok: bool
    kind: str
    rows_total: int = 0
    rows_changed: int = 0
    added: int = 0
    updated: int = 0
    removed: int = 0
    status_changes: int = 0
    message: str = ""
    warnings: List[str] = field(default_factory=list)
    finished_at: str = ""
