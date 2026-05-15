$ErrorActionPreference = "Stop"

$pythonExe = "C:\Python\python.exe"
$scriptPath = "C:\Control Bot\altimit_preview_server.py"
$workingDir = "C:\Control Bot"
$runtimeDir = "C:\Control Bot\runtime"
$stdoutLog = Join-Path $runtimeDir "preview_server.out.log"
$stderrLog = Join-Path $runtimeDir "preview_server.err.log"
$siteUrl = "http://127.0.0.1:8788/"

function Get-PreviewSiteProcesses {
    Get-CimInstance Win32_Process | Where-Object {
        $_.Name -match '^pythonw?\.exe$' -and $_.CommandLine -like "*altimit_preview_server.py*"
    }
}

function Stop-PreviewSiteProcesses {
    $processes = @(Get-PreviewSiteProcesses)
    foreach ($proc in $processes) {
        try {
            Stop-Process -Id ([int]$proc.ProcessId) -Force -ErrorAction Stop
        } catch {
        }
    }
}

function Wait-ForPreviewSite {
    param(
        [int]$TimeoutSeconds = 20
    )

    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    while ((Get-Date) -lt $deadline) {
        try {
            $response = Invoke-WebRequest -Uri $siteUrl -UseBasicParsing -TimeoutSec 5
            if ($response.StatusCode -ge 200 -and $response.StatusCode -lt 500) {
                return $true
            }
        } catch {
        }
        Start-Sleep -Milliseconds 750
    }
    return $false
}

if (-not (Test-Path $pythonExe)) {
    throw "Python executable not found at $pythonExe"
}
if (-not (Test-Path $scriptPath)) {
    throw "Site script not found at $scriptPath"
}

New-Item -ItemType Directory -Force -Path $runtimeDir | Out-Null

Stop-PreviewSiteProcesses
Start-Sleep -Seconds 2

Start-Process `
    -FilePath $pythonExe `
    -ArgumentList "`"$scriptPath`"" `
    -WorkingDirectory $workingDir `
    -WindowStyle Hidden `
    -RedirectStandardOutput $stdoutLog `
    -RedirectStandardError $stderrLog

Start-Sleep -Seconds 2

$remaining = @(Get-PreviewSiteProcesses)
if ($remaining.Count -gt 1) {
    $keeper = $remaining | Sort-Object ProcessId -Descending | Select-Object -First 1
    foreach ($proc in $remaining) {
        if ([int]$proc.ProcessId -eq [int]$keeper.ProcessId) {
            continue
        }
        try {
            Stop-Process -Id ([int]$proc.ProcessId) -Force -ErrorAction Stop
        } catch {
        }
    }
}

if (-not (Wait-ForPreviewSite -TimeoutSeconds 20)) {
    throw "Preview site did not respond at $siteUrl after restart."
}

$final = @(Get-PreviewSiteProcesses) | Sort-Object ProcessId
$pidText = if ($final.Count -gt 0) { ($final | ForEach-Object { [string]$_.ProcessId }) -join ", " } else { "unknown" }
Write-Host "Altimit preview site restarted successfully. Active PID(s): $pidText"
