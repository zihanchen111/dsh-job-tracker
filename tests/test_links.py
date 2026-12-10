import pytest

from job_tracker.links import matcher, query
from job_tracker.links.crawler import find_recruitment_link
from job_tracker.links.providers import RawResult, unwrap_bing_url
from job_tracker.links.verifier import verify


def _result(title, url, position=0, snippet=""):
    return RawResult(title=title, url=url, snippet=snippet, position=position)


def test_query_ladder_quotes_company_first():
    queries = query.build_queries("星海智能")
    assert queries[0] == '"星海智能"'
    assert any("招聘" in item for item in queries)
    assert len(queries) == len(set(queries))


def test_query_strips_company_suffix_for_extra_attempt():
    queries = query.build_queries("星海智能科技有限公司")
    assert any(item == '"星海智能科技"' or item == '"星海智能"' for item in queries)


def test_select_prefers_official_careers_domain():
    results = [
        _result("星海智能官网.飞行机器人", "https://example.com/", 0),
        _result("星海智能（示例）科技有限公司_示例百科", "https://example.com/wiki", 1),
        _result("星海智能公司主页", "https://example.com/about", 4),
    ]
    selection = matcher.select(results, "星海智能")
    assert selection.best is not None
    assert selection.best.url == "https://example.com/"
    assert selection.score >= 40


def test_blacklisted_platforms_are_excluded():
    results = [
        _result("云杉科技招聘 - BOSS直聘", "https://www.zhipin.com/gongsi/abc.html", 0),
        _result("云杉科技", "https://example.com/", 1),
    ]
    selection = matcher.select(results, "云杉科技")
    assert selection.best is not None
    assert "zhipin" not in selection.best.url


def test_ambiguous_candidates_marked_pending():
    results = [
        _result("远光数据 官网", "https://example.com/cn/", 0),
        _result("远光数据 公司主页", "https://example-cn.com/", 1),
    ]
    selection = matcher.select(results, "远光数据", ambiguity_gap=15)
    assert selection.best is not None
    assert selection.ambiguous is True


def test_low_score_produces_no_choice():
    results = [_result("某数学网站：什么是微分", "https://math.example.com/diff", 0)]
    selection = matcher.select(results, "星海智能")
    assert selection.best is None


def test_crawler_prefers_campus_page():
    html = """
    <html><body>
      <a href="/about.html">关于我们</a>
      <a href="/join.html">加入我们</a>
      <a href="/join1.html#d1">校园招聘</a>
      <a href="https://other.com/jobs">外部招聘</a>
      <a href="#">回到顶部</a>
    </body></html>
    """
    found = find_recruitment_link("https://example.com/", html)
    assert found is not None
    url, text, page_type = found
    assert url == "https://example.com/join1.html"
    assert page_type == "campus"


def test_crawler_falls_back_to_career_page():
    html = '<a href="/careers/">Careers</a><a href="/about">About</a>'
    url, _text, page_type = find_recruitment_link("https://example.com/", html)
    assert url == "https://example.com/careers/"
    assert page_type == "career"


def test_crawler_ignores_external_domains():
    html = '<a href="https://jobs.other.com/x">校园招聘</a>'
    assert find_recruitment_link("https://example.com/", html) is None


def test_unwrap_bing_redirect():
    url = "https://www.bing.com/ck/a?!&&p=abc&u=a1aHR0cHM6Ly9leGFtcGxlLmNvbS8&ntb=1"
    assert unwrap_bing_url(url) == "https://example.com/"


class _FakeResponse:
    def __init__(self, status_code, url):
        self.status_code = status_code
        self.url = url

    def close(self):
        pass


def _patch_get(monkeypatch, status_code, final_url="https://example.com/"):
    def fake_get(*args, **kwargs):
        return _FakeResponse(status_code, final_url)

    monkeypatch.setattr("job_tracker.links.verifier.requests.get", fake_get)


def test_verify_ok(monkeypatch):
    _patch_get(monkeypatch, 200)
    verdict = verify("https://example.com/")
    assert verdict.ok is True
    assert verdict.kind == "ok"


def test_verify_403_is_blocked_not_invalid(monkeypatch):
    _patch_get(monkeypatch, 403)
    verdict = verify("https://example.com/")
    assert verdict.ok is False
    assert verdict.kind == "blocked"


def test_verify_404_is_invalid(monkeypatch):
    _patch_get(monkeypatch, 404)
    verdict = verify("https://example.com/")
    assert verdict.kind == "invalid"


def test_verify_timeout_is_error(monkeypatch):
    import requests

    def fake_get(*args, **kwargs):
        raise requests.Timeout()

    monkeypatch.setattr("job_tracker.links.verifier.requests.get", fake_get)
    verdict = verify("https://example.com/")
    assert verdict.kind == "error"


def test_root_domain_handles_compound_suffix():
    assert matcher.root_domain("https://careers.example.com/campus") == "example.com"
    assert matcher.root_domain("https://www.example.com/cn/") == "example.com"
    assert matcher.root_domain("https://a.b.example.com.cn") == "example.com.cn"


def test_is_blacklisted():
    assert matcher.is_blacklisted("https://www.zhipin.com/gongsi/x.html") is True
    assert matcher.is_blacklisted("https://example.com/") is False
