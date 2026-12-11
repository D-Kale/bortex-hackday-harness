<#
.SYNOPSIS
    Genera de forma reproducible el modelo 3D completo de la máquina robótica
    EcoVision SortStation en Blender 5.2 (.blend, .glb optimizado y renders PNG).

.EXAMPLE
    .\scripts\blender\build_robot.ps1
    .\scripts\blender\build_robot.ps1 -SkipRenders
#>

param(
    [switch]$SkipRenders,
    [string]$BlenderExe = ""
)

$ErrorActionPreference = "Stop"

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$ScriptPath = Join-Path $RepoRoot "blender\ecovision_robot_builder.py"
$RulesPath = Join-Path $RepoRoot "backend\config\waste_rules.json"
$OutBlend = Join-Path $RepoRoot "blender\output\ecovision_sorting_machine.blend"
$OutGlb = Join-Path $RepoRoot "frontend\public\models\ecovision_sorting_machine.glb"
$RendersDir = Join-Path $RepoRoot "blender\renders"

if (-not $BlenderExe) {
    $candidates = @(
        "C:\Program Files\Blender Foundation\Blender 5.2\blender.exe",
        "C:\Program Files\Blender Foundation\Blender 4.4\blender.exe",
        "C:\Program Files\Blender Foundation\Blender 4.3\blender.exe"
    )
    foreach ($cand in $candidates) {
        if (Test-Path $cand) {
            $BlenderExe = $cand
            break
        }
    }
    if (-not $BlenderExe) {
        $cmd = Get-Command blender -ErrorAction SilentlyContinue
        if ($cmd) { $BlenderExe = $cmd.Source }
    }
}

if (-not $BlenderExe -or -not (Test-Path $BlenderExe)) {
    throw "No se encontro blender.exe. Instala Blender 5.2 o pasa -BlenderExe <ruta>."
}

Write-Host "[EcoVision Blender] Ejecutando: $BlenderExe" -ForegroundColor Cyan

$blenderArgs = @(
    "--background",
    "--python-exit-code", "1",
    "--python", $ScriptPath,
    "--",
    "--rules", $RulesPath,
    "--out-blend", $OutBlend,
    "--out-glb", $OutGlb,
    "--renders-dir", $RendersDir
)
if ($SkipRenders) {
    $blenderArgs += "--skip-renders"
}

& $BlenderExe @blenderArgs
if ($LASTEXITCODE -ne 0) {
    throw "Blender builder fallo con codigo $LASTEXITCODE"
}

Write-Host "[EcoVision Blender] Construccion completada correctamente." -ForegroundColor Green
