# Diseño e Interfaces — Equipo EcoVision (SortData)

## Sistema Visual (100% Offline, sin dependencias externas)
- **Dual Glass v2.0:**
  - *Modo Claro Ejecutivo* (`/` y `/dashboard`): lienzo `#F2F6FA`, tarjetas Bento Glass translúcidas, texto `#0F172A`, acento esmeralda `#10B981`.
  - *Modo Oscuro Hardware* (`/kiosk`, `/simulation`, `/claim`): lienzo oscuro `#090E17` / verde bosque profundo `#05130E` con alto contraste WCAG AA/AAA.
- **Accesibilidad Inclusiva para Daltonismo (WCAG — Color + Forma Geométrica Única):**
  - `●` Círculo Azul (`#2563EB`) → Plástico PET
  - `▲` Triángulo Amarillo (`#EAB308`) → Metales y Latas
  - `■` Cuadrado Celeste (`#38BDF8`) → Papel y Cartón
  - `⬡` Hexágono Verde (`#16A34A`) → Orgánico
  - `◆` Rombo Gris Pizarra (`#475569`) → No Reciclable

## Inventario de Capturas y Renders

| Archivo | Vista / Módulo | Qué demuestra |
| :--- | :--- | :--- |
| `01-portal-home.png` | Portal Ejecutivo (`/`) | Métricas 24h en vivo, estado del motor IA local, 5 contenedores WCAG y tarjetas de acceso a Kiosco, Dashboard y Robot 3D |
| `02-kiosco-hud-pet.png` | Kiosco en Vivo (`/kiosk`) | Bounding box HUD en tiempo real, instrucción visual inclusiva (`● Plástico PET`), peso/CO₂ y Eco-Puntos |
| `03-kiosco-multiobjeto.png` | Kiosco Multi-Objeto (`/kiosk`) | Detección simultánea de múltiples residuos e intercepción de contaminantes no reciclables |
| `04-dashboard-data-esg.png` | Dashboard DATA & ESG (`/dashboard`) | KPIs, equivalencias EPA, alertas predictivas de llenado (`>=80%` con ETA), decisiones prescriptivas y exportación ESG |
| `05-gemelo-robotico-3d.png` | Gemelo Digital 3D (`/simulation`) | Máquina clasificadora 6-DOF en Three.js offline sincronizada por WebSocket con telemetría angular `J1..J6` |
| `06-render-maquina-isometrica.png` | Render Blender 5.2 (Isométrica) | Estación robótica completa: chasis modular, banda con 16 listones, pórtico multi-cámara, brazo 6-DOF y 5 contenedores |
| `07-render-maquina-frontal.png` | Render Blender 5.2 (Frontal) | Alineación frontal del brazo robótico con los 5 contenedores inteligentes con relieves geométricos WCAG |
| `08-render-brazo-6dof.png` | Render Blender 5.2 (Detalle Brazo) | Detalle mecánico de articulaciones `J1..J6`, pinza neumática paralela, ventosa auxiliar y torreta industrial |
