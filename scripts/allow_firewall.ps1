$ErrorActionPreference = "Stop"

$Principal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $Principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    Write-Error "Run this script from an Administrator PowerShell (Right-click PowerShell -> Run as Administrator)."
    exit 1
}

$RuleName = "SmartStock AI Demo Port 5000"
$Existing = Get-NetFirewallRule -DisplayName $RuleName -ErrorAction SilentlyContinue
if ($Existing) {
    Remove-NetFirewallRule -DisplayName $RuleName
}

New-NetFirewallRule `
    -DisplayName $RuleName `
    -Direction Inbound `
    -Protocol TCP `
    -LocalPort 5000 `
    -Profile Private `
    -Action Allow | Out-Null

Write-Host "Added Windows Firewall inbound rule '$RuleName' for TCP port 5000 (Private profile)." -ForegroundColor Green
