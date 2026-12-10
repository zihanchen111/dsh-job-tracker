"""搜索服务：可替换接口 + Bing 实现。

打包后的独立程序不能依赖 DSH 的检索工具，所以这里只依赖 HTTP。
"""
from __future__ import annotations

import base64
import binascii
import html as html_lib
import re
import threading
import time
from dataclasses import dataclass
from typing import List, Optional
from urllib.parse import parse_qs, urlparse

import requests

DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)
DEFAULT_HEADERS = {
    "User-Agent": DEFAULT_UA,
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}

MIN_INTERVAL_S = 2.0
_GLOBAL_LOCK = threading.Lock()
_LAST_REQUEST = [0.0]


class SearchError(Exception):
    """检索不可用（网络 / 限流 / 验证码）。"""


def throttle(min_interval: float = MIN_INTERVAL_S) -> None:
    """全局节流：礼貌抓取，避免触发反爬。"""
    with _GLOBAL_LOCK:
        wait = min_interval - (time.monotonic() - _LAST_REQUEST[0])
        if wait > 0:
            time.sleep(wait)
        _LAST_REQUEST[0] = time.monotonic()


@dataclass
class RawResult:
    title: str
    url: str
    snippet: str = ""
    provider: str = "bing"
    query: str = ""
    position: int = 0


def strip_tags(text: str) -> str:
    text = re.sub(r"<script.*?</script>", " ", text, flags=re.S | re.I)
    text = re.sub(r"<style.*?</style>", " ", text, flags=re.S | re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html_lib.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def unwrap_bing_url(url: str) -> str:
    """Bing 有时把结果包在 /ck/a?u=a1<base64> 里。"""
    url = html_lib.unescape(url)
    if "bing.com/ck/a" not in url:
        return url
    try:
        query = parse_qs(urlparse(url).query)
    except ValueError:
        return url
    payload = (query.get("u") or [""])[0]
    if not payload:
        return url
    if payload.startswith("a1"):
        payload = payload[2:]
    padded = payload + "=" * (-len(payload) % 4)
    try:
        return base64.urlsafe_b64decode(padded).decode("utf-8", "ignore") or url
    except (binascii.Error, ValueError):
        return url


class SearchProvider:
    name = "base"

    def search(self, query: str, count: int = 10) -> List[RawResult]:  # pragma: no cover
        raise NotImplementedError


class BingProvider(SearchProvider):
    name = "bing"
    endpoint = "https://cn.bing.com/search"

    def __init__(self, timeout: float = 10.0, session: Optional[requests.Session] = None):
        self.timeout = timeout
        self.session = session or requests.Session()
        self.session.headers.update(DEFAULT_HEADERS)

    def search(self, query: str, count: int = 10) -> List[RawResult]:
        throttle()
        try:
            response = self.session.get(
                self.endpoint, params={"q": query, "FORM": "QBLH"}, timeout=self.timeout
            )
        except requests.Timeout as exc:
            raise SearchError("检索超时") from exc
        except requests.RequestException as exc:
            raise SearchError("检索失败：%s" % exc.__class__.__name__) from exc

        if response.status_code != 200:
            raise SearchError("检索返回 HTTP %d" % response.status_code)
        text = response.text
        if "b_captcha" in text or "验证码" in text[:4000]:
            raise SearchError("检索被要求验证，稍后重试")

        results: List[RawResult] = []
        blocks = re.findall(r'<li class="b_algo[^"]*".*?</li>', text, re.S | re.I)
        for position, block in enumerate(blocks[:count]):
            anchor = re.search(r"<h2[^>]*>.*?<a[^>]+href=[\"']([^\"']+)[\"'][^>]*>(.*?)</a>", block, re.S | re.I)
            if not anchor:
                continue
            url = unwrap_bing_url(anchor.group(1))
            if not url.startswith("http"):
                continue
            title = strip_tags(anchor.group(2))
            snippet_match = re.search(r"<p[^>]*>(.*?)</p>", block, re.S | re.I)
            results.append(
                RawResult(
                    title=title,
                    url=url,
                    snippet=strip_tags(snippet_match.group(1)) if snippet_match else "",
                    provider=self.name,
                    query=query,
                    position=position,
                )
            )
        return results


class CachedOnlyProvider(SearchProvider):
    """离线模式：永远返回空，用于明确禁用联网时。"""

    name = "cached"

    def search(self, query: str, count: int = 10) -> List[RawResult]:
        return []
