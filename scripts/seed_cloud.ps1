$ErrorActionPreference = "Stop"

$RepoRoot = Split-Path -Parent $PSScriptRoot
$HadDbUrl = Test-Path Env:DATABASE_URL
$OriginalDbUrl = if ($HadDbUrl) { $env:DATABASE_URL } else { $null }
$EnteredViaPrompt = $false

if (-not $env:DATABASE_URL -or [string]::IsNullOrWhiteSpace($env:DATABASE_URL)) {
    $sec = Read-Host "Enter PostgreSQL DATABASE_URL (hidden)" -AsSecureString
    $bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec)
    try {
        $env:DATABASE_URL = [Runtime.InteropServices.Marshal]::PtrToStringAuto($bstr)
        $EnteredViaPrompt = $true
    } finally {
        [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr)
    }
}

$trimmedUrl = ($env:DATABASE_URL | ForEach-Object { $_.Trim() })
if ([string]::IsNullOrWhiteSpace($trimmedUrl)) {
    Write-Error "DATABASE_URL is required."
    exit 1
}
if ($trimmedUrl.ToLower().StartsWith("sqlite:")) {
    Write-Error "Refusing to run seed_cloud.ps1 on a sqlite:// URL. Use scripts/reset_demo.ps1 instead."
    exit 1
}

Push-Location $RepoRoot
try {
    python -m backend.seed.seed_cloud
    if ($LASTEXITCODE -ne 0) {
        exit $LASTEXITCODE
    }
} finally {
    Pop-Location
    if ($EnteredViaPrompt) {
        if ($HadDbUrl) {
            $env:DATABASE_URL = $OriginalDbUrl
        } else {
            Remove-Item Env:DATABASE_URL -ErrorAction SilentlyContinue
        }
    }
}
