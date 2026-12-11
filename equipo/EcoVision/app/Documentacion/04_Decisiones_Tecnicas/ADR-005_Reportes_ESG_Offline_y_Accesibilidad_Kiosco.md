# ADR-005: Motor PDF Offline (`ReportLab`), QR Local SVG y Accesibilidad Inclusiva en Kiosco

- **Fecha:** 2026-12-09
- **Estado:** Aprobado (Línea Base Fase 0)
- **Reglas asociadas:** Reglas 6, 8, 10 y 11

## 1. Problema que Resuelve
El sistema requiere tres capacidades clave que suelen fallar en Windows sin conexión a internet si se eligen librerías inadecuadas:
1. Generación de reportes ESG ejecutivos en **PDF** en 1 clic.
2. Generación de **códigos QR dinámicos** en el Kiosco sin consumir APIs web externas.
3. **Accesibilidad inclusiva** (<2s de comprensión, daltonismo, síntesis de voz sin solapamiento y tipografía sin Google Fonts remotos).

## 2. Decisión
1. **Generación de PDF en Backend con `ReportLab`:** Librería madura, oficial en PyPI, 100% offline y con instalación directa en Windows sin requerir binarios nativos de GTK/Cairo/Pango ni navegadores headless (Chromium/Playwright). Permite construir tablas ESG limpias, gráficas vectoriales de barras integradas (`reportlab.graphics.charts`) y encabezados/pies de página con sello Real/Demo en < 150 ms.
2. **Generación de QR 100% Local en Frontend con `qrcode.react` (SVG inline):** Renderiza códigos QR nítidos sin depender de conexión a internet ni servicios externos, construyendo la URL desde `NEXT_PUBLIC_PUBLIC_QR_ORIGIN + qr_claim_path`.
3. **Tipografía e Iconos Offline:** Utilizar stack tipográfico de sistema / fuentes locales empaquetadas en el build de Next.js (evitando peticiones en tiempo de ejecución a `fonts.googleapis.com`) e iconos `lucide-react` + SVGs geométricos propios (`BinShapeIcon.tsx`).
4. **Controlador de Voz Web Speech API (`frontend/src/lib/speech.ts`):** Wrapper tipado sobre `window.speechSynthesis` con voz `es-MX`/`es-ES`, cancelación de cola (`cancel()`) al cambiar instrucción, ventana anti-repetición de `3.5s` por firma de mensaje y botón persistente *Mute/Unmute*.

## 3. Alternativas Evaluadas
- **`WeasyPrint`:** Requiere librerías GTK/Pango/Cairo en Windows, frecuente fuente de fallos de instalación y entorno. Descartada.
- **`Playwright/Puppeteer` para imprimir HTML a PDF:** Consume 300–500 MB extra de RAM y añade latencia de varios segundos por clic. Descartada.
- **API externa de QR (`api.qrserver.com`):** Viola la Regla 8 (ejecución 100% offline). Descartada.

## 4. Ventajas y Desventajas
- **Ventajas:** Instalación trivial en Windows (`pip install reportlab`), generación instantánea (< 150 ms), funcionamiento garantizado en Modo Avión, y cumplimiento integral de WCAG AA/AAA y daltonismo.
- **Desventajas:** El maquetado de PDF en ReportLab es programático en lugar de CSS, pero al ser un reporte ejecutivo estructurado de 1–2 páginas resulta limpio, determinista y testeable.

## 5. Impacto en CPU y RAM
- **CPU / RAM:** ReportLab usa < 25 MB transitorios durante los ~100 ms de generación del PDF; `qrcode.react` y Web Speech API tienen impacto despreciable en el navegador.
