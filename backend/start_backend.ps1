$ErrorActionPreference = "Stop"
$backendDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$pythonExe = Join-Path $backendDir "venv\Scripts\python.exe"
$appPy = Join-Path $backendDir "app.py"
$stdoutPath = Join-Path $backendDir ([System.IO.Path]::GetRandomFileName())
$stderrPath = Join-Path $backendDir ([System.IO.Path]::GetRandomFileName())
$pidPath = Join-Path $backendDir "backend.pid"

if (-not (Test-Path $pythonExe)) { throw "python.exe not found at $pythonExe" }

$proc = Start-Process -FilePath $pythonExe `
  -ArgumentList """$appPy""" `
  -NoNewWindow `
  -RedirectStandardOutput $stdoutPath `
  -RedirectStandardError $stderrPath `
  -WorkingDirectory $backendDir `
  -PassThru

$startedAt = Get-Date
$ready = $false

while (-not $proc.HasExited -and ((Get-Date) - $startedAt).TotalSeconds -lt 20) {
  if ($proc.HasExited) { break }
  if ((Get-Content -Path $stderrPath -Raw -ErrorAction SilentlyContinue) -match "API server on") {
    $ready = $true
    break
  }
  Start-Sleep -Milliseconds 250
}

if ($proc.HasExited) {
  throw ("Backend process exited immediately. PID={0}. STDOUT={1}\nSTDERR={2}" -f $proc.Id, (Get-Content -Path $stdoutPath -Raw -ErrorAction SilentlyContinue), (Get-Content -Path $stderrPath -Raw -ErrorAction SilentlyContinue))
}

if (-not $ready) {
  # leave the process running and surface a warning, but do not treat it as immediate failure yet
  Write-Warning "Backend process started but startup message not detected within 20s. PID=$($proc.Id)"
}

$proc.Id | Set-Content -Path $pidPath -Force
[System.IO.File]::WriteAllText((Join-Path $backendDir "backend_stdout.log"), $stdoutPath)
[System.IO.File]::WriteAllText((Join-Path $backendDir "backend_stderr.log"), $stderrPath)

Write-Host "BACKEND_PID=$($proc.Id)"
