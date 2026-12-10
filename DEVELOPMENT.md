# 开发说明

## 目录

```
src/job_tracker/        Python + PySide6 桌面程序
plugin/                 DSH bundle（dsh-job-tracker）
tests/                  pytest（178 个用例）
build/                  PyInstaller 配置与构建脚本
tools/                  模板、图标、模拟数据、截图、探测脚本
docs/                   设计、测试、迁移、发布文档
```

## 环境

- Windows 10/11 x64
- Python 3.8+
- Node.js 24（仅开发插件时需要；最终用户不需要）
- DSH Desktop 0.2.1+

## 桌面程序

```powershell
python -m venv .venv
.\.venv\Scripts\pip install -r requirements-dev.txt
.\.venv\Scripts\python -m pytest -q
.\.venv\Scripts\python run_dev.py
```

构建：

```powershell
powershell -ExecutionPolicy Bypass -File build\build.ps1 -SkipTests
```

产物在 `dist\`。`build\JobTracker.spec` 默认 onedir。

## 插件

```powershell
node --check plugin\index.js
node --check plugin\client.js
cd plugin; npm pack
```

本地安装：DSH → 设置 → 插件 → 添加插件 → 选择 `plugin/` 目录。

插件运行时约定：

- 运行组件清单：`plugin/runtime-manifest.json`（版本、URL、SHA-256、size）。
- 数据目录：`%LOCALAPPDATA%\JobTracker`；插件状态：`$DSH_HOME/job-tracker/state.json`。
- 运行状态：`%LOCALAPPDATA%\JobTracker\runtime-status.json`（程序每 10 秒写入）。
- 停止：`JobTracker.exe --data-dir <dir> --quit`。

## 版本

- 桌面程序：`3.0.0`（`config.VERSION`、`build/version_info.txt`）
- 插件：`0.1.0`（`plugin/package.json`）
- 数据库 schema：`3`（`db/migrations.py`）

发版时同步更新：

1. `plugin/runtime-manifest.json` 的版本、URL、SHA-256、size；
2. `dist/checksums.json`；
3. `CHANGELOG.md`；
4. 插件 `version` 与 `engines.dsh`。
