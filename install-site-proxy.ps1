$ErrorActionPreference = "Stop"

$serviceName = "AltimitSiteProxy"
$displayName = "Altimit Site Proxy"
$nssm = "C:\nssm\win64\nssm.exe"
$workingDir = "C:\Control Bot"
$runtimeDir = "C:\Control Bot\runtime"
$caddyConfig = "C:\Control Bot\Caddyfile"
$firewallRuleHttp = "Altimit Site Proxy HTTP"
$firewallRuleHttps = "Altimit Site Proxy HTTPS"

if (-not ([Security.Principal.WindowsPrincipal] [Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
    [Security.Principal.WindowsBuiltInRole]::Administrator
)) {
    throw "Run this script as Administrator."
}

if (-not (Test-Path $nssm)) {
    throw "NSSM not found at $nssm"
}

if (-not (Test-Path $caddyConfig)) {
    throw "Caddyfile not found at $caddyConfig"
}

$caddyExe = $null
$caddyCommand = Get-Command caddy.exe -ErrorAction SilentlyContinue
if ($caddyCommand -and $caddyCommand.Source) {
    $caddyExe = $caddyCommand.Source
}

if (-not $caddyExe) {
    $candidate = Get-ChildItem "C:\Users\Ethan Mark\AppData\Local\Microsoft\WinGet\Packages" -Recurse -Filter caddy.exe -ErrorAction SilentlyContinue |
        Sort-Object LastWriteTime -Descending |
        Select-Object -First 1
    if ($candidate) {
        $caddyExe = $candidate.FullName
    }
}

if (-not $caddyExe -or -not (Test-Path $caddyExe)) {
    throw "Unable to locate caddy.exe"
}

New-Item -ItemType Directory -Force -Path $runtimeDir | Out-Null

$serviceExists = Get-Service -Name $serviceName -ErrorAction SilentlyContinue
if (-not $serviceExists) {
    & $nssm install $serviceName $caddyExe run --config $caddyConfig --adapter caddyfile
}

& $nssm set $serviceName Application $caddyExe
& $nssm set $serviceName AppParameters "run --config `"$caddyConfig`" --adapter caddyfile"
& $nssm set $serviceName AppDirectory $workingDir
& $nssm set $serviceName DisplayName $displayName
& $nssm set $serviceName Description "Reverse proxy for dawn.blurple-waffle.space to the internal Altimit site on port 8788"
& $nssm set $serviceName Start SERVICE_AUTO_START
& $nssm set $serviceName AppStdout "$runtimeDir\site-proxy-stdout.log"
& $nssm set $serviceName AppStderr "$runtimeDir\site-proxy-stderr.log"
& $nssm set $serviceName AppRotateFiles 1
& $nssm set $serviceName AppRotateOnline 1
& $nssm set $serviceName AppRotateBytes 1048576

sc.exe failure $serviceName reset= 86400 actions= restart/5000/restart/5000/restart/5000 | Out-Null
sc.exe failureflag $serviceName 1 | Out-Null

if (-not (Get-NetFirewallRule -DisplayName $firewallRuleHttp -ErrorAction SilentlyContinue)) {
    New-NetFirewallRule -DisplayName $firewallRuleHttp -Direction Inbound -Action Allow -Protocol TCP -LocalPort 80 | Out-Null
}

if (-not (Get-NetFirewallRule -DisplayName $firewallRuleHttps -ErrorAction SilentlyContinue)) {
    New-NetFirewallRule -DisplayName $firewallRuleHttps -Direction Inbound -Action Allow -Protocol TCP -LocalPort 443 | Out-Null
}

Restart-Service -Name $serviceName -Force
Write-Host "Site proxy service configured and restarted."
Write-Host "Make sure your router forwards TCP 80 and 443 to this machine."
