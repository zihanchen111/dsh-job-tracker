# -*- mode: python ; coding: utf-8 -*-
"""实习求职进度挂件的打包配置。

默认产出 onedir（启动快）；设置环境变量 IT_ONEFILE=1 则产出单文件 EXE。
"""
import os
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH).parent
SRC = ROOT / "src"
ONEFILE = os.environ.get("IT_ONEFILE") == "1"

datas = [
    (str(ROOT / "templates" / "实习投递记录模板.xlsx"), "templates"),
    (str(SRC / "job_tracker" / "db" / "schema.sql"), "job_tracker/db"),
]

hiddenimports = collect_submodules("watchdog") + [
    "openpyxl.cell._writer",
    "PySide6.QtNetwork",
]

excludes = [
    "tkinter",
    "unittest",
    "pytest",
    "pytestqt",
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets",
    "PySide6.QtWebEngineQuick",
    "PySide6.QtQuick",
    "PySide6.QtQuick3D",
    "PySide6.QtQml",
    "PySide6.Qt3DCore",
    "PySide6.Qt3DRender",
    "PySide6.QtMultimedia",
    "PySide6.QtMultimediaWidgets",
    "PySide6.QtCharts",
    "PySide6.QtDataVisualization",
    "PySide6.QtPdf",
    "PySide6.QtPdfWidgets",
    "PySide6.QtDesigner",
    "PySide6.QtTest",
    "PySide6.QtBluetooth",
    "PySide6.QtPositioning",
    "PySide6.QtSerialPort",
    "PySide6.QtSql",
    "PySide6.QtOpenGL",
]

a = Analysis(
    ["app_entry.py"],
    pathex=[str(SRC)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
)

pyz = PYZ(a.pure)

common_exe_kwargs = dict(
    name="JobTracker",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(ROOT / "assets" / "app.ico"),
    version=str(ROOT / "build" / "version_info.txt"),
)

if ONEFILE:
    exe = EXE(
        pyz,
        a.scripts,
        a.binaries,
        a.datas,
        [],
        exclude_binaries=False,
        **common_exe_kwargs
    )
else:
    # 关键：onedir 必须 exclude_binaries=True，否则引导器会先解包到 %TEMP%，
    # 在受限环境下会报 "Failed to extract MSVCP140.dll"。
    exe = EXE(
        pyz,
        a.scripts,
        [],
        exclude_binaries=True,
        **common_exe_kwargs
    )
    coll = COLLECT(
        exe,
        a.binaries,
        a.datas,
        strip=False,
        upx=False,
        upx_exclude=[],
        name="JobTracker",
    )
