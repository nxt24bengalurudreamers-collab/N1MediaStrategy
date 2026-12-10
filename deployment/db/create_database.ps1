<#
.SYNOPSIS
    Creates the versioned PostgreSQL database (<BaseName>_<Version>, for example media_engine_v1)
    and applies every pending migration that belongs to that version.

.DESCRIPTION
    Re-runnable. The database is created only when it is missing.

    Migration files are named by the version they belong to (0001_v1.sql, strategy_svc/0001_strategy_v1.sql).
    The script applies every file whose version is less than or equal to -Version, in the order the application
    uses (platform_svc, strategy_svc, optimization_svc). Each file runs in one transaction. Each run is recorded in
    schema_migrations under the same version names that platform_svc/src/platform_svc/common/db.py uses, so the
    application's own migrate step later finds nothing to do.

    The password is never passed on the command line and never printed. Set PGPASSWORD in the session,
    or psql prompts for it. Needs the psql client and a role with CREATEDB.

.PARAMETER Plan
    Print the database name and the migrations that would run. Changes nothing.

.EXAMPLE
    .\deployment\db\create_database.ps1 -PgHost localhost -AdminUser postgres -Plan

.EXAMPLE
    .\deployment\db\create_database.ps1 -PgHost localhost -AdminUser postgres

.EXAMPLE
    .\deployment\db\create_database.ps1 -PgHost db.example.internal -AdminUser dbadmin -Version v2 -OwnerRole media_app
#>
[CmdletBinding()]
param(
    [string]$PgHost = 'localhost',
    [ValidateRange(1, 65535)] [int]$PgPort = 5432,
    [string]$AdminUser = 'postgres',
    [ValidatePattern('^[a-z][a-z0-9_]*$')] [string]$BaseName = 'media_engine',
    [ValidatePattern('^v[0-9]+$')] [string]$Version = 'v1',
    [ValidatePattern('^[a-z][a-z0-9_]*$')] [string]$OwnerRole,
    [string]$PsqlPath,
    [switch]$Plan
)

$ErrorActionPreference = 'Stop'
$DatabaseName = "${BaseName}_${Version}"
$TargetNumber = [int]$Version.Substring(1)
$RepoRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$MigrationFolders = @('platform_svc', 'strategy_svc', 'optimization_svc')

function Write-Step {
    param([string]$Text)
    Write-Host ("[{0}] {1}" -f (Get-Date -Format 'HH:mm:ss'), $Text)
}

function Resolve-Psql {
    if ($PsqlPath) {
        if (Test-Path $PsqlPath) { return (Resolve-Path $PsqlPath).Path }
        throw "psql not found at $PsqlPath"
    }
    $cmd = Get-Command psql -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    $found = Get-ChildItem 'C:\Program Files\PostgreSQL\*\bin\psql.exe' -ErrorAction SilentlyContinue |
        Sort-Object FullName -Descending | Select-Object -First 1
    if ($found) { return $found.FullName }
    throw 'psql was not found. Install the PostgreSQL client tools or pass -PsqlPath.'
}

function Get-PsqlBaseArgs {
    param([string]$Database)
    return @('-h', $PgHost, '-p', "$PgPort", '-U', $AdminUser, '-d', $Database, '-X', '-q', '-v', 'ON_ERROR_STOP=1')
}

function Invoke-Psql {
    param([string]$Database, [string[]]$Arguments)
    $base = Get-PsqlBaseArgs -Database $Database
    & $script:PsqlExe @base @Arguments
    if ($LASTEXITCODE -ne 0) { throw "psql failed (exit $LASTEXITCODE) on database '$Database'" }
}

function Get-PgScalar {
    param([string]$Database, [string]$Sql)
    $base = Get-PsqlBaseArgs -Database $Database
    $result = & $script:PsqlExe @base -tA -c $Sql
    if ($LASTEXITCODE -ne 0) { throw "query failed on database '$Database'" }
    return ($result | Out-String).Trim()
}

# ---------- collect the migrations for this version ----------

$migrations = @()
foreach ($folder in $MigrationFolders) {
    $dir = Join-Path $RepoRoot (Join-Path $folder 'migrations')
    foreach ($file in (Get-ChildItem -Path $dir -Filter '*.sql' | Sort-Object Name)) {
        if ($file.BaseName -notmatch '_v(\d+)$') {
            throw "$($file.Name) has no _vN suffix. Name migrations by the version they belong to."
        }
        $fileNumber = [int]$Matches[1]
        if ($fileNumber -gt $TargetNumber) { continue }
        # PowerShell variable names are case-insensitive: do not reuse the name of the -Version parameter here.
        $migrationVersion = if ($folder -eq 'platform_svc') { $file.BaseName } else { "$folder/$($file.BaseName)" }
        $migrations += [pscustomobject]@{ Version = $migrationVersion; File = $file.FullName }
    }
}
if ($migrations.Count -eq 0) { throw "no migrations found for $Version under $RepoRoot" }

Write-Step "target database : $DatabaseName on ${PgHost}:$PgPort as $AdminUser"
Write-Step "migrations for $Version : $($migrations.Count)"
foreach ($m in $migrations) { Write-Host "    $($m.Version)" }

if ($Plan) {
    Write-Step 'plan only. Nothing was changed.'
    return
}

$script:PsqlExe = Resolve-Psql
Write-Step "psql: $script:PsqlExe"

$serverVersion = Get-PgScalar -Database 'postgres' -Sql 'SHOW server_version'
Write-Step "connected. PostgreSQL $serverVersion"

if ($OwnerRole) {
    $roleExists = Get-PgScalar -Database 'postgres' -Sql "SELECT 1 FROM pg_roles WHERE rolname = '$OwnerRole'"
    if ($roleExists -ne '1') { throw "role '$OwnerRole' does not exist. Create it first or leave -OwnerRole out." }
}

# ---------- database ----------

$dbExists = Get-PgScalar -Database 'postgres' -Sql "SELECT 1 FROM pg_database WHERE datname = '$DatabaseName'"
if ($dbExists -eq '1') {
    Write-Step "database $DatabaseName already exists. Keeping it."
}
else {
    $ownerClause = if ($OwnerRole) { " OWNER $OwnerRole" } else { '' }
    Invoke-Psql -Database 'postgres' -Arguments @('-c', "CREATE DATABASE $DatabaseName$ownerClause ENCODING 'UTF8' TEMPLATE template0")
    Write-Step "created database $DatabaseName"
}

if ($OwnerRole) {
    Invoke-Psql -Database $DatabaseName -Arguments @('-c', "GRANT ALL ON SCHEMA public TO $OwnerRole")
}

Invoke-Psql -Database $DatabaseName -Arguments @('-c', 'CREATE TABLE IF NOT EXISTS schema_migrations (version TEXT PRIMARY KEY, applied_at TEXT NOT NULL)')

# ---------- migrations ----------

$utf8NoBom = New-Object System.Text.UTF8Encoding($false)
$appliedNow = @()
$alreadyApplied = @()
foreach ($m in $migrations) {
    $done = Get-PgScalar -Database $DatabaseName -Sql "SELECT version FROM schema_migrations WHERE version = '$($m.Version)'"
    if ($done) {
        $alreadyApplied += $m.Version
        Write-Step "skip $($m.Version) (already applied)"
        continue
    }
    $stamp = (Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ')
    $sqlText = [System.IO.File]::ReadAllText($m.File)
    $record = "INSERT INTO schema_migrations (version, applied_at) VALUES ('$($m.Version)', '$stamp');"
    $tmp = [System.IO.Path]::GetTempFileName()
    try {
        # The migration and its record run in one transaction (psql -1). A failure leaves nothing half applied.
        [System.IO.File]::WriteAllText($tmp, ($sqlText + "`r`n" + $record + "`r`n"), $utf8NoBom)
        Write-Step "apply $($m.Version)"
        Invoke-Psql -Database $DatabaseName -Arguments @('-1', '-f', $tmp)
    }
    finally {
        Remove-Item -Path $tmp -ErrorAction SilentlyContinue
    }
    $appliedNow += $m.Version
}

$tableCount = Get-PgScalar -Database $DatabaseName -Sql "SELECT count(*) FROM information_schema.tables WHERE table_schema = 'public'"
Write-Step "done. applied now: $($appliedNow.Count); already applied: $($alreadyApplied.Count); tables in public: $tableCount"
Write-Host ''
Write-Host 'Application connection string (put the real password in the secret store or a local .env, never in git):'
Write-Host "  postgresql+psycopg://<user>:<password>@${PgHost}:${PgPort}/${DatabaseName}"
