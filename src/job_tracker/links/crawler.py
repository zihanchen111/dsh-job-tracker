"""官网首页导航爬取：找出「校园招聘 / 加入我们」这类入口。"""
from __future__ import annotations

import re
from html.parser import HTMLParser
from typing import List, Optional, Tuple
from urllib.parse import urljoin, urlparse, urlunparse

import requests

from ..links.providers import DEFAULT_HEADERS
from .matcher import root_domain

MAX_BYTES = 2_000_000

CAMPUS_HINTS = ("校园招聘", "校招", "campus", "intern", "实习", "应届")
CAREER_HINTS = ("加入我们", "人才招聘", "招聘", "join us", "joinus", "careers", "career",
                "jobs", "job", "recruit", "hr", "人才", "职位")


class _LinkParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: List[Tuple[str, str]] = []
        self._current: Optional[list] = None

    def handle_starttag(self, tag, attrs):
        if tag != "a":
            return
        attributes = dict(attrs)
        href = attributes.get("href") or ""
        self._current = [href, ""]

    def handle_data(self, data):
        if self._current is not None:
            self._current[1] += data

    def handle_endtag(self, tag):
        if tag == "a" and self._current is not None:
            href, text = self._current
            self.links.append((href.strip(), re.sub(r"\s+", " ", text).strip()))
            self._current = None


def fetch_html(url: str, timeout: float = 10.0) -> Optional[str]:
    try:
        response = requests.get(
            url, headers=DEFAULT_HEADERS, timeout=timeout, allow_redirects=True, stream=True
        )
    except requests.RequestException:
        return None
    try:
        if response.status_code >= 400:
            return None
        raw = response.raw.read(MAX_BYTES, decode_content=True) or b""
        encoding = response.encoding or "utf-8"
        try:
            return raw.decode(encoding, "ignore")
        except LookupError:
            return raw.decode("utf-8", "ignore")
    except requests.RequestException:
        return None
    finally:
        response.close()


def classify(text: str, href: str) -> Tuple[str, int]:
    haystack = (text + " " + href).lower()
    if any(hint.lower() in haystack for hint in CAMPUS_HINTS):
        return "campus", 30
    if any(hint.lower() in haystack for hint in CAREER_HINTS):
        return "career", 18
    return "homepage", 0


def _normalize(base_url: str, href: str) -> Optional[str]:
    if not href or href.startswith(("javascript:", "mailto:", "tel:", "#")):
        return None
    absolute = urljoin(base_url, href)
    parts = urlparse(absolute)
    if parts.scheme not in ("http", "https"):
        return None
    if root_domain(parts.netloc) != root_domain(base_url):
        return None
    return urlunparse(parts._replace(fragment=""))


def find_recruitment_link(base_url: str, html: str) -> Optional[Tuple[str, str, str]]:
    """返回 (url, 链接文字, page_type)。"""
    parser = _LinkParser()
    try:
        parser.feed(html)
    except Exception:  # noqa: BLE001
        return None
    best: Optional[Tuple[int, str, str, str]] = None
    seen = set()
    for href, text in parser.links:
        url = _normalize(base_url, href)
        if not url or url in seen:
            continue
        seen.add(url)
        page_type, weight = classify(text, href)
        if weight <= 0:
            continue
        # 同一页面里「校园招聘」优先，其次才是通用招聘入口
        candidate = (weight, url, text, page_type)
        if best is None or candidate[0] > best[0]:
            best = candidate
    if best is None:
        return None
    return best[1], best[2], best[3]


def crawl_for_careers(url: str, timeout: float = 10.0) -> Optional[Tuple[str, str, str]]:
    html = fetch_html(url, timeout=timeout)
    if not html:
        return None
    return find_recruitment_link(url, html)
