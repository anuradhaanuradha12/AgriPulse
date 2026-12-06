$ErrorActionPreference = "Stop"
$backendDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$logPath = Join-Path $backendDir "test_writers.log"

$sw = [System.IO.StreamWriter]::new($logPath, $false, [System.Text.Encoding]::UTF8)
$sw.WriteLine("WRITER_TEST_LINE_1")
$sw.Flush()
$sw.Close()
$sw.Dispose()

if (Test-Path $logPath) {
  $content = [System.IO.File]::ReadAllText($logPath)
  if ($content -match "WRITER_TEST_LINE_1") {
    Write-Host "STREAMWRITER_TEST=PASSED"
    Write-Host "STREAMWRITER_CONTENT=$content"
    exit
  }
}
Write-Host "STREAMWRITER_TEST=FAILED"
exit 1
