from datetime import date, timedelta

from job_tracker.db.repositories import ApplicationRepo, LinkRepo
from job_tracker.domain.stats import compute
from job_tracker.domain.views import build_views


def _views(env, today, links=None):
    database, _settings, _sync = env
    apps = ApplicationRepo(database).load_all()
    return build_views(apps, links or {}, {}, today=today)


def test_waiting_days_and_long_wait_boundary(env, xlsx_factory):
    _database, _settings, sync = env
    path = xlsx_factory([["A公司", "后端", "一面", "2026-11-01", "2026-11-23"]],
                        headers=("公司", "岗位", "流程", "投递日期", "状态更新日期"))
    sync.sync(path, kind="manual", force=True, today=date(2026, 11, 23))

    views = _views(env, date(2026, 12, 2))
    assert views[0].waiting_days == 9
    assert views[0].long_wait is False

    views = _views(env, date(2026, 12, 3))
    assert views[0].waiting_days == 10
    assert views[0].long_wait is True


def test_terminal_status_never_long_wait(env, xlsx_factory):
    _database, _settings, sync = env
    path = xlsx_factory([["A公司", "后端", "被拒", "2026-10-01", "2026-10-01"]],
                        headers=("公司", "岗位", "流程", "投递日期", "状态更新日期"))
    sync.sync(path, kind="manual", force=True, today=date(2026, 10, 1))

    views = _views(env, date(2026, 12, 31))
    assert views[0].status_code == "rejected"
    assert views[0].long_wait is False


def test_stats_are_overlapping_not_exclusive(env, xlsx_factory):
    _database, _settings, sync = env
    path = xlsx_factory(
        [
            ["A公司", "后端", "一面", "2026-11-01"],
            ["B公司", "前端", "发放offer", "2026-10-01"],
            ["C公司", "算法", "投递中", "2026-11-20"],
            ["D公司", "测试", "被拒", "2026-09-01"],
        ]
    )
    sync.sync(path, kind="manual", force=True, today=date(2026, 11, 20))

    stats = compute(_views(env, date(2026, 11, 20)))
    assert stats.total == 4
    assert stats.active == 2      # 一面 + 投递中
    assert stats.interview == 1   # 一面
    assert stats.offer == 1
    assert stats.total != stats.active + stats.offer  # 指标允许重叠


def test_excel_link_marks_verified(env, xlsx_factory):
    _database, _settings, sync = env
    path = xlsx_factory(
        [["A公司", "后端", "投递中", "2026-11-01", "https://www.example.com/careers"]],
        headers=("公司", "岗位", "流程", "投递日期", "招聘链接"),
    )
    sync.sync(path, kind="manual", force=True, today=date(2026, 11, 1))

    views = _views(env, date(2026, 11, 2))
    assert views[0].link_url == "https://www.example.com/careers"
    assert views[0].link_status == "verified"


def test_cached_link_is_used(env, xlsx_factory):
    database, _settings, sync = env
    path = xlsx_factory([["星海智能", "算法工程师", "投递中", "2026-12-03"]])
    sync.sync(path, kind="manual", force=True, today=date(2026, 12, 3))

    LinkRepo(database).upsert(
        company_norm="星海智能", company="星海智能",
        url="https://example.com/join1.html", page_type="campus",
        status="verified", source="search",
    )
    database.conn.commit()

    views = _views(env, date(2026, 12, 4), LinkRepo(database).load_all())
    assert views[0].link_url == "https://example.com/join1.html"
    assert views[0].link_page_type == "campus"


def test_pending_link_is_not_opened(env, xlsx_factory):
    database, _settings, sync = env
    path = xlsx_factory([["A公司", "后端", "投递中", "2026-12-03"]])
    sync.sync(path, kind="manual", force=True, today=date(2026, 12, 3))

    LinkRepo(database).upsert(
        company_norm="a公司", company="A公司", url="https://a.example.com/",
        status="pending_confirm", source="search",
        candidates=[{"url": "https://a.example.com/", "title": "A公司"}],
    )
    database.conn.commit()

    views = _views(env, date(2026, 12, 4), LinkRepo(database).load_all())
    assert views[0].link_url == ""
    assert views[0].link_status == "pending_confirm"


def test_override_applied_date_wins(env, xlsx_factory):
    database, _settings, sync = env
    path = xlsx_factory([["A公司", "后端", "投递中", "2026-11-20"]])
    sync.sync(path, kind="manual", force=True, today=date(2026, 11, 20))

    app = ApplicationRepo(database).load_all()[0]
    views = build_views([app], {}, {app.id: {"applied_date": "2026-10-01"}}, today=date(2026, 11, 30))
    assert views[0].applied_date == date(2026, 10, 1)
