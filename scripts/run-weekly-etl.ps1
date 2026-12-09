<#
.SYNOPSIS
    Runs the full UK Migration & Housing Atlas ETL pipeline and clears API cache.
.DESCRIPTION
    Designed for manual execution or scheduled weekly runs (Fridays 10:00 AM).
    Logs timestamped output to logs/etl_refresh.log.
    Compatible with Windows PowerShell 5.1+.
#>
[CmdletBinding()]
param()

$ErrorActionPreference = "Continue"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RepoRoot = Split-Path -Parent $ScriptDir
Set-Location $RepoRoot

$LogsDir = Join-Path $RepoRoot "logs"
if (-not (Test-Path $LogsDir)) {
    New-Item -ItemType Directory -Path $LogsDir -Force | Out-Null
}
$LogFile = Join-Path $LogsDir "etl_refresh.log"

function Write-Log {
    param([string]$Message)
    $ts = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
    $line = "[$ts] $Message"
    Add-Content -Path $LogFile -Value $line -Encoding UTF8
    Write-Host $line
}

# Load .env if present (so ATLAS_ADMIN_TOKEN / API_PORT are available in Task Scheduler)
$EnvFile = Join-Path $RepoRoot ".env"
if (Test-Path $EnvFile) {
    Get-Content $EnvFile | ForEach-Object {
        $line = $_.Trim()
        if ($line -and -not $line.StartsWith("#")) {
            $eqIndex = $line.IndexOf("=")
            if ($eqIndex -gt 0) {
                $key = $line.Substring(0, $eqIndex).Trim()
                $val = $line.Substring($eqIndex + 1).Trim()
                if (-not [Environment]::GetEnvironmentVariable($key, "Process")) {
                    [Environment]::SetEnvironmentVariable($key, $val, "Process")
                }
            }
        }
    }
}

$VenvPython = Join-Path (Join-Path (Join-Path $RepoRoot ".venv") "Scripts") "python.exe"
if (-not (Test-Path $VenvPython)) {
    Write-Log "ERROR: Virtual environment Python not found at $VenvPython"
    exit 1
}

Write-Log "Starting weekly ETL refresh (python -m pipeline.run_etl --all)..."

$env:PYTHONPATH = $RepoRoot
$etlOutput = & $VenvPython -m pipeline.run_etl --all 2>&1
$etlExitCode = $LASTEXITCODE

foreach ($line in $etlOutput) {
    Add-Content -Path $LogFile -Value "$line" -Encoding UTF8
}

Write-Log "ETL finished with exit code $etlExitCode."

# Clear backend API cache if running
$ApiPort = if ($env:API_PORT) { $env:API_PORT } else { "8000" }
$CacheClearUrl = "http://localhost:$ApiPort/api/v1/admin/cache/clear"
$Headers = @{}
if ($env:ATLAS_ADMIN_TOKEN) {
    $Headers["X-Admin-Token"] = $env:ATLAS_ADMIN_TOKEN
}

try {
    $resp = Invoke-RestMethod -Uri $CacheClearUrl -Method Post -Headers $Headers -TimeoutSec 5 -ErrorAction Stop
    Write-Log "API cache cleared successfully at $CacheClearUrl ($($resp.status))."
}
catch {
    Write-Log "Note: Could not reach $CacheClearUrl to clear cache (API may not be running): $($_.Exception.Message)"
}

exit $etlExitCode
