"""凭据加密、日志脱敏与 demo 单实例隔离。"""
from __future__ import annotations

import os

import pytest

from job_tracker import config
from job_tracker.db.database import Database
from job_tracker.db.repositories import SettingsRepo
from job_tracker.security import SecretError, is_encrypted, protect, unprotect
from job_tracker.security.log_redaction import redact
from job_tracker.security.migrate import encrypt_existing


def test_protect_roundtrip():
    cipher = protect("Secret-DAV-Pass")
    assert cipher.startswith("dpapi:")
    assert is_encrypted(cipher)
    assert unprotect(cipher) == "Secret-DAV-Pass"


def test_empty_value_stays_empty():
    assert protect("") == ""
    assert unprotect("") == ""


def test_legacy_plaintext_passthrough():
    assert unprotect("legacy-plain") == "legacy-plain"


def test_corrupted_cipher_raises():
    with pytest.raises(SecretError):
        unprotect("dpapi:not-base64!!")


def test_encrypt_existing_migrates(tmp_path):
    db = Database(tmp_path / "secrets.db")
    try:
        settings = SettingsRepo(db)
        settings.set("remote_password", "plain-remote")
        settings.set("llm_api_key", "sk-test")
        assert encrypt_existing(settings) == 2
        stored = str(settings.get("remote_password"))
        assert stored.startswith("dpapi:")
        assert unprotect(stored) == "plain-remote"
        assert unprotect(str(settings.get("llm_api_key"))) == "sk-test"
        # 第二次运行不应重复加密
        assert encrypt_existing(settings) == 0
    finally:
        db.close()


def test_redact_masks_passwords_tokens_and_urls():
    text = "password=abc Authorization: Bearer abcdefghijkl https://user:pass@example.com/x"
    masked = redact(text)
    assert "abc" not in masked
    assert "abcdefghijkl" not in masked
    assert "user:pass@" not in masked
    assert "***" in masked


def test_demo_server_name_is_isolated(tmp_path, monkeypatch):
    from job_tracker import __main__ as entry

    monkeypatch.setenv("IT_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("IT_DEMO", raising=False)
    config.reset_data_dir_cache()
    try:
        normal = entry.server_name()
        monkeypatch.setenv("IT_DEMO", "1")
        config.reset_data_dir_cache()
        demo = entry.server_name()
        assert normal != demo
    finally:
        monkeypatch.delenv("IT_DEMO", raising=False)
        config.reset_data_dir_cache()
