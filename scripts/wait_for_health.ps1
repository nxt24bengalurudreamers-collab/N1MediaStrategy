# Waits until a container answers on 127.0.0.1:<Port><Path> with HTTP 200. Exit 0 when up, 1 on timeout.
param([Parameter(Mandatory = $true)][int]$Port, [string]$Path = '/health', [int]$TimeoutSeconds = 120)
$url = "http://127.0.0.1:$Port$Path"
$deadline = (Get-Date).AddSeconds($TimeoutSeconds)
while ((Get-Date) -lt $deadline) {
    try {
        $response = Invoke-WebRequest -UseBasicParsing -Uri $url -TimeoutSec 3
        if ($response.StatusCode -eq 200) { Write-Host "up: $url"; exit 0 }
    } catch { }
    Start-Sleep -Seconds 1
}
Write-Host "not up after $TimeoutSeconds seconds: $url"
exit 1
