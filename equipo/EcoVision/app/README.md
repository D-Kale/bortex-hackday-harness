# EcoVision (SortData)

**Estación Inteligente Edge AI de Clasificación Asistida y Analítica de Residuos** — Hackday BorTex 2026 (Reto 02 — Categoría DATA).

EcoVision convierte cada residuo desechado frente a una cámara en un dato estructurado de sostenibilidad, operando **100% en local (*Edge AI*)** sin depender de internet ni APIs en la nube, optimizado para CPU estándar (`Intel Core i5-1135G7 / 16 GB RAM / sin GPU`).

---

## Arquitectura del Proyecto

| Capa | Ubicación | Stack |
| :--- | :--- | :--- |
| **Fuente Única de Verdad (SSOT)** | `backend/config/waste_rules.json` | Taxonomía de 5 categorías, accesibilidad WCAG + formas geométricas, pesos estimados, factores de CO₂, micro-educación y mapeos YOLO. |
| **Motor de Visión Edge AI** | `backend/app/vision/` | Pipeline Híbrido ONNX Runtime CPU (`ADR-007`): Localizador `YOLO11-Waste` (`MIT`, `320px`) + Especialista de Materiales `SigLIP2 FP32` (`Apache-2.0`, caché asíncrona `450 ms`, `84.85%` precisión empírica en confirmados `>=60%`, `0` FP en webcam) + Tracker multi-objeto `1.5s` + `VISION_MOCK_MODE`. |
| **Backend & Analítica DATA** | `backend/app/` | Python 3.11 · FastAPI · SQLModel · SQLite WAL (compatible PostgreSQL/Supabase) · ReportLab PDF + CSV BOM offline. |
| **Frontend (3 Vistas)** | `frontend/src/` | Next.js 16 (App Router) · TypeScript estricto · Tailwind CSS 4 · Web Speech API · QR SVG local (`qrcode.react`) · Gráficas SVG nativas offline. |
| **Documentación y Gobierno** | `Documentacion/`, `Fases de implementacion/` | Plan Maestro, Arquitectura, 7 ADRs, Estrategia QA/Visión con métricas empíricas, Guión Demo e Informes de Cierre Fases 0–5. |

---

## Instalación Inicial (Windows)

### 1. Variables de entorno
Copia `.env.example` a `.env` según necesidad (nunca subas `.env` a Git).
- Para usar tu webcam física: `VISION_MOCK_MODE=false`.
- Para probar o presentar sin webcam: `VISION_MOCK_MODE=true`.
- Para escanear códigos QR desde un celular en la misma red local/hotspot: fija `NEXT_PUBLIC_PUBLIC_QR_ORIGIN=http://<IP_LAN_LAPTOP>:3000` en `frontend/.env.local`.

### 2. Backend (Python 3.11 — CPU-only)
> Ver `Documentacion/04_Decisiones_Tecnicas/ADR-006_Seleccion_Runtime_Python_3_11.md`: usa explícitamente **Python 3.11** y el índice PyTorch CPU para evitar descargas CUDA innecesarias.

```powershell
cd backend
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements.txt
```

### 3. Frontend (Node.js 20+)
```powershell
cd frontend
npm install
npm run build
```

---

## Arranque en 1 Comando (Listo para Demo Offline)

Desde la raíz del repositorio:

```powershell
# Con cámara real (producción compilada — recomendada para Hackday)
.\scripts\dev\start_local.ps1

# En modo simulador determinista sin webcam
.\scripts\dev\start_local.ps1 -Mock

# En modo desarrollo con recarga en caliente
.\scripts\dev\start_local.ps1 -Mock -Dev
```

Rutas locales:
- **Portal de inicio:** `http://localhost:3000`
- **Modo Kiosco (Front-facing <2s):** `http://localhost:3000/kiosk`
- **Dashboard DATA (Back-facing):** `http://localhost:3000/dashboard`
- **Eco-Puntos QR (Móvil):** `http://localhost:3000/claim/<token>`
- **Salud y métricas API:** `http://127.0.0.1:8000/api/health`

---

## Pruebas, Benchmark y Herramientas de Visión

```powershell
# Suite completa backend (29 tests: SSOT, DB, Fusión Híbrida, Tracker 1.5s, Privacy Crop, Bins/ETA, ESG PDF/CSV, QR, Demo)
cd backend
.\.venv\Scripts\python.exe -m pytest -v

# Verificación estática y build de producción frontend
cd ..\frontend
npx tsc --noEmit
npm run lint
npm run build

# Construir modelos ONNX 100% offline (Etapa 1 YOLO11-Waste + Etapa 2 SigLIP2 FP32) y evaluar precisión empírica
cd ..
.\backend\.venv\Scripts\python.exe scripts\vision\build_precision_models.py --imgsz 320
.\backend\.venv\Scripts\python.exe scripts\vision\evaluate_precision.py --per-class 60 --imgsz 320
.\backend\.venv\Scripts\python.exe scripts\vision\calibrate_local_webcam.py
```

---

## Gobierno y Guión de Demostración
- Reglamento obligatorio: `reglamento_ecovision.md`
- Contexto del reto (9 valores agregados): `contexto_del_proyecto_ecovision.md`
- Arquitectura y contratos: `Documentacion/01_Arquitectura/ARQUITECTURA_INICIAL.md`
- Guión de 4 minutos y plan B del Hackday: `Documentacion/06_Calidad_Operacion_y_Demo/GUION_DEMO_Y_RESILIENCIA_HACKDAY.md`
