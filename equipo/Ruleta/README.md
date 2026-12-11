# REBORN — Equipo Ruleta (Reto 02 · Hackday BorTex 2026)

> **Escanea, clasifica y transforma.**  
> Sistema inteligente en tiempo real que convierte hasta **6 teléfonos simultáneos** en cámaras de visión artificial (**YOLO-World v2 + CLIP ViT-B/32**) conectadas a una **banda transportadora 3D con desviador motorizado de 1 eje y 4 carriles de clasificación** (Esquema A), fichas educativas interactivas y panel de impacto sostenible.

## Integrantes — Equipo Ruleta
1. **Abdías Natanael López Rocha**
2. **Scarlett Valentina Cerna González**
3. **Ileana Mishell Ruiz Bello**
4. **Junieth Lucresia Soza Gutiérrez**

## Por qué Banda de 4 Carriles en lugar de Brazo Robótico
Al evaluar costos reales de fabricación, sustituimos el brazo robótico de 4 GDL + pinza (**$1,187.95**) por una **banda transportadora con desviador giratorio de 1 solo motor y 4 carriles inclinados** (**$815.35**), logrando un **ahorro del 31.4% (-$372.60)**, **-40% menos horas de ensamblaje** y mayor velocidad continua. El desglose completo está en [`diseno/Presupuesto_REBORN_Banda_4_Carriles.xlsx`](diseno/Presupuesto_REBORN_Banda_4_Carriles.xlsx).

## Estructura de esta entrega
- [`CHECKLIST.md`](CHECKLIST.md) — Documento oficial de evaluación (Gate 0, métricas reales, hitos, Chaos Engineering y firmas).
- [`diseno/`](diseno/) — Logo oficial **REBORN**, guía de color y tipografía, presupuesto comparativo Excel y capturas de interfaz.
- [`app/`](app/) — Código completo de **REBORN** (`main.py`, backend FastAPI/WebSockets + visión YOLO-World/CLIP + frontend Three.js 3D + app móvil escáner).

## Cómo ejecutar localmente (`equipo/Ruleta/app/`)
```powershell
cd equipo/Ruleta/app
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
# (Opcional GPU NVIDIA: instalar PyTorch con CUDA según tu driver)
.\.venv\Scripts\python.exe main.py
```

Al iniciar:
1. Carga **YOLO-World (`yolov8s-worldv2.pt`)** + refinador **CLIP ViT-B/32** (se descargan automáticamente al primer arranque si no existen localmente).
2. Abre `http://localhost:8000` (Dashboard 3D REBORN) y levanta túnel HTTPS automático con `cloudflared` + QR para conectar hasta **6 teléfonos simultáneos** en `/cam`.
3. Haz clic en cualquier contenedor 3D (o tarjeta inferior) para abrir su **ficha educativa interactiva** (*qué sí va, qué no va, preparación e impacto*).
4. **Atajos offline de respaldo (teclas `1–4`):** `1` Orgánico · `2` Plástico · `3` Papel · `4` Vidrio / Otros.
