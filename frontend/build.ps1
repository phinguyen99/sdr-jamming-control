# Build giao dien (React + TS + Vite) ra thang backend\app\static - noi dich vu FastAPI phuc vu file tinh.
# Chi can Node khi BUILD; dich vu Windows chay file da build, khong can Node.
#   .\build.ps1          # cai phu thuoc (neu thieu) + kiem tra kieu + test + build
param([switch]$SkipTests)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
if (-not (Get-Command node -ErrorAction SilentlyContinue)) { throw "Chua cai Node.js (chi can khi build giao dien)." }
if (-not (Test-Path node_modules)) { npm ci }
if (-not $SkipTests) { npx vitest run; if ($LASTEXITCODE) { throw "Unit test that bai" } }
npm run build
if ($LASTEXITCODE) { throw "Build that bai" }
Write-Host "Da build vao ..\backend\app\static (tai lai trang la thay, khong can Restart-Service)."
