"""生成用户可直接使用的 Excel 模板。

用法：python tools/make_template.py
"""
from __future__ import annotations

import sys
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "templates" / "实习投递记录模板.xlsx"

HEADERS = ["公司名称", "投递岗位", "当前状态", "投递日期", "状态更新日期", "招聘链接", "备注", "记录ID"]
WIDTHS = [22, 24, 12, 13, 14, 34, 26, 12]
STATUSES = ["投递中", "一面", "二面", "三面", "笔试", "被拒", "发放offer", "待入职"]

SAMPLES = [
    ["示例科技（可删除）", "算法工程师实习生", "投递中", "2026-11-20", "", "", "示例行，直接删除即可", ""],
    ["示例科技（可删除）", "产品经理实习生", "一面", "2026-11-18", "2026-12-01", "", "同一家公司可以有多条记录", ""],
    ["另一家示例公司", "数据分析实习生", "发放offer", "2026-10-09", "2026-11-28", "https://www.example.com/careers", "", ""],
]

HEADER_FILL = PatternFill("solid", fgColor="F2F5F9")
THIN = Side(style="thin", color="DDE2E8")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)


def build() -> Path:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "投递记录"

    for index, header in enumerate(HEADERS, start=1):
        cell = sheet.cell(row=1, column=index, value=header)
        cell.font = Font(bold=True, size=11, color="1F2937")
        cell.fill = HEADER_FILL
        cell.border = BORDER
        cell.alignment = Alignment(horizontal="center", vertical="center")
        sheet.column_dimensions[get_column_letter(index)].width = WIDTHS[index - 1]
    sheet.row_dimensions[1].height = 24

    for row_index, row in enumerate(SAMPLES, start=2):
        for column_index, value in enumerate(row, start=1):
            cell = sheet.cell(row=row_index, column=column_index, value=value)
            cell.border = BORDER
            cell.alignment = Alignment(vertical="center")
            if column_index in (4, 5):
                cell.number_format = "yyyy-mm-dd"

    status_validation = DataValidation(
        type="list",
        formula1='"%s"' % ",".join(STATUSES),
        allow_blank=True,
        showDropDown=False,
    )
    status_validation.error = "请从下拉列表中选择状态"
    status_validation.errorTitle = "状态不合法"
    status_validation.prompt = "选择当前招聘流程状态"
    status_validation.promptTitle = "当前状态"
    sheet.add_data_validation(status_validation)
    status_validation.add("C2:C1000")

    last_row = max(200, len(SAMPLES) + 20)
    for row in range(2, last_row + 1):
        for column in (4, 5):
            sheet.cell(row=row, column=column).number_format = "yyyy-mm-dd"

    sheet.freeze_panes = "A2"
    sheet.column_dimensions["H"].hidden = True
    sheet.sheet_view.showGridLines = True

    guide = workbook.create_sheet("使用说明")
    guide.column_dimensions["A"].width = 18
    guide.column_dimensions["B"].width = 86
    rows = [
        ("字段", "说明"),
        ("公司名称", "必填。可以写简称，程序会自动识别企业并匹配官方招聘页面。"),
        ("投递岗位", "必填。同一家公司投递多个岗位时，每行写一个岗位，分别统计。"),
        ("当前状态", "必填。点击单元格右侧下拉箭头选择：投递中 / 一面 / 二面 / 三面 / 笔试 / 被拒 / 发放offer / 待入职。"),
        ("投递日期", "建议填写。支持 2026-12-03、2026.12.03、2026/12/3、2026年12月3日。"),
        ("状态更新日期", "可选。状态变化时填当天，程序据此计算等待天数；不填则由程序自动记录变化时间。"),
        ("招聘链接", "可选。填了就以它为准；不填则程序自己联网找官方招聘页面。"),
        ("备注", "可选。只保存在本机，不会上传。"),
        ("记录ID", "隐藏列，可不理会。用于在同一岗位重新投递时保持历史记录连续。"),
        ("", ""),
        ("小提示", "把文件保存到任意位置都可以，然后在挂件「设置」里选择它即可。"),
        ("", "保存后挂件会自动刷新；如果提示文件被占用，关掉占用它的程序或等几秒。"),
    ]
    for row_index, (left, right) in enumerate(rows, start=1):
        guide.cell(row=row_index, column=1, value=left).font = Font(bold=(row_index == 1))
        cell = guide.cell(row=row_index, column=2, value=right)
        cell.alignment = Alignment(wrap_text=True, vertical="top")

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    workbook.save(OUTPUT)
    return OUTPUT


if __name__ == "__main__":
    path = build()
    print("模板已生成：%s" % path)
    sys.exit(0)
