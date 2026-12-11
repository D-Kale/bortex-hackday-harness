# ADR-010: Enmienda de Alcance Post-MVP — Multi-Cámara, Webcam Móvil Local y Simulación Robótica 3D en Blender

- **Estado:** Aprobado por responsable humano (2026-12-11)
- **Fecha:** 2026-12-11
- **Rama de aplicación:** `feat/eduardo-jostin` (Post-Fase 5)
- **Reglas asociadas:** Línea 8 (señalamiento obligatorio de contradicciones), Reglas 1, 2, 3, 5, 6, 7, 8, 10, 11, 13, 15, 18 y 19 de `reglamento_ecovision.md`

---

## 1. Contexto y Contradicción Formal Señalada (Regla 15)

El documento base inmutable `reglamento_ecovision.md` establece en su **Regla 15 (Anti Feature-Creep)** que el alcance del MVP y las Fases 1–5 queda acotado a los 9 valores agregados aprobados + Modo Demo, prohibiendo integraciones robóticas o dependencias adicionales sin autorización. Asimismo, la línea 8 del reglamento exige señalar cualquier contradicción antes de actuar.

Con las Fases 0–5 y las mejoras de precisión (`ADR-007`, `ADR-008`, `ADR-009`) ya concluidas e integradas en `main`, el responsable humano solicitó y **aprobó explícitamente** el 2026-12-11 ampliar el alcance en la rama `feat/eduardo-jostin` con dos proyectos independientes, manteniendo intactas las 18 reglas operativas restantes (documentación obligatoria, commits atómicos, compuertas de aprobación entre fases, ejecución 100% local, protección de hardware CPU sin GPU y SSOT en `waste_rules.json`).

---

## 2. Decisión Arquitectónica y de Gobierno

1. **Inmutabilidad de documentos fundacionales (Regla 19):** No se modifica `reglamento_ecovision.md` ni `contexto_del_proyecto_ecovision.md`. Esta ampliación queda trazada formalmente mediante el presente `ADR-010`, el Anexo en `Documentacion/00_Gobierno_del_Proyecto/GOBIERNO_Y_ALCANCE.md` y la extensión de `Fases de implementacion/00_Plan_Maestro/PLAN_MAESTRO.md`.
2. **Descomposición en dos proyectos independientes con compuerta obligatoria (Regla 5):**
   - **Fase 6 (`EXT-01` + `EXT-02`):** Soporte **Multi-Cámara** en el Kiosco + conexión de **celulares como webcam local** (USB, navegador móvil vía QR/WebSocket sin apps externas, y stream IP LAN).
   - **Compuerta de aprobación obligatoria:** Entrega de `INFORME_FASE_06.md`, pruebas en verde y commits atómicos; **pausa estricta** hasta recibir autorización humana explícita para iniciar Fase 7.
   - **Fase 7 (`EXT-03`):** **Simulación profesional de máquina robótica clasificadora en Blender 5.2** (modelo `.blend` paramétrico con estructura mecánica completa y rig 6-DOF, renders de estudio y `.glb` optimizado) + **Visor Gemelo Digital 3D 100% offline** (`/simulation`) sincronizado con `/ws/kiosk` y `/api/analytics/bins`.
3. **Límites estrictos de esta enmienda:**
   - **Sigue prohibido** integrar hardware actuador físico real (servomotores, Arduino, Raspberry Pi) o servicios en la nube (APIs externas, STUN/TURN públicos, CDNs).
   - La simulación robótica es estrictamente **virtual/digital** (*Digital Twin*) y debe operar 100% offline sobre CPU/iGPU estándar.

---

## 3. Impacto Esperado en Hardware (Regla 10)

| Componente | Hardware Objetivo / Local | Presupuesto CPU / RAM | Mitigación Obligatoria |
| :--- | :--- | :--- | :--- |
| **Fase 6: Multi-Cámara (1–4 fuentes)** | i5-1135G7 / i5-12450H · 16 GB RAM · Sin GPU | `+80–150 MB` RAM por buffers extra; CPU acotado por inferencia compartida | Un único detector ONNX en RAM con lock + *round-robin* adaptativo (`MAX_ACTIVE_CAMERAS=4`) + *frame dropping* de 1 slot. |
| **Fase 7: Blender 5.2 (build-time) + Three.js `/simulation`** | Blender 5.2.2 LTS offline + Navegador local | `.glb < 5 MB`; WebGL limitado a `30 FPS` (~150 MB RAM navegador) | Render WebGL pausado en `document.hidden`; modelo low/mid-poly optimizado; generación `.blend`/`.glb` offline bajo demanda. |

---

## 4. Consecuencias

- **Ventajas:** Permite demostrar escalabilidad multi-ángulo/multi-estación usando teléfonos comunes en cualquier recinto sin internet y ofrece una visualización industrial profesional del gemelo robótico sincronizado con datos reales del Kiosco.
- **Desventajas / Riesgos:** Mayor superficie de pruebas (WebSockets de ingesta, CORS LAN, render WebGL). Mitigado mediante TDD obligatorio, compuerta formal entre Fase 6 y Fase 7 y retrocompatibilidad total de la cámara primaria `cam-0`.
