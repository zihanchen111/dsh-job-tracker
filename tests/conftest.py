"""pytest 公共夹具。"""
from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

# 测试期间的运行数据放在工作区内，避免污染真实的 %LOCALAPPDATA%
os.environ.setdefault("IT_DATA_DIR", str(ROOT / ".pytest-data"))

import pytest  # noqa: E402
from openpyxl import Workbook  # noqa: E402

from job_tracker.db.database import Database  # noqa: E402
from job_tracker.db.repositories import SettingsRepo  # noqa: E402
from job_tracker.excel.sync_service import SyncService  # noqa: E402


@pytest.fixture
def xlsx_factory(tmp_path):
    def make(rows, headers=("公司", "岗位", "流程", "投递日期"), name="测试.xlsx", extra=None):
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "Sheet1"
        sheet.append(list(headers))
        for row in rows:
            sheet.append(list(row))
        if extra:
            extra(sheet)
        path = Path(tmp_path) / name
        workbook.save(path)
        return path

    return make


@pytest.fixture
def env(tmp_path):
    """(db, settings, sync) 三件套，指向临时数据库。"""
    database = Database(Path(tmp_path) / "tracker.db")
    settings = SettingsRepo(database)
    sync = SyncService(database, settings)
    yield database, settings, sync
    database.close()
