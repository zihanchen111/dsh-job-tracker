from datetime import datetime
from pathlib import Path
import io

import pytest
import requests

from job_tracker.share import schedule
from job_tracker.share.publisher import Publisher, strip_note_column
from job_tracker.share.subscriber import fetch_to_cache
from job_tracker.share.webdav import (
    WebDavClient,
    WebDavConfig,
    WebDavError,
    normalize_dir,
)


class _Response:
    def __init__(self, status_code=200, content=b"", url="https://dav.example.com/x"):
        self.status_code = status_code
        self.content = content
        self.url = url
        self.headers = {}


class _FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def request(self, method, url, **kwargs):
        self.calls.append((method, url, kwargs))
        if not self.responses:
            raise AssertionError("没有更多预置响应")
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def _client(responses, **kwargs):
    cfg = WebDavConfig(
        directory="https://dav.example.com/dav/JobTracker/",
        username="a@b.com",
        password="secret",
        **kwargs
    )
    return WebDavClient(cfg, session=_FakeSession(responses))


def test_normalize_dir():
    assert normalize_dir("https://dav.example.com/dav/x") == "https://dav.example.com/dav/x/"
    assert normalize_dir("https://dav.example.com/dav/x/") == "https://dav.example.com/dav/x/"
    with pytest.raises(WebDavError):
        normalize_dir("dav.example.com/dav")


def test_put_and_get_ok():
    client = _client([_Response(201), _Response(200, b"data")])
    client.put_bytes(b"data")
    assert client.get_bytes() == b"data"
    method, url, kwargs = client.session.calls[0]
    assert method == "PUT"
    assert url.endswith("internship.xlsx")
    assert kwargs["data"] == b"data"


def test_auth_error_mapping():
    client = _client([_Response(401)])
    with pytest.raises(WebDavError) as info:
        client.put_bytes(b"x")
    assert info.value.kind == "auth"
    assert "应用密码" in info.value.message


def test_not_found_on_get():
    client = _client([_Response(404)])
    with pytest.raises(WebDavError) as info:
        client.get_bytes()
    assert info.value.kind == "not_found"


def test_timeout_maps_to_network():
    client = _client([requests.Timeout()])
    with pytest.raises(WebDavError) as info:
        client.get_bytes()
    assert info.value.kind == "network"


def test_check_round_trip():
    client = _client([
        _Response(405),                 # MKCOL 已存在
        _Response(201),                 # 写探针
        _Response(200, b"ok"),          # 读回
        _Response(204),                 # 删除
    ])
    message = client.check()
    assert "连接成功" in message
    assert [call[0] for call in client.session.calls] == ["MKCOL", "PUT", "GET", "DELETE"]


def test_schedule_due_after_target():
    now = datetime(2026, 12, 3, 19, 5)
    last = datetime(2026, 12, 3, 8, 0)
    assert schedule.is_due(now, last, "19:00") is True


def test_schedule_not_due_when_already_fetched_after_target():
    now = datetime(2026, 12, 3, 20, 0)
    last = datetime(2026, 12, 3, 19, 2)
    assert schedule.is_due(now, last, "19:00") is False


def test_schedule_startup_catch_up():
    now = datetime(2026, 12, 4, 8, 0)
    last = datetime(2026, 12, 3, 19, 1)
    assert schedule.should_fetch_on_start(now, last, "19:00") is True


def test_schedule_never_fetched():
    assert schedule.is_due(datetime(2026, 12, 3, 9, 0), None, "19:00") is True


def test_parse_time_fallback():
    assert schedule.parse_time("19:00") == (19, 0)
    assert schedule.parse_time("bad") == (19, 0)
    assert schedule.parse_time("25:00") == (19, 0)


def test_parse_stamp():
    assert schedule.parse_stamp("2026-12-03 19:00:01") == datetime(2026, 12, 3, 19, 0, 1)
    assert schedule.parse_stamp("") is None


def test_publisher_skips_when_too_soon(tmp_path):
    path = tmp_path / "a.xlsx"
    path.write_bytes(b"x" * 10)
    clock = [1000.0]
    client = _client([
        _Response(405), _Response(201),      # 第一次发布
        _Response(405), _Response(201),      # 第三次发布
    ])
    publisher = Publisher(client, min_interval=30, clock=lambda: clock[0])
    first = publisher.publish(path)
    second = publisher.publish(path)
    assert first.ok and not first.skipped
    assert second.skipped is True
    clock[0] += 31
    third = publisher.publish(path)
    assert third.ok and not third.skipped


def test_publisher_rejects_missing_file(tmp_path):
    client = _client([])
    publisher = Publisher(client)
    result = publisher.publish(tmp_path / "nope.xlsx")
    assert result.ok is False


def test_publisher_size_limit(tmp_path, monkeypatch):
    import job_tracker.share.publisher as module

    monkeypatch.setattr(module, "MAX_PUBLISH_BYTES", 5)
    path = tmp_path / "big.xlsx"
    path.write_bytes(b"x" * 10)
    publisher = Publisher(_client([]))
    result = publisher.publish(path)
    assert result.ok is False
    assert "20MB" in result.message or "超过" in result.message


def test_strip_note_column(tmp_path):
    from openpyxl import Workbook, load_workbook

    workbook = Workbook()
    sheet = workbook.active
    sheet.append(["公司", "岗位", "流程", "备注"])
    sheet.append(["A公司", "后端", "投递中", "内推人张三"])
    buffer = tmp_path / "in.xlsx"
    workbook.save(buffer)

    stripped = strip_note_column(buffer.read_bytes())
    reloaded = load_workbook(io.BytesIO(stripped))
    assert reloaded.active.cell(row=2, column=4).value is None
    assert reloaded.active.cell(row=2, column=1).value == "A公司"


def test_fetch_to_cache_atomic(tmp_path):
    class _Client:
        def get_bytes(self):
            return b"excel-bytes"

    target = tmp_path / "cache" / "remote.xlsx"
    fetch_to_cache(_Client(), target)
    assert target.read_bytes() == b"excel-bytes"
    assert not list(target.parent.glob("*.tmp"))
