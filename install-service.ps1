$ErrorActionPreference = "Stop"

$serviceName = "NarutoBot"
$displayName = "ControlBot"
$nssm = "C:\nssm\win64\nssm.exe"
$pythonExe = "C:\Python\python.exe"
$workingDir = "C:\Control Bot"
$runtimeDir = "C:\Control Bot\runtime"
$scriptName = "control-bot.py"

if (-not ([Security.Principal.WindowsPrincipal] [Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
    [Security.Principal.WindowsBuiltInRole]::Administrator
)) {
    throw "Run this script as Administrator."
}

if (-not (Test-Path $nssm)) {
    throw "NSSM not found at $nssm"
}

New-Item -ItemType Directory -Force -Path $runtimeDir | Out-Null

$serviceExists = Get-Service -Name $serviceName -ErrorAction SilentlyContinue
if (-not $serviceExists) {
    & $nssm install $serviceName $pythonExe $scriptName
}

& $nssm set $serviceName Application $pythonExe
& $nssm set $serviceName AppParameters $scriptName
& $nssm set $serviceName AppDirectory $workingDir
& $nssm set $serviceName DisplayName $displayName
& $nssm set $serviceName Description "Discord Control Bot service"
& $nssm set $serviceName Start SERVICE_AUTO_START
& $nssm set $serviceName AppStdout "$runtimeDir\service-stdout.log"
& $nssm set $serviceName AppStderr "$runtimeDir\service-stderr.log"
& $nssm set $serviceName AppRotateFiles 1
& $nssm set $serviceName AppRotateOnline 1
& $nssm set $serviceName AppRotateBytes 1048576

sc.exe failure $serviceName reset= 86400 actions= restart/5000/restart/5000/restart/5000 | Out-Null
sc.exe failureflag $serviceName 1 | Out-Null

Restart-Service -Name $serviceName -Force
Write-Host "Service configured and restarted."
