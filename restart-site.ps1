$ErrorActionPreference = "Stop"

$serviceName = "AltimitSite"
$siteUrl = "http://127.0.0.1:8788/healthz"

function Wait-ForProductionSite {
    param(
        [int]$TimeoutSeconds = 25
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

$service = Get-Service -Name $serviceName -ErrorAction SilentlyContinue
if (-not $service) {
    throw "Production site service '$serviceName' is not installed."
}

if ($service.Status -eq "Running") {
    Restart-Service -Name $serviceName -Force
} else {
    Start-Service -Name $serviceName
}

if (-not (Wait-ForProductionSite -TimeoutSeconds 25)) {
    throw "Production site did not respond at $siteUrl after restarting service '$serviceName'."
}

$final = Get-Service -Name $serviceName
Write-Host "Altimit production site restarted successfully. Service: $($final.Name) // Status: $($final.Status)"
