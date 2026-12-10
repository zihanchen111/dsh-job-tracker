"""把当前记录导出为 Excel（备份 / 旧版父母端兼容镜像 / 手动导出）。"""
from __future__ import annotations

import io
from datetime import date
from typing import Iterable, Optional

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from ..domain import status as st
from ..domain.models import RecordView

HEADERS = [
    "公司名称", "投递岗位", "当前状态", "状态类别",
    "投递日期", "最新流程更新时间", "招聘链接", "备注", "记录ID",
]
WIDTHS = [22, 24, 14, 16, 13, 18, 34, 26, 14]


def export_bytes(views: Iterable[RecordView]) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "投递记录"
    for index, header in enumerate(HEADERS, start=1):
        cell = sheet.cell(row=1, column=index, value=header)
        cell.font = Font(bold=True, size=11)
        cell.fill = PatternFill("solid", fgColor="F2F5F9")
        cell.alignment = Alignment(horizontal="center", vertical="center")
        sheet.column_dimensions[get_column_letter(index)].width = WIDTHS[index - 1]
    sheet.freeze_panes = "A2"

    row_index = 2
    for view in views:
        if not view.is_present:
            continue
        category = view.status_category or st.category_for_code(view.status_code)
        sheet.cell(row=row_index, column=1, value=view.company)
        sheet.cell(row=row_index, column=2, value=view.position)
        sheet.cell(row=row_index, column=3, value=view.status_label or st.display_label(view.status_code, view.status_raw))
        sheet.cell(row=row_index, column=4, value=st.category_label(category))
        sheet.cell(row=row_index, column=5, value=_date(view.applied_date))
        sheet.cell(row=row_index, column=6, value=_date(view.last_update_date or view.status_start_date))
        sheet.cell(row=row_index, column=7, value=view.link_url)
        sheet.cell(row=row_index, column=8, value=view.note)
        sheet.cell(row=row_index, column=9, value=view.uid)
        for column in (5, 6):
            sheet.cell(row=row_index, column=column).number_format = "yyyy-mm-dd"
        row_index += 1

    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def export_to_file(views: Iterable[RecordView], path) -> str:
    data = export_bytes(views)
    with open(str(path), "wb") as handle:
        handle.write(data)
    return str(path)


def _date(value: Optional[date]) -> str:
    return value.isoformat() if value else ""
