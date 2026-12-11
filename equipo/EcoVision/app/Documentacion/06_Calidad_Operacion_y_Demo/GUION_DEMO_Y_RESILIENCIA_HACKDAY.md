# Guión de Demostración Ganador y Plan de Resiliencia — Hackday BorTex 2026
## EcoVision (SortData) — Reto 02 (Categoría DATA)

> **Reglas aplicables:** Reglas 8, 10, 15 y 16 de `reglamento_ecovision.md`  
> **Duración objetivo del pitch + demo en vivo:** 4 minutos exactos (máximo 5 minutos con Q&A)

---

## 1. Verificación Express Pre-Escenario (5 minutos antes de presentar)

1. **Pre-flight automático (1 comando, < 10 s):**
   ```powershell
   .\scripts\dev\preflight_demo.ps1
   ```
   Confirma en verde: Python 3.11 `.venv`, `waste_rules.json` v1.2.0, pesos ONNX locales (`ecovision_waste_det_320.onnx` + `ecovision_material_cls_fp32.onnx`), build de producción Next.js, webcam física y suite `pytest`.
2. **Arranque 100% offline (opcional apagar Wi-Fi para probar al jurado):**
   ```powershell
   .\scripts\dev\start_local.ps1
   ```
   *(Plan B sin cámara: `.\scripts\dev\start_local.ps1 -Mock`)*
3. **Lanzamiento en 1 clic desde Portal `/` (`http://localhost:3000`):**
   - Pulsar **"Presentación Dual"** para abrir `/dashboard` en la segunda ventana/monitor y navegar automáticamente a `/kiosk`.
   - En `/kiosk`: hacer 1 clic en **"Guía por voz activa"** (desbloquea chime sintético + voz) y opcionalmente pulsar **"Pantalla completa"**.
4. **Estado de Datos Inicial (Regla 16):**
   - Cargar **"Cargar Escenario Demo 24h"** en `/dashboard` (140 eventos, alertas `>=80%` con ETA, 3 recortes HITL y badge transparente **"Incluye datos Demo"**), para que el Dashboard muestre analítica ejecutiva rica desde el segundo cero, con la capacidad de cambiar al filtro **"Solo Datos Reales"** cuando entren descartes en vivo.
5. **Props físicos listos sobre la mesa:**
   - 1 botella de plástico PET vacía (`plastic_pet`),
   - 1 lata de aluminio (`metal_cans`),
   - 1 servilleta usada o empaque metalizado (`non_recyclable`),
   - 1 objeto difícil o vaso encerado para demostrar **Active Learning instantáneo en vivo**.

---

## 2. Guión Cronometrado de Demostración (4:00 min — Historia DATA de Alto Impacto)

| Minuto | Escena | Acción en Vivo | Impacto para el Jurado (Reto 02 DATA + 9 VA) |
| :---: | :--- | :--- | :--- |
| **0:00 – 0:25** | **0. Gancho + Portal Ejecutivo (`/`)** | Mostrar Portal `/` con métricas 24h en vivo, motor **IA Híbrida ONNX (84.85% precisión verificada · 100% Offline)** y pulsar **"Presentación Dual"**. | Posiciona EcoVision como producto listo para planta/campus, no un prototipo improvisado (**VA-06**). |
| **0:25 – 1:10** | **1. Kiosco en Vivo (<2s) + Tarjetas por Residuo** | Acercar **botella PET** frente a la webcam en `/kiosk`. Mostrar recuadro HUD sobre el objeto, tarjeta lateral con clasificación, reciclable, contenedor + **Círculo** (WCAG daltonismo), peso aprox. (`28g`), volumen (`500ml`), CO₂ (`45g`), Eco-Puntos (`+15 pts`), estabilización `1.5s`, **chime acústico** y voz en español. | **VA-06** (Edge AI 2 etapas sin nube), **VA-07** (Voz + Daltonismo), **VA-09** (Micro-educación), anti-duplicados `1.5s`. |
| **1:10 – 1:50** | **2. Multi-Objeto + Contaminación Evitada + QR** | Acercar juntos **lata + servilleta**. Mostrar dos tarjetas simultáneas (`#1 Amarillo Triángulo` + `#2 Gris Rombo`), intercepción del contaminante, QR 100% local y reclamo de puntos en `/claim/[token]` para el equipo **Ingeniería**. | **VA-05** (Multi-Objeto), **VA-03** (Contaminación Evitada), **VA-08** (Eco-Puntos QR). |
| **1:50 – 2:30** | **3. Momento "Wow": Active Learning Instantáneo (3 s)** | Pulsar **"¿Error? Corregir"** en el Kiosco (mostrando que solo se recorta el *bounding box* por privacidad), ir a `/dashboard`, pulsar **"Aprobar"** en la cola HITL y señalar que sube el contador **"Prototipos vivos en Kiosco"** sin reiniciar el modelo ONNX. | **VA-04** (Active Learning *Human-in-the-Loop* con calibración inmediata en `< 0.5 ms` + privacidad Regla 12). |
| **2:30 – 3:35** | **4. Centro de Inteligencia DATA + Simulador Corporativo** | Recorrer `/dashboard`: **(a)** KPIs + **Equivalencias Ambientales** (`km auto EPA`, cargas smartphone, litros de agua, valor circular MXN), **(b)** **Decisiones Prescriptivas** priorizadas (`CRÍTICA / ALERTA / OPTIMIZACIÓN`) y **Calidad del Dato IA**, **(c)** Horas pico + Contenedores con alerta `>=80%` y **ETA de vaciado**, **(d)** **Feed de Telemetría en Vivo**, **(e)** mover el **Simulador de Escala Corporativa de 1 a 25 estaciones (Anual)** para proyectar toneladas de CO₂ y ahorro circular para toda la organización. | **VA-02** (Predicción llenado/ETA), **VA-03** (Contaminación Evitada), inteligencia prescriptiva y caso de negocio ESG medible. |
| **3:35 – 4:00** | **5. Reporte ESG 1 Clic + Transparencia + Cierre** | Pulsar **"PDF ESG (1 clic)"** (abrir el PDF recién descargado mostrando gráficas, equivalencias, recomendaciones prescriptivas y nota metodológica). Cerrar mostrando el filtro **Real vs. Demo** y recordando que todo corrió 100% offline en CPU estándar. | **VA-01** (Reporte ESG 1 clic PDF/CSV), **Regla 16** (honestidad empírica), arquitectura lista para PostgreSQL/Supabase. |

---

## 3. Respuestas Clave para Preguntas del Jurado (Q&A)

- **¿Qué tan precisa es la IA y cómo la midieron?**  
  Evaluación empírica real sobre **300 imágenes inéditas** (60 por clase, dataset público CC-BY-4.0, cero datos inventados): motor híbrido de 2 etapas ONNX CPU (`YOLO11 320px` localizador + `SigLIP2 FP32` especialista de materiales) logra **90.0% de tasa de detección**, **84.85% de precisión en confirmaciones (`>= 60%`)** y **0 falsos positivos en reposo** a ~8 FPS en laptop i5 sin GPU.
- **¿Por qué no dependen de APIs en la nube?**  
  Privacidad física (cero video subido a internet), costo operativo marginal cero (sin pagar tokens por fotograma), latencia estable `< 2s` y resiliencia total si falla el Wi-Fi del recinto o planta industrial.
- **¿Cómo escala a 25+ estaciones corporativas?**  
  El esquema relacional ya usa SQLModel/SQLAlchemy con `data_scope`, migrable a PostgreSQL/Supabase cambiando únicamente `DATABASE_URL` y sincronizando lotes JSON por estación cuando haya red corporativa.

---

## 4. Plan de Contingencia Rápida (*Fallback Matrix*)

| Contingencia en Vivo | Síntoma | Acción de Recuperación (< 15 segundos) |
| :--- | :--- | :--- |
| **Fallo de webcam o luz extrema del recinto** | Cámara no abre o confianza cae | Reiniciar con `.\scripts\dev\start_local.ps1 -Mock` y usar la barra discreta de escenarios en `/kiosk`, declarando transparentemente el uso del simulador reproducible. |
| **Wi-Fi del recinto bloquea tráfico LAN al móvil** | El celular no abre el QR | Pulsar el enlace directo **"Abrir enlace de reclamo"** en la tarjeta QR del Kiosco (o abrir en vista móvil del navegador). |
| **Audio del salón saturado o navegador silencia voz** | No se escucha Web Speech API | Pulsar **"Activar guía por voz"** en la barra superior (desbloquea chime + voz) o continuar con la señalización visual de alto contraste y formas geométricas WCAG. |
| **Base de datos con ensayos previos** | Métricas con residuos de prueba | Pulsar **"Reset Demo"** (limpia solo `is_demo=True` + prototipos demo, preservando datos reales intactos) o **"Limpiar Todo"** antes de subir al escenario. |
