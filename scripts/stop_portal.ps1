# Stops any running AthenaPractice Clinical Portal process on port 8086
$existing = Get-NetTCPConnection -LocalPort 8086 -ErrorAction SilentlyContinue
if ($existing) {
    $pidToKill = $existing.OwningProcess
    Write-Host "Stopping AthenaPractice Portal process (PID: $pidToKill)..."
    Stop-Process -Id $pidToKill -Force -ErrorAction SilentlyContinue
    Write-Host "Portal stopped cleanly." -ForegroundColor Green
} else {
    Write-Host "No portal process currently running on port 8086." -ForegroundColor Yellow
}
