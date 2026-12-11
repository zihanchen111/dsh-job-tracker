"""全局配置：路径、默认设置、常量。"""
from __future__ import annotations

import logging
import os
import sys
import tempfile
from pathlib import Path
from typing import List, Optional

APP_NAME = "求职进度"
APP_ID = "JobTracker"
VERSION = "3.0.0"
SLOGAN = "每一次努力，都在积累新的可能"

APP_ORG = "JobTracker"
LEGACY_APP_ID = "InternshipTracker"

TITLE_PRESETS = {
    "internship": "实习求职进度",
    "campus": "校招进度",
    "social": "社招进度",
    "general": "求职进度",
}


# ---------------------------------------------------------------- 路径

def resource_path(relative: str) -> Path:
    """返回打包后仍可用的资源路径。"""
    if getattr(sys, "frozen", False):
        base = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    else:
        base = Path(__file__).resolve().parents[2]
    return base / relative


_DATA_DIR_CACHE: Optional[Path] = None
_DATA_DIR_NOTE = ""


def _is_writable(path: Path) -> bool:
    """真实探测：能建目录、能写一个探针文件、能删掉它。"""
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / ".write-probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return True
    except OSError:
        return False


def data_dir_candidates() -> List[Path]:
    """数据目录候选，按优先级排列。

    某些受限环境（沙箱、受控文件夹、权限被改过的 AppData）写不了
    %LOCALAPPDATA%，这时要自动回退，而不是直接崩掉。
    """
    candidates: List[Path] = []
    override = os.environ.get("IT_DATA_DIR")
    if override:
        candidates.append(Path(override))
    local = os.environ.get("LOCALAPPDATA")
    if local:
        candidates.append(Path(local) / APP_ID)
    roaming = os.environ.get("APPDATA")
    if roaming:
        candidates.append(Path(roaming) / APP_ID)
    candidates.append(Path.home() / "Documents" / APP_ID)
    # 不再把数据放进运行组件目录：升级/替换 runtime 会丢数据。
    try:
        candidates.append(Path(tempfile.gettempdir()) / APP_ID)
    except OSError:
        # TEMP/TMP 指向不存在或不可写的目录时，tempfile 会直接抛错；
        # 这是最后兜底候选，不应让整个启动失败。
        pass
    return candidates


def app_data_dir() -> Path:
    global _DATA_DIR_CACHE, _DATA_DIR_NOTE
    if _DATA_DIR_CACHE is not None:
        return _DATA_DIR_CACHE

    tried: List[str] = []
    preferred = data_dir_candidates()[0]
    for candidate in data_dir_candidates():
        if _is_writable(candidate):
            _DATA_DIR_CACHE = candidate
            if candidate != preferred:
                _DATA_DIR_NOTE = (
                    "默认数据目录不可写，已改用：%s" % candidate
                )
            return candidate
        tried.append(str(candidate))
    raise RuntimeError(
        "无法创建数据目录，请检查磁盘权限。尝试过：\n" + "\n".join(tried)
    )


def data_dir_note() -> str:
    """回退过的话返回一句提示，供界面展示。"""
    return _DATA_DIR_NOTE


def reset_data_dir_cache() -> None:
    global _DATA_DIR_CACHE, _DATA_DIR_NOTE
    _DATA_DIR_CACHE = None
    _DATA_DIR_NOTE = ""


def is_demo() -> bool:
    return os.environ.get("IT_DEMO") == "1"


def db_path() -> Path:
    if is_demo():
        return app_data_dir() / "demo.db"
    return app_data_dir() / "tracker.db"


def status_path() -> Path:
    return app_data_dir() / "runtime-status.json"


def legacy_data_dir() -> Path:
    local = os.environ.get("LOCALAPPDATA")
    if not local:
        return Path.home() / "AppData" / "Local" / LEGACY_APP_ID
    return Path(local) / LEGACY_APP_ID


def migrate_legacy_data_dir() -> bool:
    """把 V1/V2 的旧数据目录复制到新目录；只复制，不删除。"""
    if is_demo() or os.environ.get("IT_DATA_DIR"):
        return False
    new_db = db_path()
    old_db = legacy_data_dir() / "tracker.db"
    if new_db.exists() or not old_db.exists():
        return False
    try:
        import shutil

        new_db.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(old_db, new_db)
        for suffix in ("-wal", "-shm"):
            source = Path(str(old_db) + suffix)
            if source.exists():
                shutil.copy2(source, Path(str(new_db) + suffix))
        logging.getLogger(__name__).info("已从旧数据目录迁移：%s", old_db)
        return True
    except OSError:
        logging.getLogger(__name__).exception("旧数据目录迁移失败")
        return False


def log_dir() -> Path:
    path = app_data_dir() / "logs"
    path.mkdir(parents=True, exist_ok=True)
    return path


def backup_dir() -> Path:
    path = app_data_dir() / "backup"
    path.mkdir(parents=True, exist_ok=True)
    return path


def default_excel_path() -> Path:
    """公开版不再猜测个人文件；Excel 仅作为用户主动导入的来源。"""
    return Path("")


def template_path() -> Path:
    return resource_path("templates/实习投递记录模板.xlsx")


# ---------------------------------------------------------------- 默认设置

DEFAULTS = {
    "app_title": TITLE_PRESETS["general"],
    "title_preset": "general",
    "onboarded_at": "",
    "sync_backend": "none",           # none | folder | webdav
    "folder_path": "",
    "excel_path": "",
    "refresh_interval_s": 1800,       # 定时轻量检查
    "full_sync_hour": 9,              # 每日完整同步时刻
    "always_on_top": False,
    "compact": False,
    "autostart": False,
    "link_autofill": True,            # 是否允许联网匹配官方招聘链接
    "link_stale_days": 30,            # 缓存链接复检周期
    "llm_enabled": False,
    "llm_base_url": "",
    "llm_model": "",
    "http_timeout_s": 10,
    "window_geometry": "",            # "x,y,w,h"
    "status_filter": "全部",
    "sort_key": "recent",
    "hide_ended": False,
    "long_wait_threshold": 10,
    # ---- 共享（WebDAV 发布 / 订阅）
    "source_mode": "local",            # local | remote
    "publish_enabled": False,
    "publish_dir": "",                 # 例：https://dav.example.com/dav/JobTracker/
    "publish_user": "",
    "publish_password": "",
    "publish_strip_notes": False,
    "remote_dir": "",
    "remote_user": "",
    "remote_password": "",
    "remote_time": "19:00",            # 每天几点拉取
    "remote_fetch_on_start": True,
    "remote_last_fetch": "",           # "YYYY-MM-DD HH:MM:SS"
    "publish_last_at": "",
    # ---- V2：本机录入、共享快照、角色
    "app_role": "manage",              # manage | view
    "excel_imported_at": "",           # 历史 Excel 导入标记（幂等）
    "publish_legacy_xlsx": True,       # 同时发布 Excel 镜像给旧版父母端
}

REMOTE_FILENAME = "internship.xlsx"
MAX_PUBLISH_BYTES = 20 * 1024 * 1024

LONG_WAIT_THRESHOLD = 10
REFRESH_INTERVAL_RANGE = (60, 7200)


def ensure_runtime_dirs() -> None:
    app_data_dir()
    log_dir()
    backup_dir()
