# ADR-006: Selección Explícita de Python 3.11 para el Entorno Backend Edge AI

- **Fecha:** 2026-12-09
- **Estado:** Aprobado (Fase 01)
- **Reglas asociadas:** Reglas 6, 8 y 10

## 1. Problema que Resuelve
En el equipo local de desarrollo existen instaladas dos versiones de Python (`Python 3.14.7` por defecto y `Python 3.11.9`). El ecosistema de Visión Artificial en CPU sobre Windows (`torch`, `ultralytics`, `onnxruntime`, `opencv-python`) publica y estabiliza sus *wheels* precompilados principalmente sobre Python 3.11–3.12; usar Python 3.14 como intérprete por defecto conlleva alto riesgo de fallos de compilación C/C++ nativos al iniciar la Fase 2.

## 2. Decisión
Fijar **Python 3.11 (`py -3.11`)** de forma explícita para el entorno virtual `backend/.venv` y documentar este requisito en `README.md`.

## 3. Alternativas Evaluadas
- **Usar Python 3.14 por defecto:** Rechazada por alto riesgo de incompatibilidad de *wheels* binarios de PyTorch/ONNX Runtime en Windows.
- **Instalar Conda/Miniconda:** Rechazada por añadir complejidad innecesaria teniendo `py -3.11` ya instalado nativamente.

## 4. Ventajas y Desventajas
- **Ventajas:** Instalación rápida 100% mediante *wheels* precompilados en Windows (confirmado con FastAPI, SQLModel, SQLAlchemy, Pydantic y Uvicorn en < 30s) y máxima estabilidad para Fase 2.
- **Desventajas:** Al activar o recrear el entorno en esta máquina debe invocarse `py -3.11 -m venv backend\.venv` en lugar de `python -m venv`.

## 5. Impacto en CPU y RAM
- **CPU / RAM:** Neutro en ejecución; reduce significativamente tiempo de compilación y riesgo de instalación fallida en Fase 2.
