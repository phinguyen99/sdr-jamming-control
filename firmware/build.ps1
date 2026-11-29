# Build firmware bang toolchain portable o D:\stm32-tools (khong can cai gi vao he thong).
#   .\build.ps1          -> build\jamming_gateway.bin
#   .\build.ps1 clean    -> xoa build
param([string]$Target = "all", [string]$Tools = "D:\stm32-tools")
$ErrorActionPreference = "Stop"
$gcc  = Get-ChildItem "$Tools\arm-gcc" -Directory | Select-Object -First 1
$make = Get-ChildItem "$Tools\make"    -Directory | Select-Object -First 1
if (-not $gcc -or -not $make) { throw "Thieu toolchain o $Tools (arm-gcc, make). Xem CLAUDE.md muc 6." }
$env:PATH = "$($gcc.FullName)\bin;$($make.FullName)\bin;$env:PATH"
Push-Location $PSScriptRoot
$ErrorActionPreference = "Continue"   # canh bao cua trinh lien ket ghi ra stderr, khong phai loi
try { & make -j8 $Target 2>&1 | ForEach-Object { "$_" }; if ($LASTEXITCODE -ne 0) { throw "make that bai (ma $LASTEXITCODE)" } } finally { Pop-Location }
