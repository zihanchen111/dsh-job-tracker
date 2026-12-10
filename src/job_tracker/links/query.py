"""检索词构造：中文分词会把公司名拆散，必须用引号精确短语。"""
from __future__ import annotations

import re
from typing import List

_COMPANY_SUFFIX_RE = re.compile(
    r"(股份有限公司|有限责任公司|有限公司|集团有限公司|集团|公司|科技|技术|网络|信息)$"
)


def _strip_suffix(name: str) -> str:
    text = (name or "").strip()
    for _ in range(2):
        new = _COMPANY_SUFFIX_RE.sub("", text)
        if new == text:
            break
        text = new
    return text or name


def build_queries(company: str, full_name: str = "") -> List[str]:
    """按「精确 → 收窄 → 放宽」的顺序给出检索词，去重后返回。"""
    name = (company or "").strip()
    if not name:
        return []
    short = _strip_suffix(name)
    queries = [
        '"%s"' % name,
        '"%s" 招聘' % name,
        '"%s" 校园招聘' % name,
    ]
    if full_name and full_name != name:
        queries.append('"%s"' % full_name)
    if short and short != name:
        queries.append('"%s"' % short)
    queries.append("%s 招聘 官网" % name)
    queries.append("%s 官网" % name)

    seen = set()
    unique = []
    for query in queries:
        if query and query not in seen:
            seen.add(query)
            unique.append(query)
    return unique
