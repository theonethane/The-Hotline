$ErrorActionPreference = "Stop"

$heartbeatFile = "C:\Control Bot\runtime\bot_heartbeat.json"
$logFile = "C:\Control Bot\runtime\watchdog.log"
$staleAfterMinutes = 5
$restartScript = "C:\Control Bot\restart-bot.ps1"

New-Item -ItemType Directory -Force -Path "C:\Control Bot\runtime" | Out-Null

function Write-WatchdogLog([string]$message) {
    $line = "{0} {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $message
    Add-Content -Path $logFile -Value $line
}

$restartNeeded = $false

if (-not (Test-Path $heartbeatFile)) {
    Write-WatchdogLog "Heartbeat missing. Restarting bot."
    $restartNeeded = $true
} else {
    try {
        $heartbeat = Get-Content -Path $heartbeatFile -Raw | ConvertFrom-Json
        $lastBeat = [DateTimeOffset]::FromUnixTimeSeconds([int64]$heartbeat.timestamp).UtcDateTime
        $age = (Get-Date).ToUniversalTime() - $lastBeat
        if ($age.TotalMinutes -ge $staleAfterMinutes) {
            Write-WatchdogLog "Heartbeat stale ($([math]::Round($age.TotalMinutes, 2)) minutes). Restarting bot."
            $restartNeeded = $true
        }
    } catch {
        Write-WatchdogLog "Heartbeat unreadable. Restarting bot."
        $restartNeeded = $true
    }
}

if ($restartNeeded) {
    & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $restartScript
}
