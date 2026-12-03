param(
    [ValidateSet("both", "donut", "will")]
    [string]$Edition = "both",
    [string]$VersionName = "",
    [int]$VersionCode = 0,
    [string[]]$Notes = @(),
    [string]$NotesFile = ""
)

$ErrorActionPreference = "Stop"

$resolvedNotes = @()
if ($NotesFile -and (Test-Path $NotesFile)) {
    $resolvedNotes = @(Get-Content -Path $NotesFile -Encoding UTF8 | ForEach-Object { $_.Trim() } | Where-Object { $_ })
} elseif ($Notes.Count -gt 0) {
    foreach ($n in $Notes) {
        foreach ($part in ($n -split '[\r\n|]+')) {
            $t = $part.Trim()
            if ($t) { $resolvedNotes += $t }
        }
    }
}
if ($resolvedNotes.Count -eq 0) {
    $resolvedNotes = @("优化原生体验与稳定性")
}

$mobileRoot = Split-Path -Parent $PSScriptRoot
$distDir = Join-Path $mobileRoot "dist"
$gradleFile = Join-Path $mobileRoot "android\app\build.gradle"

if (-not $VersionName -or $VersionCode -le 0) {
    $gradleText = Get-Content $gradleFile -Raw
    if (-not $VersionName -and $gradleText -match 'versionName[^"]+"([^"]+)"') {
        $VersionName = $Matches[1]
    }
    if ($VersionCode -le 0 -and $gradleText -match 'versionCode[^0-9]+(\d+)') {
        $VersionCode = [int]$Matches[1]
    }
}
if (-not $VersionName -or $VersionCode -le 0) {
    throw "Unable to resolve VersionName/VersionCode. Pass -VersionName and -VersionCode explicitly."
}

function Publish-EditionApk(
    [string]$EdId,
    [string]$Brand,
    [string]$SshHost,
    [int]$SshPort,
    [string]$RemoteDir,
    [string]$VerifyUrl
) {
    $apkName = "$Brand-v$VersionName.apk"
    $apkPath = Join-Path $distDir $apkName
    if (-not (Test-Path $apkPath)) {
        throw "Signed APK not found: $apkPath. Run build_release_apks.ps1 first."
    }

    $sha256 = (Get-FileHash -Algorithm SHA256 $apkPath).Hash.ToLowerInvariant()
    $metaObj = [ordered]@{
        edition       = $EdId
        version_name  = $VersionName
        version_code  = $VersionCode
        filename      = $apkName
        sha256        = $sha256
        release_notes = @($resolvedNotes)
        published_at  = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
    }
    $metaTmp = Join-Path ([IO.Path]::GetTempPath()) "latest-$EdId.json"
    $jsonText = ($metaObj | ConvertTo-Json -Depth 4) + "`n"
    [System.IO.File]::WriteAllText($metaTmp, $jsonText, (New-Object System.Text.UTF8Encoding($false)))

    Write-Host "=== Publishing $apkName (code=$VersionCode) -> $SshHost`:$RemoteDir ===" -ForegroundColor Cyan
    $sshBase = @("-p", "$SshPort", "-o", "StrictHostKeyChecking=accept-new")
    $scpBase = @("-P", "$SshPort", "-o", "StrictHostKeyChecking=accept-new")

    & ssh @sshBase $SshHost "mkdir -p '$RemoteDir'"
    if ($LASTEXITCODE -ne 0) { throw "Failed creating remote dir on $SshHost" }

    & scp @scpBase $apkPath "${SshHost}:$RemoteDir/$apkName.tmp"
    if ($LASTEXITCODE -ne 0) { throw "Failed uploading $apkName to $SshHost" }

    & scp @scpBase $metaTmp "${SshHost}:$RemoteDir/latest.json.tmp"
    if ($LASTEXITCODE -ne 0) { throw "Failed uploading latest.json to $SshHost" }

    & ssh @sshBase $SshHost "mv -f '$RemoteDir/$apkName.tmp' '$RemoteDir/$apkName' && mv -f '$RemoteDir/latest.json.tmp' '$RemoteDir/latest.json'"
    if ($LASTEXITCODE -ne 0) { throw "Failed atomic swap on $SshHost" }

    Remove-Item -ErrorAction SilentlyContinue $metaTmp
    Write-Host "[OK] Uploaded $apkName to $EdId. Verifying $VerifyUrl ..." -ForegroundColor Green
    try {
        $resp = Invoke-RestMethod -Uri $VerifyUrl -TimeoutSec 10
        Write-Host ($resp | ConvertTo-Json -Compress) -ForegroundColor DarkGray
    } catch {
        Write-Warning "Uploaded successfully, but live verify call returned: $($_.Exception.Message)"
    }
}

if ($Edition -eq "both" -or $Edition -eq "donut") {
    Publish-EditionApk `
        -EdId "donut" `
        -Brand "Donut" `
        -SshHost "root@43.139.111.113" `
        -SshPort 22 `
        -RemoteDir "/var/lib/couple-space/portal/mobile-releases" `
        -VerifyUrl "https://icebear-yearning.fun/portal-api/mobile/latest"
}

if ($Edition -eq "both" -or $Edition -eq "will") {
    Publish-EditionApk `
        -EdId "will" `
        -Brand "Will" `
        -SshHost "sysu@172.25.56.83" `
        -SshPort 2222 `
        -RemoteDir "/opt/will/data/mobile-releases" `
        -VerifyUrl "https://app.ameii-will.top/portal-api/mobile/latest"
}
