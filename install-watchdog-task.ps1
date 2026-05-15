$ErrorActionPreference = "Stop"

$startupTaskName = "ControlBot Watchdog Startup"
$intervalTaskName = "ControlBot Watchdog Interval"
$runnerPath = "C:\Control Bot\watchdog-run.cmd"
$quotedRunnerPath = "`"$runnerPath`""

if (-not ([Security.Principal.WindowsPrincipal] [Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
    [Security.Principal.WindowsBuiltInRole]::Administrator
)) {
    throw "Run this script as Administrator."
}

cmd.exe /c "schtasks.exe /Delete /TN `"$startupTaskName`" /F >nul 2>&1" | Out-Null
cmd.exe /c "schtasks.exe /Delete /TN `"$intervalTaskName`" /F >nul 2>&1" | Out-Null

schtasks.exe /Create /TN $startupTaskName /TR $quotedRunnerPath /SC ONSTART /RU SYSTEM /RL HIGHEST /F | Out-Null
schtasks.exe /Create /TN $intervalTaskName /TR $quotedRunnerPath /SC MINUTE /MO 5 /RU SYSTEM /RL HIGHEST /F | Out-Null

Write-Host "Watchdog tasks installed."
