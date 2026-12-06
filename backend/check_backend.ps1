$ErrorActionPreference = "SilentlyContinue"
$pids = Get-Content backend/backend.pid -ErrorAction SilentlyContinue
if (-not $pids) {
  Write-Host "NO_BACKEND_PID_FILE"
  exit
}
Get-Process -Id $pids -ErrorAction SilentlyContinue |
  Select-Object Id, Name, StartTime |
  Format-Table -AutoSize
