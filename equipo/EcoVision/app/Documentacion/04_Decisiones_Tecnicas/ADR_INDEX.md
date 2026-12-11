# Índice de Decisiones Técnicas (ADRs)
## EcoVision (SortData)

> **Regla aplicable:** Regla 6 de `reglamento_ecovision.md`  
> Toda decisión arquitectónica relevante se registra indicando el problema resuelto, alternativas evaluadas, ventajas, desventajas, impacto en CPU/RAM y justificación verificable.

| ID | Título | Estado | Fase de Aplicación | Archivo |
| :--- | :--- | :--- | :--- | :--- |
| **ADR-001** | Arquitectura Edge AI Monolítica-Local y Stack Sin Infraestructura Pesada | Aprobado (Fase 0) | Fase 1–5 | [ADR-001_Arquitectura_Edge_AI_y_Stack_Local.md](./ADR-001_Arquitectura_Edge_AI_y_Stack_Local.md) |
| **ADR-002** | Separación de Video MJPEG y Telemetría WebSocket JSON a Tasa Controlada | Aprobado (Fase 0) | Fase 2, 4 | [ADR-002_Transporte_Video_y_Telemetria_Tiempo_Real.md](./ADR-002_Transporte_Video_y_Telemetria_Tiempo_Real.md) |
| **ADR-003** | Fuente Única de Verdad (`waste_rules.json`) y Transparencia de Métricas ESG / Demo | Aprobado (Fase 0) | Fase 1, 3, 4, 5 | [ADR-003_Fuente_Unica_de_Verdad_y_Transparencia_ESG.md](./ADR-003_Fuente_Unica_de_Verdad_y_Transparencia_ESG.md) |
| **ADR-004** | Algoritmo de Tracking Multi-Objeto por IoU, Estabilización `1.5s` y Anti-Duplicados | Aprobado (Fase 0) | Fase 2, 3 | [ADR-004_Algoritmo_Estabilizacion_MultiObjeto_y_AntiDuplicados.md](./ADR-004_Algoritmo_Estabilizacion_MultiObjeto_y_AntiDuplicados.md) |
| **ADR-005** | Motor PDF Offline (`ReportLab`), QR Local SVG y Accesibilidad Inclusiva en Kiosco | Aprobado (Fase 0) | Fase 3, 4, 5 | [ADR-005_Reportes_ESG_Offline_y_Accesibilidad_Kiosco.md](./ADR-005_Reportes_ESG_Offline_y_Accesibilidad_Kiosco.md) |
| **ADR-006** | Selección Explícita de Python 3.11 para el Entorno Backend Edge AI | Aprobado (Fase 1) | Fase 1–5 | [ADR-006_Seleccion_Runtime_Python_3_11.md](./ADR-006_Seleccion_Runtime_Python_3_11.md) |
| **ADR-007** | Pipeline Híbrido Edge AI de 2 Etapas (YOLO11-Waste + SigLIP2 FP32 ONNX) | Aprobado (Upgrade Precisión) | Post-Fase 5 | [ADR-007_Pipeline_Hibrido_Precision_Edge_AI.md](./ADR-007_Pipeline_Hibrido_Precision_Edge_AI.md) |
| **ADR-008** | Modo Banda Rápida (`<= 0.5 s`), Zona de Escaneo (ROI), Filtro Anti-Persona/Ropa y Checklist en Vivo | Aprobado (Upgrade Banda Rápida) | Post-Fase 5 | [ADR-008_Modo_Banda_Rapida_ROI_y_Filtro_Anti_Persona.md](./ADR-008_Modo_Banda_Rapida_ROI_y_Filtro_Anti_Persona.md) |
| **ADR-009** | Embeddings Semánticos Deep Few-Shot 768-D y Cabeza Especializada 5C (`EcoVision5CHead`, `90.56%`) | Aprobado y Promovido (Regla 16) | Post-Fase 5 | [ADR-009_Embeddings_Deep_FewShot_y_Cabeza_5C_EcoVision.md](./ADR-009_Embeddings_Deep_FewShot_y_Cabeza_5C_EcoVision.md) |
| **ADR-010** | Enmienda de Alcance Post-MVP — Multi-Cámara, Webcam Móvil Local y Simulación Robótica 3D en Blender | Aprobado (Responsable Humano) | Fase 6–7 (`feat/eduardo-jostin`) | [ADR-010_Enmienda_Alcance_MultiCamara_Movil_y_Gemelo_Robotico_3D.md](./ADR-010_Enmienda_Alcance_MultiCamara_Movil_y_Gemelo_Robotico_3D.md) |
| **ADR-011** | Arquitectura Multi-Cámara Concurrente y Conexión de Celulares como Webcam Local | Aprobado | Fase 6 | [ADR-011_Arquitectura_MultiCamara_y_Webcam_Movil_Local.md](./ADR-011_Arquitectura_MultiCamara_y_Webcam_Movil_Local.md) |
| **ADR-012** | Simulación Profesional de Máquina Robótica en Blender 5.2 y Visor Web 3D Offline | Aprobado (Planificado) | Fase 7 | [ADR-012_Simulacion_Maquina_Robotica_Blender_y_Visor_Web_Offline.md](./ADR-012_Simulacion_Maquina_Robotica_Blender_y_Visor_Web_Offline.md) |
