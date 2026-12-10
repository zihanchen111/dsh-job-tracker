"""链接有效性验证。

关键规则：403/429/503 是反爬信号，不能据此判定链接失效。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import requests

from .providers import DEFAULT_HEADERS

BLOCKED_CODES = {401, 403, 405, 429, 503}


@dataclass
class Verdict:
    ok: bool
    kind: str            # ok / blocked / invalid / error
    status: Optional[int] = None
    final_url: str = ""
    reason: str = ""


def verify(url: str, timeout: float = 8.0) -> Verdict:
    if not url or not url.startswith("http"):
        return Verdict(False, "invalid", None, url, "地址无效")
    try:
        response = requests.get(
            url, headers=DEFAULT_HEADERS, timeout=timeout, allow_redirects=True, stream=True
        )
    except requests.Timeout:
        return Verdict(False, "error", None, url, "请求超时")
    except requests.RequestException as exc:
        return Verdict(False, "error", None, url, exc.__class__.__name__)

    status = response.status_code
    final_url = response.url or url
    try:
        response.close()
    except Exception:  # noqa: BLE001
        pass

    if 200 <= status < 400:
        return Verdict(True, "ok", status, final_url, "可访问")
    if status in BLOCKED_CODES:
        return Verdict(False, "blocked", status, final_url, "反爬拦截，暂不判定失效")
    if status in (404, 410):
        return Verdict(False, "invalid", status, final_url, "页面不存在")
    if 400 <= status < 500:
        return Verdict(False, "invalid", status, final_url, "HTTP %d" % status)
    return Verdict(False, "blocked", status, final_url, "服务端暂时不可用")
