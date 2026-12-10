# Stops whatever listens on the four container ports (read from each container's .env, else the defaults).
$ErrorActionPreference = 'Continue'
$root = Split-Path -Parent $PSScriptRoot
$ports = @{ 'platform_svc' = 8100; 'strategy_svc' = 8101; 'optimization_svc' = 8102; 'frontend_svc' = 5190 }
$keys = @{ 'platform_svc' = 'PLATFORM_PORT'; 'strategy_svc' = 'STRATEGY_PORT'; 'optimization_svc' = 'OPTIMIZATION_PORT'; 'frontend_svc' = 'FRONTEND_PORT' }
foreach ($svc in @($ports.Keys)) {
    $file = Join-Path $root "$svc\.env"
    if (Test-Path $file) {
        $line = Get-Content $file | Where-Object { $_ -match "^$($keys[$svc])=(\d+)" } | Select-Object -First 1
        if ($line) { $ports[$svc] = [int]($line -replace "^$($keys[$svc])=", '') }
    }
    $listeners = Get-NetTCPConnection -LocalPort $ports[$svc] -State Listen -ErrorAction SilentlyContinue
    foreach ($listener in $listeners) {
        Stop-Process -Id $listener.OwningProcess -Force -ErrorAction SilentlyContinue
        Write-Host "stopped $svc on port $($ports[$svc]) (pid $($listener.OwningProcess))"
    }
    if (-not $listeners) { Write-Host "$svc was not running on port $($ports[$svc])" }
}
