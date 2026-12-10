"""开机自启：写入当前用户的 Run 项，不需要管理员权限。"""
from __future__ import annotations

import sys
from pathlib import Path

try:
    import winreg
except ImportError:  # pragma: no cover - 非 Windows
    winreg = None  # type: ignore

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "JobTracker"


def launch_command() -> str:
    if getattr(sys, "frozen", False):
        return '"%s"' % sys.executable
    project_root = Path(__file__).resolve().parents[2]
    return '"%s" -m job_tracker' % (project_root / "run_dev.py")


def _open_key(write: bool = False):
    if winreg is None:
        return None
    access = winreg.KEY_READ | (winreg.KEY_SET_VALUE if write else 0)
    return winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, access)


def is_enabled() -> bool:
    if winreg is None:
        return False
    try:
        with _open_key() as key:
            value, _ = winreg.QueryValueEx(key, VALUE_NAME)
            return bool(value)
        return False
    except OSError:
        return False


def set_enabled(enabled: bool) -> bool:
    if winreg is None:
        return False
    try:
        if enabled:
            with _open_key(write=True) as key:
                winreg.SetValueEx(key, VALUE_NAME, 0, winreg.REG_SZ, launch_command())
        else:
            try:
                with _open_key(write=True) as key:
                    winreg.DeleteValue(key, VALUE_NAME)
            except FileNotFoundError:
                pass
        return True
    except OSError:
        return False
