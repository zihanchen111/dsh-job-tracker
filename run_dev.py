"""开发/源码运行入口：python run_dev.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from job_tracker.__main__ import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
