<#
.SYNOPSIS
    Local launcher for the UK Migration & Housing Atlas.
.DESCRIPTION
    Supports zero-Docker local SQLite mode (default) or Docker Compose mode (-UseDocker).
    Compatible with Windows 11 PowerShell 5.1+.
#>
[CmdletBinding()]
param(
    [switch]$UseDocker,
    [switch]$SkipInstall,
    [switch]$Rebuild,
    [switch]$Dev
)

$ErrorActionPreference = "Stop"

$RepoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $RepoRoot

function Write-Info {
    param([string]$Message)
    Write-Host "[atlas] $Message" -ForegroundColor Cyan
}

function Write-Warn {
    param([string]$Message)
    Write-Host "[atlas] $Message" -ForegroundColor Yellow
}

function Write-Success {
    param([string]$Message)
    Write-Host "[atlas] $Message" -ForegroundColor Green
}

function Test-DockerAvailable {
    $dockerCmd = Get-Command "docker" -ErrorAction SilentlyContinue
    if (-not $dockerCmd) {
        return $false
    }
    try {
        $null = & docker info 2>&1
        return ($LASTEXITCODE -eq 0)
    }
    catch {
        return $false
    }
}

function Stop-ProcessTree {
    param(
        [System.Diagnostics.Process]$Process,
        [string]$Name
    )
    if ($null -eq $Process) {
        return
    }
    try {
        if (-not $Process.HasExited) {
            Write-Info "Stopping $Name (PID $($Process.Id))..."
            & taskkill.exe /PID $Process.Id /T /F 2>&1 | Out-Null
            if (-not $Process.HasExited) {
                Stop-Process -Id $Process.Id -Force -ErrorAction SilentlyContinue
            }
        }
    }
    catch {
        Write-Warn "Could not cleanly stop $Name (PID $($Process.Id)): $_"
    }
}

# Load .env if present (without overwriting already-set environment variables)
$EnvFile = Join-Path $RepoRoot ".env"
if (Test-Path $EnvFile) {
    Write-Info "Loading environment from .env"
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

# Docker mode (with automatic fallback to local SQLite mode if daemon unavailable)
if ($UseDocker) {
    if (Test-DockerAvailable) {
        $ComposeFile = Join-Path (Join-Path $RepoRoot "infra") "docker-compose.yml"
        Write-Info "Starting UK Migration & Housing Atlas via Docker Compose..."
        if (Test-Path $EnvFile) {
            & docker compose --env-file $EnvFile -f $ComposeFile up --build
        }
        else {
            & docker compose -f $ComposeFile up --build
        }
        exit $LASTEXITCODE
    }
    else {
        Write-Warn "Docker daemon is not running or Docker CLI is unavailable. Falling back to zero-Docker local SQLite mode."
    }
}

Write-Info "Starting in zero-Docker local SQLite mode..."

# Ensure Python 3 is available
$PythonSys = Get-Command "python" -ErrorAction SilentlyContinue
if (-not $PythonSys) {
    throw "Python was not found on PATH. Please install Python 3.12+ and retry."
}

# Ensure root .venv exists
$VenvDir = Join-Path $RepoRoot ".venv"
$VenvPython = Join-Path (Join-Path $VenvDir "Scripts") "python.exe"
$VenvUvicorn = Join-Path (Join-Path $VenvDir "Scripts") "uvicorn.exe"

if (-not (Test-Path $VenvPython)) {
    Write-Info "Creating Python virtual environment at .venv..."
    & python -m venv $VenvDir
    if ($LASTEXITCODE -ne 0) {
        throw "Failed to create virtual environment at $VenvDir"
    }
}

$PipelineReqs = Join-Path (Join-Path $RepoRoot "pipeline") "requirements.txt"
$BackendReqs = Join-Path (Join-Path $RepoRoot "backend") "requirements.txt"

if (-not $SkipInstall) {
    Write-Info "Installing Python dependencies (pipeline & backend)..."
    & $VenvPython -m pip install --upgrade pip --quiet
    & $VenvPython -m pip install -r $PipelineReqs -r $BackendReqs
    if ($LASTEXITCODE -ne 0) {
        throw "Failed to install Python requirements."
    }
}
else {
    Write-Info "Skipping Python dependency installation (-SkipInstall)."
}

# Configure local SQLite environment
$DataDir = Join-Path $RepoRoot "data"
if (-not (Test-Path $DataDir)) {
    New-Item -ItemType Directory -Path $DataDir -Force | Out-Null
}
$SqlitePath = Join-Path $DataDir "uk_atlas.db"

if (-not $env:SQLITE_DB_PATH) { $env:SQLITE_DB_PATH = $SqlitePath }
if (-not $env:DB_AUTO_FALLBACK) { $env:DB_AUTO_FALLBACK = "true" }
if (-not $env:API_HOST) { $env:API_HOST = "0.0.0.0" }
if (-not $env:API_PORT) { $env:API_PORT = "8000" }
if (-not $env:CORS_ORIGINS) { $env:CORS_ORIGINS = "http://localhost:3000,http://127.0.0.1:3000,http://[::1]:3000" }
if (-not $env:NEXT_PUBLIC_API_URL) { $env:NEXT_PUBLIC_API_URL = "http://localhost:8000" }

$env:PYTHONPATH = $RepoRoot

# Seed SQLite snapshot idempotently
Write-Info "Seeding local SQLite snapshot (python -m pipeline.seed_sample_snapshot)..."
& $VenvPython -m pipeline.seed_sample_snapshot
if ($LASTEXITCODE -ne 0) {
    throw "Database seed failed with exit code $LASTEXITCODE."
}

# Ensure frontend dependencies are installed using npm.cmd (never bare npm)
$FrontendDir = Join-Path $RepoRoot "frontend"
$FrontendModules = Join-Path $FrontendDir "node_modules"
$NpmCmd = Get-Command "npm.cmd" -ErrorAction SilentlyContinue
if (-not $NpmCmd) {
    throw "npm.cmd was not found on PATH. Please install Node.js 20+ and retry."
}

if (-not (Test-Path $FrontendModules)) {
    Write-Info "Installing frontend dependencies with npm.cmd install..."
    Push-Location $FrontendDir
    try {
        & npm.cmd install
        if ($LASTEXITCODE -ne 0) {
            throw "npm.cmd install failed with exit code $LASTEXITCODE."
        }
    }
    finally {
        Pop-Location
    }
}
else {
    Write-Info "Frontend node_modules already present."
}

if (-not $Dev) {
    $BuildIdPath = Join-Path (Join-Path $FrontendDir ".next") "BUILD_ID"
    $NeedsBuild = $Rebuild -or (-not (Test-Path $BuildIdPath))
    if (-not $NeedsBuild) {
        $BuildTime = (Get-Item $BuildIdPath).LastWriteTimeUtc
        $WatchFiles = @()
        $SrcDir = Join-Path $FrontendDir "src"
        if (Test-Path $SrcDir) {
            $WatchFiles += Get-ChildItem -Path $SrcDir -Recurse -File
        }
        $NextConfig = Join-Path $FrontendDir "next.config.ts"
        if (Test-Path $NextConfig) { $WatchFiles += Get-Item $NextConfig }
        $PkgJson = Join-Path $FrontendDir "package.json"
        if (Test-Path $PkgJson) { $WatchFiles += Get-Item $PkgJson }
        foreach ($f in $WatchFiles) {
            if ($f.LastWriteTimeUtc -gt $BuildTime) {
                $NeedsBuild = $true
                break
            }
        }
    }

    if ($NeedsBuild) {
        Write-Info "Building Next.js production bundle (npm.cmd run build)..."
        Push-Location $FrontendDir
        try {
            & npm.cmd run build
            if ($LASTEXITCODE -ne 0) {
                throw "npm.cmd run build failed with exit code $LASTEXITCODE."
            }
        }
        finally {
            Pop-Location
        }
    }
    else {
        Write-Info "Frontend production build is up to date."
    }
}

$BackendDir = Join-Path $RepoRoot "backend"
$BackendProc = $null
$FrontendProc = $null

try {
    Write-Info "Starting FastAPI backend on http://$($env:API_HOST):$($env:API_PORT)..."
    $BackendProc = Start-Process -FilePath $VenvUvicorn `
        -ArgumentList "app.main:app", "--host", $env:API_HOST, "--port", $env:API_PORT `
        -WorkingDirectory $BackendDir `
        -NoNewWindow `
        -PassThru

    # Wait for /api/v1/health to respond
    $HealthUrl = "http://127.0.0.1:$($env:API_PORT)/api/v1/health"
    $Healthy = $false
    $MaxAttempts = 40
    for ($i = 1; $i -le $MaxAttempts; $i++) {
        if ($BackendProc.HasExited) {
            throw "Backend process exited unexpectedly with code $($BackendProc.ExitCode)."
        }
        try {
            $resp = Invoke-WebRequest -Uri $HealthUrl -UseBasicParsing -TimeoutSec 2 -ErrorAction Stop
            if ($resp.StatusCode -eq 200) {
                $Healthy = $true
                break
            }
        }
        catch {
            Start-Sleep -Milliseconds 500
        }
    }

    if (-not $Healthy) {
        throw "Backend did not become healthy at $HealthUrl within timeout."
    }
    Write-Success "Backend health check passed ($HealthUrl)."

    if ($Dev) {
        Write-Info "Starting Next.js frontend in dev mode on http://0.0.0.0:3000..."
        $FrontendArgs = @("run", "dev", "--", "-H", "0.0.0.0", "-p", "3000")
    }
    else {
        Write-Info "Starting Next.js frontend in production mode on http://0.0.0.0:3000..."
        $FrontendArgs = @("run", "start", "--", "-H", "0.0.0.0", "-p", "3000")
    }

    $FrontendProc = Start-Process -FilePath "npm.cmd" `
        -ArgumentList $FrontendArgs `
        -WorkingDirectory $FrontendDir `
        -NoNewWindow `
        -PassThru

    # Wait for Next.js to respond HTTP 200 on port 3000
    $FrontendUrl = "http://127.0.0.1:3000"
    $FrontendReady = $false
    $MaxFrontendAttempts = 60
    for ($i = 1; $i -le $MaxFrontendAttempts; $i++) {
        if ($FrontendProc.HasExited) {
            throw "Frontend process exited unexpectedly with code $($FrontendProc.ExitCode)."
        }
        try {
            $fResp = Invoke-WebRequest -Uri $FrontendUrl -UseBasicParsing -TimeoutSec 2 -ErrorAction Stop
            if ($fResp.StatusCode -eq 200) {
                $FrontendReady = $true
                break
            }
        }
        catch {
            Start-Sleep -Milliseconds 500
        }
    }

    if (-not $FrontendReady) {
        throw "Frontend did not become ready at $FrontendUrl within timeout."
    }
    Write-Success "Frontend readiness check passed ($FrontendUrl)."

    Write-Host ""
    Write-Success "========================================================="
    Write-Success " UK Migration & Housing Atlas is running!"
    Write-Success "   Frontend UI : http://localhost:3000"
    Write-Success "   API Docs    : http://localhost:8000/docs"
    Write-Success "   Healthcheck : http://localhost:8000/api/v1/health"
    Write-Success " Press Ctrl+C to stop both services cleanly."
    Write-Success "========================================================="
    Write-Host ""

    while ($true) {
        if ($BackendProc.HasExited) {
            Write-Warn "Backend process exited with code $($BackendProc.ExitCode)."
            break
        }
        if ($FrontendProc.HasExited) {
            Write-Warn "Frontend process exited with code $($FrontendProc.ExitCode)."
            break
        }
        Start-Sleep -Seconds 1
    }
}
finally {
    Write-Host ""
    Write-Info "Shutting down services..."
    Stop-ProcessTree -Process $FrontendProc -Name "Next.js frontend"
    Stop-ProcessTree -Process $BackendProc -Name "FastAPI backend"
    Write-Success "All services stopped."
}
