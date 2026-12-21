# One self-contained browser run. Each invocation owns a new database, media
# folder, random temporary password and port; no secret is written to stdout.
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path "$PSScriptRoot\..").Path
$runId = [guid]::NewGuid().ToString('N')
$port = Get-Random -Minimum 18000 -Maximum 18999
$env:AVG_DB_PATH = "$root\artifacts\browser-runs\$runId\sandbox.sqlite3"
$env:AVG_MEDIA_ROOT = "$root\artifacts\browser-runs\$runId\media"
$env:AVG_BROWSER_PASSWORD = [guid]::NewGuid().ToString('N')
$env:AVG_BROWSER_BASE = "http://public.localhost:$port"
$python = "$root\.venv\Scripts\python.exe"
New-Item -ItemType Directory -Force -Path (Split-Path $env:AVG_DB_PATH) | Out-Null
& $python "$root\manage.py" migrate --noinput | Out-Null
if ($LASTEXITCODE -ne 0) { throw "browser sandbox migration failed (exit code $LASTEXITCODE)." }
& $python "$root\manage.py" prepare_browser_sandbox | Out-Null
if ($LASTEXITCODE -ne 0) { throw "browser sandbox fixture failed (exit code $LASTEXITCODE)." }
$server = Start-Process -PassThru -WindowStyle Hidden -FilePath $python -ArgumentList 'manage.py','runserver',"$port",'--noreload' -WorkingDirectory $root
try {
  Start-Sleep -Seconds 2
  & $python "$root\e2e\verify_security_sandbox.py"
  if ($LASTEXITCODE -ne 0) { throw "browser sandbox verification failed (exit code $LASTEXITCODE)." }
  & $python "$root\e2e\verify_branding_ui.py"
  if ($LASTEXITCODE -ne 0) { throw "branding browser verification failed (exit code $LASTEXITCODE)." }
} finally {
  if (!$server.HasExited) { Stop-Process -Id $server.Id }
}
