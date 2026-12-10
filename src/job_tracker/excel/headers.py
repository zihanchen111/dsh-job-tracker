"""表头识别：按别名映射语义字段，不依赖列顺序与列数。"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence

from ..domain.identity import to_halfwidth

ALIASES: Dict[str, List[str]] = {
    "company": ["公司", "公司名称", "企业", "企业名称", "单位", "公司名"],
    "position": ["岗位", "职位", "投递岗位", "岗位名称", "应聘岗位", "职务", "岗位/职位"],
    "status": ["流程", "状态", "当前状态", "进度", "当前进度", "进展", "结果", "求职状态", "最新状态"],
    "status_category": ["状态类别", "类别", "业务类别"],
    "applied_date": ["投递日期", "投递时间", "申请日期", "投递日", "投递"],
    "status_date": ["状态更新日期", "更新日期", "状态变更日期", "状态日期", "状态更新时间",
                    "最近更新", "最新流程更新时间", "流程更新时间"],
    "link": ["招聘链接", "链接", "官网", "投递链接", "网址", "招聘网址", "官网链接"],
    "note": ["备注", "说明", "补充", "备注信息"],
    "uid": ["记录id", "id", "编号", "唯一id", "记录编号"],
}

# 语义模糊的日期表头：既可能是投递日期，也可能是状态日期
_AMBIGUOUS_DATE = ["日期", "时间", "日期时间"]

_REQUIRED = ("company", "status")


def normalize_header(text: object) -> str:
    if text is None:
        return ""
    value = to_halfwidth(str(text)).strip().lower()
    return value.replace(" ", "").replace("\u3000", "").replace("：", "").replace(":", "")


@dataclass
class ColumnMap:
    indices: Dict[str, int] = field(default_factory=dict)
    header_row: int = 1
    date_ambiguous: bool = False
    unknown_headers: List[str] = field(default_factory=list)

    def index(self, name: str) -> Optional[int]:
        return self.indices.get(name)

    def has(self, name: str) -> bool:
        return name in self.indices

    def missing_required(self) -> List[str]:
        return [name for name in _REQUIRED if name not in self.indices]

    def describe(self) -> str:
        names = {
            "company": "公司", "position": "岗位", "status": "状态",
            "applied_date": "投递日期", "status_date": "状态更新日期",
            "link": "招聘链接", "note": "备注", "uid": "记录ID",
        }
        parts = [names[k] for k in self.indices if k in names]
        return " / ".join(parts)


def detect_columns(header_values: Sequence[object], header_row: int = 1) -> ColumnMap:
    mapping = ColumnMap(header_row=header_row)
    ambiguous_index: Optional[int] = None

    for index, raw in enumerate(header_values):
        name = normalize_header(raw)
        if not name:
            continue
        matched = None
        for field_name, aliases in ALIASES.items():
            if name in (normalize_header(a) for a in aliases):
                matched = field_name
                break
        if matched:
            # 同一语义重复出现时保留第一列
            mapping.indices.setdefault(matched, index)
            continue
        if any(name == normalize_header(a) for a in _AMBIGUOUS_DATE):
            if ambiguous_index is None:
                ambiguous_index = index
            continue
        mapping.unknown_headers.append(str(raw))

    if ambiguous_index is not None and "applied_date" not in mapping.indices:
        mapping.indices["applied_date"] = ambiguous_index
        mapping.date_ambiguous = True
        mapping.unknown_headers = [
            h for h in mapping.unknown_headers if normalize_header(h) not in _AMBIGUOUS_DATE
        ]

    return mapping
