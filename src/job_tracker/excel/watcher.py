"""文件监听：watchdog 目录事件 + 主线程防抖。"""
from __future__ import annotations

import logging
import threading
import time
from collections import deque
from pathlib import Path
from typing import Deque, Optional

from PySide6.QtCore import QObject, QTimer, Signal
from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer

log = logging.getLogger(__name__)

WATCH_SUFFIXES = (".xlsx", ".xlsm", ".xls")


class _Handler(FileSystemEventHandler):
    def __init__(self, sink: Deque[float]):
        self._sink = sink

    def _push(self, event) -> None:
        paths = [getattr(event, "src_path", "") or ""]
        dest = getattr(event, "dest_path", "")
        if dest:
            paths.append(dest)
        for raw in paths:
            name = Path(raw).name.lower()
            if name.endswith(WATCH_SUFFIXES) or name.startswith("~$"):
                self._sink.append(time.monotonic())
                return

    def on_modified(self, event):
        self._push(event)

    def on_created(self, event):
        self._push(event)

    def on_moved(self, event):
        self._push(event)

    def on_deleted(self, event):
        self._push(event)


class ExcelWatcher(QObject):
    """把文件事件合并成一次「可以读了」的通知。"""

    changed = Signal(str)

    def __init__(self, path: Optional[Path] = None, debounce_ms: int = 800, parent=None):
        super().__init__(parent)
        self._path = Path(path) if path else None
        self._debounce = debounce_ms / 1000.0
        self._events: Deque[float] = deque()
        self._observer: Optional[Observer] = None
        self._timer = QTimer(self)
        self._timer.setInterval(200)
        self._timer.timeout.connect(self._poll)

    @property
    def path(self) -> Optional[Path]:
        return self._path

    def _resolve_dir(self) -> Optional[Path]:
        path = self._path
        if not path:
            return None
        if path.exists():
            return path.parent
        if path.parent.exists():
            return path.parent
        return None

    def start(self) -> None:
        self.stop()
        directory = self._resolve_dir()
        if directory is None:
            log.warning("无法监听，目录不存在: %s", self._path)
            return
        try:
            observer = Observer()
            observer.schedule(_Handler(self._events), str(directory), recursive=False)
            observer.daemon = True
            observer.start()
            self._observer = observer
            self._timer.start()
            log.info("开始监听 %s", directory)
        except Exception as exc:  # noqa: BLE001
            log.error("监听启动失败: %s", exc)

    def stop(self) -> None:
        self._timer.stop()
        if self._observer is not None:
            try:
                self._observer.stop()
                self._observer.join(timeout=2)
            except Exception:  # noqa: BLE001
                pass
            self._observer = None
        self._events.clear()

    def set_path(self, path: Path) -> None:
        self._path = Path(path)
        self.start()

    def _poll(self) -> None:
        if not self._events:
            return
        now = time.monotonic()
        while self._events and now - self._events[0] > 10:
            self._events.popleft()
        if not self._events:
            return
        if now - self._events[-1] >= self._debounce:
            self._events.clear()
            self.changed.emit(str(self._path) if self._path else "")
