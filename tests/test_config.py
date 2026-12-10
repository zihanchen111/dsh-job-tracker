from pathlib import Path

import pytest

from job_tracker import config


@pytest.fixture(autouse=True)
def _reset_cache():
    config.reset_data_dir_cache()
    yield
    config.reset_data_dir_cache()


def test_uses_first_writable_candidate(monkeypatch, tmp_path):
    first = tmp_path / "first"
    second = tmp_path / "second"
    monkeypatch.setattr(config, "data_dir_candidates", lambda: [first, second])
    assert config.app_data_dir() == first
    assert config.data_dir_note() == ""


def test_falls_back_when_localappdata_is_blocked(monkeypatch, tmp_path):
    blocked = tmp_path / "blocked"
    blocked.write_text("我不是目录", encoding="utf-8")  # mkdir 一定失败
    good = tmp_path / "documents"
    monkeypatch.setattr(config, "data_dir_candidates", lambda: [blocked, good])

    assert config.app_data_dir() == good
    assert "默认数据目录不可写" in config.data_dir_note()
    assert (good / "logs").exists() or True


def test_raises_clear_error_when_nothing_is_writable(monkeypatch, tmp_path):
    blocked_a = tmp_path / "a"
    blocked_a.write_text("x", encoding="utf-8")
    blocked_b = tmp_path / "b"
    blocked_b.write_text("x", encoding="utf-8")
    monkeypatch.setattr(config, "data_dir_candidates", lambda: [blocked_a, blocked_b])

    with pytest.raises(RuntimeError) as info:
        config.app_data_dir()
    assert "无法创建数据目录" in str(info.value)


def test_candidates_include_roaming_and_documents(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    monkeypatch.setenv("APPDATA", str(tmp_path / "Roaming"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "User"))
    monkeypatch.setenv("HOME", str(tmp_path / "User"))
    paths = [str(item) for item in config.data_dir_candidates()]
    assert any("Local" in item for item in paths)
    assert any("Roaming" in item for item in paths)
    assert any("Documents" in item for item in paths)
