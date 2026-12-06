$ErrorActionPreference = "SilentlyContinue"
$procs = Get-CimInstance Win32_Process -Filter "name like '%%python%%'"
if (-not $procs) {
  Write-Host "NO_PYTHON_PROCESSES"
  exit
}
$procs |
  Select-Object ProcessId,
    @{n="Name";e={$_.Name}},
    @{n="CommandLine";e={$_.CommandLine}},
    @{n="StartTime";e={[System.Management.ManagementDateTimeConverter]::ToDateTime($_.CreationDate)}} |
  Sort-Object StartTime -Descending |
  Format-Table -AutoSize
