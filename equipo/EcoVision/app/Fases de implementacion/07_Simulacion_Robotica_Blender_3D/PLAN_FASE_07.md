# Plan de Implementación — Fase 7: Simulación Profesional de Máquina Robótica en Blender 5.2 y Gemelo Digital 3D Offline

> **Identificación:** Fase 7 (Proyecto Independiente 2 — Extensión aprobada `ADR-010` / `ADR-012`)  
> **Rama:** `feat/eduardo-jostin`  
> **Fecha:** 2026-12-11  
> **Prerrequisito obligatorio:** Cierre y aprobación humana explícita de **Fase 6** (Regla 5)

---

## 1. Objetivo de la Fase

Construir en **Blender 5.2.2 LTS** (vía pipeline Python `bpy` reproducible) una máquina robótica industrial profesional clasificadora de residuos **EcoVision SortStation** con toda su estructura mecánica completa, rig articulado de 6 ejes, arco multi-cámara, banda transportadora y 5 contenedores sincronizados con `backend/config/waste_rules.json`; exportar el archivo fuente `.blend` editable, renders de estudio PNG y un modelo `.glb` optimizado (`< 5 MB`); e integrarlo en una vista web 3D **100% offline** (`/simulation`) en Next.js sincronizada en vivo con `/ws/kiosk` y `/api/analytics/bins`.

---

## 2. Alcance, Tareas y Subtareas en Orden de Ejecución

### Tarea 7.1 — Verificación API Blender 5.2 y Módulos Paramétricos de Estructura Completa
- Sondear compatibilidad de APIs en Blender 5.2.2 LTS (EEVEE, Principled BSDF, Actions/Channelbags, exportador glTF).
- Implementar módulos limpios en `blender/builders/`:
  - `materials.py` (materiales PBR industriales + lectura SSOT de `backend/config/waste_rules.json`).
  - `chassis_and_conveyor.py` (chasis perfiles aluminio, patas, paneles acrílicos, gabinete IPC, botón E-Stop, baliza LED 3 niveles, pantalla kiosco integrada, banda transportadora motorizada con rodillos/guías/tolva/sensores, pórtico de visión con 2 cámaras industriales e iluminación LED).
  - `robot_arm.py` (brazo robótico 6-DOF sobre pedestal con pivotes exactos `J1_Base_Yaw` .. `J6_Wrist_Roll`, pinza paralela `Gripper_Finger_Left/Right` + ventosa).
  - `smart_bins_and_waste.py` (5 contenedores SSOT con formas geométricas 3D en relieve, compuertas `Lid_<cat>`, barras de llenado `FillBar_<cat>` y 5 residuos modelo).
- **Commit:** `feat(blender): add modular parametric robotic sorting machine builders`

### Tarea 7.2 — Animaciones en Blender, Orquestador CLI, Exportación `.blend`/`.glb`/Renders y Test de Asset
- Implementar `blender/builders/animations_and_studio.py`, `blender/ecovision_robot_builder.py` y `scripts/blender/build_robot.ps1`.
- Actualizar `.gitignore` para excluir `*.blend1`, `*.blend2` y temporales de Blender.
- Generar `blender/output/ecovision_sorting_machine.blend`, `frontend/public/models/ecovision_sorting_machine.glb` (`< 5 MB`) y 3 renders PNG en `blender/renders/`.
- Escribir y ejecutar `backend/tests/test_blender_robot_asset.py` validando tamaño `.glb`, nodos exactos del rig (`J1..J6`, pinza, banda), 5 contenedores/compuertas sincronizados con `waste_rules.json` y existencia del `.blend` y renders.
- **Commit:** `feat(blender): generate 6-DOF sorting machine blend, GLB and studio renders`

### Tarea 7.3 — Visor Gemelo Digital 3D Offline (`/simulation`) Sincronizado con el Kiosco
- Instalar `three` y `@types/three` en `frontend/` (100% local en `node_modules`).
- Implementar `frontend/src/lib/robotKinematics.ts` (máquina de estados cinemática pura y suavizada para las 5 categorías).
- Implementar `frontend/src/components/simulation/RoboticSimulationCanvas.tsx` (carga `GLTFLoader` local, `OrbitControls`, sincronización de `FillBar_<cat>`, cap `30 FPS`, pausa en `document.hidden`, limpieza completa WebGL en unmount).
- Crear `frontend/src/app/simulation/page.tsx` (conexión en vivo a `/ws/kiosk` + `/api/analytics/bins`, cola de clasificación en tiempo real, controles manuales para las 5 categorías, presets de cámara, velocidad y telemetría de ángulos `J1..J6`).
- Añadir accesos desde Home (`frontend/src/app/page.tsx`) y barra superior de Kiosco (`VoiceControlBar.tsx`).
- **Commit:** `feat(simulation): add offline 3D robotic digital twin synced with kiosk`

### Tarea 7.4 — Verificación Integral, Pruebas Visuales y Cierre de Fase 7
- Ejecutar suite completa backend (`pytest -v`), validación de tipos/lint/build frontend (`npx tsc --noEmit`, `npm run lint`, `npm run build`) y verificación en navegador sobre `/simulation`.
- Crear `Documentacion/05_Informes_de_Fases/INFORME_FASE_07.md` y Walkthrough final con capturas/renders.
- **Commit:** `docs(phase-7): add phase 7 closure report and 3D simulation evidence`

---

## 3. Criterios de Aceptación (*Definition of Done*)

1. `scripts/blender/build_robot.ps1` genera de forma determinista el `.blend`, `.glb` (`< 5 MB`) y 3 renders PNG con código de salida `0` en Blender 5.2.2 LTS.
2. `pytest backend/tests/test_blender_robot_asset.py -v` y toda la suite backend pasan al 100%.
3. `/simulation` compila, pasa lint/typecheck, renderiza el modelo 3D sin internet (0 llamadas externas), anima el brazo robótico al clasificar residuos manuales o recibidos desde `/ws/kiosk` y respeta los colores y formas geométricas de `waste_rules.json`.
4. `INFORME_FASE_07.md` entregado con evidencia verificable para aprobación humana.

---

## 4. Riesgos y Plan de Contingencia

| Riesgo | Mitigación / Contingencia |
| :--- | :--- |
| Cambios de API interna en Blender 5.2 (EEVEE / Actions / glTF) | Sondeo previo en Tarea 7.1 con script de verificación antes de construir el generador completo. |
| Modelo `.glb` pesado o FPS bajos en laptop sin GPU dedicada | Geometría limpia low/mid-poly con biseles moderados, sin texturas pesadas embebidas, cap 30 FPS y pausa en pestaña oculta. |
| Falta de contexto WebGL en algún navegador antiguo | Estado de fallback elegante mostrando los renders PNG locales de estudio y la telemetría de estados del robot. |
