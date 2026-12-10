"""Excel 只读解析：容错、带警告、绝不修改用户文件。"""
from __future__ import annotations

import zipfile
from pathlib import Path
from typing import List, Optional, Tuple

from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from ..domain import status as st
from ..domain.identity import clean_display, make_uid, normalize_company, normalize_position
from ..domain.models import ParsedRecord, ParsedSheet
from .dates import parse_date_value
from .headers import ColumnMap, detect_columns

MAX_HEADER_SCAN = 6
VALID_SUFFIXES = (".xlsx", ".xlsm")


class ExcelFormatError(Exception):
    """文件结构无法识别。"""


class ExcelBusyError(Exception):
    """文件被占用或暂时不可读。"""


def _cell_link(cell) -> str:
    hyperlink = getattr(cell, "hyperlink", None)
    if hyperlink is None:
        return ""
    target = getattr(hyperlink, "target", None) or getattr(hyperlink, "location", None)
    if target:
        return str(target).strip()
    if isinstance(hyperlink, str):
        return hyperlink.strip()
    return ""


def _value(row: Tuple[object, ...], index: Optional[int]) -> object:
    if index is None or index >= len(row):
        return None
    cell = row[index]
    if cell is None:
        return None
    return getattr(cell, "value", cell)


def open_workbook(path: Path):
    if path.suffix.lower() not in VALID_SUFFIXES:
        raise ExcelFormatError("仅支持 .xlsx / .xlsm 文件（当前为 %s）" % path.suffix)
    if not path.exists():
        raise FileNotFoundError(str(path))
    try:
        # 不用 read_only：只读模式拿不到单元格超链接，而链接列是核心字段之一
        return load_workbook(str(path), data_only=True, keep_links=True)
    except PermissionError as exc:
        raise ExcelBusyError("文件被其他程序占用") from exc
    except (InvalidFileException, zipfile.BadZipFile, KeyError) as exc:
        raise ExcelFormatError("文件格式无法识别，请确认是有效的 Excel 文件") from exc


def _find_header(rows: List[Tuple[object, ...]]) -> Tuple[int, ColumnMap]:
    best: Optional[Tuple[int, ColumnMap]] = None
    for offset, row in enumerate(rows[:MAX_HEADER_SCAN]):
        values = [getattr(cell, "value", cell) for cell in row]
        if not any(v not in (None, "") for v in values):
            continue
        mapping = detect_columns(values, header_row=offset + 1)
        if not mapping.missing_required():
            return offset + 1, mapping
        if "company" in mapping.indices and best is None:
            best = (offset + 1, mapping)
    raise ExcelFormatError(
        "未找到必需的表头「公司」和「流程/状态」，请检查第一行是否为表头"
    )


def _build_record(
    row: Tuple[object, ...],
    mapping: ColumnMap,
    row_number: int,
    warnings_out: List[str],
) -> Optional[ParsedRecord]:
    company = clean_display(_value(row, mapping.index("company")))
    position = clean_display(_value(row, mapping.index("position")))
    if not company and not position:
        return None
    warnings: List[str] = []
    if not company:
        warnings_out.append("第 %d 行缺少公司名称，已跳过" % row_number)
        return None

    raw_status = _value(row, mapping.index("status"))
    status_text = clean_display(raw_status)
    status_code, status_valid = st.normalize_status(status_text)
    category_text = clean_display(_value(row, mapping.index("status_category")))
    category = _category_from_text(category_text) or st.category_of(status_text, status_code)
    if not status_valid and status_text:
        # V2：Excel 里出现的非预设状态按自定义状态导入，不再标“待确认”
        status_code = "custom"
        status_valid = True
        warnings.append(
            "第 %d 行状态「%s」按自定义状态导入（类别：%s）"
            % (row_number, status_text, st.category_label(category))
        )

    applied_raw = _value(row, mapping.index("applied_date"))
    applied_date, applied_invalid = parse_date_value(applied_raw)
    status_raw = _value(row, mapping.index("status_date"))
    status_date, status_invalid = parse_date_value(status_raw)

    if mapping.date_ambiguous and applied_date and status_code != st.APPLIED and not status_date:
        # 语义模糊的「日期」列：非投递中状态下按「最近状态变化日期」使用
        status_date = applied_date

    if applied_invalid:
        warnings.append("第 %d 行投递日期无法识别：%s" % (row_number, applied_raw))
    if status_invalid:
        warnings.append("第 %d 行状态更新日期无法识别：%s" % (row_number, status_raw))
    if not status_valid:
        warnings.append("第 %d 行状态「%s」无法识别" % (row_number, status_text))
    if not position:
        warnings.append("第 %d 行缺少岗位名称" % row_number)

    uid_cell = _value(row, mapping.index("uid"))
    uid_text = clean_display(uid_cell)
    uid = uid_text or make_uid(company, position)

    link_index = mapping.index("link")
    link = _cell_link(row[link_index]) if link_index is not None and link_index < len(row) else ""
    if not link:
        link = clean_display(_value(row, link_index))

    return ParsedRecord(
        uid=uid,
        company=company,
        company_norm=normalize_company(company),
        position=position,
        position_norm=normalize_position(position),
        status_code=status_code,
        status_raw=status_text,
        status_category=category,
        status_valid=status_valid,
        applied_date=applied_date,
        status_date=status_date,
        applied_date_invalid=applied_invalid,
        status_date_invalid=status_invalid,
        row_index=row_number,
        excel_link=link,
        note=clean_display(_value(row, mapping.index("note"))),
        warnings=warnings,
    )


def _category_from_text(text: str) -> str:
    """把「状态类别」列的中文名映射回内部类别。"""
    if not text:
        return ""
    for key, label in st.CATEGORY_LABEL.items():
        if text.strip() == label:
            return key
    return ""


def read_sheet(path: Path) -> ParsedSheet:
    """读取 workbook 的第一个工作表。"""
    path = Path(path)
    workbook = open_workbook(path)
    try:
        if not workbook.worksheets:
            raise ExcelFormatError("工作簿里没有工作表")
        sheet = workbook.worksheets[0]
        # 先记下真实行数：openpyxl 在迭代时会为空行创建单元格，导致 max_row 变大
        max_row = sheet.max_row

        preview = []
        for row in sheet.iter_rows(min_row=1, max_row=min(MAX_HEADER_SCAN, max_row)):
            preview.append(row)
        header_row, mapping = _find_header(preview)

        max_col = max(mapping.indices.values()) + 1 if mapping.indices else 1
        records: List[ParsedRecord] = []
        warnings: List[str] = []
        empty_rows = 0
        duplicates = 0
        seen = {}

        for row_number, row in enumerate(
            sheet.iter_rows(min_row=header_row + 1, max_row=max_row, max_col=max_col),
            start=header_row + 1,
        ):
            values = [getattr(cell, "value", cell) for cell in row]
            if not any(v not in (None, "") for v in values):
                empty_rows += 1
                continue
            record = _build_record(row, mapping, row_number, warnings)
            if record is None:
                continue
            if record.uid in seen:
                duplicates += 1
                continue
            seen[record.uid] = row_number
            warnings.extend(record.warnings)
            records.append(record)

        if duplicates:
            warnings.insert(
                0,
                "有 %d 行「公司+岗位」与前面的行重复，已合并为 %d 条记录；"
                "若要分别跟踪，请让岗位名称不同" % (duplicates, len(records)),
            )
        if mapping.unknown_headers:
            warnings.append("未识别的列：" + "、".join(mapping.unknown_headers))

        return ParsedSheet(
            path=str(path),
            sheet_title=sheet.title,
            columns={
                "indices": dict(mapping.indices),
                "date_ambiguous": mapping.date_ambiguous,
                "header_row": header_row,
                "describe": mapping.describe(),
            },
            records=records,
            warnings=warnings,
            empty_rows=empty_rows,
        )
    finally:
        try:
            workbook.close()
        except Exception:  # noqa: BLE001
            pass
