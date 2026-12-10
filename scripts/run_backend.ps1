# Starts the API on http://127.0.0.1:8000 (platform, strategy and optimization routes).
# DATABASE_URL always comes from .env (or the local SQLite default), never from a machine-level variable.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$values = @{}
if (Test-Path '.env') {
    foreach ($line in Get-Content '.env') {
        if ($line -match '^\s*([A-Z_]+)\s*=\s*(.*)$') { $values[$matches[1]] = $matches[2].Trim() }
    }
}
foreach ($key in $values.Keys) { [Environment]::SetEnvironmentVariable($key, $values[$key], 'Process') }
$dbUrl = if ($values.ContainsKey('DATABASE_URL') -and $values['DATABASE_URL']) { $values['DATABASE_URL'] } else { 'sqlite:///localOnly/control.db' }
[Environment]::SetEnvironmentVariable('DATABASE_URL', $dbUrl, 'Process')
$env:PYTHONPATH = 'platform_svc\src;strategy_svc\src;optimization_svc\src'

.\.venv\Scripts\python.exe -m uvicorn platform_svc.main:app --host 127.0.0.1 --port 8000
