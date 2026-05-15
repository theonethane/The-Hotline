$ErrorActionPreference = "Stop"

$serviceName = "AltimitSite"
$displayName = "Altimit Site"
$description = "Altimit site preview service"
$nssm = "C:\nssm\win64\nssm.exe"
$pythonExe = "C:\Python\python.exe"
$canonicalRoot = "C:\ControlBot"
$workingDir = if (Test-Path $canonicalRoot) { $canonicalRoot } elseif ($PSScriptRoot) { $PSScriptRoot } else { "C:\Control Bot" }
$runtimeDir = Join-Path $workingDir "runtime"
$scriptName = "altimit_preview_server.py"
$stdoutLog = Join-Path $runtimeDir "altimit-site-stdout.log"
$stderrLog = Join-Path $runtimeDir "altimit-site-stderr.log"

if (-not ([Security.Principal.WindowsPrincipal] [Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
    [Security.Principal.WindowsBuiltInRole]::Administrator
)) {
    $elevatedScript = if (Test-Path (Join-Path $canonicalRoot "install-altimit-site-service.ps1")) {
        Join-Path $canonicalRoot "install-altimit-site-service.ps1"
    } elseif ($PSCommandPath) {
        $PSCommandPath
    } else {
        Join-Path $workingDir "install-altimit-site-service.ps1"
    }
    Start-Process -FilePath "powershell.exe" -Verb RunAs -ArgumentList @(
        "-NoProfile",
        "-ExecutionPolicy", "Bypass",
        "-File", ('"' + $elevatedScript + '"')
    )
    Write-Host "Requested administrator elevation for Altimit site service install."
    return
}

if (-not (Test-Path $nssm)) {
    throw "NSSM not found at $nssm"
}

if (-not (Test-Path $pythonExe)) {
    throw "Python not found at $pythonExe"
}

New-Item -ItemType Directory -Force -Path $runtimeDir | Out-Null

$existingListeners = @(
    Get-NetTCPConnection -LocalPort 8788 -State Listen -ErrorAction SilentlyContinue |
    Select-Object -ExpandProperty OwningProcess -Unique
) | Where-Object { $_ }
foreach ($processId in $existingListeners) {
    try {
        Stop-Process -Id $processId -Force -ErrorAction Stop
    } catch {
        Write-Warning ("Failed to stop existing listener PID {0}: {1}" -f $processId, $_.Exception.Message)
    }
}
Start-Sleep -Seconds 2

$serviceExists = Get-Service -Name $serviceName -ErrorAction SilentlyContinue
if (-not $serviceExists) {
    & $nssm install $serviceName $pythonExe $scriptName
}

& $nssm set $serviceName Application $pythonExe
& $nssm set $serviceName AppParameters $scriptName
& $nssm set $serviceName AppDirectory $workingDir
& $nssm set $serviceName DisplayName $displayName
& $nssm set $serviceName Description $description
& $nssm set $serviceName Start SERVICE_AUTO_START
& $nssm set $serviceName AppEnvironmentExtra ALTIMIT_SITE_PORT=8788
& $nssm set $serviceName AppStdout $stdoutLog
& $nssm set $serviceName AppStderr $stderrLog
& $nssm set $serviceName AppRotateFiles 1
& $nssm set $serviceName AppRotateOnline 1
& $nssm set $serviceName AppRotateBytes 1048576

sc.exe failure $serviceName reset= 86400 actions= restart/5000/restart/5000/restart/5000 | Out-Null
sc.exe failureflag $serviceName 1 | Out-Null

Restart-Service -Name $serviceName -Force
Write-Host "Altimit site service configured and restarted."
