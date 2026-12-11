# Plan de Implementación — Fase 04: Frontend Modo Kiosco (`/kiosk`), Accesibilidad y Vista QR (`/claim/[token]`)
## EcoVision (SortData)

> **Fase:** 04 de 05  
> **Prerrequisito:** Aprobación humana expresa del informe de cierre de Fase 03  
> **Documentos de referencia:** `ARQUITECTURA_INICIAL.md`, `GUIA_ACCESIBILIDAD_UX_Y_SISTEMA_DISENO.md`, `ADR-002`, `ADR-005`

---

## 1. Identificación y Objetivo de la Fase

- **Nombre:** Interfaz Front-Facing Modo Kiosco (Lectura <2s, Multi-Objeto, Voz, Daltonismo, Active Learning) y Experiencia Móvil Eco-Puntos QR.
- **Objetivo principal:** Construir la experiencia de usuario final en `/kiosk` y `/claim/[token]` completamente impulsada por `GET /api/config/waste-rules` (SSOT), optimizada para comprensión en menos de 2 segundos, 100% inclusiva para daltonismo (color WCAG + forma geométrica SVG + texto explícito), con guía por voz en español sin solapamiento, detección multi-objeto dividida, flujo de baja confianza (`<60%`) + corrección *Active Learning*, QR generado 100% offline y reconexión resiliente ante cortes de cámara o WebSocket.

---

## 2. Alcance, Tareas y Subtareas en Orden de Ejecución

### T4.1 — Dependencias Offline Frontend y Componentes Accesibles Compartidos
- [ ] Instalar `qrcode.react` en `frontend/` para generación de códigos QR SVG 100% locales sin servicios externos (ADR-005).
- [ ] Crear `frontend/src/components/shared/BinShapeIcon.tsx`: renderiza SVGs geométricos nítidos y de alto contraste (`circle`, `triangle`, `square`, `hexagon`, `diamond` con X interior) parametrizados por tamaño y color, con atributos `aria-label` accesibles.
- [ ] Crear `frontend/src/components/shared/ConnectionBadge.tsx` (estado en vivo: Conectado / Reconectando / Modo Mock / Cámara sin señal).
- [ ] Crear `frontend/src/lib/ws.ts` (`ReconnectingWebSocket` con backoff exponencial `1s -> 2s -> 4s -> máx 8s`, heartbeat `ping/pong` cada `15s` y limpieza garantizada en unmount).

### T4.2 — Motor de Guía por Voz Web Speech API sin Solapamiento (Regla 11)
- [ ] Implementar `frontend/src/lib/speech.ts` (`EcoSpeechController`):
  - Selecciona voz local en español (`es-MX` → `es-ES` → cualquier `es-*`).
  - Deduplicación por firma de categorías (`sortedCategoryIds.join("|")`) con cooldown mínimo de `3.5s` y cancelación inmediata de cola (`window.speechSynthesis.cancel()`) ante nueva instrucción para evitar solapamientos.
  - Redacta mensajes naturales para detección simple (leído de `voice_instruction_es` en `waste_rules.json`), multi-objeto ("Detectados 2 residuos: uno, ...; dos, ...") e incertidumbre ("Objeto dudoso, por favor gíralo frente a la cámara").
  - Persiste estado `muted` en `localStorage` y gestiona desbloqueo inicial por interacción de usuario sin lanzar excepciones si el navegador no soporta `speechSynthesis`.

### T4.3 — Hook de Kiosco (`useKioskSocket`) y Overlay Vectorial Multi-Objeto
- [ ] Implementar `frontend/src/hooks/useKioskSocket.ts`: conecta a `WS /ws/kiosk`, mantiene estado tipado (`frameTelemetry`, `lastConfirmedBatch`, `connectionStatus`, `activeTeamCode`) y expone comandos `selectTeam(teamCode)` y `triggerMockScenario(scenario)`.
- [ ] Implementar `frontend/src/components/kiosk/VideoOverlayCanvas.tsx`:
  - Muestra `<img src="${API_BASE}/api/vision/stream">` con manejo de error/reconexión si se interrumpe la señal.
  - Superpone `<canvas>` sincronizado con `ResizeObserver` dibujando por cada elemento en `detections[]`:
    - Caja delimitadora gruesa en `color_hex` del contenedor.
    - Insignia numerada (`#1`, `#2`, `#3`, `#4`) con forma geométrica, etiqueta corta y porcentaje de confianza.
    - Barra de progreso de estabilización `1.5s` integrada sobre el borde inferior de la caja (o contorno ámbar punteado si `is_low_confidence`).

### T4.4 — Panel de Instrucciones <2s (Simple + Multi-Objeto Split + Micro-Educación + Incertidumbre)
- [ ] Implementar `frontend/src/components/kiosk/DisposalInstructionPanel.tsx`:
  - **Estado `idle`:** Invitación clara, leyenda de las 5 parejas (Color + Forma + Nombre) y racha del equipo activo.
  - **1 categoría detectada:** Tarjeta de pantalla completa en panel derecho con fondo/borde de alto contraste, `BinShapeIcon` de `96px+`, nombre gigante del contenedor, barra de progreso `1.5s`, micro-consejo contextual rotativo (`micro_tips_es`) y aviso de contaminación (`contamination_warning_es`), más botón *"¿Error? Corregir"*.
  - **Multi-objeto (`distinct_categories_count >= 2`):** Cambia automáticamente a **Split View** (2 columnas o grid 2x2) con tarjetas diferenciadas `#1`, `#2`, ..., cada una con su color, forma geométrica, micro-consejo y botón individual *"Corregir #N"*.
- [ ] Implementar `frontend/src/components/kiosk/UncertaintyCard.tsx` para estado `low_confidence` (`< 60%`):
  - Solicita girar el objeto y ofrece dos botones de 1 toque: **"Enviar a No Reciclable (Evitar contaminación)"** (`POST /api/events/manual` con `is_contamination_prevented=true`) y **"¿Error? Corregir categoría"**.

### T4.5 — Modal de Aprendizaje Activo (*"¿Error? Corregir"*), Barra de Control y Tarjeta QR
- [ ] Implementar `frontend/src/components/kiosk/CorrectionModal.tsx`: permite seleccionar en 1 toque la categoría correcta entre las 5 (mostrando color + forma + nombre), añadir nota breve opcional y enviar `POST /api/active-learning/correct` con el `bbox` exacto del objeto y `event_id`/`track_id`, mostrando confirmación inmediata ("¡Gracias! Recorte guardado para mejorar EcoVision").
- [ ] Implementar `frontend/src/components/kiosk/VoiceControlBar.tsx`: botón prominente **Silenciar / Activar Voz**, selector rápido de Equipo/Área (cargado de `GET /api/teams`), insignia de racha, enlace directo a `/dashboard` y control discreto de escenarios solo visible cuando el backend reporta `vision_mode === "mock"`.
- [ ] Implementar `frontend/src/components/kiosk/QrRewardCard.tsx`: al recibir `batch_confirmed`, muestra los puntos ganados, gramos de $CO_2$ evitados (con etiqueta "estimado"), código **QR SVG local** apuntando a `${NEXT_PUBLIC_PUBLIC_QR_ORIGIN}${qr_claim_path}` y enlace de vista rápida para demos sin red LAN.
- [ ] Ensamblar la página completa `frontend/src/app/kiosk/page.tsx`.

### T4.6 — Vista Móvil de Eco-Puntos QR (`/claim/[token]`)
- [ ] Implementar `frontend/src/app/claim/[token]/page.tsx` (diseño *mobile-first* 360px+):
  - Consulta `GET /api/claim/{token}` mostrando estado de carga, error claro si el token no existe o expiró, y resumen visual de los residuos clasificados (con `BinShapeIcon`), Eco-Puntos ganados y $CO_2$ evitado estimado.
  - Permite confirmar el equipo/área y opcionalmente ingresar alias breve, enviando `POST /api/claim/{token}`.
  - Maneja elegantemente estado `claimed=true` (reclamo ya realizado) mostrando el ranking actualizado del equipo.

### T4.7 — Pruebas, Verificación de Accesibilidad, Documentación y Cierre
- [ ] Ejecutar verificación estática y build: `npx tsc --noEmit`, `npm run lint`, `npm run build`.
- [ ] Ejecutar verificación funcional contra backend en `VISION_MOCK_MODE=true` probando todos los escenarios: `idle`, `single_pet`, `multi_can_napkin`, `low_confidence`, corrección *Active Learning*, voz + Mute y flujo completo `/kiosk` → `/claim/[token]`.
- [ ] Ejecutar auditoría de accesibilidad (contraste WCAG, formas geométricas sin depender de color, desconexión y reconexión del backend).
- [ ] Generar `Documentacion/05_Informes_de_Fases/INFORME_FASE_04.md`, commits atómicos + `git push` y esperar aprobación para Fase 5.

---

## 3. Archivos, Endpoints y Módulos Involucrados

- **Frontend nuevo/modificado:**
  - `frontend/src/lib/{ws.ts, speech.ts}`
  - `frontend/src/hooks/useKioskSocket.ts`
  - `frontend/src/components/shared/{BinShapeIcon.tsx, ConnectionBadge.tsx}`
  - `frontend/src/components/kiosk/{VideoOverlayCanvas.tsx, DisposalInstructionPanel.tsx, UncertaintyCard.tsx, CorrectionModal.tsx, QrRewardCard.tsx, VoiceControlBar.tsx}`
  - `frontend/src/app/kiosk/page.tsx`
  - `frontend/src/app/claim/[token]/page.tsx`
- **Endpoints consumidos:** `GET /api/config/waste-rules`, `GET /api/vision/stream`, `WS /ws/kiosk`, `POST /api/vision/mock/scenario`, `POST /api/events/manual`, `POST /api/active-learning/correct`, `GET /api/teams`, `GET /api/claim/{token}`, `POST /api/claim/{token}`

---

## 4. Pruebas Previstas y Criterios de Aceptación (*Definition of Done*)

### Pruebas y Verificaciones Obligatorias
1. `npx tsc --noEmit` (0 errores, 0 `any`), `npm run lint` (0 errores) y `npm run build` exitoso.
2. **Prueba Multi-Objeto:** Activar escenario `multi_can_napkin` y verificar 2 cajas numeradas (`#1`, `#2`) en `<canvas>` + 2 tarjetas separadas con colores y formas distintas (Triángulo amarillo + Rombo gris) + confirmación de 1 lote con 1 QR.
3. **Prueba Baja Confianza y Active Learning:** Activar `low_confidence`, probar redirección a No Reciclable y probar *"¿Error? Corregir"* verificando que se crea el registro y crop en backend.
4. **Prueba Voz y Daltonismo:** Confirmar que no hay solapamiento de locuciones en 5 segundos de detección continua, que el botón *Mute* silencia de inmediato y que todas las categorías muestran forma geométrica + nombre explícito.
5. **Prueba Flujo QR:** Abrir `/claim/[token]`, reclamar puntos y verificar que un segundo intento muestra estado "Ya reclamado" sin error fatal.
6. **Prueba Reconexión (QA-12):** Reiniciar el servidor FastAPI con `/kiosk` abierto y verificar recuperación automática del WebSocket.

### Criterios de Aceptación
- [ ] Ninguna constante de categoría, color, forma o consejo está hardcodeada en el frontend.
- [ ] Modo Kiosco legible en <2s, 100% accesible para daltonismo y con voz en español controlable.
- [ ] Multi-objeto, baja confianza, Active Learning y QR `/claim/[token]` operan de extremo a extremo en local sin internet.
- [ ] Informe de cierre de Fase 4 entregado y commits sincronizados.

---

## 5. Riesgos y Plan de Contingencia

| Riesgo | Impacto | Plan de Contingencia |
| :--- | :---: | :--- |
| Navegador bloquea Web Speech API antes del primer clic del usuario | Medio | Mostrar botón visible "Activar guía por voz" al cargar si el navegador bloquea la primera locución; el flujo visual <2s sigue completo sin bloquearse. |
| Desalineación del `<canvas>` overlay cuando cambia el tamaño de ventana o relación de aspecto `4:3` (`640x480`) | Medio | Calcular exactamente el rectángulo de video renderizado (`object-contain` math o contenedor bloqueado `aspect-[4/3]`) para que las cajas `[0..1]` coincidan al píxel con la imagen MJPEG. |
| Voces en español no instaladas en el SO Windows del equipo de prueba | Bajo | Fallback automático a cualquier voz `es` disponible o voz por defecto del navegador, mostrando siempre el texto en pantalla. |
