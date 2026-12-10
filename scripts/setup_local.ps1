# One-time local setup. start.bat calls this when something is missing; it is safe to run again.
# - creates the project virtual environment and installs the Python packages (platform_svc/requirements.txt)
# - installs the front-end packages (frontend_svc)
# - creates each container's .env from its .env.example (LLM keys stay blank until you add them)
# - creates demo sign-in passwords in platform_svc\.env. If an older root .env exists, its passwords are reused,
#   so the existing local database keeps working.
$ErrorActionPreference = 'Continue'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

if (-not (Test-Path '.venv\Scripts\python.exe')) { python -m venv .venv }
.\.venv\Scripts\python.exe -m pip install --quiet -r platform_svc\requirements.txt
if ($LASTEXITCODE -ne 0) { Write-Host 'pip install failed'; exit 1 }

Push-Location frontend_svc
npm install --no-audit --no-fund
$npmExit = $LASTEXITCODE
Pop-Location
if ($npmExit -ne 0) { Write-Host 'npm install failed'; exit 1 }

$chars = (48..57) + (65..90) + (97..122)
$oldSeeds = @{}
if (Test-Path '.env') {
    foreach ($line in Get-Content '.env') {
        if ($line -match '^(SEED_PASSWORD_[A-Z_]+)=(.+)$') { $oldSeeds[$matches[1]] = $matches[2] }
    }
}

foreach ($svc in @('platform_svc', 'strategy_svc', 'optimization_svc', 'frontend_svc')) {
    $target = Join-Path $svc '.env'
    if (Test-Path $target) { Write-Host "kept $target"; continue }
    $text = Get-Content (Join-Path $svc '.env.example') -Raw
    if ($svc -eq 'platform_svc') {
        foreach ($name in @('SEED_PASSWORD_ADMIN', 'SEED_PASSWORD_NIKE_ADMIN', 'SEED_PASSWORD_NIKE_PLANNER',
                            'SEED_PASSWORD_TARGET_ADMIN', 'SEED_PASSWORD_TARGET_PLANNER')) {
            if ($oldSeeds.ContainsKey($name)) { $secret = $oldSeeds[$name] }
            else { $secret = -join ($chars | Get-Random -Count 20 | ForEach-Object { [char]$_ }) }
            $text = $text -replace "(?m)^$name=.*$", "$name=$secret"
        }
    }
    Set-Content -Path $target -Value $text -Encoding utf8
    Write-Host "created $target"
}
Write-Host 'Local setup complete. Demo sign-in passwords are in platform_svc\.env.'
