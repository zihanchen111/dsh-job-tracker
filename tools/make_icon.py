"""生成应用图标（PNG + ICO），只用 Qt 绘制，不依赖第三方库。

用法：python tools/make_icon.py
"""
from __future__ import annotations

import os
import struct
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from PySide6.QtCore import QBuffer, QIODevice  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from job_tracker.ui import icons  # noqa: E402

SIZES = [16, 24, 32, 48, 64, 128, 256]


def png_bytes(pixmap) -> bytes:
    buffer = QBuffer()
    buffer.open(QIODevice.WriteOnly)
    pixmap.save(buffer, "PNG")
    data = bytes(buffer.data())
    buffer.close()
    return data


def build_ico(images) -> bytes:
    header = struct.pack("<HHH", 0, 1, len(images))
    offset = 6 + 16 * len(images)
    entries = b""
    payload = b""
    for size, data in images:
        dimension = 0 if size >= 256 else size
        entries += struct.pack(
            "<BBBBHHII", dimension, dimension, 0, 0, 1, 32, len(data), offset
        )
        offset += len(data)
        payload += data
    return header + entries + payload


def main() -> int:
    app = QApplication.instance() or QApplication([])  # noqa: F841
    assets = ROOT / "assets"
    assets.mkdir(parents=True, exist_ok=True)

    images = [(size, png_bytes(icons.app_icon_pixmap(size))) for size in SIZES]
    (assets / "app.ico").write_bytes(build_ico(images))
    (assets / "app-256.png").write_bytes(dict(images)[256])
    print("图标已生成：%s, %s" % (assets / "app.ico", assets / "app-256.png"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
