"""同步编排：读 Excel → 比对 → 写库 → 产出结果。

原则：Excel 读取失败时不动数据库，界面继续展示上一次成功的数据。
"""
from __future__ import annotations

import hashlib
import logging
import threading
import time
from datetime import date
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from ..db.database import Database
from ..db.repositories import (
    ApplicationRepo,
    HistoryRepo,
    OverrideRepo,
    SyncLogRepo,
    now_iso,
    parse_date,
)
from ..domain import status as st
from ..domain.models import Application, ParsedRecord, ParsedSheet, SyncResult
from .reader import ExcelBusyError, ExcelFormatError, read_sheet

log = logging.getLogger(__name__)

RETRY_DELAYS = (0.3, 0.6, 1.2, 2.4, 4.8)


def file_signature(path: Path) -> str:
    """内容指纹：大小 + mtime + 前若干字节哈希，避免无谓全量读取。"""
    try:
        stat = path.stat()
        digest = hashlib.sha1()
        with open(path, "rb") as handle:
            digest.update(handle.read(1024 * 1024))
        return "%d|%d|%s" % (stat.st_size, int(stat.st_mtime), digest.hexdigest()[:16])
    except OSError:
        return ""


class SyncService:
    def __init__(self, db: Database, settings):
        self.db = db
        self.settings = settings
        self.apps = ApplicationRepo(db)
        self.history = HistoryRepo(db)
        self.overrides = OverrideRepo(db)
        self.logs = SyncLogRepo(db)
        self._signature = ""
        self._lock = threading.Lock()
        self.last_result: Optional[SyncResult] = None
        self.last_success_at: str = ""

    # ------------------------------------------------------------ 读取

    def _read_with_retry(self, path: Path, attempts: int = 5) -> ParsedSheet:
        last: Optional[Exception] = None
        for attempt in range(attempts):
            try:
                return read_sheet(path)
            except ExcelBusyError as exc:
                last = exc
            except PermissionError as exc:
                last = ExcelBusyError("文件被占用")
            except OSError as exc:
                last = ExcelBusyError(str(exc))
            if attempt < attempts - 1:
                delay = RETRY_DELAYS[min(attempt, len(RETRY_DELAYS) - 1)]
                log.info("读取失败，%.1fs 后重试（%s）", delay, last)
                time.sleep(delay)
        raise last if last else ExcelBusyError("未知读取错误")

    # ------------------------------------------------------------ 同步

    def sync(
        self,
        path: Optional[Path] = None,
        kind: str = "manual",
        force: bool = False,
        today: Optional[date] = None,
    ) -> SyncResult:
        target = Path(path or self.settings.get("excel_path"))
        today = today or date.today()
        started = now_iso()

        if not target.exists():
            result = SyncResult(ok=False, kind=kind, message="Excel 文件不存在：%s" % target,
                                finished_at=now_iso())
            self.last_result = result
            return result

        signature = file_signature(target)
        with self._lock:
            if not force and signature and signature == self._signature:
                present = [a for a in self.apps.load_all(include_removed=False)]
                result = SyncResult(ok=True, kind=kind, rows_total=len(present), rows_changed=0,
                                    message="文件无变化", finished_at=now_iso())
                self.last_result = result
                return result

            try:
                sheet = self._read_with_retry(target)
            except ExcelFormatError as exc:
                result = SyncResult(ok=False, kind=kind, message=str(exc), finished_at=now_iso())
                self._log_failure(kind, started, result.message)
                self.last_result = result
                return result
            except ExcelBusyError as exc:
                result = SyncResult(
                    ok=False, kind=kind,
                    message="Excel 正被其他程序占用，稍后自动重试（%s）" % exc,
                    finished_at=now_iso(),
                )
                self._log_failure(kind, started, result.message)
                self.last_result = result
                return result
            except Exception as exc:  # noqa: BLE001
                log.exception("读取 Excel 失败")
                result = SyncResult(ok=False, kind=kind, message="读取失败：%s" % exc,
                                    finished_at=now_iso())
                self._log_failure(kind, started, result.message)
                self.last_result = result
                return result

            result = self._apply(sheet, kind, today)
            self._signature = signature
            return result

    def _log_failure(self, kind: str, started: str, message: str) -> None:
        try:
            self.logs.add(kind, started, now_iso(), 0, 0, False, message)
        except Exception:  # noqa: BLE001
            log.exception("写同步日志失败")

    def _initial_start(self, record: ParsedRecord, today: date) -> Tuple[date, bool, str, str]:
        if record.status_code == st.APPLIED and record.applied_date:
            return record.applied_date, True, "exact", "import"
        if record.status_date:
            return record.status_date, True, "exact", "import"
        # 缺历史日期：以首次导入时间为起点，并明确标记「历史日期未知」
        return today, False, "unknown_date", "import"

    def _apply(self, sheet: ParsedSheet, kind: str, today: date) -> SyncResult:
        now = now_iso()
        result = SyncResult(ok=True, kind=kind, rows_total=len(sheet.records),
                            warnings=list(sheet.warnings), finished_at=now)
        existing: Dict[str, Application] = {a.uid: a for a in self.apps.load_all()}
        present_uids = set()
        started = now_iso()

        try:
            with self.db.lock, self.db.conn as conn:  # 单事务：失败则整体回滚
                for record in sheet.records:
                    present_uids.add(record.uid)
                    app = existing.get(record.uid)
                    if app is None:
                        start, known, confidence, source = self._initial_start(record, today)
                        app_id = self.apps.insert(record, start, known, now)
                        self.history.open_segment(
                            app_id, record.status_code, start, confidence, source
                        )
                        result.added += 1
                        result.rows_changed += 1
                        continue

                    changed, status_changed = self._update_one(app, record, now, today)
                    if status_changed:
                        result.status_changes += 1
                    if changed:
                        result.updated += 1
                        result.rows_changed += 1

                missing = [
                    uid for uid, app in existing.items()
                    if app.is_present and uid not in present_uids
                ]
                if missing:
                    result.removed = self.apps.mark_absent(missing, now)
                    result.rows_changed += result.removed

                self.logs.add(kind, started, now_iso(), result.rows_total,
                              result.rows_changed, True, "ok")
        except Exception as exc:  # noqa: BLE001
            log.exception("写入数据库失败")
            try:
                self.db.conn.rollback()
            except Exception:  # noqa: BLE001
                pass
            failure = SyncResult(ok=False, kind=kind, message="写入数据库失败：%s" % exc,
                                 finished_at=now_iso(), warnings=result.warnings)
            self._log_failure(kind, started, failure.message)
            self.last_result = failure
            return failure

        result.finished_at = now_iso()
        self.last_success_at = result.finished_at
        self.last_result = result
        if result.warnings:
            log.info("同步完成，%d 条警告", len(result.warnings))
        return result

    def _update_one(
        self, app: Application, record: ParsedRecord, now: str, today: date
    ) -> Tuple[bool, bool]:
        overrides = self.overrides.get(app.id)
        start = app.status_start_date
        known = app.status_date_known
        status_changed = record.status_code != app.status_code
        changed = False

        if status_changed:
            candidate = record.status_date or today
            if record.status_date and start and record.status_date < start:
                # 比既有起点更早的日期不可信，按今天计时
                candidate = today
            self.history.close_open(app.id, candidate)
            self.history.open_segment(
                app.id, record.status_code, candidate,
                "exact" if record.status_date else "inferred", "excel",
            )
            start, known = candidate, bool(record.status_date)
            changed = True
        elif record.status_date and start and record.status_date > start:
            # 用户在 Excel 里补了更晚的状态日期：视为手动校正
            self.history.set_open_start(app.id, record.status_date)
            start, known = record.status_date, True
            changed = True

        applied_date = record.applied_date
        override_applied = parse_date(overrides.get("applied_date"))
        if override_applied:
            applied_date = override_applied
        override_start = parse_date(overrides.get("status_start_date"))
        if override_start and override_start != start:
            self.history.set_open_start(app.id, override_start)
            start, known = override_start, True
            changed = True

        fields_changed = (
            app.company != record.company
            or app.position != record.position
            or app.status_code != record.status_code
            or app.status_raw != record.status_raw
            or app.status_valid != record.status_valid
            or app.applied_date != applied_date
            or app.status_start_date != start
            or app.status_date_known != known
            or app.excel_link != record.excel_link
            or app.note != record.note
            or app.row_index != record.row_index
            or not app.is_present
        )

        record.applied_date = applied_date
        self.apps.update(app.id, record, start, known, now)
        return bool(changed or fields_changed), status_changed
