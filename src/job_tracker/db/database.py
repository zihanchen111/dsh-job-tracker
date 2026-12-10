"""SQLite 连接、完整性检查与损坏恢复。"""
from __future__ import annotations

import logging
import shutil
import sqlite3
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

from .. import config
from .migrations import migrate

log = logging.getLogger(__name__)

SCHEMA_VERSION = 3


def load_schema_sql() -> str:
    """打包后 schema.sql 位于 _MEIPASS 下，这里做多路径兜底。"""
    candidates = [
        Path(__file__).parent / "schema.sql",
        config.resource_path("job_tracker/db/schema.sql"),
        config.resource_path("schema.sql"),
    ]
    for candidate in candidates:
        try:
            if candidate.exists():
                return candidate.read_text(encoding="utf-8")
        except OSError:
            continue
    raise FileNotFoundError("找不到数据库结构文件 schema.sql")


class Database:
    """单连接、WAL、启动自检；损坏时备份改名并尝试恢复。"""

    def __init__(self, path: Optional[Path] = None):
        self.path = Path(path) if path else config.db_path()
        self._conn: Optional[sqlite3.Connection] = None
        self.lock = threading.RLock()
        self.recovered = False
        self.recovery_message = ""
        self.corrupt_copy: Optional[Path] = None

    # ------------------------------------------------------------ 连接

    @property
    def conn(self) -> sqlite3.Connection:
        if self._conn is None:
            self._conn = self._open_with_recovery()
        return self._conn

    def _connect(self, path: Path) -> sqlite3.Connection:
        conn = sqlite3.connect(str(path), timeout=10.0, check_same_thread=False)
        try:
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA foreign_keys=ON")
            conn.execute("PRAGMA synchronous=NORMAL")
        except sqlite3.Error:
            # 连接失败时立刻释放文件句柄，否则损坏文件无法被改名备份
            try:
                conn.close()
            except sqlite3.Error:
                pass
            raise
        return conn

    def _open_with_recovery(self) -> sqlite3.Connection:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        conn = None
        try:
            conn = self._connect(self.path)
            self._ensure_schema(conn)
            return conn
        except (sqlite3.DatabaseError, sqlite3.OperationalError) as exc:
            log.error("数据库不可用，尝试恢复: %s", exc)
            if conn is not None:
                try:
                    conn.close()
                except sqlite3.Error:
                    pass
            return self._recover(exc)

    def _integrity_ok(self, conn: sqlite3.Connection) -> bool:
        try:
            row = conn.execute("PRAGMA quick_check").fetchone()
            return bool(row) and str(row[0]).lower() == "ok"
        except sqlite3.DatabaseError:
            return False

    def _ensure_schema(self, conn: sqlite3.Connection) -> None:
        row = conn.execute("PRAGMA user_version").fetchone()
        version = int(row[0]) if row else 0
        if version == SCHEMA_VERSION:
            if not self._integrity_ok(conn):
                raise sqlite3.DatabaseError("quick_check failed")
            return
        # 迁移前先备份（已有数据时）
        if version != 0:
            self._backup_conn(conn)
        conn.executescript(load_schema_sql())
        migrate(conn, version)
        if not self._integrity_ok(conn):
            raise sqlite3.DatabaseError("migration check failed")
        conn.commit()

    def _backup_conn(self, conn: sqlite3.Connection) -> Optional[Path]:
        try:
            target = config.backup_dir() / (
                "tracker-%s.db" % datetime.now().strftime("%Y%m%d-%H%M%S")
            )
            dest = sqlite3.connect(str(target))
            with dest:
                conn.backup(dest)
            dest.close()
            self._prune_backups()
            return target
        except Exception as exc:  # noqa: BLE001
            log.warning("备份失败: %s", exc)
            return None

    def backup(self) -> Optional[Path]:
        return self._backup_conn(self.conn)

    def _prune_backups(self, keep: int = 5) -> None:
        try:
            files = sorted(config.backup_dir().glob("tracker-*.db"))
            for old in files[:-keep]:
                old.unlink(missing_ok=True)
        except Exception:  # noqa: BLE001
            pass

    def _recover(self, exc: Exception) -> sqlite3.Connection:
        timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        self.recovered = True
        moved = False
        if self.path.exists():
            target = self.path.with_name("tracker-corrupt-%s.db" % timestamp)
            for attempt in range(3):
                try:
                    shutil.move(str(self.path), str(target))
                    self.corrupt_copy = target
                    moved = True
                    break
                except OSError as move_exc:
                    log.warning("移动损坏数据库失败（第 %d 次）: %s", attempt + 1, move_exc)
                    try:
                        time.sleep(0.2)
                    except Exception:  # noqa: BLE001
                        pass
        for wal in ("-wal", "-shm"):
            side = Path(str(self.path) + wal)
            if side.exists():
                try:
                    side.unlink()
                except OSError:
                    pass

        backups = sorted(config.backup_dir().glob("tracker-*.db"), reverse=True)
        for candidate in backups:
            try:
                restored = self._connect(candidate)
                if self._integrity_ok(restored):
                    restored.close()
                    shutil.copy2(str(candidate), str(self.path))
                    conn = self._connect(self.path)
                    self._ensure_schema(conn)
                    self.recovery_message = "数据库已损坏，已从备份恢复（%s）" % candidate.name
                    log.warning(self.recovery_message)
                    return conn
                restored.close()
            except sqlite3.DatabaseError:
                continue

        if not moved and self.path.exists():
            # 文件仍被占用，无法重建到原路径：退回内存数据库，保证界面可用
            self.recovery_message = (
                "数据库文件损坏且被占用，本次使用临时数据库；历史记录不可读，原文件已保留。"
            )
            log.warning(self.recovery_message)
            conn = sqlite3.connect(":memory:", check_same_thread=False)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys=ON")
            conn.executescript(
                load_schema_sql()
            )
            conn.execute("PRAGMA user_version = %d" % SCHEMA_VERSION)
            conn.commit()
            return conn

        conn = self._connect(self.path)
        conn.executescript(
            load_schema_sql()
        )
        conn.execute("PRAGMA user_version = %d" % SCHEMA_VERSION)
        conn.commit()
        self.recovery_message = "数据库已损坏且无可用备份，已重建；Excel 数据仍会重新读入。"
        log.warning(self.recovery_message)
        return conn

    # ------------------------------------------------------------ 工具

    def close(self) -> None:
        if self._conn is not None:
            try:
                self._conn.commit()
            except sqlite3.Error:
                pass
            self._conn.close()
            self._conn = None


