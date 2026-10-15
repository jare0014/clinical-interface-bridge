# Full stack launcher for Clinical Interface Bridge (Docker Compose + AthenaPractice Portal)
$ErrorActionPreference = "Continue"
$projectRoot = Split-Path -Parent $PSScriptRoot

Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "    🏥 Starting Clinical Interface Bridge Stack           " -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan

# 1. Verify / Launch Docker Desktop
$dockerReady = $false
try {
    $info = docker info 2>&1
    if ($LASTEXITCODE -eq 0) {
        $dockerReady = $true
    }
} catch {}

if (-not $dockerReady) {
    Write-Host "[1/3] Docker Desktop daemon not yet responsive." -ForegroundColor Yellow
    $dockerExe = "C:\Program Files\Docker\Docker\Docker Desktop.exe"
    if (Test-Path $dockerExe) {
        Write-Host "      Launching Docker Desktop..." -ForegroundColor Cyan
        Start-Process $dockerExe
        Write-Host "      Waiting for Docker engine to initialize (up to 60s)..."
        $elapsed = 0
        while (-not $dockerReady -and $elapsed -lt 60) {
            Start-Sleep -Seconds 3
            $elapsed += 3
            try {
                $check = docker info 2>&1
                if ($LASTEXITCODE -eq 0) {
                    $dockerReady = $true
                    break
                }
            } catch {}
            Write-Host "      Still waiting ($elapsed s)..."
        }
    } else {
        Write-Host "      Docker Desktop executable not found at $dockerExe" -ForegroundColor Red
    }
}

if ($dockerReady) {
    Write-Host "[1/3] Docker Desktop engine is ready!" -ForegroundColor Green
    Write-Host "[2/3] Launching Docker Compose containers (HAPI FHIR + Mirth Connect)..." -ForegroundColor Cyan
    Push-Location $projectRoot
    try {
        docker compose up -d
        Write-Host "      Containers started in background." -ForegroundColor Green
    } catch {
        Write-Host "      Error starting containers: $_" -ForegroundColor Red
    } finally {
        Pop-Location
    }
} else {
    Write-Host "[2/3] Skipping Docker containers (Docker Desktop did not start in time)." -ForegroundColor Yellow
    Write-Host "      Note: Once Docker Desktop icon appears in system tray, re-run this script." -ForegroundColor Yellow
}

# 3. Launch AthenaPractice Portal UI
Write-Host "[3/3] Ensuring AthenaPractice Clinical Portal is running..." -ForegroundColor Cyan
$startPortalScript = Join-Path $PSScriptRoot "start_portal.ps1"
& powershell -ExecutionPolicy Bypass -File "$startPortalScript"

Write-Host ""
Write-Host "==========================================================" -ForegroundColor Green
Write-Host "    🏥 Clinical Interface Bridge is Ready!                " -ForegroundColor Green
Write-Host "==========================================================" -ForegroundColor Green
Write-Host "  -> Clinical Chart UI:   http://localhost:8086/chart" -ForegroundColor White
Write-Host "  -> Portal Home:         http://localhost:8086" -ForegroundColor White
Write-Host "  -> HAPI FHIR JPA:       http://localhost:8082" -ForegroundColor White
Write-Host "  -> Mirth Admin:         https://localhost:8443" -ForegroundColor White
Write-Host "  -> Inbound MLLP ADT:    Port 6661" -ForegroundColor White
Write-Host "  -> Inbound MLLP Lab:    Port 6662" -ForegroundColor White
Write-Host "==========================================================" -ForegroundColor Green

# 4. Open Browser to the Clinical Chart
Start-Process "http://localhost:8086/chart"
