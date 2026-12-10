"""链接编排：缓存 → 检索 → 打分 → 爬取 → 验证 → 落库。"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Dict, List, Optional
from urllib.parse import urlparse

from ..db.repositories import LinkRepo, now_iso, parse_date
from ..domain.identity import normalize_company
from . import matcher
from .crawler import crawl_for_careers
from .providers import BingProvider, RawResult, SearchError, SearchProvider
from .query import build_queries
from .verifier import verify

log = logging.getLogger(__name__)

MAX_QUERIES = 4


def _is_career_url(url: str) -> bool:
    """已经在招聘子路径上，就不用再换检索词了。"""
    path = (urlparse(url).path or "/").lower()
    return any(hint in path for hint in matcher.CAREER_PATH_HINTS)


def _is_campus_url(url: str) -> bool:
    path = (urlparse(url).path or "/").lower()
    return any(hint in path for hint in ("campus", "xiaozhao", "intern", "shixi", "campus"))


@dataclass
class ResolveOutcome:
    company: str
    url: str = ""
    page_type: str = ""
    status: str = "none"          # verified / pending_confirm / none / error
    message: str = ""
    candidates: List[dict] = field(default_factory=list)
    source: str = ""
    cached: bool = False

    @property
    def ok(self) -> bool:
        return self.status == "verified" and bool(self.url)


class LinkService:
    def __init__(self, db, settings, provider: Optional[SearchProvider] = None):
        self.db = db
        self.settings = settings
        self.repo = LinkRepo(db)
        self.provider = provider or BingProvider()
        self.llm = None  # 由控制器在用户启用后注入

    def _persist(self, **fields) -> None:
        with self.db.lock:
            self.repo.upsert(**fields)
            self.db.conn.commit()

    # ------------------------------------------------------------ 缓存

    def cached(self, company: str) -> Optional[Dict[str, object]]:
        return self.repo.get(normalize_company(company))

    def _fresh(self, entry: Dict[str, object]) -> bool:
        stamp = entry.get("verified_at") or entry.get("last_checked_at")
        if not stamp:
            return False
        try:
            verified = datetime.strptime(str(stamp)[:19], "%Y-%m-%d %H:%M:%S")
        except ValueError:
            return False
        days = self.settings.get_int("link_stale_days", 30)
        return datetime.now() - verified < timedelta(days=max(1, days))

    def outcome_from_cache(self, company: str, entry: Dict[str, object]) -> ResolveOutcome:
        status = str(entry.get("status") or "")
        if status == "verified":
            return ResolveOutcome(
                company=company,
                url=str(entry.get("url") or ""),
                page_type=str(entry.get("page_type") or ""),
                status="verified",
                message="来自本地已验证缓存",
                source=str(entry.get("source") or "cache"),
                cached=True,
            )
        return ResolveOutcome(
            company=company,
            url=str(entry.get("url") or ""),
            page_type=str(entry.get("page_type") or ""),
            status="pending_confirm",
            message="存在多个可能的企业主页，请确认",
            candidates=list(entry.get("candidates") or []),
            source=str(entry.get("source") or "cache"),
            cached=True,
        )

    # ------------------------------------------------------------ 解析

    def resolve(self, company: str, force: bool = False, network: Optional[bool] = None) -> ResolveOutcome:
        company = (company or "").strip()
        if not company:
            return ResolveOutcome(company, status="none", message="公司名称为空")
        norm = normalize_company(company)
        entry = self.repo.get(norm)

        if entry and not force:
            if entry.get("status") == "verified" and self._fresh(entry):
                return self.outcome_from_cache(company, entry)
            if entry.get("status") == "pending_confirm":
                return self.outcome_from_cache(company, entry)

        if network is None:
            network = bool(self.settings.get_bool("link_autofill", True))
        if not network:
            if entry:
                return self.outcome_from_cache(company, entry)
            return ResolveOutcome(
                company, status="none", message="已关闭自动匹配，可手动填写链接"
            )

        results: List[RawResult] = []
        error_message = ""
        for query in build_queries(company)[:MAX_QUERIES]:
            try:
                batch = self.provider.search(query)
            except SearchError as exc:
                error_message = str(exc)
                log.info("检索失败 %s: %s", query, exc)
                continue
            if not batch:
                continue
            results.extend(batch)
            selection = matcher.select(results, company)
            if selection.best and not selection.ambiguous:
                # 已经拿到校招页，或匹配度高到可以直接用，就停止换词
                if _is_campus_url(selection.best.url) or selection.score >= 85:
                    break
        selection = matcher.select(results, company)
        if not results:
            outcome = ResolveOutcome(
                company, status="none",
                message=error_message or "未能在网络上找到该企业的官网",
            )
            if entry:
                cached = self.outcome_from_cache(company, entry)
                cached.message = outcome.message
                return cached
            return outcome

        if not selection.best:
            return self._store_pending(company, norm, selection, "未找到可信的官方招聘页面", source="search")

        if selection.ambiguous:
            chosen = self._consult_llm(company, selection)
            if chosen is None:
                return self._store_pending(
                    company, norm, selection, "存在多个可能的企业主页，请确认", source="search"
                )
            selection.best = chosen
            selection.ambiguous = False

        best = selection.best
        verdict = verify(best.url, timeout=float(self.settings.get_int("http_timeout_s", 10)))
        if verdict.kind == "invalid":
            for alternative, _score in selection.alternatives:
                alt_verdict = verify(alternative.url, timeout=float(self.settings.get_int("http_timeout_s", 10)))
                if alt_verdict.kind != "invalid":
                    best = alternative
                    verdict = alt_verdict
                    break
            else:
                return self._store_pending(
                    company, norm, selection, "候选页面均无法访问", source="search"
                )

        url, page_type = self._refine(best.url)
        self._persist(
            company_norm=norm,
            company=company,
            url=url,
            page_type=page_type,
            source="search",
            status="verified",
            score=selection.score,
            http_status=verdict.status,
            candidates=matcher.candidates_payload(selection),
        )
        return ResolveOutcome(
            company=company, url=url, page_type=page_type, status="verified",
            message="已匹配官方招聘页面", source="search",
        )

    def _refine(self, url: str) -> tuple:
        """官网首页继续往下找招聘入口；已在招聘页则直接用。"""
        path = (urlparse(url).path or "/").lower()
        hints = matcher.CAREER_PATH_HINTS
        if path not in ("", "/", "/index.html", "/index.htm") and any(h in path for h in hints):
            page_type = "campus" if any(k in path for k in ("campus", "xiaozhao", "intern")) else "career"
            return url, page_type

        found = crawl_for_careers(url)
        if found:
            candidate_url, _text, page_type = found
            verdict = verify(candidate_url, timeout=float(self.settings.get_int("http_timeout_s", 10)))
            if verdict.ok:
                return verdict.final_url or candidate_url, page_type
            if verdict.kind == "blocked":
                return candidate_url, page_type
        return url, "homepage"

    def _store_pending(
        self, company: str, norm: str, selection: matcher.Selection, message: str, source: str
    ) -> ResolveOutcome:
        payload = matcher.candidates_payload(selection)
        if payload:
            try:
                self._persist(
                    company_norm=norm,
                    company=company,
                    url=payload[0]["url"],
                    page_type="",
                    source=source,
                    status="pending_confirm",
                    score=selection.score,
                    candidates=payload,
                )
            except Exception:  # noqa: BLE001
                log.exception("写入待确认链接失败")
        return ResolveOutcome(
            company=company,
            url=payload[0]["url"] if payload else "",
            status="pending_confirm" if payload else "none",
            message=message,
            candidates=payload,
            source=source,
        )

    def _consult_llm(self, company: str, selection: matcher.Selection) -> Optional[RawResult]:
        if self.llm is None:
            return None
        candidates = [selection.best] + [item[0] for item in selection.alternatives]
        candidates = [c for c in candidates if c is not None]
        try:
            chosen_url = self.llm.disambiguate(company, [
                {"url": c.url, "title": c.title} for c in candidates
            ])
        except Exception as exc:  # noqa: BLE001
            log.info("大模型复核失败，按待确认处理: %s", exc)
            return None
        if not chosen_url:
            return None
        for candidate in candidates:
            if candidate.url == chosen_url:
                return candidate
        return None

    # ------------------------------------------------------------ 手动

    def set_manual(self, company: str, url: str) -> bool:
        norm = normalize_company(company)
        if not norm or not url:
            return False
        self._persist(
            company_norm=norm, company=company, url=url, page_type="manual",
            source="manual", status="verified", score=100,
        )
        return True

    def choose_candidate(self, company: str, url: str) -> bool:
        norm = normalize_company(company)
        entry = self.repo.get(norm)
        if not entry:
            return self.set_manual(company, url)
        verdict = verify(url, timeout=float(self.settings.get_int("http_timeout_s", 10)))
        self._persist(
            company_norm=norm, company=company, url=url,
            page_type=str(entry.get("page_type") or "career"),
            source="manual", status="verified", score=100,
            http_status=verdict.status,
            candidates=list(entry.get("candidates") or []),
        )
        return True

    def forget(self, company: str) -> None:
        self.repo.delete(normalize_company(company))
        self.db.conn.commit()

    # ------------------------------------------------------------ 复检

    def refresh_stale(self, limit: int = 5) -> List[str]:
        """定期复检已验证链接；403/429 不算失效。返回被标记失效的公司。"""
        changed: List[str] = []
        stale: List[Dict[str, object]] = []
        for entry in self.repo.load_all().values():
            if entry.get("status") != "verified" or not entry.get("url"):
                continue
            if not self._fresh(entry):
                stale.append(entry)
            if len(stale) >= limit:
                break
        for entry in stale:
            verdict = verify(str(entry["url"]), timeout=float(self.settings.get_int("http_timeout_s", 10)))
            if verdict.kind == "invalid":
                self.repo.mark_checked(str(entry["company_norm"]), verdict.status, status="invalid")
                self.repo.log_probe(str(entry["company_norm"]), str(entry["url"]), "refresh",
                                    verdict.status, "invalid")
                changed.append(str(entry.get("company") or ""))
            elif verdict.kind == "blocked":
                self.repo.mark_checked(str(entry["company_norm"]), verdict.status)
                self.repo.log_probe(str(entry["company_norm"]), str(entry["url"]), "refresh",
                                    verdict.status, "blocked")
            else:
                self._persist(
                    company_norm=str(entry["company_norm"]),
                    company=str(entry.get("company") or ""),
                    url=str(entry["url"]),
                    page_type=str(entry.get("page_type") or ""),
                    source=str(entry.get("source") or "search"),
                    status="verified",
                    score=int(entry.get("score") or 0),
                    http_status=verdict.status,
                    candidates=list(entry.get("candidates") or []),
                )
        if stale:
            with self.db.lock:
                self.db.conn.commit()
        return changed
