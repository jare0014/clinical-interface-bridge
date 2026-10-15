# Starts the AthenaPractice Clinical Portal as a detached, silent background process (zero UI/console handles)
$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot

$logDir = Join-Path $projectRoot "logs"
if (-not (Test-Path $logDir)) {
    New-Item -ItemType Directory -Path $logDir | Out-Null
}
$logFile = Join-Path $logDir "portal.log"

# Stop existing process on port 8086 if running
$existing = Get-NetTCPConnection -LocalPort 8086 -ErrorAction SilentlyContinue
if ($existing) {
    Write-Host "Stopping previous portal process on port 8086 (PID: $($existing.OwningProcess))..."
    Stop-Process -Id $existing.OwningProcess -Force -ErrorAction SilentlyContinue
    Start-Sleep -Milliseconds 800
}

Write-Host "Starting AthenaPractice Clinical Portal silently via detached WMI process..."
$cmd = "cmd.exe /c `"C:\Python314\python.exe -m uvicorn app.portal:app --host 0.0.0.0 --port 8086 > `"$logFile`" 2>&1`""
$res = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{
    CommandLine = $cmd
    CurrentDirectory = $projectRoot
}
$procId = $res.ProcessId

# Verify service startup
$started = $false
for ($i = 0; $i -lt 10; $i++) {
    Start-Sleep -Milliseconds 500
    try {
        $res = Invoke-RestMethod -Uri "http://localhost:8086/api/health" -TimeoutSec 2 -ErrorAction Stop
        if ($res.status -eq "healthy") {
            $started = $true
            break
        }
    } catch {}
}

if ($started) {
    Write-Host "AthenaPractice Clinical Portal is running silently in background!" -ForegroundColor Green
    Write-Host "  -> URL: http://localhost:8086"
    Write-Host "  -> PID: $procId"
    Write-Host "  -> Log: $logFile"
} else {
    Write-Host "Warning: Service started with PID $procId, but healthcheck did not respond within 5s." -ForegroundColor Yellow
    Write-Host "Check log file: $logFile"
}
