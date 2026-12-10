from job_tracker.excel.headers import detect_columns


def test_real_four_column_layout():
    mapping = detect_columns(["公司", "岗位", "流程", "投递日期"])
    assert mapping.indices["company"] == 0
    assert mapping.indices["position"] == 1
    assert mapping.indices["status"] == 2
    assert mapping.indices["applied_date"] == 3
    assert mapping.date_ambiguous is False
    assert mapping.missing_required() == []


def test_three_column_layout_is_tolerated():
    mapping = detect_columns(["公司", "岗位", "流程"])
    assert mapping.missing_required() == []
    assert "applied_date" not in mapping.indices


def test_full_seven_column_layout():
    mapping = detect_columns(
        ["公司名称", "投递岗位", "当前状态", "投递日期", "状态更新日期", "招聘链接", "备注"]
    )
    assert mapping.indices == {
        "company": 0, "position": 1, "status": 2,
        "applied_date": 3, "status_date": 4, "link": 5, "note": 6,
    }


def test_aliases_and_reordering():
    mapping = detect_columns(["备注", "企业", "当前进度", "职位"])
    assert mapping.indices["company"] == 1
    assert mapping.indices["status"] == 2
    assert mapping.indices["position"] == 3


def test_ambiguous_date_header():
    mapping = detect_columns(["公司", "岗位", "状态", "日期"])
    assert mapping.indices["applied_date"] == 3
    assert mapping.date_ambiguous is True


def test_missing_required():
    mapping = detect_columns(["公司", "备注"])
    assert "status" in mapping.missing_required()


def test_unknown_headers_are_reported():
    mapping = detect_columns(["公司", "岗位", "流程", "内推人微信"])
    assert "内推人微信" in mapping.unknown_headers
