# One-time local setup for the V1 demo.
# Creates the project venv, installs backend and front-end packages, and creates .env with generated demo passwords.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

if (-not (Test-Path '.venv')) { python -m venv .venv }
.\.venv\Scripts\python.exe -m pip install --quiet -r platform_svc\requirements.txt
Push-Location frontend_svc
npm install --no-audit --no-fund
Pop-Location

if (-not (Test-Path '.env')) {
    $text = Get-Content '.env.example' -Raw
    $chars = (48..57) + (65..90) + (97..122)
    foreach ($name in @('SEED_PASSWORD_ADMIN', 'SEED_PASSWORD_NIKE_ADMIN', 'SEED_PASSWORD_NIKE_PLANNER',
                        'SEED_PASSWORD_TARGET_ADMIN', 'SEED_PASSWORD_TARGET_PLANNER')) {
        $secret = -join ($chars | Get-Random -Count 20 | ForEach-Object { [char]$_ })
        $text = $text -replace "(?m)^$name=.*$", "$name=$secret"
    }
    Set-Content -Path '.env' -Value $text -Encoding utf8
    Write-Host 'Created .env with generated demo passwords. Open .env to read them. The file is git-ignored.'
} else {
    Write-Host '.env already exists; left unchanged.'
}
