param(
    [string]$TaskName = "EconomyFinance-Cleanup",
    [string]$At = "03:30"
)

$ErrorActionPreference = "Stop"
$script = Join-Path $PSScriptRoot "run_cleanup.ps1"
if (-not (Test-Path $script)) {
    throw "Cleanup script not found: $script"
}

$action = New-ScheduledTaskAction `
    -Execute "powershell.exe" `
    -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$script`""
$trigger = New-ScheduledTaskTrigger -Daily -At $At
$settings = New-ScheduledTaskSettingsSet `
    -StartWhenAvailable `
    -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 30)

Register-ScheduledTask `
    -TaskName $TaskName `
    -Action $action `
    -Trigger $trigger `
    -Settings $settings `
    -Description "清理 EconomyFinance 的 _locked/_partial/.stale/.tmp 产物（保留 7 天）" `
    -Force | Out-Null

Get-ScheduledTask -TaskName $TaskName |
    Select-Object TaskName, State
