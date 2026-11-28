$ErrorActionPreference = "Stop"

$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot

$FrontendDir = Join-Path $RepoRoot "frontend"
$DistIndex = Join-Path $FrontendDir "dist\index.html"
$SrcDir = Join-Path $FrontendDir "src"

$NeedBuild = -not (Test-Path $DistIndex)
if (-not $NeedBuild) {
    $DistTime = (Get-Item $DistIndex).LastWriteTimeUtc
    $NewerSrc = Get-ChildItem -Path $SrcDir -Recurse -File |
        Where-Object { $_.LastWriteTimeUtc -gt $DistTime } |
        Select-Object -First 1
    $ConfigFiles = @("index.html", "package.json", "vite.config.ts") |
        ForEach-Object { Join-Path $FrontendDir $_ } |
        Where-Object { Test-Path $_ } |
        Where-Object { (Get-Item $_).LastWriteTimeUtc -gt $DistTime } |
        Select-Object -First 1
    if ($NewerSrc -or $ConfigFiles) {
        $NeedBuild = $true
    }
}

if ($NeedBuild) {
    Write-Host "Building frontend production bundle..." -ForegroundColor Cyan
    Push-Location $FrontendDir
    try {
        npm run build
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    } finally {
        Pop-Location
    }
} else {
    Write-Host "Frontend dist/ is up to date." -ForegroundColor Green
}

$Ips = @()
try {
    $Ips = Get-NetIPAddress -AddressFamily IPv4 -ErrorAction Stop |
        Where-Object {
            $_.IPAddress -ne "127.0.0.1" -and
            $_.IPAddress -notlike "169.254.*" -and
            $_.AddressState -eq "Preferred"
        } |
        Select-Object -ExpandProperty IPAddress -Unique
} catch {
    $Ips = [System.Net.Dns]::GetHostAddresses([System.Net.Dns]::GetHostName()) |
        Where-Object { $_.AddressFamily -eq "InterNetwork" -and $_.IPAddressToString -ne "127.0.0.1" } |
        ForEach-Object { $_.IPAddressToString } |
        Select-Object -Unique
}

Write-Host ""
Write-Host "=== SmartStock AI Local Demo Server ===" -ForegroundColor Green
Write-Host "Browser URL : http://localhost:5000" -ForegroundColor White
if ($Ips -and $Ips.Count -gt 0) {
    foreach ($ip in $Ips) {
        Write-Host "Phone APK URL: http://${ip}:5000" -ForegroundColor Cyan
    }
} else {
    Write-Host "Phone APK URL: (No non-loopback IPv4 address detected; check Wi-Fi/hotspot)" -ForegroundColor Yellow
}
Write-Host "Database     : Local SQLite (smartstock.db)" -ForegroundColor Gray
Write-Host "Press Ctrl+C to stop." -ForegroundColor Gray
Write-Host ""

$env:FLASK_ENV = "development"
python -c "from backend.app import create_app; create_app().run(host='0.0.0.0', port=5000, debug=False, threaded=True)"
