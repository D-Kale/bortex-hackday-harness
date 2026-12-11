# Gobierno del Proyecto, Alcance y Matriz de Trazabilidad
## EcoVision (SortData) — Hackday BorTex 2026 (Reto 02 — Categoría DATA)

> **Estado del documento:** Vigente (Fase 0 — Planificación Maestra)  
> **Fecha de creación:** 2026-12-09  
> **Responsable:** Arquitectura de Software / Ingeniería Full-Stack & ML

---

## 1. Documentos Base Inmutables

Por cumplimiento de la **Regla 19** del reglamento de desarrollo, los dos documentos fundacionales permanecen intactos en la raíz del repositorio y constituyen la autoridad superior del proyecto:

1. **Reglamento General de Desarrollo:** [`reglamento_ecovision.md`](../../reglamento_ecovision.md)  
   Define las 19 reglas obligatorias que rigen planificación, arquitectura, commits, hardware local, accesibilidad, privacidad, pruebas y cierre entre fases.
2. **Contexto Funcional y Alcance del Reto:** [`contexto_del_proyecto_ecovision.md`](../../contexto_del_proyecto_ecovision.md)  
   Define la experiencia de usuario, el stack base, las 5 categorías del MVP, los 9 valores agregados aprobados y la propuesta de valor para la categoría DATA.

---

## 2. Mapa Oficial de Documentación

```text
EcoVision/
├── reglamento_ecovision.md                             # Documento base (inmutable)
├── contexto_del_proyecto_ecovision.md                  # Documento base (inmutable)
├── Documentacion/
│   ├── 00_Gobierno_del_Proyecto/
│   │   └── GOBIERNO_Y_ALCANCE.md                       # Este documento
│   ├── 01_Arquitectura/
│   │   └── ARQUITECTURA_INICIAL.md                     # Esquema SQLite, APIs, WebSocket y waste_rules.json
│   ├── 02_Datasets_y_Vision/
│   │   └── ESTRATEGIA_DATASETS_Y_VISION.md             # Estrategia Edge AI, TACO/TrashNet, privacidad y métricas
│   ├── 03_Registro_de_Incidencias/
│   │   └── REGISTRO_INCIDENCIAS.md                     # Bitácora obligatoria de incidentes (Regla 17)
│   ├── 04_Decisiones_Tecnicas/
│   │   ├── ADR_INDEX.md                                # Índice de Architectural Decision Records
│   │   ├── ADR-001_Arquitectura_Edge_AI_y_Stack_Local.md
│   │   ├── ADR-002_Transporte_Video_y_Telemetria_Tiempo_Real.md
│   │   ├── ADR-003_Fuente_Unica_de_Verdad_y_Transparencia_ESG.md
│   │   ├── ADR-004_Algoritmo_Estabilizacion_MultiObjeto_y_AntiDuplicados.md
│   │   └── ADR-005_Reportes_ESG_Offline_y_Accesibilidad_Kiosco.md
│   ├── 05_Informes_de_Fases/
│   │   ├── PLANTILLA_INFORME_CIERRE_FASE.md            # Formato estándar de cierre (Reglas 1, 5 y 18)
│   │   └── INFORME_FASE_00_PLANIFICACION_MAESTRA.md    # Informe de cierre de Fase 0
│   └── 06_Calidad_Operacion_y_Demo/
│       ├── ESTRATEGIA_DE_PRUEBAS_Y_QA.md               # Plan maestro de pruebas y verificación
│       ├── GUIA_ACCESIBILIDAD_UX_Y_SISTEMA_DISENO.md   # Diseño inclusivo (<2s, daltonismo, voz, offline)
│       └── GUION_DEMO_Y_RESILIENCIA_HACKDAY.md         # Runbook de demostración y contingencia en vivo
└── Fases de implementacion/
    ├── 00_Plan_Maestro/
    │   └── PLAN_MAESTRO.md                             # Hoja de ruta definitiva (Fases 0 a 5)
    ├── 01_Cimientos_y_Base_de_Datos/
    │   └── PLAN_FASE_01.md
    ├── 02_Motor_de_Vision_Edge_AI/
    │   └── PLAN_FASE_02.md
    ├── 03_API_Analitica_y_Reportes_ESG/
    │   └── PLAN_FASE_03.md
    ├── 04_Frontend_Modo_Kiosco_y_QR/
    │   └── PLAN_FASE_04.md
    └── 05_Frontend_Dashboard_DATA_y_Modo_Demo/
        └── PLAN_FASE_05.md
```

---

## 3. Matriz de Trazabilidad: Alcance Aprobado vs. Fases

El alcance queda estrictamente acotado (Regla 15 — Anti Feature-Creep) al MVP base, los **9 valores agregados aprobados** y el **Modo Demo / Seed reversible**.

| ID | Requisito / Valor Agregado | Categoría | Fase(s) Responsable(s) | Verificación Principal |
| :--- | :--- | :--- | :--- | :--- |
| **MVP-01** | Clasificación en 5 categorías (Plástico PET, Metales/Latas, Papel/Cartón, Orgánico, No Reciclable) | MVP Visión | Fase 1, Fase 2 | `waste_rules.json` + test de inferencia y mapeo |
| **MVP-02** | Estabilización continua de `1.5s` anti-duplicados + cooldown | MVP Telemetría | Fase 2, Fase 3 | Test unitario e integración del tracker temporal |
| **MVP-03** | Manejo de incertidumbre (`confianza < 60%`) | MVP Visión / UX | Fase 2, Fase 4 | Escenario Mock baja confianza + alerta visual/manual |
| **MVP-04** | Fuente única de verdad (`backend/config/waste_rules.json`) | MVP Arquitectura | Fase 1, Fase 3, Fase 4, Fase 5 | Validación Pydantic + consumo dinámico vía API |
| **MVP-05** | Base de datos local SQLite (compatible PostgreSQL/Supabase) | MVP Datos | Fase 1, Fase 3 | Tests CRUD, integridad referencial y migración limpia |
| **VA-01** | Reporte ESG en 1 clic (PDF ejecutivo + CSV tabular) | Analítica DATA | Fase 3, Fase 5 | Tests de descarga PDF/CSV válidos y completos |
| **VA-02** | Predicción de llenado, ETA de vaciado y alertas `>= 80%` | Analítica DATA | Fase 3, Fase 5 | Test matemático de tasa/hora, ETA y bandera alerta |
| **VA-03** | Índice de "Contaminación Evitada" | Analítica DATA | Fase 2, Fase 3, Fase 5 | Test de contabilización de rechazos y dudas interceptadas |
| **VA-04** | Aprendizaje Activo (*Human-in-the-Loop*: "¿Error? Corregir" + crops) | Madurez CV | Fase 2, Fase 3, Fase 4, Fase 5 | Test de recorte exclusivo por bbox y cola de revisión |
| **VA-05** | Detección Multi-Objeto simultánea con instrucciones divididas | Madurez CV / UX | Fase 2, Fase 4 | Escenario Mock 2+ objetos y renderizado split-screen |
| **VA-06** | Inferencia 100% Local (*Edge AI*) y resiliencia offline | Madurez CV | Fase 2, Fase 4, Fase 5 | Prueba funcional con red desconectada (Modo Avión) |
| **VA-07** | Guía por voz (Web Speech API sin solapamiento + Mute) y diseño inclusivo (color + forma geométrica) | Accesibilidad / UX | Fase 4 | Auditoría de contraste WCAG + test cola de voz |
| **VA-08** | Gamificación institucional (Eco-Puntos por equipo + QR dinámico `/claim/[token]`) | UX / Engagement | Fase 3, Fase 4, Fase 5 | Test de emisión/reclamo idempotente de token QR |
| **VA-09** | Micro-educación contextual por material detectado | UX / Sostenibilidad | Fase 1, Fase 4 | Renderizado dinámico de tips desde `waste_rules.json` |
| **DEMO-01** | Modo Demo / Seed reversible con separación estricta Real vs. Simulado | Demostración | Fase 3, Fase 5 | Test de seed, etiqueta `is_demo` y reset limpio |

---

## 4. Elementos Explícitamente Fuera de Alcance (Regla 15)

Las siguientes ideas quedan registradas únicamente como **evolución futura (post-Hackday)** y está prohibido implementarlas durante las Fases 1–5:
- Integración con hardware actuador (servomotores, compuertas robóticas, sensores ultrasónicos físicos, Arduino/Raspberry Pi).
- Despliegue en contenedores Docker, orquestadores, Redis, Kafka o colas distribuidas.
- Autenticación multi-tenant empresarial con OAuth/SSO o pasarelas en la nube.
- APIs externas de visión en la nube (OpenAI Vision, Google Vision, Roboflow Hosted Inference).
- Entrenamiento de modelos grandes (`YOLOv8m/l/x`) o reentrenamiento automático en segundo plano en la laptop de demo.

---

## 5. Matriz de Cumplimiento de las 19 Reglas

| Regla | Mecanismo de Control Operativo |
| :--- | :--- |
| **R1. Documentación obligatoria** | Carpeta `Documentacion/` actualizada al cierre de cada fase con los 8 puntos exigidos. |
| **R2. Commits atómicos** | Conventional Commits (`feat`, `fix`, `docs`, `test`, `perf`, `build`, `refactor`, `chore`) tras pasar pruebas. |
| **R3. Planificación individual** | Ninguna fase inicia sin su `PLAN_FASE_0X.md` aprobado dentro de `Fases de implementacion/`. |
| **R4. Sincronización GitHub** | `git push` obligatorio al cerrar fase (si no existe remoto configurado, se reporta explícitamente). |
| **R5. Aprobación entre fases** | Pausa obligatoria y entrega de informe de cierre esperando autorización humana expresa. |
| **R6. Investigación y ADRs** | Decisiones técnicas documentadas en `Documentacion/04_Decisiones_Tecnicas/` con impacto CPU/RAM. |
| **R7. Arquitectura y SSOT** | `backend/config/waste_rules.json` como única fuente; contratos sincronizados Pydantic ↔ TypeScript. |
| **R8. Edge AI y Offline** | YOLO local, Web Speech API nativa, fuentes/QR locales, `VISION_MOCK_MODE=true` obligatorio. |
| **R9. Calidad y pruebas** | Tipado estricto Python/TS + suite `pytest` + build/typecheck frontend antes de cerrar fase. |
| **R10. Hardware responsable** | Target Intel Core i5-1135G7 / 16GB RAM / sin GPU; nano + ONNX CPU + 5–10 FPS + `640x480`. |
| **R11. Accesibilidad y UX** | Lectura <2s, color + forma geométrica + nombre, voz sin solapamiento + Mute, multi-objeto dividido. |
| **R12. Datasets y privacidad** | Fuentes/licencias documentadas; recortes de Active Learning estrictamente limitados al bounding box. |
| **R13. Seguridad repositorio** | `.gitignore` estricto (`.venv`, `node_modules`, `*.db`, crops, pesos pesados, `.env`) + `.env.example`. |
| **R14. Coordinación de agentes** | Separación estricta de propiedad de archivos por capa y prohibición de alterar contratos unilateralmente. |
| **R15. Anti Feature-Creep** | Control estricto contra la matriz de trazabilidad de la Sección 3. |
| **R16. Integridad de métricas** | Bandera `is_demo`, avisos metodológicos de CO₂/peso estimado y métricas reales medidas en hardware. |
| **R17. Registro incidencias** | Toda incidencia relevante registrada en `Documentacion/03_Registro_de_Incidencias/REGISTRO_INCIDENCIAS.md`. |
| **R18. Cierre obligatorio** | Checklist de 5 pasos verificado en cada `INFORME_FASE_0X.md`. |
| **R19. Protocolo Fase 0** | Solo documentación en Fase 0; cero código, cero instalaciones, cero alteración de documentos base. |

---

## 6. Protocolo de Control de Cambios y Coordinación de Agentes (Regla 14)

1. **Propiedad de capas:**
   - **Capa Backend & Datos (`backend/app/`, `backend/config/`, `backend/tests/`):** Define los modelos SQLModel, esquemas Pydantic y reglas `waste_rules.json`.
   - **Capa Visión Edge AI (`backend/vision/`, `scripts/vision/`):** Implementa captura OpenCV, inferencia YOLO/ONNX, tracker `1.5s`, `VISION_MOCK_MODE` y recorte de crops.
   - **Capa Frontend (`frontend/src/`):** Implementa las vistas `/kiosk`, `/dashboard`, `/claim/[token]` y mantiene `frontend/src/types/ecovision.ts` sincronizado con el contrato del backend.
2. **Regla de modificación de contratos:** Ningún cambio en endpoints REST, mensajes WebSocket o estructura de `waste_rules.json` puede aplicarse sin actualizar en el mismo bloque lógico:
   - `Documentacion/01_Arquitectura/ARQUITECTURA_INICIAL.md` (o documento de versión vigente),
   - los modelos Pydantic del backend,
   - las interfaces TypeScript del frontend, y
   - las pruebas automatizadas afectadas.

---

## 7. Anexo de Ampliación de Alcance Post-MVP (Rama `feat/eduardo-jostin` — `ADR-010`)

Con las Fases 0–5 cerradas e integradas en `main`, y tras señalar formalmente la restricción de la **Regla 15**, el responsable humano otorgó **aprobación explícita** (2026-12-11) para incorporar dos proyectos independientes documentados en [`ADR-010`](../04_Decisiones_Tecnicas/ADR-010_Enmienda_Alcance_MultiCamara_Movil_y_Gemelo_Robotico_3D.md), respetando las demás reglas del proyecto (documentación, commits atómicos, compuerta obligatoria entre fases, ejecución 100% offline y cuidado de CPU/RAM):

| ID | Requisito Ampliado | Fase Responsable | ADR Asociado | Verificación Principal |
| :--- | :--- | :--- | :--- | :--- |
| **EXT-01** | Soporte Multi-Cámara en Kiosco (múltiples webcams USB / IP / Mock en vista enfocada o mosaico con detector ONNX compartido y estabilizador por cámara) | Fase 6 | `ADR-010`, `ADR-011` | `pytest backend/tests/test_multicamera_and_mobile.py` + `next build` |
| **EXT-02** | Conexión de celulares como webcam local del Kiosco (`/mobile-cam/[cameraId]` vía QR local WebSocket + fallback captura HTTP + stream IP LAN) | Fase 6 | `ADR-010`, `ADR-011` | Tests de ingesta WS/HTTP, seguridad URL LAN y prueba E2E local |
| **EXT-03** | Simulación profesional de máquina robótica clasificadora en Blender 5.2 (`.blend` completo + `.glb` + renders PNG) y Gemelo Digital 3D offline (`/simulation`) sincronizado con `/ws/kiosk` | Fase 7 | `ADR-010`, `ADR-012` | `scripts/blender/build_robot.ps1` + test de grafo glTF/SSOT + verificación visual `/simulation` |

> **Límite vigente:** La simulación robótica es estrictamente digital/virtual; se mantiene fuera de alcance cualquier conexión con hardware actuador físico (Arduino/servomotores) o APIs en la nube.
