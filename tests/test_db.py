import sqlite3
from pathlib import Path

from job_tracker.db.database import Database
from job_tracker.db.repositories import SettingsRepo


def test_settings_persist_across_reopen(tmp_path):
    path = tmp_path / "s.db"
    database = Database(path)
    settings = SettingsRepo(database)
    settings.set("link_autofill", False)
    settings.set("refresh_interval_s", 600)
    database.close()

    reopened = Database(path)
    settings2 = SettingsRepo(reopened)
    assert settings2.get_bool("link_autofill") is False
    assert settings2.get_int("refresh_interval_s") == 600
    reopened.close()


def test_corrupted_database_is_recovered(tmp_path):
    path = tmp_path / "broken.db"
    path.write_bytes(b"this is definitely not a sqlite database" * 10)

    database = Database(path)
    try:
        database.conn.execute("SELECT 1")
        assert database.recovered is True
        assert database.corrupt_copy is not None
        assert Path(database.corrupt_copy).exists()
        settings = SettingsRepo(database)
        settings.set("excel_path", "C:/x.xlsx")
        assert settings.get("excel_path") == "C:/x.xlsx"
    finally:
        database.close()


def test_schema_version_is_set(tmp_path):
    database = Database(tmp_path / "v.db")
    try:
        version = database.conn.execute("PRAGMA user_version").fetchone()[0]
        assert version == 3
        tables = {
            row[0]
            for row in database.conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        assert {"applications", "status_history", "link_cache", "settings", "sync_log"} <= tables
    finally:
        database.close()


def test_wal_mode(tmp_path):
    database = Database(tmp_path / "w.db")
    try:
        mode = database.conn.execute("PRAGMA journal_mode").fetchone()[0]
        assert mode.lower() == "wal"
    finally:
        database.close()


def test_backup_creates_file(tmp_path, monkeypatch):
    import job_tracker.config as config

    monkeypatch.setattr(config, "backup_dir", lambda: tmp_path / "backup")
    (tmp_path / "backup").mkdir()
    database = Database(tmp_path / "b.db")
    try:
        target = database.backup()
        assert target is not None and target.exists()
    finally:
        database.close()

