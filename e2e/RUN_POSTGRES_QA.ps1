# Local PostgreSQL QA only. No password is written to disk, history or output.
param(
  [string]$UserName = 'avg_local_qa',
  [string]$VerifyExistingRunId = ''
)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path "$PSScriptRoot\..").Path
$pgbin = 'C:\Program Files\PostgreSQL\19\bin'
$runId = if ($VerifyExistingRunId) { $VerifyExistingRunId } else { [guid]::NewGuid().ToString('N').Substring(0, 12) }
$runDb = "avg_qa_$runId"
$restoreDb = "avg_restore_$runId"
$artifact = Join-Path $root "artifacts\postgres-qa\$runId"
$python = Join-Path $root '.venv\Scripts\python.exe'

function Invoke-CheckedExternal([string]$Stage, [scriptblock]$Command) {
  & $Command
  if ($LASTEXITCODE -ne 0) { throw "$Stage failed (exit code $LASTEXITCODE)." }
}

New-Item -ItemType Directory -Force -Path $artifact | Out-Null
$secure = Read-Host -Prompt 'PostgreSQL QA password' -AsSecureString
$bstr = [IntPtr]::Zero
try {
  $bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
  $plain = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr)
  # Both psql/pg_* and psycopg inherit this only for this PowerShell process.
  $env:PGPASSWORD = $plain
  Invoke-CheckedExternal 'pg_isready' { & "$pgbin\pg_isready.exe" -h localhost -p 5432 }
  $identity = & "$pgbin\psql.exe" -h localhost -p 5432 -U $UserName -d postgres -w -v ON_ERROR_STOP=1 -Atqc "SELECT current_user || '|createdb=' || rolcreatedb FROM pg_roles WHERE rolname=current_user;"
  if ($LASTEXITCODE -ne 0) { throw "verify QA role and CREATEDB failed (exit code $LASTEXITCODE)." }
  if ($identity -notmatch "^$([regex]::Escape($UserName))\|createdb=true$") {
    throw "verify QA role and CREATEDB failed: the connected role is not the requested CREATEDB role."
  }
  Write-Output $identity
  if ($VerifyExistingRunId) {
    $flowEvidence = Join-Path $artifact 'flow.json'
    $sourceMedia = Join-Path $artifact 'media-source'
    $restoreMedia = Join-Path $artifact 'media-restored'
    if (-not (Test-Path -LiteralPath $flowEvidence)) { throw "verify existing restore failed: missing flow.json for $runId." }
    if (-not (Test-Path -LiteralPath $sourceMedia)) { throw "verify existing restore failed: missing source media for $runId." }
    if (-not (Test-Path -LiteralPath $restoreMedia)) { throw "verify existing restore failed: missing restored media for $runId." }
    # This mode is intentionally read-only: it creates no database, migration or fixture.
    $env:AVG_DATABASE_URL = "postgresql://$UserName@localhost:5432/$restoreDb"
    $env:AVG_MEDIA_ROOT = $restoreMedia
    Invoke-CheckedExternal 'restored database and media verification' {
      $restored = & $python "$root\manage.py" verify_postgres_flow --verify-evidence $flowEvidence --source-media-root $sourceMedia
      if ($LASTEXITCODE -ne 0) { throw "restored database and media verification failed (exit code $LASTEXITCODE)." }
      $restored | Set-Content -Encoding utf8 (Join-Path $artifact 'restore-verification.json')
    }
    Write-Output "PostgreSQL restore verification PASS. Evidence: $artifact"
    return
  }
  Invoke-CheckedExternal 'create isolated QA database' {
    & "$pgbin\psql.exe" -h localhost -p 5432 -U $UserName -d postgres -w -v ON_ERROR_STOP=1 -c "CREATE DATABASE $runDb"
  }
  # Deliberately no password in the Django URL: psycopg reads PGPASSWORD.
  $env:AVG_DATABASE_URL = "postgresql://$UserName@localhost:5432/$runDb"
  $env:AVG_MEDIA_ROOT = Join-Path $artifact 'media-source'
  Invoke-CheckedExternal 'Django PostgreSQL identity check' {
    & $python "$root\manage.py" shell -c "from django.db import connection; c=connection.cursor(); c.execute('select current_database(), current_user'); print(connection.vendor + '|' + '|'.join(c.fetchone()))"
  }
  Invoke-CheckedExternal 'migrate' { & $python "$root\manage.py" migrate --noinput }
  Invoke-CheckedExternal 'Django check' { & $python "$root\manage.py" check }
  Invoke-CheckedExternal 'Django test suite' { & $python "$root\manage.py" test -v 1 }
  $flow = & $python "$root\manage.py" verify_postgres_flow
  if ($LASTEXITCODE -ne 0) { throw "concurrent revision verification failed (exit code $LASTEXITCODE)." }
  $flow | Set-Content -Encoding utf8 (Join-Path $artifact 'flow.json')
  Invoke-CheckedExternal 'pg_dump' { & "$pgbin\pg_dump.exe" -h localhost -p 5432 -U $UserName -d $runDb -w -Fc -f (Join-Path $artifact 'database.dump') }
  Compress-Archive -Path (Join-Path $env:AVG_MEDIA_ROOT '*') -DestinationPath (Join-Path $artifact 'media.zip') -Force
  Invoke-CheckedExternal 'create restore database' {
    & "$pgbin\psql.exe" -h localhost -p 5432 -U $UserName -d postgres -w -v ON_ERROR_STOP=1 -c "CREATE DATABASE $restoreDb"
  }
  Invoke-CheckedExternal 'pg_restore' { & "$pgbin\pg_restore.exe" -h localhost -p 5432 -U $UserName -d $restoreDb -w --no-owner (Join-Path $artifact 'database.dump') }
  $restoreMedia = Join-Path $artifact 'media-restored'
  Expand-Archive -Path (Join-Path $artifact 'media.zip') -DestinationPath $restoreMedia -Force
  $env:AVG_DATABASE_URL = "postgresql://$UserName@localhost:5432/$restoreDb"
  $env:AVG_MEDIA_ROOT = $restoreMedia
  Invoke-CheckedExternal 'restored database and media verification' {
    $restored = & $python "$root\manage.py" verify_postgres_flow --verify-evidence (Join-Path $artifact 'flow.json') --source-media-root (Join-Path $artifact 'media-source')
    if ($LASTEXITCODE -ne 0) { throw "restored database and media verification failed (exit code $LASTEXITCODE)." }
    $restored | Set-Content -Encoding utf8 (Join-Path $artifact 'restore-verification.json')
  }
  Write-Output "PostgreSQL QA PASS. Evidence: $artifact"
} finally {
  if ($bstr -ne [IntPtr]::Zero) { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr) }
  Remove-Item Env:PGPASSWORD -ErrorAction SilentlyContinue
  Remove-Item Env:AVG_DATABASE_URL -ErrorAction SilentlyContinue
  Remove-Item Env:AVG_MEDIA_ROOT -ErrorAction SilentlyContinue
}
