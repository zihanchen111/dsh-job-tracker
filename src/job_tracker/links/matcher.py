"""官网判定：确定性打分 + 歧义识别。

原则：宁可标「待确认」，也不把第三方平台或内容站当成官网。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Iterable, List, Optional, Sequence, Tuple
from urllib.parse import urlparse

from ..domain.identity import normalize_company
from .providers import RawResult

# 内容站 / 招聘平台 / 企业信息站：都不是企业官网
BLACKLIST_ROOTS = {
    "baidu.com", "baike.baidu.com", "zhihu.com", "csdn.net", "sohu.com",
    "sina.com.cn", "weibo.com", "163.com", "qq.com", "bilibili.com",
    "douban.com", "jianshu.com", "toutiao.com", "xiaohongshu.com",
    "aiqicha.baidu.com", "qcc.com", "tianyancha.com", "qichacha.com",
    "51job.com", "zhipin.com", "liepin.com", "zhaopin.com", "lagou.com",
    "maimai.cn", "kanzhun.com", "nowcoder.com", "niuke.com", "offershow.cn",
    "shixiseng.com", "yingjiesheng.com", "dajie.com", "ganji.com",
    "wikipedia.org", "baike.com", "360doc.com", "docin.com", "book118.com",
    "cnblogs.com", "oschina.net", "gitee.com", "github.com",
}

CAREER_PATH_HINTS = ("job", "career", "recruit", "zhaopin", "campus", "join", "hr", "xiaozhao")
TITLE_HINTS = ("招聘", "校园招聘", "人才", "加入我们", "career", "jobs", "recruit")

# 明显是聚合页/子页面的路径，降低可信度
DIRECTORY_HINTS = ("orgs", "company", "companies", "wiki", "item", "question", "article")


def root_domain(url_or_host: str) -> str:
    host = url_or_host
    if "://" in host:
        host = urlparse(host).netloc
    host = host.split("@")[-1].split(":")[0].lower()
    host = host[4:] if host.startswith("www.") else host
    parts = [p for p in host.split(".") if p]
    if len(parts) <= 2:
        return host
    # 处理 com.cn / co.uk / com.hk 这类二级后缀
    if parts[-2] in ("com", "co", "net", "org", "gov", "edu") and len(parts[-1]) == 2:
        return ".".join(parts[-3:])
    return ".".join(parts[-2:])


def is_blacklisted(url: str) -> bool:
    host = root_domain(url)
    if host in BLACKLIST_ROOTS:
        return True
    return any(host.endswith("." + root) or host == root for root in BLACKLIST_ROOTS)


def _title_key(text: str) -> str:
    return re.sub(r"[\s\-_|·—:,，。.!！?？()（）\[\]【】]", "", text or "").lower()


def _ascii_brand(company: str) -> str:
    match = re.search(r"[A-Za-z][A-Za-z0-9]{2,}", company or "")
    return match.group(0).lower() if match else ""


def score_result(result: RawResult, company: str, company_norm: str = "") -> int:
    if not result.url.startswith("http"):
        return -999
    if is_blacklisted(result.url):
        return -999

    url = result.url
    host = root_domain(url)
    path = (urlparse(url).path or "/").lower()
    title = result.title or ""
    title_key = _title_key(title)
    name_key = _title_key(company)

    score = 0
    if name_key and name_key in title_key:
        score += 40
    elif company_norm and company_norm and company_norm in _title_key(title):
        score += 40
    else:
        score -= 30

    if any(hint in path for hint in CAREER_PATH_HINTS):
        score += 15
    if any(hint in path for hint in ("campus", "xiaozhao", "intern", "shixi")):
        score += 6  # 校招/实习页最符合需求，优先于通用招聘主页
    if any(hint in title.lower() for hint in TITLE_HINTS):
        score += 10
    if any(hint in path for hint in DIRECTORY_HINTS):
        score -= 10

    # 具体岗位详情页（长数字 ID、层级很深）不该当作企业招聘入口
    segments = [part for part in path.split("/") if part]
    if len(segments) >= 4:
        score -= 15
    if re.search(r"\d{6,}", path):
        score -= 20

    brand = _ascii_brand(company)
    if brand and brand in host:
        score += 15
    if brand and brand in (result.url or "").lower():
        score += 5
    # 专门的招聘子域（jobs./career./hr./zhaopin.）比业务子域更像招聘入口
    host_labels = host.split(".")
    if host_labels and host_labels[0] in ("jobs", "job", "career", "careers", "hr", "zhaopin", "campus", "recruit"):
        score += 10

    # 首页本身比深层页面更可能是官网
    if path in ("", "/", "/index.html", "/index.htm"):
        score += 5

    # 搜索结果靠前更可信（Bing 的位置信号）
    if result.position == 0:
        score += 8
    elif result.position == 1:
        score += 4
    elif result.position == 2:
        score += 2

    if "招聘" in title and any(hint in path for hint in ("job", "career", "recruit", "campus")):
        score += 5
    return score


@dataclass
class Selection:
    best: Optional[RawResult] = None
    score: int = 0
    alternatives: List[Tuple[RawResult, int]] = field(default_factory=list)
    ambiguous: bool = False
    rejected: int = 0


def select(
    results: Iterable[RawResult],
    company: str,
    threshold: int = 40,
    ambiguity_gap: int = 10,
) -> Selection:
    company_norm = normalize_company(company)
    scored: List[Tuple[int, RawResult]] = []
    for result in results:
        value = score_result(result, company, company_norm)
        if value <= -999:
            continue
        scored.append((value, result))
    scored.sort(key=lambda item: (-item[0], item[1].position))

    selection = Selection()
    if not scored:
        return selection
    best_score, best = scored[0]
    selection.best = best if best_score >= threshold else None
    selection.score = best_score
    selection.alternatives = [(item[1], item[0]) for item in scored[1:6]]
    selection.rejected = len(scored) - 1

    if selection.best:
        best_root = root_domain(best.url)
        same_root = [value for value, result in scored if root_domain(result.url) == best_root]
        others = [value for value, result in scored if root_domain(result.url) != best_root]
        runner = others[0] if others else 0
        # 同一主域反复出现，或明显领先，都说明匹配足够确定
        strong = best_score >= 55 and (len(same_root) >= 2 or (best_score - runner) >= 12)
        if not strong and runner >= threshold and (best_score - runner) < ambiguity_gap:
            selection.ambiguous = True
    return selection


def candidates_payload(selection: Selection) -> List[dict]:
    payload = []
    if selection.best:
        payload.append(
            {"url": selection.best.url, "title": selection.best.title,
             "score": selection.score, "kind": selection.best.provider}
        )
    for result, value in selection.alternatives:
        payload.append(
            {"url": result.url, "title": result.title, "score": value,
             "kind": result.provider}
        )
    return payload
