# ============================================================
#  install-service.ps1 -- Cai SdrJamming-Control thanh Windows Service (NSSM)
#  Tu khoi dong cung Windows (Automatic - Delayed Start), tu chay lai khi chet,
#  KHONG can dang nhap, chay bang LocalSystem (venv doc lap, khong phu thuoc Python cua user).
#  Dung chung nssm.exe + thu muc log voi cac service UAV-Tracker / SDR-IQ-STFT-AI.
# ============================================================
param(
    [int]$Port = 8003,
    [switch]$NoStart
)
$ErrorActionPreference = "Stop"

$SvcName   = "SdrJamming-Control"
$Root      = Split-Path -Parent $PSScriptRoot
$Python    = Join-Path $Root "venv\Scripts\python.exe"
$Backend   = Join-Path $Root "backend"
$SvcHome   = Join-Path $env:ProgramData "UAV-SDR-Services"
$LogDir    = Join-Path $SvcHome "logs"
$Nssm      = Join-Path $SvcHome "nssm.exe"

function Info($m) { Write-Host "    $m" -ForegroundColor Gray }
function Ok($m)   { Write-Host "    [OK] $m" -ForegroundColor Green }
function Warn($m) { Write-Host "    [!] $m" -ForegroundColor Yellow }
function Fail($m) { Write-Host "    [FAIL] $m" -ForegroundColor Red }

$me = [Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()
if (-not $me.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    Info "Can quyen Administrator - mo lai voi UAC..."
    $argList = @("-NoProfile", "-ExecutionPolicy", "Bypass", "-File", "`"$PSCommandPath`"", "-Port", "$Port")
    if ($NoStart) { $argList += "-NoStart" }
    Start-Process powershell -Verb RunAs -ArgumentList $argList
    exit
}

try {
    Write-Host "`n==> Kiem tra moi truong" -ForegroundColor Cyan
    if (-not (Test-Path $Python))  { throw "Khong thay venv: $Python (chay: runtime\python\python.exe -m venv venv; pip install -r backend\requirements.txt)" }
    if (-not (Test-Path $Nssm))    { throw "Khong thay NSSM: $Nssm (cai cac service UAV-Tracker truoc, hoac tai nssm.exe vao do)" }
    New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
    & $Python -c "import fastapi, uvicorn, httpx" 2>&1 | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "venv thieu thu vien - chay: venv\Scripts\pip install -r backend\requirements.txt" }
    Ok "venv + NSSM san sang"

    $inUse = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
    $existing = Get-Service -Name $SvcName -ErrorAction SilentlyContinue
    if ($inUse -and -not $existing) { throw "Cong $Port dang bi tien trinh khac chiem (PID $($inUse[0].OwningProcess))" }

    Write-Host "`n==> Cai service $SvcName" -ForegroundColor Cyan
    if ($existing) {
        Info "Da co service cu - go de cai lai"
        & $Nssm stop $SvcName 2>&1 | Out-Null
        Start-Sleep -Seconds 2
        & $Nssm remove $SvcName confirm 2>&1 | Out-Null
        Start-Sleep -Seconds 1
    }
    & $Nssm install $SvcName $Python "-m uvicorn app.main:app --host 0.0.0.0 --port $Port --log-level info" | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "nssm install that bai" }
    & $Nssm set $SvcName AppDirectory $Backend | Out-Null
    & $Nssm set $SvcName DisplayName "SDR Jamming Control (Gay nhieu dai tan rong - gateway STM32)" | Out-Null
    & $Nssm set $SvcName Description "Dieu khien khoi tao nhieu SDR qua gateway STM32 (Ethernet -> RS422 + GPIO RF/PA). Web UI cong $Port." | Out-Null
    & $Nssm set $SvcName Start SERVICE_DELAYED_AUTO_START | Out-Null
    & $Nssm set $SvcName ObjectName LocalSystem | Out-Null
    & $Nssm set $SvcName AppEnvironmentExtra "PYTHONUNBUFFERED=1" "PYTHONUTF8=1" | Out-Null
    & $Nssm set $SvcName AppStdout (Join-Path $LogDir "$SvcName.out.log") | Out-Null
    & $Nssm set $SvcName AppStderr (Join-Path $LogDir "$SvcName.err.log") | Out-Null
    & $Nssm set $SvcName AppRotateFiles 1 | Out-Null
    & $Nssm set $SvcName AppRotateOnline 1 | Out-Null
    & $Nssm set $SvcName AppRotateBytes 10485760 | Out-Null
    & $Nssm set $SvcName AppExit Default Restart | Out-Null
    & $Nssm set $SvcName AppRestartDelay 5000 | Out-Null
    & $Nssm set $SvcName AppThrottle 10000 | Out-Null
    & $Nssm set $SvcName AppStopMethodConsole 5000 | Out-Null    # Ctrl+C -> uvicorn tat sach -> dong TCP -> board tat PA
    Ok "Da cai service (Automatic - Delayed Start, LocalSystem, tu chay lai khi chet)"

    Write-Host "`n==> Tuong lua (chi mang Domain/Private)" -ForegroundColor Cyan
    $rule = "SDR Jamming Control (TCP $Port)"
    Get-NetFirewallRule -DisplayName $rule -ErrorAction SilentlyContinue | Remove-NetFirewallRule
    New-NetFirewallRule -DisplayName $rule -Direction Inbound -Protocol TCP -LocalPort $Port -Action Allow -Profile Domain,Private | Out-Null
    Ok "Cho phep TCP $Port vao"

    if (-not $NoStart) {
        Write-Host "`n==> Khoi dong" -ForegroundColor Cyan
        Start-Service $SvcName
        $up = $false
        for ($i = 0; $i -lt 30; $i++) {
            Start-Sleep -Seconds 1
            try { $r = Invoke-RestMethod "http://127.0.0.1:$Port/api/health" -TimeoutSec 2; $up = $true; break } catch { }
        }
        if ($up) { Ok "Dich vu chay: board_connected=$($r.board_connected)  -> http://localhost:$Port" }
        else { Fail "Dich vu chua tra loi - xem log: $LogDir\$SvcName.err.log" }
    }
    Write-Host "`nLog: $LogDir\$SvcName.out.log / .err.log   |   Go: service\uninstall-service.ps1`n" -ForegroundColor Gray
} catch {
    Fail $_.Exception.Message
}
Start-Sleep -Seconds 4
