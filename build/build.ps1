# 一键打包：建环境 → 生成资源 → 跑测试 → PyInstaller → 校验产物
# 用法：
#   powershell -ExecutionPolicy Bypass -File build\build.ps1
#   powershell -ExecutionPolicy Bypass -File build\build.ps1 -OneFile -SkipTests

param(
    [switch]$OneFile,
    [switch]$SkipTests
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$Python = Join-Path $Root ".venv\Scripts\python.exe"
$Mirror = "https://pypi.tuna.tsinghua.edu.cn/simple"

if (-not (Test-Path $Python)) {
    Write-Host "创建虚拟环境 .venv ..."
    $BasePython = $env:IT_PYTHON; if (-not $BasePython) { $BasePython = "python" }
    if (-not (Test-Path $BasePython)) { $BasePython = "python" }
    & $BasePython -m venv .venv
}

Write-Host "安装依赖 ..."
& $Python -m pip install --disable-pip-version-check -q -i $Mirror -r requirements-dev.txt

Write-Host "生成 Excel 模板与图标 ..."
& $Python tools\make_template.py
& $Python tools\make_icon.py

if (-not $SkipTests) {
    Write-Host "运行测试 ..."
    & $Python -m pytest -q
    if ($LASTEXITCODE -ne 0) { throw "测试未通过，已中止打包" }
}

Write-Host "PyInstaller 打包 ..."
$env:IT_ONEFILE = if ($OneFile) { "1" } else { "0" }
Remove-Item -Recurse -Force (Join-Path $Root "build\dist") -ErrorAction SilentlyContinue
Remove-Item -Recurse -Force (Join-Path $Root "build\build") -ErrorAction SilentlyContinue
Push-Location build
& $Python -m PyInstaller --noconfirm --clean `
    --distpath (Join-Path $Root "dist") `
    --workpath (Join-Path $Root "build\_work") `
    JobTracker.spec
$Code = $LASTEXITCODE
Pop-Location
if ($Code -ne 0) { throw "PyInstaller 打包失败" }

if ($OneFile) {
    $Exe = Join-Path $Root "dist\JobTracker.exe"
} else {
    $Exe = Join-Path $Root "dist\JobTracker\JobTracker.exe"
}
if (-not (Test-Path $Exe)) { throw "找不到产物：$Exe" }

$SizeMb = [math]::Round((Get-Item $Exe).Length / 1MB, 1)
Write-Host "打包完成：$Exe ($SizeMb MB)"

# 许可与第三方声明随包分发
Copy-Item (Join-Path $Root "LICENSE") (Join-Path $Root "dist\JobTracker\LICENSE") -Force
Copy-Item (Join-Path $Root "THIRD_PARTY_NOTICES.md") (Join-Path $Root "dist\JobTracker\THIRD_PARTY_NOTICES.md") -Force
Copy-Item (Join-Path $Root "licenses") (Join-Path $Root "dist\JobTracker\licenses") -Recurse -Force

$Zip = Join-Path $Root "dist\JobTracker-3.0.0-win64.zip"
if (Test-Path $Zip) { Remove-Item $Zip -Force }
if ($OneFile) {
    Compress-Archive -Path $Exe -DestinationPath $Zip
} else {
    Compress-Archive -Path (Join-Path $Root "dist\JobTracker\*") -DestinationPath $Zip
}
Write-Host "压缩包：$Zip"
