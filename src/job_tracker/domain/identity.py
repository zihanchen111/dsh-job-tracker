"""公司 / 岗位归一化与记录身份。

记录身份不依赖 Excel 行号：行序变化、插入、删除都不会丢失历史。
"""
from __future__ import annotations

import hashlib
import re
from typing import Optional

_SPACE_RE = re.compile(r"[\s\u00a0\u3000]+")
_COMPANY_NOISE = [
    "有限公司", "有限责任公司", "股份有限公司", "集团有限公司", "集团", "公司",
    "（中国）", "(中国)", "中国", "科技", "技术", "网络", "信息",
]
_BRACKETS_RE = re.compile(r"[（(][^）)]*[）)]")
_PUNCT_RE = re.compile(r"[,，.。、·\-—_/\\|:：;；'\"“”‘’!！?？#&+]")


def to_halfwidth(text: str) -> str:
    out = []
    for ch in text:
        code = ord(ch)
        if code == 0x3000:
            out.append(" ")
        elif 0xFF01 <= code <= 0xFF5E:
            out.append(chr(code - 0xFEE0))
        else:
            out.append(ch)
    return "".join(out)


def clean_display(text: Optional[str]) -> str:
    if text is None:
        return ""
    return _SPACE_RE.sub(" ", to_halfwidth(str(text))).strip()


def normalize_company(name: Optional[str]) -> str:
    """用于匹配与去重的公司键：去空白/标点/括号/常见后缀，统一大小写。"""
    text = clean_display(name)
    if not text:
        return ""
    text = to_halfwidth(text).lower()
    text = _BRACKETS_RE.sub("", text)
    text = _PUNCT_RE.sub("", text)
    text = _SPACE_RE.sub("", text)
    for noise in _COMPANY_NOISE:
        if text.endswith(noise) and len(text) > len(noise) + 1:
            text = text[: -len(noise)]
            break
    return text


def normalize_position(name: Optional[str]) -> str:
    text = clean_display(name)
    if not text:
        return ""
    text = to_halfwidth(text).lower()
    text = _PUNCT_RE.sub("", text)
    return _SPACE_RE.sub("", text)


def make_uid(company: Optional[str], position: Optional[str]) -> str:
    """稳定的记录指纹：公司 + 岗位。"""
    key = (normalize_company(company) + "\x1f" + normalize_position(position)).encode("utf-8")
    return hashlib.sha1(key).hexdigest()[:16]


def initial_of(company: Optional[str]) -> str:
    text = clean_display(company)
    if not text:
        return "·"
    first = text[0]
    if first.isascii() and first.isalnum():
        return first.upper()
    return first


def color_bucket(name: Optional[str], count: int) -> int:
    """稳定地把公司名映射到调色板下标。"""
    if count <= 0:
        return 0
    key = normalize_company(name) or "?"
    return int(hashlib.md5(key.encode("utf-8")).hexdigest()[:8], 16) % count
