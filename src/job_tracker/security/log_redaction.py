"""日志脱敏：密码、Token、Authorization 与 URL 中的用户信息。"""
from __future__ import annotations

import logging
import re

_BEARER = re.compile(r"(?i)(bearer\s+)([A-Za-z0-9._~+/=-]{8,})")
_PATTERNS = [
    re.compile(r"(?i)(password|passwd|pwd|token|secret|authorization|api[_-]?key)(\s*[=:]\s*)([^\s,;]+)"),
]
_USERINFO = re.compile(r"(https?://)[^/\s:@]+:[^/\s@]+@")


def redact(text: str) -> str:
    text = str(text)
    text = _USERINFO.sub(r"\1***:***@", text)
    text = _BEARER.sub(r"\1***", text)
    for pattern in _PATTERNS:
        text = pattern.sub(lambda m: m.group(1) + m.group(2) + "***", text)
    return text


class RedactingFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return redact(super().format(record))


def install(handler: logging.Handler) -> None:
    handler.setFormatter(RedactingFormatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
