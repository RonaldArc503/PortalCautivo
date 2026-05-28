param(
    [string]$ListenAddress = "0.0.0.0",
    [int]$ListenPort = 80
)

$ErrorActionPreference = "Stop"

$currentUser = [Security.Principal.WindowsIdentity]::GetCurrent()
$principal = [Security.Principal.WindowsPrincipal]::new($currentUser)
$adminRole = [Security.Principal.WindowsBuiltInRole]::Administrator

if (-not $principal.IsInRole($adminRole)) {
    throw "Run this script from an elevated PowerShell window."
}

netsh interface portproxy delete v4tov4 listenaddress=$ListenAddress listenport=$ListenPort 2>$null | Out-Null

$ruleName = "UniFi Captive Portal HTTP $ListenPort"
$existingRule = Get-NetFirewallRule -DisplayName $ruleName -ErrorAction SilentlyContinue
if ($existingRule) {
    Remove-NetFirewallRule -DisplayName $ruleName
}

Write-Host "Removed portproxy and firewall rule for TCP $ListenPort."
