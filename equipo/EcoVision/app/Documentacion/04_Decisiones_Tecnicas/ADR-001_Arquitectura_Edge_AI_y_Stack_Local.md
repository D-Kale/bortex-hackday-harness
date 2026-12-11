# ADR-001: Arquitectura Edge AI Monolítica-Local y Stack Sin Infraestructura Pesada

- **Fecha:** 2026-12-09
- **Estado:** Aprobado (Línea Base Fase 0)
- **Reglas asociadas:** Reglas 6, 7, 8 y 10

## 1. Problema que Resuelve
EcoVision debe ejecutarse de forma 100% autónoma y fluida durante una demostración en vivo sin acceso a internet, sobre una laptop con **Intel Core i5-1135G7 (4C/8T), 16 GB RAM y sin GPU dedicada**. El uso de microservicios distribuidos, Docker Desktop en Windows (WSL2), Redis o colas externas incrementaría el consumo de RAM, la latencia de arranque y el riesgo de fallos de red/puertos el día del Hackday.

## 2. Decisión
Adoptar una arquitectura **local desacoplada en dos procesos**:
1. **Backend Python 3.11+ (FastAPI + Uvicorn + SQLModel + SQLite WAL + Ultralytics YOLO/ONNX Runtime + OpenCV)** en puerto `8000`.
2. **Frontend Next.js (React + TypeScript + Tailwind CSS)** en puerto `3000`.

Se descartan Docker, Redis, Celery, Kafka y APIs cloud de inferencia. SQLite opera con modo `WAL` y modelos SQLModel compatibles con PostgreSQL/Supabase mediante variable `DATABASE_URL`.

## 3. Alternativas Evaluadas
- **Microservicios + Docker Compose + PostgreSQL + Redis:** Rechazada por violar Regla 7 y consumir 2–4 GB extra de RAM en Windows + WSL2, además de complicar el acceso a la webcam USB en Windows dentro de contenedores.
- **Inferencia en navegador (ONNX Web / TensorFlow.js):** Rechazada porque dificulta el recorte seguro en servidor para *Active Learning*, duplica la carga en el hilo principal del navegador junto a Canvas/Web Speech y restringe optimizaciones nativas CPU/OpenCV.

## 4. Ventajas y Desventajas
- **Ventajas:** Arranque en <5 segundos, acceso directo y estable a la webcam en Windows vía OpenCV (`CAP_DSHOW`), cero dependencia de internet, fácil depuración y portabilidad directa de SQLite a PostgreSQL.
- **Desventajas:** Escalabilidad horizontal limitada a una sola instancia por estación (totalmente adecuado para una estación Edge AI).

## 5. Impacto en CPU y RAM
- **CPU:** ~25–45% en operación continua (`OMP_NUM_THREADS=4`, 6–8 FPS), dejando holgura para Next.js y Chromium.
- **RAM:** ~700 MB – 1.2 GB backend + ~600 MB – 1.0 GB navegador/Next.js (< 15% de los 16 GB disponibles).
