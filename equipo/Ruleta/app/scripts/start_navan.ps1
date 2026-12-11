# Script de arranque rápido para NAVAN
$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$VenvPython = Join-Path $ProjectRoot ".venv\Scripts\python.exe"

if (-not (Test-Path $VenvPython)) {
    Write-Error "No se encontró el entorno virtual en $VenvPython"
    exit 1
}

Set-Location $ProjectRoot
& $VenvPython "main.py"
