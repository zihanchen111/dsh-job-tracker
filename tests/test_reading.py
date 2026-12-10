import pytest

from job_tracker.excel.reader import ExcelFormatError, read_sheet


def test_read_real_shape_four_columns(xlsx_factory):
    path = xlsx_factory(
        [["星海智能", "算法工程师", "投递中", "2026.12.03"]],
    )
    sheet = read_sheet(path)
    assert len(sheet.records) == 1
    record = sheet.records[0]
    assert record.company == "星海智能"
    assert record.position == "算法工程师"
    assert record.status_code == "applied"
    assert record.applied_date.isoformat() == "2026-12-03"
    assert record.row_index == 2


def test_empty_rows_are_skipped(xlsx_factory):
    path = xlsx_factory(
        [
            ["A公司", "后端", "投递中", "2026-12-01"],
            [None, None, None, None],
            ["B公司", "前端", "一面", "2026-11-01"],
        ]
    )
    sheet = read_sheet(path)
    assert len(sheet.records) == 2
    assert sheet.empty_rows == 1


def test_row_without_company_is_skipped(xlsx_factory):
    path = xlsx_factory([["", "算法", "投递中", "2026-12-01"]])
    sheet = read_sheet(path)
    assert sheet.records == []
    assert any("缺少公司名称" in warning for warning in sheet.warnings)


def test_invalid_date_and_status_are_flagged_not_dropped(xlsx_factory):
    path = xlsx_factory([["C公司", "算法", "已投👇", "2026.13.45"]])
    sheet = read_sheet(path)
    record = sheet.records[0]
    assert record.status_valid is True
    assert record.status_code == "custom"
    assert record.applied_date is None
    assert record.applied_date_invalid is True
    assert any("自定义状态" in warning for warning in sheet.warnings)


def test_duplicate_company_position_is_merged(xlsx_factory):
    path = xlsx_factory(
        [
            ["A公司", "后端", "投递中", "2026-12-01"],
            ["A 公司", "后端", "一面", "2026-12-02"],
        ]
    )
    sheet = read_sheet(path)
    assert len(sheet.records) == 1
    assert any("重复" in warning and "合并" in warning for warning in sheet.warnings)


def test_many_duplicate_rows_get_summary_warning(xlsx_factory):
    rows = [
        ["星海智能", "算法工程师", "投递中", "2026-12-%02d" % (day + 1)]
        for day in range(17)
    ]
    path = xlsx_factory(rows)
    sheet = read_sheet(path)
    assert len(sheet.records) == 1
    assert any("16 行" in warning and "重复" in warning for warning in sheet.warnings)


def test_same_company_multiple_positions_are_independent(xlsx_factory):
    path = xlsx_factory(
        [
            ["A公司", "后端", "投递中", "2026-12-01"],
            ["A公司", "算法", "一面", "2026-11-20"],
        ]
    )
    sheet = read_sheet(path)
    assert len(sheet.records) == 2
    assert sheet.records[0].uid != sheet.records[1].uid


def test_hyperlink_cell_is_extracted(xlsx_factory):
    def add_link(sheet):
        sheet.cell(row=2, column=4, value="招聘页")
        sheet.cell(row=2, column=4).hyperlink = "https://www.example.com/campus"

    path = xlsx_factory(
        [["A公司", "后端", "投递中", "2026-12-01"]],
        headers=("公司", "岗位", "流程", "招聘链接"),
        extra=add_link,
    )
    sheet = read_sheet(path)
    assert sheet.records[0].excel_link == "https://www.example.com/campus"


def test_ambiguous_date_column_drives_status_start(xlsx_factory):
    path = xlsx_factory(
        [["A公司", "后端", "一面", "2026-11-01"]],
        headers=("公司", "岗位", "流程", "日期"),
    )
    sheet = read_sheet(path)
    record = sheet.records[0]
    assert record.applied_date.isoformat() == "2026-11-01"
    assert record.status_date.isoformat() == "2026-11-01"


def test_missing_headers_raise(tmp_path):
    from openpyxl import Workbook

    workbook = Workbook()
    workbook.active.append(["随便", "写点"])
    path = tmp_path / "bad.xlsx"
    workbook.save(path)
    with pytest.raises(ExcelFormatError):
        read_sheet(path)


def test_unsupported_suffix(tmp_path):
    path = tmp_path / "旧格式.xls"
    path.write_bytes(b"legacy")
    with pytest.raises(ExcelFormatError):
        read_sheet(path)


def test_uid_column_is_used_when_present(xlsx_factory):
    path = xlsx_factory(
        [["A公司", "后端", "投递中", "2026-12-01", "fixed-id-123"]],
        headers=("公司", "岗位", "流程", "投递日期", "记录ID"),
    )
    sheet = read_sheet(path)
    assert sheet.records[0].uid == "fixed-id-123"

