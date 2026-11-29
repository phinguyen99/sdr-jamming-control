# Dung lai moi truong Python doc lap + venv (khi clone sang may khac). KHONG can Python cai san.
# Nguon Python: goi NuGet python 3.12.10 trong cache bo cai UavSuite (hoac dat tay vao runtime\python).
param([string]$PythonZip = "D:\uav-suite-installer\cache\python-3.12.10.zip")
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$py = Join-Path $root "runtime\python\python.exe"
if (-not (Test-Path $py)) {
    if (-not (Test-Path $PythonZip)) { throw "Khong thay $PythonZip - tai python 3.12 (embeddable/NuGet) vao runtime\python" }
    $tmp = Join-Path $root "runtime\_x"
    New-Item -ItemType Directory -Force $tmp | Out-Null
    Expand-Archive -Force $PythonZip $tmp
    Move-Item (Join-Path $tmp "tools") (Join-Path $root "runtime\python")
    Remove-Item $tmp -Recurse -Force
}
& $py -m venv (Join-Path $root "venv")
& (Join-Path $root "venv\Scripts\python.exe") -m pip install --disable-pip-version-check -r (Join-Path $root "backend\requirements-dev.txt")
Write-Host "Xong. Test: venv\Scripts\python.exe -m pytest backend" -ForegroundColor Green
