# Stops the full stack (AthenaPractice Portal and Docker Compose containers)
$ErrorActionPreference = "Continue"
$projectRoot = Split-Path -Parent $PSScriptRoot

Write-Host "==========================================================" -ForegroundColor Yellow
Write-Host "    🛑 Stopping Clinical Interface Bridge Stack           " -ForegroundColor Yellow
Write-Host "==========================================================" -ForegroundColor Yellow

# 1. Stop AthenaPractice Portal
$stopPortalScript = Join-Path $PSScriptRoot "stop_portal.ps1"
& powershell -ExecutionPolicy Bypass -File "$stopPortalScript"

# 2. Stop Docker Compose containers
Push-Location $projectRoot
try {
    $null = docker info 2>&1
    if ($LASTEXITCODE -eq 0) {
        Write-Host "Stopping Docker containers..." -ForegroundColor Cyan
        docker compose down
        Write-Host "Containers stopped." -ForegroundColor Green
    } else {
        Write-Host "Docker daemon not running; containers already down." -ForegroundColor Gray
    }
} catch {
    Write-Host "Docker containers not active." -ForegroundColor Gray
} finally {
    Pop-Location
}

Write-Host "Clinical Interface Bridge stack stopped." -ForegroundColor Green
