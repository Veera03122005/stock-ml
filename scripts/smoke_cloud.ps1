param(
    [Parameter(Mandatory = $true)]
    [string]$BaseUrl,
    [ValidateSet("postgresql", "sqlite")]
    [string]$ExpectedDialect = "postgresql"
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
$Base = $BaseUrl.Trim().TrimEnd("/")

# Load missing DEMO_* variables from repo .env if not already present in process env
$DotEnvPath = Join-Path $RepoRoot ".env"
$EnvCache = @{}
if (Test-Path $DotEnvPath) {
    foreach ($line in Get-Content $DotEnvPath) {
        $trimmed = $line.Trim()
        if (-not $trimmed -or $trimmed.StartsWith("#")) { continue }
        $idx = $trimmed.IndexOf("=")
        if ($idx -gt 0) {
            $k = $trimmed.Substring(0, $idx).Trim()
            $v = $trimmed.Substring($idx + 1).Trim()
            if (($v.StartsWith('"') -and $v.EndsWith('"')) -or ($v.StartsWith("'") -and $v.EndsWith("'"))) {
                $v = $v.Substring(1, $v.Length - 2)
            }
            $EnvCache[$k] = $v
        }
    }
}

function Get-ConfigVal([string]$Name, [string]$DefaultVal = "") {
    $val = [Environment]::GetEnvironmentVariable($Name)
    if (-not [string]::IsNullOrWhiteSpace($val)) { return $val.Trim() }
    if ($EnvCache.ContainsKey($Name) -and -not [string]::IsNullOrWhiteSpace($EnvCache[$Name])) {
        return $EnvCache[$Name]
    }
    return $DefaultVal
}

$OwnerEmail = Get-ConfigVal "DEMO_OWNER_EMAIL" "demo.owner@smartstock.app"
$OwnerPassword = Get-ConfigVal "DEMO_OWNER_PASSWORD"
$ManagerEmail = Get-ConfigVal "DEMO_MANAGER_EMAIL" "demo.manager@smartstock.app"
$ManagerPassword = Get-ConfigVal "DEMO_MANAGER_PASSWORD"
$StaffEmail = Get-ConfigVal "DEMO_STAFF1_EMAIL" "demo.staff1@smartstock.app"
$StaffPassword = Get-ConfigVal "DEMO_STAFF_PASSWORD"

foreach ($pair in @(
    @("DEMO_OWNER_PASSWORD", $OwnerPassword),
    @("DEMO_MANAGER_PASSWORD", $ManagerPassword),
    @("DEMO_STAFF_PASSWORD", $StaffPassword)
)) {
    if ([string]::IsNullOrWhiteSpace($pair[1])) {
        Write-Error "Missing required env var: $($pair[0])"
        exit 1
    }
}

Add-Type -AssemblyName System.Net.Http
$HttpClient = New-Object System.Net.Http.HttpClient
$HttpClient.Timeout = [TimeSpan]::FromSeconds(120)

function Invoke-SmokeHttp {
    param(
        [string]$Method,
        [string]$Path,
        [string]$Token = "",
        [string]$JsonBody = ""
    )
    $url = "$Base$Path"
    $req = New-Object System.Net.Http.HttpRequestMessage([System.Net.Http.HttpMethod]::new($Method), $url)
    if ($Token) {
        $req.Headers.Authorization = New-Object System.Net.Http.Headers.AuthenticationHeaderValue("Bearer", $Token)
    }
    if ($JsonBody) {
        $req.Content = New-Object System.Net.Http.StringContent($JsonBody, [System.Text.Encoding]::UTF8, "application/json")
    }
    $resp = $HttpClient.SendAsync($req).GetAwaiter().GetResult()
    $bytes = $resp.Content.ReadAsByteArrayAsync().GetAwaiter().GetResult()
    $text = [System.Text.Encoding]::UTF8.GetString($bytes)
    return @{
        StatusCode = [int]$resp.StatusCode
        Bytes      = $bytes
        Text       = $text
        Endpoint   = "$Method $Path"
    }
}

function Fail-Smoke([string]$Endpoint, [int]$Status, [string]$Body, [string]$Reason = "") {
    $snippet = if ($Body) {
        if ($Body.Length -gt 200) { $Body.Substring(0, 200) } else { $Body }
    } else {
        "<empty>"
    }
    if ($Reason) {
        Write-Host "FAIL [$Endpoint] status=$Status ($Reason) body=$snippet" -ForegroundColor Red
    } else {
        Write-Host "FAIL [$Endpoint] status=$Status body=$snippet" -ForegroundColor Red
    }
    exit 1
}

function Expect-Json([string]$Method, [string]$Path, [int]$ExpectedStatus, [string]$Token = "", [string]$JsonBody = "") {
    $res = Invoke-SmokeHttp -Method $Method -Path $Path -Token $Token -JsonBody $JsonBody
    if ($res.StatusCode -ne $ExpectedStatus) {
        Fail-Smoke $res.Endpoint $res.StatusCode $res.Text "expected $ExpectedStatus"
    }
    try {
        $parsed = $res.Text | ConvertFrom-Json
    } catch {
        Fail-Smoke $res.Endpoint $res.StatusCode $res.Text "invalid JSON"
    }
    return @{ Raw = $res; Json = $parsed }
}

$IstZone = [System.TimeZoneInfo]::FindSystemTimeZoneById("India Standard Time")
$TodayIst = [System.TimeZoneInfo]::ConvertTimeFromUtc([DateTime]::UtcNow, $IstZone).ToString("yyyy-MM-dd")
$TomorrowIst = [System.TimeZoneInfo]::ConvertTimeFromUtc([DateTime]::UtcNow, $IstZone).AddDays(1).ToString("yyyy-MM-dd")

try {
    Write-Host "=== Smoke Testing $Base (expected dialect: $ExpectedDialect) ===" -ForegroundColor Cyan

    # 1. /api/health
    $healthRes = Expect-Json "GET" "/api/health" 200
    $h = $healthRes.Json
    if ($h.status -ne "ok" -or $h.db -ne "ok") {
        Fail-Smoke "GET /api/health" 200 $healthRes.Raw.Text "status/db not ok"
    }
    if ($h.db_dialect -ne $ExpectedDialect) {
        Fail-Smoke "GET /api/health" 200 $healthRes.Raw.Text "expected db_dialect=$ExpectedDialect, got $($h.db_dialect)"
    }
    if (-not ($h.models.consumption -and $h.models.waste -and $h.models.order_z_policy)) {
        Fail-Smoke "GET /api/health" 200 $healthRes.Raw.Text "models not loaded"
    }
    if ([string]::IsNullOrWhiteSpace($h.gemini)) {
        Fail-Smoke "GET /api/health" 200 $healthRes.Raw.Text "missing gemini field"
    }
    Write-Host ("PASS [GET /api/health] status={0} db_dialect={1} models=(cons={2},waste={3},z={4}) gemini={5} version={6}" -f `
        $h.status, $h.db_dialect, $h.models.consumption, $h.models.waste, $h.models.order_z_policy, $h.gemini, $h.version) -ForegroundColor Green

    # 2. Owner flow
    $ownerLoginBody = @{ email = $OwnerEmail; password = $OwnerPassword } | ConvertTo-Json -Compress
    $ownerAuth = (Expect-Json "POST" "/api/auth/login" 200 "" $ownerLoginBody).Json
    $ownerToken = $ownerAuth.token
    $ownerRests = (Expect-Json "GET" "/api/restaurants" 200 $ownerToken).Json
    if (-not $ownerRests.restaurants -or $ownerRests.restaurants.Count -lt 1) {
        Fail-Smoke "GET /api/restaurants" 200 ($ownerRests | ConvertTo-Json -Compress) "no restaurants returned"
    }
    $rid = [int]$ownerRests.restaurants[0].id
    Write-Host "PASS [owner login & list restaurants] count=$($ownerRests.restaurants.Count) rid=$rid" -ForegroundColor Green

    $null = Expect-Json "GET" "/api/restaurants/$rid/entries?date=$TodayIst" 200 $ownerToken
    $null = Expect-Json "GET" "/api/restaurants/$rid/predictions?date=$TomorrowIst" 200 $ownerToken
    $null = Expect-Json "GET" "/api/restaurants/$rid/orders?date=$TomorrowIst" 200 $ownerToken
    $null = Expect-Json "GET" "/api/restaurants/$rid/alerts?date=$TodayIst" 200 $ownerToken
    Write-Host "PASS [owner ops endpoints] entries/predictions/orders/alerts returned 200" -ForegroundColor Green

    $pdfRes = Invoke-SmokeHttp -Method "GET" -Path "/api/restaurants/$rid/reports/weekly?format=pdf" -Token $ownerToken
    if ($pdfRes.StatusCode -ne 200) {
        Fail-Smoke $pdfRes.Endpoint $pdfRes.StatusCode $pdfRes.Text "expected 200"
    }
    $pdfHeader = if ($pdfRes.Bytes.Length -ge 4) { [System.Text.Encoding]::ASCII.GetString($pdfRes.Bytes, 0, 4) } else { "" }
    if ($pdfHeader -ne "%PDF" -or $pdfRes.Bytes.Length -le 1024) {
        Fail-Smoke $pdfRes.Endpoint $pdfRes.StatusCode $pdfRes.Text "invalid PDF (header=$pdfHeader, bytes=$($pdfRes.Bytes.Length))"
    }
    Write-Host "PASS [owner weekly PDF] valid %PDF, $($pdfRes.Bytes.Length) bytes" -ForegroundColor Green

    # 3. Manager flow
    $mgrLoginBody = @{ email = $ManagerEmail; password = $ManagerPassword } | ConvertTo-Json -Compress
    $mgrAuth = (Expect-Json "POST" "/api/auth/login" 200 "" $mgrLoginBody).Json
    $mgrToken = $mgrAuth.token
    $mgrMe = (Expect-Json "GET" "/api/me" 200 $mgrToken).Json
    if (-not $mgrMe.restaurants -or $mgrMe.restaurants.Count -lt 1) {
        Fail-Smoke "GET /api/me" 200 ($mgrMe | ConvertTo-Json -Compress) "manager has no restaurant"
    }
    $mgrRid = [int]$mgrMe.restaurants[0].id
    $null = Expect-Json "GET" "/api/restaurants/$mgrRid" 200 $mgrToken
    $null = Expect-Json "GET" "/api/restaurants/$mgrRid/entries?date=$TodayIst" 200 $mgrToken
    $null = Expect-Json "GET" "/api/restaurants/$mgrRid/predictions?date=$TomorrowIst" 200 $mgrToken
    $null = Expect-Json "GET" "/api/restaurants/$mgrRid/orders?date=$TomorrowIst" 200 $mgrToken
    $null = Expect-Json "GET" "/api/restaurants/$mgrRid/alerts?date=$TodayIst" 200 $mgrToken
    Write-Host "PASS [manager login & endpoints] rid=$mgrRid entries/predictions/orders/alerts returned 200" -ForegroundColor Green

    # 4. Staff flow + 403 RBAC checks
    $staffLoginBody = @{ email = $StaffEmail; password = $StaffPassword } | ConvertTo-Json -Compress
    $staffAuth = (Expect-Json "POST" "/api/auth/login" 200 "" $staffLoginBody).Json
    $staffToken = $staffAuth.token
    $staffMe = (Expect-Json "GET" "/api/me" 200 $staffToken).Json
    if (-not $staffMe.restaurants -or $staffMe.restaurants.Count -lt 1) {
        Fail-Smoke "GET /api/me" 200 ($staffMe | ConvertTo-Json -Compress) "staff has no restaurant"
    }
    $staffRid = [int]$staffMe.restaurants[0].id
    $null = Expect-Json "GET" "/api/restaurants/$staffRid/entries?date=$TodayIst" 200 $staffToken
    Write-Host "PASS [staff login & today's entry] rid=$staffRid returned 200" -ForegroundColor Green

    foreach ($forbiddenPath in @(
        "/api/restaurants",
        "/api/evaluation",
        "/api/restaurants/$staffRid/reports/weekly",
        "/api/restaurants/$staffRid/predictions?date=$TomorrowIst",
        "/api/restaurants/$staffRid/orders?date=$TomorrowIst",
        "/api/restaurants/$staffRid/alerts?date=$TodayIst"
    )) {
        $fRes = Invoke-SmokeHttp -Method "GET" -Path $forbiddenPath -Token $staffToken
        if ($fRes.StatusCode -ne 403) {
            Fail-Smoke $fRes.Endpoint $fRes.StatusCode $fRes.Text "expected 403 for staff"
        }
    }
    Write-Host "PASS [staff RBAC isolation] all 6 owner/manager endpoints returned 403" -ForegroundColor Green
    Write-Host "ALL SMOKE CHECKS PASSED." -ForegroundColor Green
} finally {
    $HttpClient.Dispose()
}
