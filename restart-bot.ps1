$ErrorActionPreference = "Stop"

$serviceName = "NarutoBot"
$pythonExe = "C:\Python\python.exe"
$scriptPath = "C:\Control Bot\control-bot.py"
$workingDir = "C:\Control Bot"
$heartbeatPath = "C:\Control Bot\runtime\bot_heartbeat.json"

function Get-ControlBotProcessIds {
    $ids = New-Object System.Collections.Generic.HashSet[int]

    $processes = Get-CimInstance Win32_Process | Where-Object {
        $_.Name -match '^pythonw?\.exe$' -and $_.CommandLine -like "*control-bot.py*"
    }

    foreach ($proc in $processes) {
        [void]$ids.Add([int]$proc.ProcessId)
    }

    if (Test-Path $heartbeatPath) {
        try {
            $heartbeat = Get-Content $heartbeatPath -Raw | ConvertFrom-Json
            $heartbeatPid = [int]($heartbeat.pid | ForEach-Object { $_ })
            $heartbeatScript = [string]($heartbeat.script | ForEach-Object { $_ })
            if ($heartbeatPid -gt 0 -and $heartbeatScript -eq $scriptPath) {
                [void]$ids.Add($heartbeatPid)
            }
        } catch {
        }
    }

    return @($ids)
}

function Stop-ControlBotProcesses {
    param(
        [int[]]$ExcludeIds = @()
    )

    $excludeSet = New-Object System.Collections.Generic.HashSet[int]
    foreach ($id in $ExcludeIds) {
        if ($id -gt 0) {
            [void]$excludeSet.Add([int]$id)
        }
    }

    $targetIds = Get-ControlBotProcessIds | Where-Object { -not $excludeSet.Contains([int]$_) }
    foreach ($procId in $targetIds) {
        try {
            Stop-Process -Id $procId -Force -ErrorAction Stop
        } catch {
        }
    }
}

function Restart-ControlBotProcess {
    Stop-ControlBotProcesses
    Start-Sleep -Seconds 2
    Start-Process -FilePath $pythonExe -ArgumentList "`"$scriptPath`"" -WorkingDirectory $workingDir -WindowStyle Hidden
}

$service = Get-Service -Name $serviceName -ErrorAction SilentlyContinue
if ($service) {
    $serviceRestarted = $false
    try {
        if ($service.Status -ne "Stopped") {
            Stop-Service -Name $serviceName -Force -ErrorAction Stop
            $service.WaitForStatus("Stopped", "00:00:20")
        }
    } catch {
    }

    try {
        Stop-ControlBotProcesses
        Start-Sleep -Seconds 2
        Start-Service -Name $serviceName -ErrorAction Stop
        $serviceRestarted = $true
    } catch {
    }

    if ($serviceRestarted) {
        exit 0
    }

    throw "NarutoBot service exists but could not be restarted cleanly. Refusing to launch a second manual bot process."
}

Restart-ControlBotProcess
