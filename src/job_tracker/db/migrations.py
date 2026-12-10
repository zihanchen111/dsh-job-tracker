"""数据库结构迁移（当前目标 v3）。

只做 ADD COLUMN / UPDATE 回填，不删改旧数据；迁移前由 Database 自动备份。
"""
from __future__ import annotations

import logging
import sqlite3

log = logging.getLogger(__name__)

TARGET_VERSION = 3

_LABEL_BY_CODE = {
    "applied": "投递中",
    "first": "一面",
    "second": "二面",
    "third": "三面",
    "test": "笔试",
    "rejected": "未通过",
    "offer": "发放offer",
    "onboarding": "待入职",
    "unknown": "状态待确认",
}

_CATEGORY_BY_CODE = {
    "applied": "waiting",
    "first": "interview",
    "second": "interview",
    "third": "interview",
    "test": "test",
    "rejected": "ended",
    "offer": "offer",
    "onboarding": "other",
    "unknown": "other",
}


def _columns(conn: sqlite3.Connection, table: str):
    try:
        return {row[1] for row in conn.execute("PRAGMA table_info(%s)" % table)}
    except sqlite3.Error:
        return set()


def _migrate_v3(conn: sqlite3.Connection) -> None:
    """区分记录创建时间、记录修改时间、招聘流程更新时间。"""
    cols = _columns(conn, "applications")
    if "created_at" not in cols:
        conn.execute("ALTER TABLE applications ADD COLUMN created_at TEXT NOT NULL DEFAULT ''")
    if "updated_at" not in cols:
        conn.execute("ALTER TABLE applications ADD COLUMN updated_at TEXT NOT NULL DEFAULT ''")
    conn.execute(
        "UPDATE applications SET created_at = "
        "COALESCE(NULLIF(first_seen_at, ''), NULLIF(last_synced_at, ''), datetime('now', 'localtime')) "
        "WHERE created_at = ''"
    )
    conn.execute(
        "UPDATE applications SET updated_at = "
        "COALESCE(NULLIF(last_synced_at, ''), NULLIF(created_at, ''), datetime('now', 'localtime')) "
        "WHERE updated_at = ''"
    )
    log.info("数据库已迁移到 v3")


def migrate(conn: sqlite3.Connection, from_version: int) -> None:
    if from_version < 2:
        _migrate_v2(conn)
    if from_version < 3:
        _migrate_v3(conn)
    conn.execute("PRAGMA user_version = %d" % TARGET_VERSION)
    conn.commit()


def _migrate_v2(conn: sqlite3.Connection) -> None:
    app_cols = _columns(conn, "applications")
    added_label = "status_label" not in app_cols
    added_category = "status_category" not in app_cols
    if added_label:
        conn.execute("ALTER TABLE applications ADD COLUMN status_label TEXT NOT NULL DEFAULT ''")
    if added_category:
        conn.execute(
            "ALTER TABLE applications ADD COLUMN status_category TEXT NOT NULL DEFAULT 'waiting'"
        )

    history_cols = _columns(conn, "status_history")
    added_history_label = "status_label" not in history_cols
    if added_history_label:
        conn.execute("ALTER TABLE status_history ADD COLUMN status_label TEXT NOT NULL DEFAULT ''")

    # 回填显示名：新列直接按状态码映射；老列只补空值
    for code, text in _LABEL_BY_CODE.items():
        if added_label:
            conn.execute(
                "UPDATE applications SET status_label = ? WHERE status_code = ?", (text, code)
            )
        else:
            conn.execute(
                "UPDATE applications SET status_label = ? "
                "WHERE status_code = ? AND (status_label IS NULL OR status_label = '')",
                (text, code),
            )
        if added_history_label:
            conn.execute(
                "UPDATE status_history SET status_label = ? WHERE status_code = ?", (text, code)
            )
        else:
            conn.execute(
                "UPDATE status_history SET status_label = ? "
                "WHERE status_code = ? AND (status_label IS NULL OR status_label = '')",
                (text, code),
            )
    conn.execute(
        "UPDATE applications SET status_label = status_raw "
        "WHERE (status_label IS NULL OR status_label = '') AND status_raw <> ''"
    )

    # 回填类别：新列直接按状态码映射，避免默认值掩盖真实类别
    for code, category in _CATEGORY_BY_CODE.items():
        if added_category:
            conn.execute(
                "UPDATE applications SET status_category = ? WHERE status_code = ?",
                (category, code),
            )
        else:
            conn.execute(
                "UPDATE applications SET status_category = ? "
                "WHERE status_code = ? AND (status_category IS NULL OR status_category = '')",
                (category, code),
            )
    conn.execute(
        "UPDATE applications SET status_category = 'other' "
        "WHERE status_category IS NULL OR status_category = ''"
    )
    # 最新流程更新时间缺失时，用投递日期兜底（不伪造更晚的时间）
    conn.execute(
        "UPDATE applications SET status_start_date = applied_date "
        "WHERE (status_start_date IS NULL OR status_start_date = '') AND applied_date IS NOT NULL"
    )
    log.info("数据库已迁移到 v2")
