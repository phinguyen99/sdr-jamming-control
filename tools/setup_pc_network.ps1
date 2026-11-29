# Dat IP tinh 192.168.50.10/24 cho card Realtek noi truc tiep toi board STM32 (192.168.50.2).
# Tu nang quyen Administrator. Chay 1 lan; cau hinh duoc Windows luu lai qua khoi dong.
param([string]$Alias = "Ethernet", [string]$Ip = "192.168.50.10", [int]$Prefix = 24)

$me = [Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()
if (-not $me.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    Start-Process powershell -Verb RunAs -ArgumentList "-NoProfile -ExecutionPolicy Bypass -File `"$PSCommandPath`" -Alias `"$Alias`" -Ip $Ip -Prefix $Prefix"
    exit
}

$ad = Get-NetAdapter -Name $Alias -ErrorAction Stop
Write-Host "Card: $($ad.InterfaceDescription) ($($ad.Status))"
Set-NetIPInterface -InterfaceAlias $Alias -Dhcp Disabled
Get-NetIPAddress -InterfaceAlias $Alias -AddressFamily IPv4 -ErrorAction SilentlyContinue | Remove-NetIPAddress -Confirm:$false -ErrorAction SilentlyContinue
# Khong dat gateway: day chi la mang noi bo 1 cap day, khong lam doi duong ra Internet cua may
New-NetIPAddress -InterfaceAlias $Alias -IPAddress $Ip -PrefixLength $Prefix | Out-Null
Write-Host "Da dat $Ip/$Prefix cho '$Alias'."
Get-NetIPAddress -InterfaceAlias $Alias -AddressFamily IPv4 | Format-Table IPAddress, PrefixLength
Start-Sleep -Seconds 2
