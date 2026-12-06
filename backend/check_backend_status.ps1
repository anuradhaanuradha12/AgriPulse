$ErrorActionPreference = "SilentlyContinue"
$backendDir = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host "BACKEND_DIR=$backendDir"

$pid = Get-Content -Path (Join-Path $backendDir "backend.pid") -ErrorAction SilentlyContinue
if (-not $pid -or $pid.Trim() -eq "") {
  Write-Host "BACKEND_STATUS=not_started"
  exit
}

Write-Host "BACKEND_PID=$pid"

try {
  $proc = Get-Process -Id ([int]$pid.Trim()) -ErrorAction Stop
  $name = $proc.ProcessName
  $start = [System.Management.ManagementDateTimeConverter]::ToDateTime($proc.StartTime)
  $since = (New-TimeSpan -Start $start -End (Get-Date)).ToString("dd\.hh\:mm\:ss")
  Write-Host "BACKEND_NAME=$name"
  Write-Host "BACKEND_START_TIME=$start"
  Write-Host "BACKEND_UPTIME=$since"
  Write-Host "BACKEND_STATUS=running"
} catch {
  Write-Host "BACKEND_STATUS=stopped_or_dead"
}

$stdoutPath = Get-Content -Path (Join-Path $backendDir "backend_stdout.log") -ErrorAction SilentlyContinue
$stderrPath = Get-Content -Path (Join-Path $backendDir "backend_stderr.log") -ErrorAction SilentlyContinue

function EmitTail($path, $label) {
  if (-not $path) { return }
  $lines = Get-Content -Path $path -Tail 20 -ErrorAction SilentlyContinue
  if ($lines) {
    Write-Host "$label=$([string]::Join("`n", $lines))"
  }
}

EmitTail $stdoutPath "BACKEND_LAST_STDOUT_LINES"
EmitTail $stderrPath "BACKEND_LAST_STDERR_LINES"
