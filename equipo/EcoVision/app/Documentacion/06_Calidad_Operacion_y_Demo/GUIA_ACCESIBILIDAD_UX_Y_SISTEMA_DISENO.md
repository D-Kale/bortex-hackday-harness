# Guía de Accesibilidad, UX y Sistema de Diseño
## EcoVision (SortData)

> **Reglas aplicables:** Reglas 7, 8 y 11 de `reglamento_ecovision.md`

---

## 1. Principio Rector de Experiencia

EcoVision atiende **tres contextos de uso radicalmente distintos**, por lo que cada vista tiene una ergonomía diseñada específicamente para su audiencia:

| Vista | Audiencia | Tiempo de Lectura Objetivo | Prioridad Visual |
| :--- | :--- | :---: | :--- |
| **`/kiosk`** | Usuario frente a los contenedores con basura en la mano | **< 2 segundos** | Contraste extremo, forma geométrica gigante, instrucción en 1 frase, voz inmediata. |
| **`/dashboard`** | Jurado DATA, equipo de sostenibilidad y personal de limpieza | Escaneo ejecutivo en **< 10 segundos** | Claridad analítica, trazabilidad Real vs. Demo, alertas accionables de llenado y descarga ESG 1 clic. |
| **`/claim/[token]`** | Usuario en su teléfono móvil tras escanear el QR | **< 5 segundos** | Mobile-first (360px+), feedback inmediato de Eco-Puntos y CO₂ ahorrado, botón de 1 toque. |

---

## 2. Sistema de Accesibilidad para Daltonismo (Regla 11)

**Regla inviolable:** Ningún contenedor puede identificarse únicamente por color. Cada categoría se presenta SIEMPRE con la tríada **`Color de Alto Contraste WCAG` + `Forma Geométrica SVG Exclusiva` + `Nombre Explícito del Contenedor`**, obtenidos dinámicamente de `waste_rules.json`:

| Categoría | Color Principal | Texto sobre Color | Contraste WCAG | Forma Geométrica Exclusiva | Etiqueta Explícita |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **Plástico PET** | `#1D4ED8` (Azul profundo) | `#FFFFFF` | ~6.7:1 (AA+) | **Círculo** (`circle`) | Contenedor Azul — Plástico PET |
| **Metales y Latas** | `#FACC15` (Amarillo brillante) | `#111827` | >12.0:1 (AAA) | **Triángulo** (`triangle`) | Contenedor Amarillo — Metales y Latas |
| **Papel y Cartón** | `#38BDF8` (Celeste claro) | `#0C4A6E` | >8.1:1 (AAA) | **Cuadrado** (`square`) | Contenedor Celeste — Papel y Cartón |
| **Orgánico** | `#15803D` (Verde bosque) | `#FFFFFF` | ~5.1:1 (AA) | **Hexágono** (`hexagon`) | Contenedor Verde — Orgánico |
| **No Reciclable** | `#374151` (Gris carbón) | `#FFFFFF` | >10.0:1 (AAA) | **Rombo con X** (`diamond`) | Contenedor Gris — No Reciclable |

> **Nota sobre distinción Azul vs. Celeste bajo daltonismo (deuteranopía/protanopía/tritanopía):** Además de formas geométricas diferentes (Círculo vs. Cuadrado), Plástico PET usa un tono oscuro (`#1D4ED8`, texto blanco) mientras Papel/Cartón usa un tono luminoso (`#38BDF8`, texto marino oscuro), garantizando diferenciación inmediata incluso en escala de grises pura.

---

## 3. Arquitectura de Layouts del Modo Kiosco (`/kiosk`)

### 3.1 Estado `idle` (En espera)
- Video en vivo a la izquierda (55–60% del ancho en desktop/pantalla kiosco) con marco limpio de encuadre.
- Panel derecho con invitación breve ("Acerca un residuo a la cámara"), leyenda compacta de los 5 contenedores (color + forma), selector rápido de equipo/área y contador de racha actual.

### 3.2 Estado `scanning` / `stabilizing` (1 objeto)
- Overlay `<canvas>` sobre el video con caja delimitadora del color de la categoría, badge `#1` con la forma geométrica, porcentaje de confianza y barra radial/lineal de estabilización (`0% -> 100%` en `1.5s`).
- Panel derecho completamente teñido/enmarcado con el color de alto contraste del contenedor, **forma geométrica gigante (`>= 96px`)**, nombre del contenedor en tipografía display (`>= 36px`), confianza, micro-consejo contextual y botón secundario *"¿Error? Corregir"*.

### 3.3 Estado Multi-Objeto Simultáneo (`distinct_categories_count >= 2`)
- En el video, cada objeto lleva una etiqueta numerada inequívoca (`#1`, `#2`, hasta `#4`) enlazada por color y forma.
- El panel derecho se divide automáticamente en **tarjetas separadas (Split View 2 columnas o grid 2x2)** mostrando:
  - Tarjeta `#1`: Color + Forma + Contenedor del objeto 1 + micro-consejo.
  - Tarjeta `#2`: Color + Forma + Contenedor del objeto 2 + micro-consejo.
- Cada tarjeta incluye su propio botón compacto *"Corregir #N"* para enviar exactamente el recorte de esa bounding box a *Active Learning*.

### 3.4 Estado `low_confidence` (`confianza < 60%`)
- Fondo ámbar neutro de advertencia (no confunde con un reciclable confirmado).
- Mensaje claro: **"Objeto dudoso (XX%) — Gira el residuo para mejor lectura"**.
- Dos acciones de un toque para evitar contaminación cruzada:
  1. **"Enviar a No Reciclable (Evitar contaminación)"** → Registra `is_contamination_prevented = true` (`low_confidence_redirected`).
  2. **"¿Error? Corregir categoría"** → Abre modal de selección de las 5 clases y guarda el recorte en *Active Learning*.

### 3.5 Estado `confirmed` (Post-estabilización `1.5s`)
- Confirmación visual instantánea ("¡Registrado! +XX Eco-Puntos · XXg CO₂ evitados").
- Tarjeta con **QR SVG generado localmente** para escanear desde el móvil (`/claim/[token]`) + enlace/código rápido de prueba local.
- Racha actualizada y temporizador visual de cooldown (`3.0s`) listo para el siguiente residuo.

---

## 4. Diseño de Guía por Voz (Web Speech API — Regla 11)

1. **Idioma:** Selecciona la mejor voz local en español disponible (`es-MX`, `es-ES`, `es-419` o cualquier `es-*`).
2. **Control anti-solapamiento:**
   - Antes de emitir un nuevo anuncio, ejecuta `window.speechSynthesis.cancel()`.
   - Mantiene una firma de último mensaje (`lastSignature = sortedCategoryIds.join("|")`) y `lastSpokenAt`: si la misma firma se repite en menos de `3.5s`, se suprime el audio duplicado.
3. **Locución multi-objeto:** Combina las instrucciones en una sola frase corta y natural: *"Detectados dos residuos. Uno: Lata al contenedor amarillo triángulo. Dos: No reciclable al contenedor gris rombo."*
4. **Control visible de usuario:** Botón de alto contraste **Silenciar / Activar Voz** siempre visible en la barra superior del Kiosco (`aria-pressed`), acompañado de un banner discreto si el navegador requiere un primer clic para desbloquear audio.

---

## 5. Resiliencia Visual Offline (Regla 8)

- **Fuentes:** Uso exclusivo de fuentes del sistema de alta legibilidad (`Inter` local si se incluye o stack `system-ui, -apple-system, "Segoe UI", Roboto, sans-serif` + monospace de sistema para cifras tabulares `tabular-nums`). Prohibidas peticiones en runtime a CDNs externos.
- **Gráficas Dashboard:** Librería cliente ligera bundleada localmente (`recharts` o SVG responsive nativo) sin llamadas externas.
- **Estados degradados elegantes:** Indicadores claros si la cámara física no está disponible (invitando a activar `VISION_MOCK_MODE=true` o reconectar USB) o si el WebSocket está reconectando.
