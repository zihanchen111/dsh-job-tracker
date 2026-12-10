"""大模型使用边界。

这份策略是硬约束：只有「企业身份/官网歧义」类任务允许调用模型，
其余全部功能（读取、监听、日期、状态、统计、渲染、定时）在代码层面不依赖模型。
"""
from __future__ import annotations

from typing import Dict, List, Sequence

ALLOWED_TASKS = (
    "unknown_company_official_site",
    "company_name_ambiguity",
    "search_result_semantic_check",
)

FORBIDDEN_TASKS = (
    "excel_read",
    "file_watch",
    "date_math",
    "status_transition",
    "waiting_time",
    "statistics",
    "ui_render",
    "scheduling",
    "cached_link_lookup",
    "connectivity_check",
)

# 允许发送给模型的字段（白名单）
ALLOWED_PAYLOAD_KEYS = ("company", "candidates")

MAX_CANDIDATES = 5


class LlmPolicyError(Exception):
    pass


def sanitize_payload(company: str, candidates: Sequence[Dict[str, str]]) -> Dict[str, object]:
    """只保留企业名与候选的 title/url，绝不发送 Excel 内容或个人数据。"""
    trimmed = []
    for item in list(candidates)[:MAX_CANDIDATES]:
        trimmed.append(
            {
                "title": str(item.get("title", ""))[:120],
                "url": str(item.get("url", ""))[:300],
            }
        )
    return {"company": str(company)[:80], "candidates": trimmed}


def validate_choice(url: str, allowed: Sequence[str]) -> str:
    """模型的选择必须落在真实候选集内，否则视为无效（杜绝凭空生成网址）。"""
    if not url:
        return ""
    for candidate in allowed:
        if candidate and candidate == url:
            return candidate
    return ""
