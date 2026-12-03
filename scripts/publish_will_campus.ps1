param(
    [string]$CampusHost = $(if ($env:WILL_CAMPUS_HOST) { $env:WILL_CAMPUS_HOST } else { "sysu@172.25.56.83" }),
    [int]$CampusPort = $(if ($env:WILL_CAMPUS_PORT) { [int]$env:WILL_CAMPUS_PORT } else { 2222 }),
    [string]$HealthUrl = "https://ameii-will.top:18760/portal-api/health"
)

# Dedicated SYSU Intranet Publisher for Will Edition.
# Physically isolated from Donut (`publish_cloud.ps1`, `43.139.111.113`, and `/var/lib/couple-space`
# are NEVER touched by this script; `/opt/will/data` and `/opt/will/backend/.env` are preserved).

$ErrorActionPreference = "Stop"
$RepoDir = Split-Path -Parent $PSScriptRoot
$WslRepoDir = [regex]::Replace(($RepoDir -replace '\\', '/'), '^([A-Za-z]):', { param($m) '/mnt/' + $m.Groups[1].Value.ToLower() })
$BundleWin = Join-Path $env:TEMP "will-release.tar.gz"
$BundleWsl = [regex]::Replace(($BundleWin -replace '\\', '/'), '^([A-Za-z]):', { param($m) '/mnt/' + $m.Groups[1].Value.ToLower() })

Write-Host "=== [1/3] Building Will Campus bundle (VITE_EDITION=will) in WSL2 ===" -ForegroundColor Cyan
wsl -d OpenClaw -- bash "$WslRepoDir/scripts/build_will_bundle.sh" "$BundleWsl"
if ($LASTEXITCODE -ne 0) { throw "Will Campus frontend build or bundle packing failed." }

Write-Host "=== [2/3] Uploading Will bundle to ${CampusHost}:${CampusPort} ===" -ForegroundColor Cyan
try {
    & scp.exe -P $CampusPort -o BatchMode=yes -o ConnectTimeout=10 $BundleWin "${CampusHost}:/tmp/will-release.tar.gz"
    if ($LASTEXITCODE -ne 0) { throw "SCP upload failed (ensure SSH public key is authorized on campus server)." }
} finally {
    Remove-Item $BundleWin -Force -ErrorAction SilentlyContinue
}

Write-Host "=== [3/3] Deploying Will on campus server (zero data / .env touch) ===" -ForegroundColor Cyan
$remoteScript = @'
set -euo pipefail
rm -rf /tmp/will-stage && mkdir -p /tmp/will-stage
tar -xzf /tmp/will-release.tar.gz -C /tmp/will-stage

rm -rf /opt/will/backend/app.prev && [ -d /opt/will/backend/app ] && cp -a /opt/will/backend/app /opt/will/backend/app.prev
rm -rf /opt/will/frontend/dist.prev && [ -d /opt/will/frontend/dist ] && cp -a /opt/will/frontend/dist /opt/will/frontend/dist.prev

rm -rf /opt/will/backend/app && cp -a /tmp/will-stage/backend/app /opt/will/backend/app
cp -f /tmp/will-stage/backend/requirements.txt /opt/will/backend/requirements.txt
rm -rf /opt/will/openclaw-skills && [ -d /tmp/will-stage/openclaw-skills ] && cp -a /tmp/will-stage/openclaw-skills /opt/will/openclaw-skills
mkdir -p /opt/will/scripts && [ -f /tmp/will-stage/scripts/sync_openclaw_skills.py ] && cp -f /tmp/will-stage/scripts/sync_openclaw_skills.py /opt/will/scripts/sync_openclaw_skills.py
rm -rf /opt/will/frontend/dist && mkdir -p /opt/will/frontend && cp -a /tmp/will-stage/frontend/dist /opt/will/frontend/dist
if [ -d /tmp/will-stage/website/dist ]; then
  rm -rf /opt/will/website/dist.prev && [ -d /opt/will/website/dist ] && cp -a /opt/will/website/dist /opt/will/website/dist.prev
  rm -rf /opt/will/website/dist && mkdir -p /opt/will/website && cp -a /tmp/will-stage/website/dist /opt/will/website/dist
fi
rm -rf /tmp/will-stage /tmp/will-release.tar.gz

# Non-destructively upgrade skills & tools in existing Will user workspaces
if [ -f /opt/will/scripts/sync_openclaw_skills.py ] && [ -d /home/openclaw/will-workspaces ]; then
  for ws in /home/openclaw/will-workspaces/u_*; do
    [ -d "$ws" ] && /opt/will/backend/.venv/bin/python /opt/will/scripts/sync_openclaw_skills.py --source /opt/will/openclaw-skills --source-tag will --edition will --workspace "$ws" || true
  done
fi

sudo -n systemctl restart will-backend.service
sleep 2
systemctl is-active will-backend.service will-web.service
curl -sk https://127.0.0.1:18760/portal-api/health
echo ""
'@ -replace "`r", ""
$remoteB64 = [Convert]::ToBase64String([System.Text.Encoding]::UTF8.GetBytes($remoteScript))

& ssh.exe -p $CampusPort -o BatchMode=yes -o ConnectTimeout=10 $CampusHost "echo $remoteB64 | base64 -d | bash"
if ($LASTEXITCODE -ne 0) { throw "Remote Will campus deploy failed." }

Write-Host "=== Verifying campus HTTPS endpoint ===" -ForegroundColor Green
& curl.exe -sk --max-time 6 $HealthUrl
Write-Host ""
Write-Host "[OK] Will Campus Edition published cleanly to ${CampusHost}:${CampusPort} !" -ForegroundColor Green
