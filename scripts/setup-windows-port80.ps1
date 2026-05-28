param(
    [string]$ListenAddress = "0.0.0.0",
    [int]$ListenPort = 80,
    [string]$ConnectAddress = "127.0.0.1",
    [int]$ConnectPort = 8000
)

$ErrorActionPreference = "Stop"

$currentUser = [Security.Principal.WindowsIdentity]::GetCurrent()
$principal = [Security.Principal.WindowsPrincipal]::new($currentUser)
$adminRole = [Security.Principal.WindowsBuiltInRole]::Administrator

if (-not $principal.IsInRole($adminRole)) {
    throw "Run this script from an elevated PowerShell window."
}

Set-Service iphlpsvc -StartupType Automatic
Start-Service iphlpsvc

netsh interface portproxy delete v4tov4 listenaddress=$ListenAddress listenport=$ListenPort 2>$null | Out-Null

$activeListener = Get-NetTCPConnection -LocalPort $ListenPort -State Listen -ErrorAction SilentlyContinue

if ($activeListener) {
    $owners = $activeListener | Select-Object -ExpandProperty OwningProcess -Unique
    throw "TCP port $ListenPort already has a listener owned by process id(s): $($owners -join ', '). Stop that service before enabling the UniFi portal proxy."
}

netsh interface portproxy add v4tov4 listenaddress=$ListenAddress listenport=$ListenPort connectaddress=$ConnectAddress connectport=$ConnectPort | Out-Null

$ruleName = "UniFi Captive Portal HTTP $ListenPort"
$existingRule = Get-NetFirewallRule -DisplayName $ruleName -ErrorAction SilentlyContinue

if ($existingRule) {
    Set-NetFirewallRule -DisplayName $ruleName -Enabled True -Profile Any -Action Allow
    Get-NetFirewallRule -DisplayName $ruleName |
        Get-NetFirewallPortFilter |
        Set-NetFirewallPortFilter -Protocol TCP -LocalPort $ListenPort
} else {
    New-NetFirewallRule `
        -DisplayName $ruleName `
        -Direction Inbound `
        -Profile Any `
        -Action Allow `
        -Protocol TCP `
        -LocalPort $ListenPort | Out-Null
}

Write-Host "Port $ListenPort now forwards to $ConnectAddress`:$ConnectPort."
Write-Host "Firewall rule '$ruleName' allows TCP $ListenPort on any Windows network profile."
Write-Host "Use http://<THIS_PC_IP>/health from another device to test."
netsh interface portproxy show v4tov4
