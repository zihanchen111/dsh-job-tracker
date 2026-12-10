# 源码方式启动（开发用）
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$Python = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) { throw "请先运行 build\build.ps1 建立虚拟环境" }
& $Python run_dev.py
