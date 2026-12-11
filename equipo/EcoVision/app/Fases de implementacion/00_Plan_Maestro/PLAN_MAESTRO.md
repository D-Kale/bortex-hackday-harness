# Plan Maestro del Proyecto — EcoVision (SortData)
## Hackday BorTex 2026 — Reto 02 (Categoría DATA)

> **Versión:** 1.0 (Fase 0 — Planificación Maestra)  
> **Fecha:** 2026-12-09  
> **Autoridad técnica:** `reglamento_ecovision.md`, `contexto_del_proyecto_ecovision.md`, `Documentacion/01_Arquitectura/ARQUITECTURA_INICIAL.md`

---

## 1. Propósito del Plan Maestro

Este documento define la hoja de ruta oficial, secuencial y verificable para construir **EcoVision (SortData)** de principio a fin bajo ingeniería reproducible, ejecución **100% local (*Edge AI*)** sobre hardware estándar (`Intel Core i5-1135G7 / 16 GB RAM / sin GPU dedicada`) y control estricto de calidad entre fases.

El avance del proyecto es **estrictamente por compuertas (*stage-gated*)** conforme a la **Regla 5** y la **Regla 18**: ninguna fase inicia sin aprobación humana explícita sobre el informe de cierre y pruebas de la fase anterior.

---

## 2. Roadmap Definitivo de Fases

```mermaid
flowchart LR
    F0["Fase 0<br/>Planificacion Maestra"] --> F1["Fase 1<br/>Cimientos, SSOT<br/>y Base de Datos"]
    F1 --> F2["Fase 2<br/>Motor de Vision<br/>Edge AI y Tracker 1.5s"]
    F2 --> F3["Fase 3<br/>API Analitica DATA,<br/>Reportes ESG y Demo"]
    F3 --> F4["Fase 4<br/>Frontend Modo Kiosco,<br/>Accesibilidad y QR"]
    F4 --> F5["Fase 5<br/>Dashboard DATA,<br/>Modo Demo y E2E Offline"]
    F5 --> F6["Fase 6 (ADR-010)<br/>Multi-Camara y<br/>Webcam Movil Local"]
    F6 --> F7["Fase 7 (ADR-010)<br/>Maquina Robotica Blender<br/>y Gemelo Digital 3D"]
```

| Fase | Carpeta de Plan | Enfoque Técnico | Entregables Verificables Clave |
| :--- | :--- | :--- | :--- |
| **Fase 0** | `00_Plan_Maestro/` | Gobierno, Arquitectura, ADRs, QA, Planes 0–5 | Documentación completa en `Documentacion/` y `Fases de implementacion/`. Cero código. |
| **Fase 1** | `01_Cimientos_y_Base_de_Datos/` | Git, `.gitignore`, Monorepo, SSOT y SQLite | Repo Git limpio, `waste_rules.json` validado, SQLModel + SQLite WAL (7 tablas), `/api/health`, `/api/config/waste-rules`, scaffold Next.js + tipos TS espejo. |
| **Fase 2** | `02_Motor_de_Vision_Edge_AI/` | Visión Local CPU + Multi-Objeto + `1.5s` | `VisionWorker` OpenCV/YOLO nano/ONNX + `VISION_MOCK_MODE=true`, tracker IoU `1.5s` + cooldown `3.0s`, cropper seguro por bbox, `/api/vision/stream` MJPEG, `/ws/kiosk`, benchmark real CPU/RAM y scripts de dataset/fine-tuning. |
| **Fase 3** | `03_API_Analitica_y_Reportes_ESG/` | Servicios DATA, ESG, HITL, QR y Demo | Registro transaccional de lotes, llenado predictivo + ETA + alerta `>=80%`, Índice Contaminación Evitada, Active Learning CRUD + export YOLO, Reportes PDF (ReportLab) y CSV 1 clic, Teams + QR `/api/claim`, Demo Seed/Reset reversible, `/ws/dashboard`. |
| **Fase 4** | `04_Frontend_Modo_Kiosco_y_QR/` | UX Inclusiva <2s + Voz + Móvil QR | Vista `/kiosk` (video + canvas overlay multi-objeto, split-screen, color + forma geométrica daltonismo, micro-educación, Web Speech API sin solapamiento + Mute, baja confianza `<60%`, modal *"¿Error? Corregir"*, QR local SVG + racha) y vista móvil `/claim/[token]`. |
| **Fase 5** | `05_Frontend_Dashboard_DATA_y_Modo_Demo/` | Analítica en Vivo + Modo Demo + Ensayo Offline | Vista `/dashboard` reactiva por WS (KPIs ESG, distribución, horas pico, bins + ETA + alertas + vaciar, contaminación evitada, revisión Active Learning, exportación PDF/CSV 1 clic, panel Demo Seed/Simulate/Reset), validación E2E en Modo Avión y cierre final Hackday. |
| **Fase 6** | `06_MultiCamara_y_Webcam_Movil/` | Multi-Cámara CPU Compartido + Celular Local (`ADR-011`) | `VisionWorker` multi-slot (`usb`, `ip_stream`, `mobile_push`, `mock`), descubrimiento USB, ingesta móvil WS/HTTP, `/api/vision/cameras*`, `/api/vision/network-info`, vista mosaico/enfocada en `/kiosk`, modal conectar cámara/celular con QR, ruta `/mobile-cam/[cameraId]`. |
| **Fase 7** | `07_Simulacion_Robotica_Blender_3D/` | Máquina Robótica Blender 5.2 + Gemelo Digital Offline (`ADR-012`) | Generador modular Python (`bpy`) en Blender 5.2 sincronizado con `waste_rules.json`, archivo `.blend` editable con rig 6-DOF y animaciones, renders PNG, `.glb` optimizado (`< 5 MB`) y vista `/simulation` en Three.js 100% offline sincronizada con `/ws/kiosk` y `/api/analytics/bins`. |

---

## 3. Dependencias Críticas y Contratos Compartidos

1. **Fuente Única de Verdad (`backend/config/waste_rules.json`):** Se establece en **Fase 1** y queda congelada en estructura. Fases 2, 3, 4 y 5 la consumen dinámicamente; nunca se duplican constantes de categorías, colores, formas, pesos o $CO_2$.
2. **Contratos REST y WebSocket:** Definidos en [`ARQUITECTURA_INICIAL.md`](../../Documentacion/01_Arquitectura/ARQUITECTURA_INICIAL.md). Si durante las Fases 2–5 surge necesidad de ajuste, debe actualizarse simultáneamente el documento de arquitectura, Pydantic (`backend/app/schemas/`), TypeScript (`frontend/src/types/ecovision.ts`) y los tests.
3. **Resiliencia con `VISION_MOCK_MODE=true`:** Introducida desde **Fase 2**, permite desarrollar, probar y demostrar Fases 3, 4 y 5 de manera determinista aun sin webcam física conectada.
4. **Separación Real vs. Demo (`is_demo`):** Integrada desde el esquema de **Fase 1** y reforzada en **Fase 3** y **Fase 5** para garantizar transparencia total y limpieza reversible (Regla 16).

---

## 4. Estrategia de Control de Versiones y GitHub (Reglas 2 y 4)

- **Estado detectado en Fase 0:** Ver incidencia `INC-001` — aún no existe `.git` ni remoto configurado.
- **Apertura de Fase 1:** Inicializar `git init -b main`, crear `.gitignore` (Regla 13) y `.env.example`, efectuar commit inicial de la documentación de Fase 0 (`docs(planning): add phase 0 master plan, architecture and ADRs`) y vincular el remoto de GitHub proporcionado por el usuario.
- **Ritmo de commits:** Commits atómicos por hito funcional probado usando *Conventional Commits* (`feat`, `fix`, `docs`, `test`, `perf`, `build`, `refactor`, `chore`).
- **Sincronización obligatoria:** Al cerrar cada fase (1 a 5), verificar `git status` limpio, tests en verde, informe de cierre completo y ejecutar `git push origin main` (sin `--force`).

---

## 5. Presupuesto Global de Rendimiento y Calidad

| Dimensión                                  | Meta Verificable                                                                               | Instrumento de Medición                           |
| :----------------------------------------- | :--------------------------------------------------------------------------------------------- | :------------------------------------------------ |
| **Inferencia Edge AI (CPU i5-1135G7)**     | `>= 6 FPS` sostenidos (objetivo `6–8 FPS`), latencia p95 `< 160 ms` en `640x480`               | `scripts/vision/benchmark_cpu.py`                 |
| **Estabilización Anti-Duplicados**         | `0` registros con duración `< 1.5s`; exactamente `1` registro en exposición continua de `4.0s` | `pytest backend/tests/test_tracker_and_vision.py` |
| **Generación Reporte ESG PDF / CSV**       | `< 500 ms` por descarga, 100% offline                                                          | `pytest backend/tests/test_reports_esg.py`        |
| **Comprensión Kiosco y Accesibilidad**     | Lectura `< 2s`, contraste WCAG AA/AAA + forma geométrica + voz sin solapamiento                | Auditoría checklist UX en Fase 4                  |
| **Consumo RAM Total (Backend + Frontend)** | `< 3.0 GB` combinados (< 20% de los 16 GB disponibles)                                         | Monitoreo local en Fase 2 y Fase 5                |
| **Operación Sin Red (Modo Avión)**         | 0 errores funcionales al desconectar Wi-Fi                                                     | Prueba E2E offline en Fase 5                      |

---

## 6. Matriz Global de Riesgos y Mitigaciones

| Riesgo | Probabilidad | Impacto | Mitigación Planificada |
| :--- | :---: | :---: | :--- |
| **Baja precisión del modelo base COCO en latas/servilletas** | Alta | Alto | Usar `ecovision_5c` fine-tuned sobre TACO/TrashNet + micro-dataset local capturado con la webcam real; mantener `coco_fallback` solo para smoke-test y `VISION_MOCK_MODE` como respaldo determinista. |
| **Saturación de CPU o lag de video en i5-1135G7** | Media | Alto | Limitar hilos (`CPU_THREADS=4`), resolución `640x480`, tasa `6–8 FPS`, *frame dropping* en productor único, exportación a ONNX Runtime CPU y overlay Canvas en cliente (ADR-002). |
| **Fallo de librerías PDF nativas en Windows** | Media | Medio | Elegir `ReportLab` (Python puro/wheels Windows) en lugar de `WeasyPrint` (ADR-005). |
| **Bloqueo de autoplay de Web Speech API en navegador** | Alta | Medio | Incluir botón visible de activación/Mute de voz en barra superior del Kiosco y manejo defensivo de errores de `speechSynthesis`. |
| **Red del recinto bloquea acceso móvil al QR** | Media | Medio | Configurar `NEXT_PUBLIC_PUBLIC_QR_ORIGIN` a la IP LAN / hotspot local y proveer enlace/vista móvil directa para demostración offline en la misma laptop. |
| **Contaminación de métricas con ensayos previos** | Media | Alto | Bandera `is_demo` en todas las tablas transaccionales + botón reversible `POST /api/demo/reset` con recálculo determinístico de `bin_states` y `teams`. |

---

## 7. Criterios de Aprobación Global del Proyecto (*Project Definition of Done*)

El proyecto **EcoVision** se considerará listo para el Hackday BorTex 2026 únicamente cuando:
1. Las 5 fases de implementación cuenten con informe de cierre aprobado y commits sincronizados.
2. Los **9 valores agregados + MVP + Modo Demo reversible** pasen la suite completa de pruebas (`pytest`, `tsc --noEmit`, `next build` y checklist E2E en Modo Avión).
3. Las métricas reales de rendimiento (FPS, latencia, RAM) y evaluación del modelo estén registradas con evidencia en `Documentacion/02_Datasets_y_Vision/ESTRATEGIA_DATASETS_Y_VISION.md`.
4. El guión de demostración de 4 minutos en `Documentacion/06_Calidad_Operacion_y_Demo/GUION_DEMO_Y_RESILIENCIA_HACKDAY.md` haya sido ensayado de punta a punta sin internet.
