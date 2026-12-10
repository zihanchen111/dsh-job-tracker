"""联网探测公司官方招聘页（用于验收与排障）。

用法：python tools/link_probe.py 星海智能 "云杉科技"
"""
from __future__ import annotations

import json
import sys
import tempfile
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from job_tracker.db.database import Database  # noqa: E402
from job_tracker.db.repositories import SettingsRepo  # noqa: E402
from job_tracker.links.service import LinkService  # noqa: E402


def main(names) -> int:
    if not names:
        names = ["星海智能"]
    temp_dir = Path(tempfile.mkdtemp(prefix="it-probe-"))
    db = Database(temp_dir / "probe.db")
    settings = SettingsRepo(db)
    settings.set("http_timeout_s", 10)
    settings.set("link_autofill", True)
    service = LinkService(db, settings)
    exit_code = 0
    for name in names:
        outcome = service.resolve(name, force=True)
        payload = asdict(outcome)
        payload["ok"] = outcome.ok
        print(json.dumps(payload, ensure_ascii=False))
        if not outcome.ok:
            exit_code = 1
    db.close()
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
