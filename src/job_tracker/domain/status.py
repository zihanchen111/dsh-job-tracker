"""状态体系：预设状态 + 自定义状态的显示名与内部类别。

设计要点（V2）：
- 显示名（status_label）与业务类别（status_category）分开存储；
- 预设状态沿用原有配色，自定义状态按类别取色；
- 归类完全确定性，不调用大模型。
"""
from __future__ import annotations

import re
from typing import Dict, Optional, Tuple

APPLIED = "applied"
FIRST = "first"
SECOND = "second"
THIRD = "third"
TEST = "test"
REJECTED = "rejected"
OFFER = "offer"
ONBOARDING = "onboarding"
UNKNOWN = "unknown"

# 展示文案（被拒按需求显示为「未通过」，但库内状态码始终是 rejected）
STATUS_LABEL: Dict[str, str] = {
    APPLIED: "投递中",
    FIRST: "一面",
    SECOND: "二面",
    THIRD: "三面",
    TEST: "笔试",
    REJECTED: "未通过",
    OFFER: "发放offer",
    ONBOARDING: "待入职",
    UNKNOWN: "状态待确认",
}

STATUS_DB_LABEL: Dict[str, str] = dict(STATUS_LABEL, **{REJECTED: "被拒"})

STATUS_ORDER = [APPLIED, FIRST, SECOND, THIRD, TEST, OFFER, ONBOARDING, REJECTED]

TERMINAL_STATUSES = frozenset({REJECTED, OFFER})

FILTER_STATUSES = [APPLIED, FIRST, SECOND, THIRD, TEST, OFFER, REJECTED]

STATUS_COLORS: Dict[str, Tuple[str, str]] = {
    APPLIED: ("#E8F1FB", "#3B82C4"),
    FIRST: ("#E6F7EE", "#3FA97A"),
    SECOND: ("#EFEAFB", "#7A66C9"),
    THIRD: ("#EDE9FE", "#6D5BD0"),
    TEST: ("#EAF2F8", "#4A7EA8"),
    OFFER: ("#E3F7EF", "#1F9E6E"),
    REJECTED: ("#F2F3F5", "#8A9099"),
    ONBOARDING: ("#E7F4F8", "#2E8CA8"),
    UNKNOWN: ("#F4F1EA", "#9A8A66"),
}

LONG_WAIT_COLORS = ("#FBEFD6", "#B5811F")

# ---------------------------------------------------------------- 业务类别

WAITING = "waiting"
TEST_CAT = "test"
INTERVIEW = "interview"
APPROVAL = "approval"
OFFER_CAT = "offer"
ENDED = "ended"
OTHER = "other"

CATEGORY_ORDER = [WAITING, TEST_CAT, INTERVIEW, APPROVAL, OFFER_CAT, OTHER, ENDED]

CATEGORY_LABEL: Dict[str, str] = {
    WAITING: "等待阶段",
    TEST_CAT: "笔试阶段",
    INTERVIEW: "面试阶段",
    APPROVAL: "流程审批阶段",
    OFFER_CAT: "已获得 Offer",
    ENDED: "已结束流程",
    OTHER: "其他进行中阶段",
}

CATEGORY_COLORS: Dict[str, Tuple[str, str]] = {
    WAITING: ("#E8F1FB", "#3B82C4"),
    TEST_CAT: ("#EAF2F8", "#4A7EA8"),
    INTERVIEW: ("#E6F7EE", "#3FA97A"),
    APPROVAL: ("#FDF0E3", "#C08A3E"),
    OFFER_CAT: ("#E3F7EF", "#1F9E6E"),
    ENDED: ("#F2F3F5", "#8A9099"),
    OTHER: ("#EFEAFB", "#7A66C9"),
}

TERMINAL_CATEGORIES = frozenset({OFFER_CAT, ENDED})
FILTER_CATEGORIES = [WAITING, TEST_CAT, INTERVIEW, APPROVAL, OFFER_CAT, ENDED]

CATEGORY_OF_CODE: Dict[str, str] = {
    APPLIED: WAITING,
    TEST: TEST_CAT,
    FIRST: INTERVIEW,
    SECOND: INTERVIEW,
    THIRD: INTERVIEW,
    OFFER: OFFER_CAT,
    REJECTED: ENDED,
    ONBOARDING: OTHER,
    UNKNOWN: OTHER,
}

_ALIASES = {
    APPLIED: ["投递", "投递中", "已投递", "已投", "申请中", "简历投递", "已申请", "在投"],
    FIRST: ["一面", "初面", "第一次面试", "1面", "电话面", "技术面", "第一面"],
    SECOND: ["二面", "复面", "第二次面试", "2面", "第二面"],
    THIRD: ["三面", "终面", "hr面", "第三次面试", "3面", "第三面", "终面hr"],
    TEST: ["笔试", "测评", "在线测评", "机试", "coding test", "oa"],
    REJECTED: ["被拒", "拒", "拒绝", "拒信", "未通过", "挂", "已拒", "感谢信", "不合适"],
    OFFER: ["发放offer", "offer", "录用", "已获offer", "offers", "拿到offer", "意向书", "发offer"],
    ONBOARDING: ["待入职", "入职中", "已接受offer", "准备入职"],
}


def _key(text: str) -> str:
    """归一化到可比较的键：去除空白、全角字符、大小写差异。"""
    if text is None:
        return ""
    out = []
    for ch in str(text):
        code = ord(ch)
        if code == 0x3000:
            out.append(" ")
        elif 0xFF01 <= code <= 0xFF5E:
            out.append(chr(code - 0xFEE0))
        else:
            out.append(ch)
    return "".join(out).strip().lower().replace(" ", "").replace("\u00a0", "")


_LOOKUP: Dict[str, str] = {}
for _code, _names in _ALIASES.items():
    for _name in _names:
        _LOOKUP[_key(_name)] = _code


def normalize_status(raw: Optional[str]) -> Tuple[str, bool]:
    """返回 (状态码, 是否合法)。空值视为投递中。"""
    if raw is None or str(raw).strip() == "":
        return APPLIED, True
    code = _LOOKUP.get(_key(raw))
    if code is None:
        return UNKNOWN, False
    return code, True


def label(code: str) -> str:
    return STATUS_LABEL.get(code, "状态待确认")


def db_label(code: str) -> str:
    return STATUS_DB_LABEL.get(code, label(code))


def is_terminal(code: str) -> bool:
    return code in TERMINAL_STATUSES


def is_active(code: str) -> bool:
    return code not in TERMINAL_STATUSES


def color(code: str) -> Tuple[str, str]:
    return STATUS_COLORS.get(code, STATUS_COLORS[UNKNOWN])


def sort_rank(code: str) -> int:
    try:
        return STATUS_ORDER.index(code)
    except ValueError:
        return len(STATUS_ORDER)


# ---------------------------------------------------------------- 类别归类

_ENDED_KEYS = ("未通过", "被拒", "拒绝", "拒信", "已拒", "结束", "终止", "挂", "不合适", "感谢信")
_APPROVAL_KEYS = ("审批", "背调", "背景调查", "等待通知", "流程审批", "内部审批")
_TEST_KEYS = ("笔试", "测评", "机试", "在线测试", "技术测试", "coding", "笔试/")
_OFFER_KEYS = ("发放offer", "发放 offer", "offer", "录用", "意向书", "已接受", "接受offer", "已获")
_WAITING_KEYS = ("投递", "申请", "流程中", "等待", "简历", "待定")
_INTERVIEW_RE = re.compile(r"\d+\s*面|hr\s*面|主管面|总监面|交叉面|终面|群面|面试|面$", re.IGNORECASE)


def classify_label(text: Optional[str]) -> str:
    """按关键字把任意状态名归入业务类别（顺序敏感）。"""
    raw = str(text or "").strip()
    if not raw:
        return OTHER
    key = _key(raw)
    # 结束类优先
    if any(_key(word) in key for word in _ENDED_KEYS):
        return ENDED
    # 审批/背调先于 offer：「Offer 审批中」不是已获得 offer
    if any(_key(word) in key for word in _APPROVAL_KEYS):
        return APPROVAL
    if any(_key(word) in key for word in _TEST_KEYS):
        return TEST_CAT
    lowered = raw.lower()
    if any(word in lowered or _key(word) in key for word in _OFFER_KEYS):
        return OFFER_CAT
    if _INTERVIEW_RE.search(raw):
        return INTERVIEW
    if any(_key(word) in key for word in _WAITING_KEYS):
        return WAITING
    return OTHER


def category_for_code(code: Optional[str]) -> str:
    return CATEGORY_OF_CODE.get(str(code or ""), OTHER)


def category_of(label_text: Optional[str], code: Optional[str] = None) -> str:
    """优先用已知状态码映射；自定义状态再走关键字规则。"""
    code = str(code or "")
    if code in CATEGORY_OF_CODE and code not in (UNKNOWN, ""):
        return CATEGORY_OF_CODE[code]
    return classify_label(label_text)


def category_label(category: str) -> str:
    return CATEGORY_LABEL.get(category, CATEGORY_LABEL[OTHER])


def category_color(category: str) -> Tuple[str, str]:
    return CATEGORY_COLORS.get(category, CATEGORY_COLORS[OTHER])


def is_terminal_category(category: str) -> bool:
    return category in TERMINAL_CATEGORIES


def is_active_category(category: str) -> bool:
    return category not in TERMINAL_CATEGORIES


def color_for(code: str, category: str = "") -> Tuple[str, str]:
    """预设状态沿用原配色，自定义状态按类别取色。"""
    if code in STATUS_COLORS and code != UNKNOWN:
        return STATUS_COLORS[code]
    if category:
        return category_color(category)
    return STATUS_COLORS[UNKNOWN]


def display_label(code: str, label_text: str = "") -> str:
    """优先显示用户填写的真实名称，其次预设文案。"""
    text = str(label_text or "").strip()
    if text:
        return text
    return label(code)
