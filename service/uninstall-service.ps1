# Go service SdrJamming-Control (khong dong den service khac). Tu xin quyen Administrator.
$SvcName = "SdrJamming-Control"
$Nssm = Join-Path $env:ProgramData "UAV-SDR-Services\nssm.exe"
$me = [Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()
if (-not $me.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    Start-Process powershell -Verb RunAs -ArgumentList @("-NoProfile", "-ExecutionPolicy", "Bypass", "-File", "`"$PSCommandPath`"")
    exit
}
if (Get-Service -Name $SvcName -ErrorAction SilentlyContinue) {
    & $Nssm stop $SvcName 2>&1 | Out-Null
    Start-Sleep -Seconds 2
    & $Nssm remove $SvcName confirm 2>&1 | Out-Null
    Write-Host "Da go service $SvcName"
} else { Write-Host "Khong co service $SvcName" }
Get-NetFirewallRule -DisplayName "SDR Jamming Control*" -ErrorAction SilentlyContinue | Remove-NetFirewallRule
Start-Sleep -Seconds 3
