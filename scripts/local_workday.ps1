# Local Workday collector (design §16.1). Workday refuses GitHub's runners, so this PC collects only the
# Workday boards, once a day before the CI run, into their own folders on the data branch:
#   finance-workday/  <- data/companies.finance.yaml (Workday boards only)
#   workday/          <- data/companies.yaml         (Workday boards only)
# CI's matchers read these alongside its own snapshots. Nothing else on the data branch is touched.
#
# Run by hand:  powershell -NoProfile -ExecutionPolicy Bypass -File scripts\local_workday.ps1
# Scheduled:    scripts\register_local_workday.ps1 (Windows Task Scheduler, daily)
# Uses the repo's .venv and your normal git credentials to push to the data branch.

param(
    [string]$DataDir = (Join-Path $env:LOCALAPPDATA 'hiring-radar\data')
)

$ErrorActionPreference = 'Continue'
$repo = Split-Path $PSScriptRoot -Parent
$exe = Join-Path $repo '.venv\Scripts\hiring-radar.exe'
$logDir = Split-Path $DataDir -Parent
New-Item -ItemType Directory -Force $logDir | Out-Null
$log = Join-Path $logDir 'local_workday.log'

function Write-Log([string]$msg) {
    $line = "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') $msg"
    Add-Content -Path $log -Value $line -Encoding utf8
    Write-Output $line
}

Write-Log '--- start'
if (-not (Test-Path $exe)) { Write-Log "missing $exe (create the .venv first)"; exit 1 }

# 1. Up-to-date copy of the data branch (a separate clone, so the repo's working tree is never touched).
$remote = (git -C $repo remote get-url origin).Trim()
if (-not (Test-Path (Join-Path $DataDir '.git'))) {
    git clone --quiet --depth 1 --branch data $remote $DataDir 2>&1 | ForEach-Object { Write-Log "$_" }
} else {
    git -C $DataDir pull --quiet --rebase origin data 2>&1 | ForEach-Object { Write-Log "$_" }
}
if (-not (Test-Path (Join-Path $DataDir '.git'))) { Write-Log 'could not get the data branch'; exit 1 }

# 2. Collect. Finance first: it is small, and Workday throttles harder the more one IP asks.
# A non-zero exit only means many boards failed; failures are recorded, never read as closed jobs.
$runs = @(
    @{ Companies = 'data\companies.finance.yaml'; State = 'finance-workday' },
    @{ Companies = 'data\companies.yaml';         State = 'workday' }
)
foreach ($r in $runs) {
    $companies = Join-Path $repo $r.Companies
    $state = Join-Path $DataDir $r.State
    Write-Log "collect $($r.Companies) -> $($r.State)"
    & $exe run --companies $companies --platforms workday --state $state 2>&1 |
        Select-String -Pattern '"boards"|"boards_ok"|"boards_error"|"observations"|"duration_s"' |
        ForEach-Object { Write-Log ("  " + $_.Line.Trim()) }
}

# 3. Commit and push only the two local folders; retry if CI pushed in between.
git -C $DataDir add -A -- workday finance-workday
git -C $DataDir diff --cached --quiet
if ($LASTEXITCODE -eq 0) { Write-Log 'nothing to commit'; Write-Log '--- done'; exit 0 }
git -C $DataDir -c user.name='hiring-radar-local' -c user.email='hiring-radar-local@users.noreply.github.com' `
    commit --quiet -m "data: local workday snapshot $((Get-Date).ToUniversalTime().ToString('yyyy-MM-dd'))"
$pushed = $false
foreach ($i in 1..3) {
    git -C $DataDir pull --quiet --rebase origin data 2>&1 | ForEach-Object { Write-Log "$_" }
    git -C $DataDir push --quiet origin data 2>&1 | ForEach-Object { Write-Log "$_" }
    if ($LASTEXITCODE -eq 0) { $pushed = $true; break }
    Start-Sleep -Seconds 20
}
Write-Log $(if ($pushed) { 'pushed' } else { 'PUSH FAILED (will retry with the next run)' })
Write-Log '--- done'
if (-not $pushed) { exit 1 }
