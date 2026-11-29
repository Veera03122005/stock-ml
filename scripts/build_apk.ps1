$ErrorActionPreference = "Stop"

$RepoRoot = Split-Path -Parent $PSScriptRoot
$FrontendDir = Join-Path $RepoRoot "frontend"
$MobileDir = Join-Path $RepoRoot "mobile"
$AndroidDir = Join-Path $MobileDir "android"

if (-not $env:JAVA_HOME -or -not (Test-Path $env:JAVA_HOME)) {
    $jbr = "C:\Program Files\Android\Android Studio\jbr"
    if (Test-Path $jbr) {
        $env:JAVA_HOME = $jbr
    }
}
if (-not $env:ANDROID_HOME -or -not (Test-Path $env:ANDROID_HOME)) {
    $sdk = Join-Path $env:LOCALAPPDATA "Android\Sdk"
    if (Test-Path $sdk) {
        $env:ANDROID_HOME = $sdk
    }
}

$ConfiguredApiUrl = if ($env:VITE_API_BASE_URL) { $env:VITE_API_BASE_URL } else { "" }
$ProdEnvFile = Join-Path $FrontendDir ".env.production"
if (-not $ConfiguredApiUrl -and (Test-Path $ProdEnvFile)) {
    $match = Select-String -Path $ProdEnvFile -Pattern '^VITE_API_BASE_URL=(.+)$' | Select-Object -First 1
    if ($match) {
        $ConfiguredApiUrl = $match.Matches[0].Groups[1].Value.Trim()
    }
}
if (-not $ConfiguredApiUrl) {
    $ConfiguredApiUrl = "http://192.168.1.100:5000 (default fallback; set frontend/.env.production for Render URL)"
}
Write-Host "Building frontend (production mode) with VITE_API_BASE_URL=$ConfiguredApiUrl" -ForegroundColor Cyan

Push-Location $FrontendDir
try {
    npm ci
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    npx tsc
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    npx vite build --mode production
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
} finally {
    Pop-Location
}

Push-Location $MobileDir
try {
    npx cap sync android
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
} finally {
    Pop-Location
}

Push-Location $AndroidDir
try {
    $gradlew = Join-Path $AndroidDir "gradlew.bat"
    & $gradlew assembleDebug
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    $keystorePath = $env:ANDROID_KEYSTORE_PATH
    if ($keystorePath -and (Test-Path $keystorePath) -and $env:ANDROID_KEYSTORE_PASSWORD -and $env:ANDROID_KEY_ALIAS) {
        $keyPass = if ($env:ANDROID_KEY_PASSWORD) { $env:ANDROID_KEY_PASSWORD } else { $env:ANDROID_KEYSTORE_PASSWORD }
        & $gradlew assembleRelease `
            "-Pandroid.injected.signing.store.file=$keystorePath" `
            "-Pandroid.injected.signing.store.password=$($env:ANDROID_KEYSTORE_PASSWORD)" `
            "-Pandroid.injected.signing.key.alias=$($env:ANDROID_KEY_ALIAS)" `
            "-Pandroid.injected.signing.key.password=$keyPass"
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    }
} finally {
    Pop-Location
}

$DebugApk = Join-Path $AndroidDir "app\build\outputs\apk\debug\app-debug.apk"
Write-Host "Debug APK built: $DebugApk" -ForegroundColor Green
$ReleaseApk = Join-Path $AndroidDir "app\build\outputs\apk\release\app-release.apk"
if (Test-Path $ReleaseApk) {
    Write-Host "Release APK built: $ReleaseApk" -ForegroundColor Green
}
