<#
.SYNOPSIS
    Verificacion pre-escenario (< 10 segundos) para EcoVision (SortData) — Hackday BorTex 2026.

.EXAMPLE
    .\scripts\dev\preflight_demo.ps1
    Ejecuta todas las verificaciones: venv Python 3.11, pesos ONNX, camara, build Next.js, puertos y pytest.

.EXAMPLE
    .\scripts\dev\preflight_demo.ps1 -SkipTests
    Verificacion express (< 3 segundos) omitiendo la suite pytest.
#>

param(
    [switch]$SkipCamera,
    [switch]$SkipTests,
    [int]$BackendPort = 8000,
    [int]$FrontendPort = 3000
)

$ErrorActionPreference = "Stop"

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$BackendDir = Join-Path $RepoRoot "backend"
$FrontendDir = Join-Path $RepoRoot "frontend"
$PythonExe = Join-Path $BackendDir ".venv\Scripts\python.exe"
$WeightsDir = Join-Path $BackendDir "weights"
$RulesPath = Join-Path $BackendDir "config\waste_rules.json"

$Failures = 0
$Warnings = 0

function Write-CheckPass([string]$Label, [string]$Detail) {
    Write-Host ("  [PASS] {0,-32} {1}" -f $Label, $Detail) -ForegroundColor Green
}

function Write-CheckWarn([string]$Label, [string]$Detail) {
    $script:Warnings++
    Write-Host ("  [WARN] {0,-32} {1}" -f $Label, $Detail) -ForegroundColor Yellow
}

function Write-CheckFail([string]$Label, [string]$Detail) {
    $script:Failures++
    Write-Host ("  [FAIL] {0,-32} {1}" -f $Label, $Detail) -ForegroundColor Red
}

Write-Host ""
Write-Host "==================================================================" -ForegroundColor Cyan
Write-Host "  EcoVision (SortData) — Pre-Flight Demo Check (100% Offline)" -ForegroundColor Cyan
Write-Host "==================================================================" -ForegroundColor Cyan

# 1. Python 3.11 virtual environment
if (Test-Path $PythonExe) {
    $pyVer = (& $PythonExe --version 2>&1) -join " "
    if ($pyVer -match "3\.11") {
        Write-CheckPass "Entorno Python (.venv)" $pyVer
    } else {
        Write-CheckWarn "Entorno Python (.venv)" "$pyVer (recomendado Python 3.11)"
    }
} else {
    Write-CheckFail "Entorno Python (.venv)" "No existe backend\.venv\Scripts\python.exe"
}

# 2. waste_rules.json SSOT validation
if ((Test-Path $RulesPath) -and (Test-Path $PythonExe)) {
    $prevPref = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    $rulesCheck = & $PythonExe -c "from pathlib import Path; import sys; sys.path.insert(0, r'$BackendDir'); from app.core.rules_loader import load_waste_rules; r = load_waste_rules(Path(r'$RulesPath')); print(f'v{r.schema_version} | {len(r.categories)} categorias | equivalencias OK')" 2>&1
    $rc = $LASTEXITCODE
    $ErrorActionPreference = $prevPref
    if ($rc -eq 0) {
        Write-CheckPass "Reglas SSOT (waste_rules.json)" ($rulesCheck -join " ")
    } else {
        Write-CheckFail "Reglas SSOT (waste_rules.json)" ($rulesCheck -join " ")
    }
} else {
    Write-CheckFail "Reglas SSOT (waste_rules.json)" "Archivo no encontrado en $RulesPath"
}

# 3. Offline ONNX weights
$Stage1Model = Join-Path $WeightsDir "ecovision_waste_det_256.onnx"
$Stage1Fallback320 = Join-Path $WeightsDir "ecovision_waste_det_320.onnx"
$Stage2Model = Join-Path $WeightsDir "ecovision_material_cls_fp32.onnx"
$Stage2Meta = Join-Path $WeightsDir "ecovision_material_cls.meta.json"

if (Test-Path $Stage1Model) {
    $mb = [math]::Round((Get-Item $Stage1Model).Length / 1MB, 1)
    Write-CheckPass "Peso Etapa 1 (YOLO11 256 ONNX)" "$mb MB listo en backend\weights (modo banda rapido)"
} elseif (Test-Path $Stage1Fallback320) {
    $mb = [math]::Round((Get-Item $Stage1Fallback320).Length / 1MB, 1)
    Write-CheckWarn "Peso Etapa 1 (YOLO11 320 ONNX)" "$mb MB presente; ejecuta build_precision_models.py --imgsz 256 para maxima velocidad"
} else {
    Write-CheckWarn "Peso Etapa 1 (YOLO11 256 ONNX)" "Falta ecovision_waste_det_256.onnx (usara fallback)"
}

if ((Test-Path $Stage2Model) -and (Test-Path $Stage2Meta)) {
    $mb = [math]::Round((Get-Item $Stage2Model).Length / 1MB, 1)
    Write-CheckPass "Peso Etapa 2 (SigLIP2 Dual)" "$mb MB + metadata JSON (logits + 768-D) listos"
} else {
    Write-CheckWarn "Peso Etapa 2 (SigLIP2 Dual)" "Falta ecovision_material_cls_fp32.onnx o .meta.json"
}

$Head5cModel = Join-Path $WeightsDir "ecovision_5c_head.npz"
$Head5cMeta = Join-Path $WeightsDir "ecovision_5c_head.meta.json"
if ((Test-Path $Head5cModel) -and (Test-Path $Head5cMeta)) {
    $kb = [math]::Round((Get-Item $Head5cModel).Length / 1KB, 1)
    Write-CheckPass "Cabeza 5C EcoVision (MLP)" "$kb KB lista en backend\weights (<0.15 ms NumPy)"
} else {
    Write-CheckWarn "Cabeza 5C EcoVision (MLP)" "Opcional no encontrada (operara con SigLIP2-10c)"
}

# 4. Frontend production build
$BuildIdPath = Join-Path $FrontendDir ".next\BUILD_ID"
if (Test-Path $BuildIdPath) {
    $buildId = (Get-Content $BuildIdPath -Raw).Trim()
    Write-CheckPass "Build Frontend (.next)" "Listo para next start (BUILD_ID=$buildId)"
} else {
    Write-CheckWarn "Build Frontend (.next)" "Sin compilacion de produccion; ejecuta 'npm run build' en frontend/"
}

# 5. Ports status
foreach ($portInfo in @(
    @{ Name = "Puerto Backend ($BackendPort)"; Port = $BackendPort },
    @{ Name = "Puerto Frontend ($FrontendPort)"; Port = $FrontendPort }
)) {
    $listener = Get-NetTCPConnection -LocalPort $portInfo.Port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($listener) {
        Write-CheckWarn $portInfo.Name "En uso por PID $($listener.OwningProcess) (si es EcoVision ya activo, OK)"
    } else {
        Write-CheckPass $portInfo.Name "Libre y disponible"
    }
}

# 6. Physical webcam quick probe
if (-not $SkipCamera -and (Test-Path $PythonExe)) {
    $prevPref = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    $camOut = & $PythonExe -c "import cv2; cap = cv2.VideoCapture(0, cv2.CAP_DSHOW); ok = cap.isOpened(); ret, frm = (cap.read() if ok else (False, None)); cap.release(); print('OK ' + str(frm.shape[1]) + 'x' + str(frm.shape[0]) if (ok and ret and frm is not None) else 'NO_CAM')" 2>&1
    $ErrorActionPreference = $prevPref
    $camText = ($camOut -join " ").Trim()
    if ($camText -match "^OK\s+") {
        Write-CheckPass "Webcam fisica (index 0)" $camText
    } else {
        Write-CheckWarn "Webcam fisica (index 0)" "No disponible ahora ($camText) — usa 'start_local.ps1 -Mock' como respaldo"
    }
} elseif ($SkipCamera) {
    Write-CheckWarn "Webcam fisica (index 0)" "Omitida por -SkipCamera"
}

# 7. Fast automated regression test suite
if (-not $SkipTests -and (Test-Path $PythonExe)) {
    Push-Location $BackendDir
    $prevPref = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        $pytestOut = & $PythonExe -m pytest -q 2>&1
        $rc = $LASTEXITCODE
        $lastLine = ($pytestOut | Select-Object -Last 1)
        if ($rc -eq 0) {
            Write-CheckPass "Suite Backend (pytest)" "$lastLine"
        } else {
            Write-CheckFail "Suite Backend (pytest)" "$lastLine"
        }
    } finally {
        $ErrorActionPreference = $prevPref
        Pop-Location
    }
} elseif ($SkipTests) {
    Write-CheckWarn "Suite Backend (pytest)" "Omitida por -SkipTests"
}

Write-Host "==================================================================" -ForegroundColor Cyan
if ($Failures -eq 0) {
    Write-Host "  RESULTADO: LISTO PARA ESCENARIO ($Warnings advertencias, 0 fallos)" -ForegroundColor Green
    Write-Host "  Arranque recomendado: .\scripts\dev\start_local.ps1" -ForegroundColor Gray
    Write-Host "  Respaldo sin camara : .\scripts\dev\start_local.ps1 -Mock" -ForegroundColor Gray
    Write-Host "==================================================================" -ForegroundColor Cyan
    exit 0
} else {
    Write-Host "  RESULTADO: REQUIERE ATENCION ($Failures fallos, $Warnings advertencias)" -ForegroundColor Red
    Write-Host "==================================================================" -ForegroundColor Cyan
    exit 1
}
