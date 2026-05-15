$ErrorActionPreference = "Stop"

$canonicalRoot = "C:\ControlBot"
$repoRoot = if (Test-Path $canonicalRoot) { $canonicalRoot } elseif ($PSScriptRoot) { $PSScriptRoot } else { "C:\Control Bot" }
$pythonExe = "C:\Python\python.exe"
$scriptPath = Join-Path $repoRoot "altimit_preview_server.py"

if (-not (Test-Path $pythonExe)) {
    throw "Python not found at $pythonExe"
}

if (-not (Test-Path $scriptPath)) {
    throw "Site entrypoint not found at $scriptPath"
}

$env:ALTIMIT_SITE_PORT = "8788"
Set-Location $repoRoot

& $pythonExe $scriptPath
