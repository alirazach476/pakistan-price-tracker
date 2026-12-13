# Run this yourself, once, to collect prices every day at 11:00 on this computer.
# It adds a Windows scheduled task under your own account (no admin rights).
# Remove it with: Unregister-ScheduledTask -TaskName PakistanPriceTracker-Daily
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root ".venv\Scripts\pythonw.exe"
if (-not (Test-Path $python)) { throw "Python environment not found: $python" }

$action = New-ScheduledTaskAction -Execute $python -Argument "-m pipeline.daily" -WorkingDirectory $root
$trigger = New-ScheduledTaskTrigger -Daily -At "11:00"
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 3)
Register-ScheduledTask -TaskName "PakistanPriceTracker-Daily" -Action $action -Trigger $trigger `
    -Settings $settings -Description "Daily price collection for the Pakistan Price Tracker"
