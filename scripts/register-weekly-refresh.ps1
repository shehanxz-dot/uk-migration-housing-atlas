<#
.SYNOPSIS
    Registers or unregisters the weekly Windows Task Scheduler job for UK Atlas ETL.
.DESCRIPTION
    Schedules scripts\run-weekly-etl.ps1 every Friday at 10:00 AM.
    Supports -Force, -Unregister, and -DryRun for safe non-admin validation.
    Compatible with Windows PowerShell 5.1+.
#>
[CmdletBinding()]
param(
    [switch]$Force,
    [switch]$Unregister,
    [switch]$DryRun,
    [string]$TaskName = "UKAtlas-WeeklyRefresh"
)

$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RepoRoot = Split-Path -Parent $ScriptDir
$EtlScript = Join-Path $ScriptDir "run-weekly-etl.ps1"

if (-not (Test-Path $EtlScript)) {
    throw "ETL script not found at $EtlScript"
}

if ($Unregister) {
    if ($DryRun) {
        Write-Host "[dry-run] Would unregister scheduled task '$TaskName'." -ForegroundColor Yellow
        exit 0
    }
    $existing = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    if ($existing) {
        Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
        Write-Host "Unregistered scheduled task '$TaskName'." -ForegroundColor Green
    }
    else {
        Write-Host "Scheduled task '$TaskName' does not exist." -ForegroundColor Yellow
    }
    exit 0
}

$PsArgs = "-NoProfile -ExecutionPolicy Bypass -File `"$EtlScript`""

if ($DryRun) {
    Write-Host "[dry-run] Scheduled Task Configuration:" -ForegroundColor Cyan
    Write-Host "  TaskName         : $TaskName"
    Write-Host "  Trigger          : Weekly on Friday at 10:00 AM"
    Write-Host "  Execute          : powershell.exe $PsArgs"
    Write-Host "  WorkingDirectory : $RepoRoot"
    exit 0
}

$Action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument $PsArgs -WorkingDirectory $RepoRoot
$Trigger = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Friday -At 10:00AM
$Settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable

$existingTask = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
if ($existingTask -and (-not $Force)) {
    Write-Host "Scheduled task '$TaskName' already exists. Re-run with -Force to update it." -ForegroundColor Yellow
    exit 0
}

Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Settings $Settings -Force:$Force -Description "Weekly UK Migration & Housing Atlas live ETL refresh (Fridays 10:00 AM)" | Out-Null
Write-Host "Registered scheduled task '$TaskName' (Fridays at 10:00 AM)." -ForegroundColor Green
