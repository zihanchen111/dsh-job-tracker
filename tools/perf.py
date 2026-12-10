"""性能测量：冷启动、同步、首屏渲染、增量刷新。"""
from __future__ import annotations

import os
import statistics
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("IT_DATA_DIR", tempfile.mkdtemp(prefix="it-perf-"))

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from PySide6.QtWidgets import QApplication  # noqa: E402

from job_tracker.app import Controller  # noqa: E402
from job_tracker.domain.views import build_views  # noqa: E402
from job_tracker.ui.main_window import MainWindow  # noqa: E402
from job_tracker.ui import theme  # noqa: E402


def ms(value: float) -> str:
    return "%.0f ms" % (value * 1000)


def main() -> int:
    excel = ROOT / "tests" / "fixtures" / "mock_120.xlsx"
    app = QApplication.instance() or QApplication([])
    app.setStyleSheet(theme.stylesheet())

    tmp = Path(tempfile.mkdtemp(prefix="it-perf-db-"))
    t0 = time.perf_counter()
    controller = Controller(app, tmp / "perf.db")
    controller.settings.set("excel_path", str(excel))
    controller.settings.set("link_autofill", False)
    t_controller = time.perf_counter() - t0

    t0 = time.perf_counter()
    result = controller.sync.sync(excel, kind="manual", force=True)
    t_sync = time.perf_counter() - t0

    t0 = time.perf_counter()
    controller.reload_views()
    t_views = time.perf_counter() - t0

    t0 = time.perf_counter()
    window = MainWindow(controller)
    window.resize(420, 700)
    window.show()
    app.processEvents()
    t_first = time.perf_counter() - t0

    refreshes = []
    for _ in range(5):
        t0 = time.perf_counter()
        window.refresh()
        app.processEvents()
        refreshes.append(time.perf_counter() - t0)

    # 纯数据层：120 条视图计算
    apps = controller.apps.load_all()
    t0 = time.perf_counter()
    for _ in range(50):
        build_views(apps, {}, {}, today=__import__("datetime").date.today())
    t_build = (time.perf_counter() - t0) / 50

    print("记录数:", result.rows_total)
    print("控制器初始化:", ms(t_controller))
    print("首次全量同步（120 条）:", ms(t_sync))
    print("视图合并:", ms(t_views))
    print("窗口构建 + 首屏渲染:", ms(t_first))
    print("增量刷新（重建 %d 张卡片）中位数:" % len(window._cards), ms(statistics.median(refreshes)))
    print("单次 build_views:", ms(t_build))
    controller.shutdown()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
