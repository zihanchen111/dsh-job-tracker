"""应用控制器：把数据库、同步、链接匹配、托盘与窗口粘在一起。"""
from __future__ import annotations

import logging
import os
import subprocess
from collections import deque
from datetime import date, datetime
from pathlib import Path
from typing import Deque, Dict, List, Optional, Set

from PySide6.QtCore import QObject, QRunnable, QThreadPool, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QApplication

from . import config, startup
from .db.database import Database
from .db.repositories import (
    ApplicationRepo,
    HistoryRepo,
    LinkRepo,
    OverrideRepo,
    SettingsRepo,
    parse_date,
)
from .domain.models import RecordInput, RecordView, SyncResult
from .domain.record_service import RecordError, RecordService
from .domain.views import build_views
from .excel.export import export_bytes
from .excel.sync_service import SyncService
from .excel.watcher import ExcelWatcher
from .links.service import LinkService, ResolveOutcome
from .llm.client import LlmClient
from .share import schedule
from .share.publisher import SharePublisher
from .share.snapshot import (
    SNAPSHOT_FILENAME,
    build_snapshot,
    decode_snapshot,
    encode_snapshot,
    views_from_snapshot,
)
from .share.subscriber import fetch_snapshot
from .share.webdav import WebDavClient, WebDavConfig, WebDavError
from .security import SecretError, unprotect
from .security.migrate import encrypt_existing

log = logging.getLogger(__name__)


class TaskSignals(QObject):
    done = Signal(object)
    failed = Signal(str)


class Task(QRunnable):
    def __init__(self, fn):
        super().__init__()
        self.fn = fn
        self.signals = TaskSignals()

    def run(self) -> None:  # pragma: no cover - 线程内执行
        try:
            result = self.fn()
        except Exception as exc:  # noqa: BLE001
            log.exception("后台任务失败")
            try:
                self.signals.failed.emit(str(exc))
            except RuntimeError:
                log.info("程序退出中，忽略后台失败回调")
            return
        try:
            self.signals.done.emit(result)
        except RuntimeError:
            log.info("程序退出中，忽略后台完成回调")


class Controller(QObject):
    data_changed = Signal()
    sync_started = Signal(str)
    sync_finished = Signal(object)
    link_changed = Signal(str, object)
    notice = Signal(str)

    def __init__(self, app: QApplication, db_file: Optional[Path] = None):
        super().__init__()
        self.app = app
        config.ensure_runtime_dirs()
        self.db = Database(db_file)
        self.settings = SettingsRepo(self.db)
        self.apps = ApplicationRepo(self.db)
        self.history = HistoryRepo(self.db)
        self.overrides = OverrideRepo(self.db)
        self.link_repo = LinkRepo(self.db)
        # 触发一次连接，让损坏检测与恢复尽早发生（恢复发生在第一次取连接时）
        try:
            self.db.conn.execute("SELECT 1")
        except Exception:  # noqa: BLE001
            log.exception("数据库初始化失败")
        try:
            migrated = encrypt_existing(self.settings)
            if migrated:
                log.info("已加密 %d 个历史明文凭据", migrated)
        except Exception:  # noqa: BLE001
            log.exception("凭据迁移失败")

        self.sync = SyncService(self.db, self.settings)
        self.links = LinkService(self.db, self.settings)
        self.records = RecordService(self.db)
        self.watcher = ExcelWatcher(Path(str(self.settings.get("excel_path"))))
        self.watcher.changed.connect(self._on_file_changed)

        self.pool = QThreadPool()
        self.pool.setMaxThreadCount(3)
        self._tasks: Set[Task] = set()

        self._views: List[RecordView] = []
        self._outcomes: Dict[str, ResolveOutcome] = {}
        self._last_warning = ""
        self._link_queue: Deque[str] = deque()
        self._link_queued: Set[str] = set()
        self._link_active = False
        self._syncing = False
        self._today = date.today()
        self._last_daily: Optional[date] = None
        self.window = None

        self._refresh_timer = QTimer(self)
        self._refresh_timer.timeout.connect(lambda: self.sync_now(manual=False))
        self._daily_timer = QTimer(self)
        self._daily_timer.setInterval(60_000)
        self._daily_timer.timeout.connect(self._check_daily)
        self._date_timer = QTimer(self)
        self._date_timer.setInterval(60_000)
        self._date_timer.timeout.connect(self._check_date_flip)

        # ---- 共享：订阅端每天到点检查，发布端同步后上传
        self._remote_timer = QTimer(self)
        self._remote_timer.setInterval(60_000)
        self._remote_timer.timeout.connect(self._check_remote_due)
        self._remote_fetching = False
        self._remote_offline = False
        self._remote_retries_left = 0
        self._publish_active = False
        self._remote_payload: Optional[dict] = None
        self._remote_used_json = False
        self._last_saved_at = ""
        self._closing = False

        if self.db.recovered:
            QTimer.singleShot(500, lambda: self.notice.emit(self.db.recovery_message))

    def _secret(self, key: str) -> str:
        """读取并解密凭据；解密失败时返回空串并提示重填。"""
        raw = str(self.settings.get(key) or "")
        if not raw:
            return ""
        try:
            return unprotect(raw)
        except SecretError as exc:
            log.warning("凭据 %s 无法解密：%s", key, exc)
            self.notice.emit("本机凭据无法解密，请在设置中重新输入")
            return ""

    # ------------------------------------------------------------ 生命周期

    def attach_window(self, window) -> None:
        self.window = window

    def start(self) -> None:
        self._configure_llm()
        self.reload_views()
        self._apply_timers()
        self._date_timer.start()
        if self.is_remote_mode():
            self._start_remote()
        else:
            self._start_local()

    def _start_local(self) -> None:
        """V2：SQLite 是唯一权威源，不再监听 Excel。"""
        try:
            self.watcher.stop()
        except Exception:  # noqa: BLE001
            pass
        self._daily_timer.start()
        self._ensure_legacy_import()
        self.reload_views()
        if self.settings.get_bool("publish_enabled", False):
            self._publish_async(force=True)

    def _ensure_legacy_import(self) -> None:
        """首次升级时把历史 Excel 完整导入一次，之后不再自动读取 Excel。"""
        if str(self.settings.get("excel_imported_at") or ""):
            return
        raw_path = str(self.settings.get("excel_path") or "").strip()
        if not raw_path:
            return
        path = Path(raw_path)
        if not path.is_file():
            log.info("没有可导入的历史 Excel：%s", path)
            return
        log.info("首次导入历史 Excel：%s", path)
        try:
            result = self.sync.sync(path, kind="import", force=True)
            if result.ok:
                self.settings.set(
                    "excel_imported_at", datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                )
                log.info("历史导入完成：%d 条", result.rows_total)
            else:
                self.notice.emit("历史 Excel 导入失败：%s" % result.message)
        except Exception as exc:  # noqa: BLE001
            log.exception("历史导入异常")
            self.notice.emit("历史 Excel 导入失败：%s" % exc)

    def _start_remote(self) -> None:
        log.info("共享订阅模式启动")
        try:
            self.watcher.stop()
        except Exception:  # noqa: BLE001
            pass
        self._daily_timer.stop()
        self._refresh_timer.stop()
        self._remote_timer.start()

        cached = self.remote_cache_path().parent / SNAPSHOT_FILENAME
        if cached.exists():
            try:
                self._remote_payload = decode_snapshot(cached.read_bytes())
                self._remote_used_json = True
                self.reload_views()
            except Exception:  # noqa: BLE001
                log.warning("本地共享快照缓存不可读", exc_info=True)

        if self.settings.get_bool("remote_fetch_on_start", True):
            now = datetime.now()
            last = schedule.parse_stamp(str(self.settings.get("remote_last_fetch") or ""))
            target = str(self.settings.get("remote_time") or "19:00")
            if schedule.should_fetch_on_start(now, last, target):
                self.fetch_remote(manual=False)
        elif self._remote_payload is None:
            self.notice.emit("尚未获取共享数据：请在设置里填写订阅地址与账号")

    def shutdown(self) -> None:
        self._closing = True
        try:
            self.watcher.stop()
        except Exception:  # noqa: BLE001
            pass
        for timer in (self._refresh_timer, self._daily_timer, self._date_timer, self._remote_timer):
            timer.stop()
        self.pool.clear()
        self.pool.waitForDone(2000)
        try:
            self.db.close()
        except Exception:  # noqa: BLE001
            pass

    def _apply_timers(self) -> None:
        seconds = max(60, min(7200, self.settings.get_int("refresh_interval_s", 1800)))
        self._refresh_timer.setInterval(seconds * 1000)
        if not self.is_remote_mode():
            self._refresh_timer.start()

    def _submit(self, work, on_done, on_failed=None) -> None:
        task = Task(work)

        def _done(result) -> None:
            self._tasks.discard(task)
            if self._closing:
                return
            on_done(result)

        def _failed(message: str) -> None:
            self._tasks.discard(task)
            if self._closing:
                return
            (on_failed or self._unhandled_failure)(message)

        task.signals.done.connect(_done)
        task.signals.failed.connect(_failed)
        self._tasks.add(task)
        self.pool.start(task)

    def _unhandled_failure(self, message: str) -> None:
        log.error("任务失败: %s", message)
        self.notice.emit("后台任务失败：%s" % message)

    # ------------------------------------------------------------ 共享

    def is_remote_mode(self) -> bool:
        return str(self.settings.get("source_mode") or "local") == "remote"

    def remote_cache_path(self) -> Path:
        return config.app_data_dir() / "shared" / config.REMOTE_FILENAME

    def _remote_client(self) -> Optional[WebDavClient]:
        directory = str(self.settings.get("remote_dir") or "")
        user = str(self.settings.get("remote_user") or "")
        password = self._secret("remote_password")
        if not (directory and user and password):
            return None
        return WebDavClient(WebDavConfig(directory=directory, username=user, password=password))

    def _publish_client(self) -> Optional[WebDavClient]:
        directory = str(self.settings.get("publish_dir") or "")
        user = str(self.settings.get("publish_user") or "")
        password = self._secret("publish_password")
        if not (directory and user and password):
            return None
        return WebDavClient(WebDavConfig(directory=directory, username=user, password=password))

    def test_connection(self, mode: str) -> str:
        """给设置面板用的同步自检（在后台线程里调用）。"""
        if mode == "publish":
            client = self._publish_client()
        else:
            client = self._remote_client()
        if client is None:
            raise WebDavError("请先填写地址、账号和应用密码", "error")
        return client.check()

    def fetch_remote(self, manual: bool = False) -> None:
        if self._remote_fetching:
            log.info("正在拉取共享数据，忽略本次请求")
            return
        client = self._remote_client()
        if client is None:
            self._remote_offline = True
            self.notice.emit("共享订阅未配置：请填写地址、账号与应用密码")
            self.sync_finished.emit(
                SyncResult(ok=False, kind="remote", message="共享订阅未配置")
            )
            return
        cache_dir = self.remote_cache_path().parent
        self._remote_fetching = True
        self.sync_started.emit("remote")
        log.info("开始拉取共享数据（manual=%s）", manual)

        def work():
            return fetch_snapshot(client, cache_dir)

        self._submit(work, self._on_remote_done, self._on_remote_failed)

    def _on_remote_done(self, fetched) -> None:
        self._remote_fetching = False
        self._remote_offline = False
        self._remote_retries_left = 2
        self.settings.set(
            "remote_last_fetch", datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        )
        if fetched.kind == "json":
            self._remote_payload = fetched.payload
            self._remote_used_json = True
            self.reload_views()
            count = len(self._views)
            self.sync_finished.emit(
                SyncResult(ok=True, kind="remote", rows_total=count, message="共享数据已更新")
            )
            self._enqueue_missing_links()
            return

        # 旧版 Excel 回退
        self._remote_payload = None
        self._remote_used_json = False
        result = self.sync.sync(fetched.path, kind="remote", force=True)
        self.reload_views()
        self.sync_finished.emit(result)
        if result.ok:
            self._enqueue_missing_links()
        else:
            self.notice.emit("共享文件读取失败：%s" % result.message)

    def _on_remote_failed(self, message: str) -> None:
        self._remote_fetching = False
        self._remote_offline = True
        log.warning("拉取共享数据失败：%s", message)
        self.notice.emit("共享数据更新失败：%s" % message)
        self.sync_finished.emit(SyncResult(ok=False, kind="remote", message=message))
        if self._remote_retries_left > 0:
            self._remote_retries_left -= 1
            QTimer.singleShot(3600_000, lambda: self.fetch_remote(manual=False))

    def _check_remote_due(self) -> None:
        if not self.is_remote_mode() or self._remote_fetching:
            return
        now = datetime.now()
        last = schedule.parse_stamp(str(self.settings.get("remote_last_fetch") or ""))
        target = str(self.settings.get("remote_time") or "19:00")
        if schedule.is_due(now, last, target):
            log.info("到达每日更新时间 %s，开始拉取", target)
            self.fetch_remote(manual=False)

    def _publish_async(self, force: bool = False) -> None:
        if self.is_remote_mode() or self._publish_active:
            return
        if not self.settings.get_bool("publish_enabled", False):
            return
        client = self._publish_client()
        if client is None:
            return
        snapshot_bytes = encode_snapshot(build_snapshot(self._views))
        legacy = self.settings.get_bool("publish_legacy_xlsx", True)
        xlsx_bytes = None
        if legacy:
            try:
                xlsx_bytes = export_bytes(self._views)
            except Exception:  # noqa: BLE001
                log.warning("生成 Excel 镜像失败，仅发布 JSON", exc_info=True)
        publisher = SharePublisher(client)
        self._publish_active = True
        log.info("开始发布共享快照（%d 条记录）", len(self._views))

        def work():
            return publisher.publish(snapshot_bytes, xlsx_bytes, force=force)

        self._submit(work, self._on_publish_done, self._on_publish_failed)

    def _on_publish_done(self, result) -> None:
        self._publish_active = False
        if result.ok and not result.skipped:
            self.settings.set("publish_last_at", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
            log.info("发布成功：JSON %d 字节 / Excel %d 字节", result.json_size, result.xlsx_size)
            self.data_changed.emit()
        elif not result.ok:
            log.warning("发布失败：%s", result.message)
            self.notice.emit("发布到网盘失败：%s" % result.message)

    def _on_publish_failed(self, message: str) -> None:
        self._publish_active = False
        self.notice.emit("发布到网盘失败：%s" % message)

    # ------------------------------------------------------------ 视图

    def views(self) -> List[RecordView]:
        return list(self._views)

    def reload_views(self) -> None:
        if self.is_remote_mode() and self._remote_payload is not None:
            self._views = views_from_snapshot(self._remote_payload, today=date.today())
            self.data_changed.emit()
            return
        with self.db.lock:
            applications = self.apps.load_all()
            links = self.link_repo.load_all()
            overrides = {app.id: self.overrides.get(app.id) for app in applications}
        self._views = build_views(applications, links, overrides, today=date.today())
        self.data_changed.emit()

    def is_view_mode(self) -> bool:
        return str(self.settings.get("app_role") or "manage") == "view"

    def can_edit(self) -> bool:
        """展示模式与远程订阅都不允许写入。"""
        return not self.is_view_mode() and not self.is_remote_mode()

    def status_text(self) -> str:
        count = len([view for view in self._views if view.is_present])
        if self.is_remote_mode():
            if self._remote_payload is not None:
                stamp_text = str(self._remote_payload.get("generated_at") or "")
                if stamp_text:
                    try:
                        stamp_text = datetime.strptime(
                            stamp_text[:19], "%Y-%m-%d %H:%M:%S"
                        ).strftime("%m-%d %H:%M")
                    except ValueError:
                        pass
                text = "共享数据 · %s · %d 条记录" % (stamp_text or "已更新", count)
            else:
                stamp = schedule.parse_stamp(str(self.settings.get("remote_last_fetch") or ""))
                text = (
                    "共享数据 · %s 更新 · %d 条记录" % (stamp.strftime("%H:%M"), count)
                    if stamp
                    else "共享数据 · 尚未更新"
                )
            if self._remote_offline:
                text += " · 离线"
            return text

        text = "本地数据 · %d 条记录" % count
        if self._last_saved_at:
            text = "已保存 %s · %d 条记录" % (self._last_saved_at, count)
        if self.is_view_mode():
            text += " · 只读"
        published = schedule.parse_stamp(str(self.settings.get("publish_last_at") or ""))
        if self.settings.get_bool("publish_enabled", False) and published:
            text += " · 已发布 %s" % published.strftime("%H:%M")
        return text

    def link_for(self, company: str) -> Optional[ResolveOutcome]:
        from .domain.identity import normalize_company

        return self._outcomes.get(normalize_company(company))

    def cached_links(self) -> List[Dict[str, object]]:
        with self.db.lock:
            entries = list(self.link_repo.load_all().values())
        return sorted(entries, key=lambda item: str(item.get("company") or ""))

    # ------------------------------------------------------------ 同步

    def sync_now(self, manual: bool = False, force: bool = False) -> None:
        """V2 本地模式：刷新视图（重算等待天数）并按需重新发布。"""
        if self.is_remote_mode():
            self.fetch_remote(manual=manual)
            return
        log.info("刷新本地数据（manual=%s）", manual)
        self.reload_views()
        if self.settings.get_bool("publish_enabled", False):
            self._publish_async(force=True)
        self.data_changed.emit()

    def import_excel(self, source: Optional[Path] = None) -> SyncResult:
        """手动从 Excel 合并导入（幂等）。"""
        path = Path(source) if source is not None else Path(
            str(self.settings.get("excel_path") or "")
        )
        if not path.is_file():
            return SyncResult(ok=False, kind="import", message="找不到 Excel：%s" % path)
        result = self.sync.sync(path, kind="import", force=True)
        if result.ok:
            self.settings.set("excel_imported_at", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
            self._last_saved_at = datetime.now().strftime("%H:%M")
            if source is not None:
                self.settings.set("excel_path", str(path))
            self.reload_views()
            self._publish_async(force=True)
        return result

    def export_excel(self, target: Path) -> Path:
        data = export_bytes(self._views)
        target = Path(target)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        log.info("已导出 Excel：%s（%d 字节）", target, len(data))
        return target

    def _after_write(self, company: str = "") -> None:
        self._last_saved_at = datetime.now().strftime("%H:%M:%S")
        self.reload_views()
        if company:
            self.resolve_link(company, force=False)
        if self.settings.get_bool("publish_enabled", False):
            self._publish_async(force=True)
        self.data_changed.emit()

    def create_record(self, data: RecordInput) -> str:
        if not self.can_edit():
            raise RecordError("当前是只读的展示模式，不能新增记录")
        uid = self.records.create(data)
        self._after_write(data.company)
        return uid

    def update_record(self, uid: str, data: RecordInput):
        if not self.can_edit():
            raise RecordError("当前是只读的展示模式，不能修改记录")
        result = self.records.update(uid, data)
        self._after_write(data.company)
        return result

    def delete_record(self, uid: str) -> None:
        if not self.can_edit():
            raise RecordError("当前是只读的展示模式，不能删除记录")
        self.records.delete(uid)
        self._after_write()

    def custom_status_options(self):
        return self.records.custom_labels()

    def record_for_edit(self, uid: str):
        return self.records.get(uid)

    def _on_sync_done(self, result: SyncResult) -> None:
        self._syncing = False
        self.reload_views()
        log.info(
            "同步完成 kind=%s rows=%d changed=%d removed=%d status=%d ok=%s msg=%s",
            result.kind, result.rows_total, result.rows_changed, result.removed,
            result.status_changes, result.ok, result.message,
        )
        self._last_warning = next(
            (w for w in result.warnings if "重复" in w), ""
        )
        self.sync_finished.emit(result)
        if result.ok:
            self._enqueue_missing_links()
            if self.settings.get_bool("publish_enabled", False) and not self.is_remote_mode():
                self._publish_async()
            if result.status_changes:
                self.notice.emit("有 %d 条记录状态发生变化" % result.status_changes)
            if self._last_warning:
                self.notice.emit(self._last_warning)
        else:
            self.notice.emit(result.message)
            QTimer.singleShot(30_000, lambda: self.sync_now(manual=False))

    def _on_sync_failed(self, message: str) -> None:
        self._syncing = False
        self.sync_finished.emit(SyncResult(ok=False, kind="auto", message=message))

    def _on_file_changed(self, _path: str) -> None:
        log.info("检测到 Excel 文件变化")
        self.sync_now(manual=False)

    def _check_daily(self) -> None:
        now = datetime.now()
        if self._last_daily == now.date():
            return
        if now.hour >= self.settings.get_int("full_sync_hour", 9):
            self._last_daily = now.date()
            self.sync_now(manual=False, force=True)

    def _check_date_flip(self) -> None:
        if date.today() != self._today:
            self._today = date.today()
            self.reload_views()

    def recompute(self) -> None:
        self.reload_views()

    # ------------------------------------------------------------ 链接

    def resolve_link(self, company: str, force: bool = False) -> None:
        from .domain.identity import normalize_company

        key = normalize_company(company)
        if not key:
            return
        if not force:
            existing = self._outcomes.get(key)
            if existing and existing.status == "verified":
                self.link_changed.emit(company, existing)
                return
        if key in self._link_queued:
            return
        self._link_queued.add(key)
        if force:
            self._link_queue.appendleft((company, True))
        else:
            self._link_queue.append((company, False))
        self._pump_links()

    def _enqueue_missing_links(self) -> None:
        if not self.settings.get_bool("link_autofill", True):
            return
        if self.is_remote_mode() or self.is_view_mode():
            # 共享模式使用发布端带过来的链接，避免两端不一致
            return
        for view in self._views:
            if not view.is_present:
                continue
            if view.link_url and view.link_status == "verified":
                continue
            if view.link_status == "pending_confirm":
                continue
            self.resolve_link(view.company, force=False)

    def _pump_links(self) -> None:
        if self._link_active or not self._link_queue:
            return
        company, force = self._link_queue.popleft()
        from .domain.identity import normalize_company

        key = normalize_company(company)
        self._link_active = True

        def work() -> ResolveOutcome:
            return self.links.resolve(company, force=force)

        self._submit(
            work,
            lambda outcome: self._on_link_done(company, key, outcome),
            lambda message: self._on_link_failed(company, key, message),
        )

    def _on_link_done(self, company: str, key: str, outcome: ResolveOutcome) -> None:
        self._link_active = False
        self._link_queued.discard(key)
        self._outcomes[key] = outcome
        self.reload_views()
        self.link_changed.emit(company, outcome)
        if self.settings.get_bool("publish_enabled", False) and not self.is_remote_mode():
            self._publish_async(force=False)
        self._pump_links()

    def _on_link_failed(self, company: str, key: str, message: str) -> None:
        self._link_active = False
        self._link_queued.discard(key)
        outcome = ResolveOutcome(company, status="none", message="匹配失败：%s" % message)
        self._outcomes[key] = outcome
        self.link_changed.emit(company, outcome)
        self._pump_links()

    def set_manual_link(self, company: str, url: str) -> None:
        from .domain.identity import normalize_company

        if self.links.set_manual(company, url):
            key = normalize_company(company)
            self._outcomes[key] = ResolveOutcome(
                company=company, url=url, page_type="manual", status="verified",
                message="已手动设置", source="manual",
            )
            self.reload_views()

    def choose_candidate(self, company: str, url: str) -> None:
        from .domain.identity import normalize_company

        if self.links.choose_candidate(company, url):
            key = normalize_company(company)
            self._outcomes[key] = ResolveOutcome(
                company=company, url=url, status="verified", message="已确认",
                source="manual",
            )
            self.reload_views()

    def forget_link(self, company_norm: str) -> None:
        with self.db.lock:
            self.link_repo.delete(company_norm)
            self.db.conn.commit()
        self._outcomes.pop(company_norm, None)
        self.reload_views()

    def refresh_link_cache(self) -> None:
        def work():
            return self.links.refresh_stale(limit=5)

        self._submit(work, self._on_cache_refreshed)

    def _on_cache_refreshed(self, changed) -> None:
        self.reload_views()
        if changed:
            self.notice.emit("%d 条链接已失效，需要重新匹配" % len(changed))

    # ------------------------------------------------------------ 设置与动作

    def set_override(self, uid: str, field: str, value: Optional[str]) -> None:
        app = next((item for item in self.apps.load_all() if item.uid == uid), None)
        if app is None:
            return
        with self.db.lock:
            self.overrides.set(app.id, field, value)
            if value:
                parsed = parse_date(value)
                if parsed and field == "status_start_date":
                    self.history.set_open_start(app.id, parsed)
                    self.apps.set_start(app.id, parsed, True)
                elif parsed and field == "applied_date":
                    self.db.conn.execute(
                        "UPDATE applications SET applied_date = ? WHERE id = ?",
                        (parsed.isoformat(), app.id),
                    )
                    if app.status_code == "applied":
                        self.history.set_open_start(app.id, parsed)
                        self.apps.set_start(app.id, parsed, True)
            self.db.conn.commit()
        self.reload_views()

    def apply_settings(self, values: Dict[str, object]) -> None:
        old_mode = "remote" if self.is_remote_mode() else "local"
        old_path = str(self.settings.get("excel_path"))
        old_remote = (
            str(self.settings.get("remote_dir") or ""),
            str(self.settings.get("remote_user") or ""),
            str(self.settings.get("remote_password") or ""),
        )
        for key, value in values.items():
            self.settings.set(key, value)
        new_mode = "remote" if self.is_remote_mode() else "local"
        new_path = str(self.settings.get("excel_path"))
        new_remote = (
            str(self.settings.get("remote_dir") or ""),
            str(self.settings.get("remote_user") or ""),
            str(self.settings.get("remote_password") or ""),
        )
        self._configure_llm()
        self._apply_timers()

        if new_mode != old_mode:
            if new_mode == "remote":
                self.watcher.stop()
                self._daily_timer.stop()
                self._refresh_timer.stop()
                self.settings.set("remote_last_fetch", "")
                self._remote_timer.start()
                self.fetch_remote(manual=True)
            else:
                self._remote_timer.stop()
                self._remote_payload = None
                self.watcher.stop()
                self._daily_timer.start()
                self._refresh_timer.start()
                self.reload_views()
                if self.settings.get_bool("publish_enabled", False):
                    self._publish_async(force=True)
        elif new_mode == "remote":
            if new_remote != old_remote:
                self.settings.set("remote_last_fetch", "")
                self.fetch_remote(manual=True)
        else:
            if new_path and new_path != old_path:
                log.info("Excel 路径更新为 %s（V2 仅用于导入/导出）", new_path)
            if self.settings.get_bool("publish_enabled", False):
                self._publish_async(force=True)

        self.reload_views()
        if self.window is not None:
            keep = bool(values.get("compact", False))
            if keep != getattr(self.window, "_compact", False):
                self.window._toggle_compact(keep)
            if hasattr(self.window, "apply_role"):
                self.window.apply_role()

    def set_autostart(self, enabled: bool) -> None:
        ok = startup.set_enabled(enabled)
        if ok:
            self.settings.set("autostart", enabled)
        else:
            self.notice.emit("开机自启动设置失败（可能被系统策略限制）")

    def autostart_enabled(self) -> bool:
        return startup.is_enabled()

    def open_url(self, url: str) -> None:
        if not url:
            return
        log.info("打开链接：%s", url)
        try:
            if QDesktopServices.openUrl(QUrl(url)):
                return
        except Exception:  # noqa: BLE001
            log.exception("QDesktopServices 打开失败")
        try:
            os.startfile(url)  # type: ignore[attr-defined]
            return
        except Exception:  # noqa: BLE001
            log.info("os.startfile 打开失败，改用 cmd start")
        try:
            subprocess.Popen('start "" "%s"' % url, shell=True)
        except Exception:  # noqa: BLE001
            log.exception("无法打开浏览器")
            self.notice.emit("无法打开浏览器，请手动复制链接：%s" % url)

    def open_excel_file(self) -> None:
        if self.is_remote_mode():
            self.notice.emit("共享订阅模式下，本机没有那份 Excel")
            return
        path = Path(str(self.settings.get("excel_path")))
        if path.exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
        else:
            self.notice.emit("Excel 文件不存在：%s" % path)
            parent = path.parent if path.parent.exists() else Path.home()
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(parent)))

    def _configure_llm(self) -> None:
        enabled = self.settings.get_bool("llm_enabled", False)
        base = str(self.settings.get("llm_base_url") or "")
        model = str(self.settings.get("llm_model") or "")
        key = self._secret("llm_api_key")
        if enabled and base and model:
            client = LlmClient(base, model, key or None)
            self.links.llm = client if client.ready else None
        else:
            self.links.llm = None
