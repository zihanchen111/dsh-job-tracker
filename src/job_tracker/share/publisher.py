"""发布端：把 Excel 副本上传到 WebDAV，带去抖、大小校验与可选脱敏。"""
from __future__ import annotations

import io
import logging
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

from ..config import MAX_PUBLISH_BYTES
from .webdav import WebDavClient, WebDavError

log = logging.getLogger(__name__)

NOTE_HEADERS = ("备注", "说明", "补充")


@dataclass
class PublishResult:
    ok: bool
    message: str = ""
    skipped: bool = False
    size: int = 0


def strip_note_column(data: bytes) -> bytes:
    """生成去掉备注列的副本（失败时退回原始内容）。"""
    try:
        from openpyxl import load_workbook

        workbook = load_workbook(io.BytesIO(data))
        sheet = workbook.worksheets[0]
        header = [str(cell.value).strip() if cell.value is not None else "" for cell in sheet[1]]
        index = next((i for i, name in enumerate(header) if name in NOTE_HEADERS), None)
        if index is None:
            return data
        for row in range(2, sheet.max_row + 1):
            sheet.cell(row=row, column=index + 1).value = None
        buffer = io.BytesIO()
        workbook.save(buffer)
        return buffer.getvalue()
    except Exception:  # noqa: BLE001
        log.warning("生成脱敏副本失败，改为发布原文件", exc_info=True)
        return data


class Publisher:
    def __init__(
        self,
        client: WebDavClient,
        min_interval: float = 30.0,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.client = client
        self.min_interval = min_interval
        self._clock = clock
        self._last = 0.0

    def publish(
        self, path: Path, strip_notes: bool = False, force: bool = False
    ) -> PublishResult:
        now = self._clock()
        if not force and self._last and now - self._last < self.min_interval:
            return PublishResult(ok=True, skipped=True, message="距上次发布太近，已跳过")

        path = Path(path)
        if not path.exists():
            return PublishResult(ok=False, message="本地 Excel 不存在，无法发布")
        size = path.stat().st_size
        if size > MAX_PUBLISH_BYTES:
            return PublishResult(ok=False, message="文件超过 20MB，已停止发布", size=size)

        data = path.read_bytes()
        if strip_notes:
            data = strip_note_column(data)

        try:
            self.client.ensure_dir()
            self.client.put_bytes(data)
        except WebDavError as exc:
            log.warning("发布失败：%s", exc.message)
            return PublishResult(ok=False, message=exc.message, size=len(data))
        except Exception as exc:  # noqa: BLE001
            log.exception("发布异常")
            return PublishResult(ok=False, message="发布失败：%s" % exc, size=len(data))

        self._last = now
        return PublishResult(ok=True, message="已发布", size=len(data))


@dataclass
class SharePublishResult:
    ok: bool
    skipped: bool = False
    message: str = ""
    json_size: int = 0
    xlsx_size: int = 0


class SharePublisher:
    """V2 发布器：JSON 快照为主，Excel 镜像兼容旧版父母端。"""

    def __init__(
        self,
        client: WebDavClient,
        min_interval: float = 30.0,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.client = client
        self.min_interval = min_interval
        self._clock = clock
        self._last = 0.0

    def publish(
        self,
        snapshot: bytes,
        xlsx: Optional[bytes] = None,
        force: bool = False,
    ) -> SharePublishResult:
        from .snapshot import LEGACY_XLSX_FILENAME, SNAPSHOT_FILENAME

        now = self._clock()
        if not force and self._last and now - self._last < self.min_interval:
            return SharePublishResult(ok=True, skipped=True, message="距上次发布太近，已跳过")
        if len(snapshot) > MAX_PUBLISH_BYTES:
            return SharePublishResult(ok=False, message="共享数据超过 20MB，已停止发布")

        try:
            self.client.ensure_dir()
            self.client.put_named(SNAPSHOT_FILENAME, snapshot)
        except WebDavError as exc:
            log.warning("发布共享快照失败：%s", exc.message)
            return SharePublishResult(ok=False, message=exc.message, json_size=len(snapshot))
        except Exception as exc:  # noqa: BLE001
            log.exception("发布共享快照异常")
            return SharePublishResult(ok=False, message="发布失败：%s" % exc, json_size=len(snapshot))

        xlsx_size = 0
        if xlsx:
            try:
                self.client.put_named(LEGACY_XLSX_FILENAME, xlsx)
                xlsx_size = len(xlsx)
            except Exception as exc:  # noqa: BLE001
                log.warning("旧版 Excel 镜像发布失败（不影响 JSON）：%s", exc)

        self._last = now
        return SharePublishResult(
            ok=True, message="已发布", json_size=len(snapshot), xlsx_size=xlsx_size
        )
