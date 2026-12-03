# Registers scripts\local_workday.ps1 as a daily Windows scheduled task for the current user.
# It runs only while you are signed in (no stored password) and catches up if the PC was off at the time.
# The CI run is at 07:00 IST, so the default start is 06:00 local time (this PC is on IST).
#   powershell -NoProfile -ExecutionPolicy Bypass -File scripts\register_local_workday.ps1 [-At 06:00]
# Remove with:  Unregister-ScheduledTask -TaskName 'HiringRadar-LocalWorkday' -Confirm:$false

param([string]$At = '06:00')

$script = Join-Path $PSScriptRoot 'local_workday.ps1'
$action = New-ScheduledTaskAction -Execute 'powershell.exe' `
    -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$script`"" `
    -WorkingDirectory (Split-Path $PSScriptRoot -Parent)
$trigger = New-ScheduledTaskTrigger -Daily -At $At
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Hours 1) `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName 'HiringRadar-LocalWorkday' -Action $action -Trigger $trigger -Settings $settings `
    -Description 'Hiring Radar: collect Workday boards locally (GitHub runners are refused) and push to the data branch' `
    -Force | Out-Null
Get-ScheduledTask -TaskName 'HiringRadar-LocalWorkday' | Select-Object TaskName, State
