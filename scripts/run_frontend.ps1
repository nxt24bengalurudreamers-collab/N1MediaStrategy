# Starts the front end on http://127.0.0.1:5190 with /api proxied to the backend on port 8000.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location (Join-Path $root 'frontend_svc')
npm run dev
