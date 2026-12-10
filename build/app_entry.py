"""PyInstaller 入口：把 src 目录加入搜索路径后再启动应用。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from job_tracker.__main__ import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
