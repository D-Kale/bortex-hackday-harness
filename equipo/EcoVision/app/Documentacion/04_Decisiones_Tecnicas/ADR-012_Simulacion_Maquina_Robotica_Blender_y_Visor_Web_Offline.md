# ADR-012: Simulación Profesional de Máquina Robótica en Blender 5.2 y Visor Web 3D Offline

- **Estado:** Aprobado (Fase 7 — Pendiente de ejecución tras cierre de Fase 6)
- **Fecha:** 2026-12-11
- **Depende de:** `ADR-003` (SSOT `waste_rules.json`), `ADR-005` (Accesibilidad), `ADR-010`
- **Reglas asociadas:** Reglas 6, 7, 8, 10, 11 y 13 de `reglamento_ecovision.md`

---

## 1. Problema a Resolver

Se requiere construir una simulación profesional de una máquina robótica clasificadora de residuos EcoVision en **Blender 5.2** con su estructura mecánica completa y conectarla con la experiencia del proyecto respetando ejecución 100% offline, hardware sin GPU dedicada y fuente única de verdad (`waste_rules.json`).

---

## 2. Alternativas Evaluadas

| Alternativa | Ventajas | Desventajas | Decisión |
| :--- | :--- | :--- | :--- |
| **A. Solo un archivo `.blend` creado manualmente sin script** | Rápido de editar manualmente | No reproducible por código, difícil de mantener sincronizado con `waste_rules.json`, no interactivo desde la web de EcoVision. | **Descartada** |
| **B. Video MP4 pre-renderizado incrustado** | Bajo consumo en navegador | No es interactivo ni reacciona a las detecciones reales del Kiosco; archivos MP4 pesados en Git. | **Descartada** |
| **C. Generador paramétrico modular en Python para Blender 5.2 (`bpy`) → `.blend` editable + renders PNG + `.glb` optimizado + visor `three` 100% offline (`/simulation`)** | 100% reproducible, sincronizado con `waste_rules.json`, editable en Blender 5.2, e interactivo en tiempo real con `/ws/kiosk` y `/api/analytics/bins` | Requiere cuidar presupuesto de polígonos (`< 5 MB` `.glb`) y compatibilidad exacta con API de Blender 5.2. | **SELECCIONADA** |

---

## 3. Arquitectura y Políticas Definidas

1. **Generador Paramétrico en Blender 5.2 (`blender/ecovision_robot_builder.py` + `blender/builders/`):**
   - Lee `backend/config/waste_rules.json` en tiempo de construcción para aplicar los 5 colores hexadecimales oficiales y las 5 formas geométricas accesibles en relieve 3D (círculo, triángulo, cuadrado, hexágono, rombo — `Regla 11`).
   - Construye la estructura completa en colecciones organizadas:
     - Chasis industrial de aluminio extruido, patas niveladoras, paneles acrílicos de seguridad, gabinete Edge IPC, botón E-Stop, torre baliza LED y pantalla Kiosco integrada.
     - Banda transportadora motorizada con rodillos, guías laterales, tolva de entrada y sensores ópticos.
     - Pórtico de visión multi-cámara iluminado (2 cámaras industriales: cenital + lateral 35°).
     - Brazo robótico articulado 6-DOF con jerarquía de pivotes reales (`J1_Base_Yaw` .. `J6_Wrist_Roll`) y pinza paralela neumática (`Gripper_Finger_Left`, `Gripper_Finger_Right`) + ventosa auxiliar.
     - 5 contenedores inteligentes con compuerta abatible animable (`Lid_<cat>`) y barra LED de llenado (`FillBar_<cat>`).
     - 5 modelos de residuo de referencia + animaciones clave en Blender + 3 renders de estudio PNG.
2. **Visor Gemelo Digital 3D Offline (`/simulation`):**
   - Usa únicamente `three` + `@types/three` instalados localmente en `frontend/node_modules` (sin React Three Fiber para evitar fricción con React 19 y controlar directamente el bucle WebGL).
   - Carga `/models/ecovision_sorting_machine.glb` local (cero CDNs).
   - Se suscribe a `/ws/kiosk` (`batch_confirmed`) y `/api/analytics/bins`: cada residuo clasificado en el Kiosco ejecuta el ciclo cinemático completo (`conveying → scanning → picking → moving_to_bin → dropping → returning`) hacia su contenedor real.
   - Permite también simulación manual por categoría, presets de cámara y control de velocidad.
3. **Política de rendimiento y repositorio (Reglas 10 y 13):**
   - Renderizado limitado a `30 FPS`, pausa automática cuando `document.hidden === true`, limpieza explícita de `WebGLRenderer`, geometrías y materiales en unmount.
   - `.gitignore` excluye `*.blend1`, `*.blend2` y temporales de Blender; el script Python fuente, `frontend/public/models/ecovision_sorting_machine.glb` (`< 5 MB`) y los renders PNG quedan versionados y verificados mediante prueba automatizada del grafo de nodos glTF.

---

## 4. Impacto en Hardware

- **Build en Blender 5.2 (offline bajo demanda):** ~15–45 segundos en CPU para generar `.blend`, `.glb` y 3 renders.
- **Runtime en navegador (`/simulation`):** ~120–180 MB RAM y `< 15%` CPU en i5-12450H/i5-1135G7 gracias al cap de 30 FPS y geometría limpia.
