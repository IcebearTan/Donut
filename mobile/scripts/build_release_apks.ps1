param(
    [string]$VersionName = "",
    [int]$VersionCode = 0,
    [ValidateSet("both", "donut", "will")]
    [string]$Edition = "both"
)

$ErrorActionPreference = "Stop"

$mobileRoot = Split-Path -Parent $PSScriptRoot
$androidDir = Join-Path $mobileRoot "android"
$distDir = Join-Path $mobileRoot "dist"
$propsFile = Join-Path $androidDir "keystore.properties"

if (-not $env:JAVA_HOME) { $env:JAVA_HOME = "C:\Program Files\Java\jdk-21" }
if (-not $env:ANDROID_HOME) { $env:ANDROID_HOME = "D:\Android\Sdk" }

if (-not (Test-Path $propsFile) -and -not $env:ANDROID_KEYSTORE_PATH) {
    throw "Missing signing config: create $propsFile (see keystore.properties.example) or set ANDROID_KEYSTORE_* env vars."
}

# 1. Sync production flavor configs (webContentsDebuggingEnabled=false)
Write-Host "=== [1/4] Syncing production Capacitor flavor configs ===" -ForegroundColor Cyan
$prevNodeEnv = $env:NODE_ENV
$env:NODE_ENV = "production"
try {
    & node (Join-Path $PSScriptRoot "sync_flavor_configs.mjs")
    if ($LASTEXITCODE -ne 0) { throw "sync_flavor_configs.mjs failed" }
} finally {
    if ($null -eq $prevNodeEnv) { Remove-Item Env:NODE_ENV -ErrorAction SilentlyContinue } else { $env:NODE_ENV = $prevNodeEnv }
}

# 2. Assemble signed Release APK(s)
Write-Host "=== [2/4] Building signed Release APK(s) ($Edition) ===" -ForegroundColor Cyan
$gradleTasks = @()
if ($Edition -eq "both" -or $Edition -eq "donut") { $gradleTasks += "assembleDonutRelease" }
if ($Edition -eq "both" -or $Edition -eq "will") { $gradleTasks += "assembleWillRelease" }

$gradleArgs = @() + $gradleTasks + @("--no-daemon")
if ($VersionName) { $gradleArgs += "-PappVersionName=$VersionName" }
if ($VersionCode -gt 0) { $gradleArgs += "-PappVersionCode=$VersionCode" }

Push-Location $androidDir
try {
    & .\gradlew.bat @gradleArgs
    if ($LASTEXITCODE -ne 0) { throw "Gradle release build failed" }
} finally {
    Pop-Location
}

# Restore default dev-friendly flavor config in git working tree
& node (Join-Path $PSScriptRoot "sync_flavor_configs.mjs") | Out-Null

# 3. Copy & rename artifacts to mobile/dist/
Write-Host "=== [3/4] Collecting signed APKs to mobile/dist/ ===" -ForegroundColor Cyan
New-Item -ItemType Directory -Force -Path $distDir | Out-Null

if (-not $VersionName) {
    $gradleText = Get-Content (Join-Path $androidDir "app\build.gradle") -Raw
    if ($gradleText -match 'versionName[^"]+"([^"]+)"') {
        $VersionName = $Matches[1]
    } else {
        $VersionName = "release"
    }
}

$apksigner = Join-Path $env:ANDROID_HOME "build-tools\35.0.0\apksigner.bat"
$outputs = @()

function Export-SignedApk([string]$Flavor, [string]$Brand) {
    $src = Join-Path $androidDir "app\build\outputs\apk\$Flavor\release\app-$Flavor-release.apk"
    if (-not (Test-Path $src)) { throw "Expected signed APK not found: $src" }
    $dst = Join-Path $distDir "$Brand-v$VersionName.apk"
    Copy-Item -Force $src $dst

    if (Test-Path $apksigner) {
        & $apksigner verify --print-certs $dst | Out-Null
        if ($LASTEXITCODE -ne 0) { throw "apksigner verification failed for $dst" }
    }

    $hash = (Get-FileHash -Algorithm SHA256 $dst).Hash.ToLowerInvariant()
    $sizeMb = [math]::Round((Get-Item $dst).Length / 1MB, 2)
    return [pscustomobject]@{
        File = $dst
        SizeMB = $sizeMb
        SHA256 = $hash
    }
}

if ($Edition -eq "both" -or $Edition -eq "donut") { $outputs += Export-SignedApk "donut" "Donut" }
if ($Edition -eq "both" -or $Edition -eq "will") { $outputs += Export-SignedApk "will" "Will" }

# 4. Write SHA256SUMS.txt
Write-Host "=== [4/4] Verified Release APKs ===" -ForegroundColor Green
$outputs | ForEach-Object { "$($_.SHA256)  $(Split-Path -Leaf $_.File)" } |
    Set-Content -Path (Join-Path $distDir "SHA256SUMS.txt") -Encoding UTF8

$outputs | Format-Table -AutoSize
