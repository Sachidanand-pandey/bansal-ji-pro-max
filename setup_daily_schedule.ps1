param(
    [string]$Time = "08:00",
    [ValidateSet("private", "unlisted", "public")]
    [string]$Privacy = "public"
)

$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$PythonExe = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
$ScriptPath = Join-Path $ProjectRoot "run_daily.py"

if (-not (Test-Path $PythonExe)) {
    Write-Error "Virtual environment python not found at: $PythonExe"
    exit 1
}

$TaskName = "MalikJiProMaxDaily"
$Action = New-ScheduledTaskAction `
    -Execute $PythonExe `
    -Argument "`"$ScriptPath`" --privacy $Privacy --skip-if-uploaded-today --pin-comment --playlist" `
    -WorkingDirectory $ProjectRoot

$Trigger = New-ScheduledTaskTrigger -Daily -At $Time
$Settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries

Register-ScheduledTask `
    -TaskName $TaskName `
    -Action $Action `
    -Trigger $Trigger `
    -Settings $Settings `
    -Description "Daily automated 3D Hindi comedy Short generation and YouTube upload for Malik Ji Pro Max." `
    -Force | Out-Null

Write-Host "Scheduled task '$TaskName' created!" -ForegroundColor Green
Write-Host "  Runs daily at : $Time"
Write-Host "  Privacy       : $Privacy"
Write-Host "  Working dir   : $ProjectRoot"
