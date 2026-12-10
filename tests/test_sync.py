from datetime import date, timedelta

from job_tracker.db.repositories import ApplicationRepo, HistoryRepo


def _segments(env):
    database, _settings, _sync = env
    repo = ApplicationRepo(database)
    history = HistoryRepo(database)
    apps = repo.load_all()
    assert len(apps) == 1
    return apps[0], history.list_for(apps[0].id)


_load = _segments


def test_first_import_uses_applied_date(env, xlsx_factory):
    database, settings, sync = env
    path = xlsx_factory([["A公司", "后端", "投递中", "2026-11-20"]])
    result = sync.sync(path, kind="manual", force=True, today=date(2026, 12, 3))
    assert result.ok and result.added == 1

    app, segments = _segments(env)
    assert app.applied_date == date(2026, 11, 20)
    assert app.status_start_date == date(2026, 11, 20)
    assert app.status_date_known is True
    assert len(segments) == 1
    assert segments[0]["status_code"] == "applied"
    assert segments[0]["confidence"] == "exact"


def test_unknown_status_without_date_uses_import_time(env, xlsx_factory):
    _database, _settings, sync = env
    path = xlsx_factory([["A公司", "后端", "一面", "2026-11-20"]])
    sync.sync(path, kind="manual", force=True, today=date(2026, 12, 3))

    app, segments = _segments(env)
    assert app.status_start_date == date(2026, 12, 3)
    assert app.status_date_known is False
    assert segments[0]["confidence"] == "unknown_date"


def test_repeat_sync_does_not_reset_timer(env, xlsx_factory):
    _database, _settings, sync = env
    path = xlsx_factory([["A公司", "后端", "投递中", "2026-11-20"]])
    sync.sync(path, kind="manual", force=True, today=date(2026, 11, 20))
    first = _segments(env)[0]
    sync.sync(path, kind="manual", force=True, today=date(2026, 12, 1))
    second = _segments(env)[0]
    assert second.status_start_date == first.status_start_date
    assert len(_segments(env)[1]) == 1


def test_status_change_opens_new_segment(env, xlsx_factory):
    _database, _settings, sync = env
    path = xlsx_factory([["A公司", "后端", "投递中", "2026-11-20"]])
    sync.sync(path, kind="manual", force=True, today=date(2026, 11, 20))

    path = xlsx_factory([["A公司", "后端", "一面", "2026-11-20"]], name="测试2.xlsx")
    result = sync.sync(path, kind="manual", force=True, today=date(2026, 11, 28))
    assert result.status_changes == 1

    app, segments = _segments(env)
    assert app.status_code == "first"
    assert app.status_start_date == date(2026, 11, 28)
    assert len(segments) == 2
    assert segments[0]["ended_at"] == "2026-11-28"
    assert segments[1]["started_at"] == "2026-11-28"
    assert segments[1]["ended_at"] is None


def test_status_change_with_explicit_date(env, xlsx_factory):
    _database, _settings, sync = env
    path = xlsx_factory(
        [["A公司", "后端", "投递中", "2026-11-20"]],
        headers=("公司", "岗位", "流程", "投递日期", "状态更新日期"),
    )
    sync.sync(path, kind="manual", force=True, today=date(2026, 11, 20))

    path = xlsx_factory(
        [["A公司", "后端", "二面", "2026-11-20", "2026-11-30"]],
        headers=("公司", "岗位", "流程", "投递日期", "状态更新日期"),
        name="测试2.xlsx",
    )
    sync.sync(path, kind="manual", force=True, today=date(2026, 12, 3))

    app, segments = _segments(env)
    assert app.status_start_date == date(2026, 11, 30)
    assert app.status_date_known is True
    assert segments[-1]["started_at"] == "2026-11-30"


def test_earlier_status_date_is_ignored(env, xlsx_factory):
    _database, _settings, sync = env
    headers = ("公司", "岗位", "流程", "投递日期", "状态更新日期")
    path = xlsx_factory([["A公司", "后端", "投递中", "2026-11-20", "2026-11-20"]], headers=headers)
    sync.sync(path, kind="manual", force=True, today=date(2026, 11, 20))

    path = xlsx_factory(
        [["A公司", "后端", "一面", "2026-11-20", "2026-11-01"]], headers=headers, name="测试2.xlsx"
    )
    sync.sync(path, kind="manual", force=True, today=date(2026, 12, 3))

    app, _seg = _load(env)
    assert app.status_start_date == date(2026, 12, 3)


def test_later_status_date_corrects_segment(env, xlsx_factory):
    _database, _settings, sync = env
    headers = ("公司", "岗位", "流程", "投递日期", "状态更新日期")
    path = xlsx_factory([["A公司", "后端", "一面", "2026-11-10", "2026-11-15"]], headers=headers)
    sync.sync(path, kind="manual", force=True, today=date(2026, 11, 15))

    path = xlsx_factory(
        [["A公司", "后端", "一面", "2026-11-10", "2026-11-28"]], headers=headers, name="测试2.xlsx"
    )
    sync.sync(path, kind="manual", force=True, today=date(2026, 12, 3))

    app, segments = _segments(env)
    assert app.status_start_date == date(2026, 11, 28)
    assert len(segments) == 1
    assert segments[0]["started_at"] == "2026-11-28"


def test_removed_rows_are_soft_deleted(env, xlsx_factory):
    database, _settings, sync = env
    path = xlsx_factory(
        [
            ["A公司", "后端", "投递中", "2026-11-20"],
            ["B公司", "前端", "投递中", "2026-11-21"],
        ]
    )
    sync.sync(path, kind="manual", force=True, today=date(2026, 11, 21))

    path = xlsx_factory([["A公司", "后端", "投递中", "2026-11-20"]], name="测试2.xlsx")
    result = sync.sync(path, kind="manual", force=True, today=date(2026, 12, 1))
    assert result.removed == 1

    apps = ApplicationRepo(database).load_all()
    present = [app for app in apps if app.is_present]
    assert len(present) == 1
    assert any(not app.is_present for app in apps)


def test_override_survives_sync(env, xlsx_factory):
    database, _settings, sync = env
    path = xlsx_factory([["A公司", "后端", "投递中", "2026-11-20"]])
    sync.sync(path, kind="manual", force=True, today=date(2026, 11, 20))

    app = ApplicationRepo(database).load_all()[0]
    from job_tracker.db.repositories import OverrideRepo

    OverrideRepo(database).set(app.id, "applied_date", "2026-10-01")
    sync.sync(path, kind="manual", force=True, today=date(2026, 11, 25))

    updated = ApplicationRepo(database).load_all()[0]
    assert updated.applied_date == date(2026, 10, 1)


def test_missing_file_keeps_previous_data(env, xlsx_factory, tmp_path):
    database, _settings, sync = env
    path = xlsx_factory([["A公司", "后端", "投递中", "2026-11-20"]])
    sync.sync(path, kind="manual", force=True, today=date(2026, 11, 20))

    missing = tmp_path / "不存在.xlsx"
    result = sync.sync(missing, kind="manual", force=True, today=date(2026, 12, 1))
    assert result.ok is False
    assert len(ApplicationRepo(database).load_all()) == 1


def test_empty_sheet_marks_all_absent(env, xlsx_factory):
    database, _settings, sync = env
    path = xlsx_factory([["A公司", "后端", "投递中", "2026-11-20"]])
    sync.sync(path, kind="manual", force=True, today=date(2026, 11, 20))

    empty = xlsx_factory([], name="空.xlsx")
    result = sync.sync(empty, kind="manual", force=True, today=date(2026, 12, 1))
    assert result.ok is True
    assert result.removed == 1
