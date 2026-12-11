<#
.SYNOPSIS
    Arranque coordinado 100% local de EcoVision (SortData) en Windows.

.EXAMPLE
    .\scripts\dev\start_local.ps1
    Inicia Backend (webcam real + YOLO CPU/ONNX) y Frontend en modo produccion (next start).

.EXAMPLE
    .\scripts\dev\start_local.ps1 -Mock
    Inicia Backend en VISION_MOCK_MODE=true (sin requerir webcam) y Frontend en produccion.

.EXAMPLE
    .\scripts\dev\start_local.ps1 -Mock -Dev
    Inicia en modo desarrollo (uvicorn --reload + next dev).
#>

param(
    [switch]$Mock,
    [switch]$Dev,
    [int]$BackendPort = 8000,
    [int]$FrontendPort = 3000
)

$ErrorActionPreference = "Stop"

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$BackendDir = Join-Path $RepoRoot "backend"
$FrontendDir = Join-Path $RepoRoot "frontend"
$UvicornExe = Join-Path $BackendDir ".venv\Scripts\uvicorn.exe"

if (-not (Test-Path $UvicornExe)) {
    throw "No se encontro backend\.venv. Ejecuta primero la instalacion descrita en README.md."
}

$env:VISION_MOCK_MODE = if ($Mock) { "true" } else { "false" }
$env:WEBSOCKETS_MAX_LINE_LENGTH = "65536"
$env:WEBSOCKETS_MAX_NUM_HEADERS = "256"

if (-not $Dev -and -not (Test-Path (Join-Path $FrontendDir ".next\BUILD_ID"))) {
    Write-Host "[EcoVision] Compilando frontend de produccion (primera ejecucion)..." -ForegroundColor Cyan
    Push-Location $FrontendDir
    try {
        npm run build
        if ($LASTEXITCODE -ne 0) { throw "Error compilando frontend" }
    } finally {
        Pop-Location
    }
}

$BackendArgs = @("app.main:app", "--host", "0.0.0.0", "--port", "$BackendPort")
if ($Dev) { $BackendArgs += "--reload" }

$FrontendCmd = if ($Dev) { "run dev -- --port $FrontendPort" } else { "run start -- --port $FrontendPort" }

Write-Host ""
Write-Host "==========================================================" -ForegroundColor Green
Write-Host "  EcoVision (SortData) - Arranque Local Edge AI" -ForegroundColor Green
Write-Host "==========================================================" -ForegroundColor Green
Write-Host "  VISION_MOCK_MODE : $($env:VISION_MOCK_MODE)"
Write-Host "  Modo Frontend    : $(if ($Dev) { 'Desarrollo (next dev)' } else { 'Produccion (next start)' })"
Write-Host "  Portal           : http://localhost:$FrontendPort"
Write-Host "  Modo Kiosco      : http://localhost:$FrontendPort/kiosk"
Write-Host "  Dashboard DATA   : http://localhost:$FrontendPort/dashboard"
Write-Host "  API Salud        : http://127.0.0.1:$BackendPort/api/health"
Write-Host "  Presiona Ctrl+C para detener ambos servicios."
Write-Host "==========================================================" -ForegroundColor Green
Write-Host ""

$BackendProc = Start-Process -FilePath $UvicornExe -ArgumentList $BackendArgs -WorkingDirectory $BackendDir -NoNewWindow -PassThru
$FrontendProc = Start-Process -FilePath "npm.cmd" -ArgumentList $FrontendCmd -WorkingDirectory $FrontendDir -NoNewWindow -PassThru

try {
    Wait-Process -Id $BackendProc.Id, $FrontendProc.Id
} finally {
    Write-Host "`n[EcoVision] Deteniendo servicios locales..." -ForegroundColor Yellow
    foreach ($proc in @($FrontendProc, $BackendProc)) {
        if ($proc -and -not $proc.HasExited) {
            Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue
        }
    }
    Write-Host "[EcoVision] Servicios detenidos limpiamente." -ForegroundColor Green
}
