"""订阅端：优先拉 JSON 快照，旧版回退 Excel，缓存到本地目录。"""
from __future__ import annotations

import json
import logging
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from .snapshot import (
    LEGACY_XLSX_FILENAME,
    SNAPSHOT_FILENAME,
    decode_snapshot,
)
from .webdav import WebDavClient, WebDavError

log = logging.getLogger(__name__)


@dataclass
class FetchResult:
    kind: str                       # "json" | "xlsx"
    path: Path
    payload: Optional[dict] = None


def _write_atomic(target: Path, data: bytes) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".shared-", suffix=".tmp", dir=str(target.parent))
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        os.replace(tmp_name, target)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise
    return target


def fetch_to_cache(client: WebDavClient, cache_path: Path) -> Path:
    """兼容旧接口：只拉 Excel。"""
    data = client.get_bytes()
    if not data:
        raise WebDavError("网盘上的共享文件是空的", "error")
    log.info("已下载共享文件：%d 字节 → %s", len(data), cache_path)
    return _write_atomic(Path(cache_path), data)


def fetch_snapshot(client: WebDavClient, cache_dir: Path) -> FetchResult:
    """优先 JSON；没有 JSON 时回退旧版 Excel。"""
    cache_dir = Path(cache_dir)
    try:
        data = client.get_named(SNAPSHOT_FILENAME)
        payload = decode_snapshot(data)
        target = _write_atomic(cache_dir / SNAPSHOT_FILENAME, data)
        log.info("已下载共享快照：%d 字节，%d 条记录",
                 len(data), len(payload.get("records", [])))
        return FetchResult(kind="json", path=target, payload=payload)
    except WebDavError as exc:
        if exc.kind != "not_found":
            raise
        log.info("网盘上没有 JSON 快照，回退旧版 Excel")
    except (ValueError, json.JSONDecodeError) as exc:
        raise WebDavError("共享数据解析失败：%s" % exc, "error")

    data = client.get_named(LEGACY_XLSX_FILENAME)
    target = _write_atomic(cache_dir / LEGACY_XLSX_FILENAME, data)
    log.info("已下载旧版共享 Excel：%d 字节", len(data))
    return FetchResult(kind="xlsx", path=target)
