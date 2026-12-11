# EcoVision — Estación Inteligente de Clasificación y Analítica de Residuos

**EcoVision** es una estación inteligente de clasificación asistida y analítica de residuos diseñada para el **Reto 02 (Categoría DATA)** de Hackday BorTex 2026. Más allá de identificar basura mediante una cámara, el sistema convierte cada objeto desechado en un dato estructurado: guía al usuario en tiempo real hacia el contenedor correcto y alimenta un panel de sostenibilidad para medir y optimizar el impacto ambiental del lugar donde esté instalado.

---

## Flujo de la experiencia

1. **Detección en tiempo real:** El usuario acerca un residuo (botella plástica, lata, papel/cartón, resto orgánico o no reciclable) a una cámara conectada a una pantalla en **Modo Kiosco**.
2. **Clasificación instantánea:** El sistema detecta el objeto en milisegundos, dibuja el recuadro de identificación y determina su categoría y nivel de confianza.
3. **Guía visual y sonora:** La pantalla se ilumina con el color e icono del contenedor correspondiente (azul para plástico, amarillo para metales/latas, celeste para papel/cartón, verde para orgánico y gris para no reciclables), acompañado de una instrucción por voz y un micro-consejo práctico (ej. *"Aplasta la botella"* o *"Si tiene grasa, va en no reciclables"*).
4. **Registro de datos (Telemetría):** Una vez estabilizada la detección (tras 1.5 segundos continuos para evitar conteos duplicados), el sistema registra el evento en la base de datos con fecha, hora, categoría, peso estimado y equivalencia ambiental.

---

## Arquitectura técnica

El sistema está diseñado para operar con baja latencia y de forma autónoma, sin depender de conexión a internet durante la clasificación.

| Capa | Tecnología | Función en el sistema |
| :--- | :--- | :--- |
| **Visión Artificial** | YOLOv8n / YOLOv11n (PyTorch + OpenCV) | Modelos ligeros (*nano*) optimizados para ejecutarse en tiempo real sobre CPU estándar sin requerir GPU dedicada. |
| **Backend & API** | Python + FastAPI | Procesa los eventos de detección vía WebSockets/REST, aplica la lógica anti-duplicados, calcula métricas y genera reportes. |
| **Base de Datos** | SQLite (compatible con PostgreSQL / Supabase) | Almacena el historial de residuos clasificados, métricas de impacto, cola de aprendizaje activo y estado de contenedores. |
| **Interfaz Visual** | Next.js (React) + TypeScript + Tailwind CSS | Divide la aplicación en tres vistas: **Modo Kiosco** (usuario final), **Dashboard DATA** (analítica y administración) y **Vista de Eco-Puntos** (móvil vía QR). |

---

## Cobertura de los subcampos del reto

### 1. Visión Artificial
* **Clases del MVP:** El modelo clasifica 5 categorías principales para priorizar la precisión operativa: Plástico PET, Metales/Latas, Papel/Cartón, Orgánico y No Reciclable.
* **Estrategia de entrenamiento:** Base preentrenada con datasets públicos (como TACO o TrashNet) complementada con *fine-tuning* utilizando fotografías de residuos reales locales capturadas con la misma cámara de despliegue.
* **Manejo de incertidumbre:** Si la confianza de una detección cae por debajo del umbral configurado (60%), la interfaz solicita girar el objeto o permite redirigirlo a revisión manual / no reciclable para evitar contaminar lotes reciclables.

### 2. Interfaz Visual
* **Modo Kiosco (Front-facing):** Diseñado para lectura inmediata (menos de 2 segundos). Combina video en vivo con cajas delimitadoras, indicador gigante del contenedor, nivel de confianza y contador de racha de reciclaje.
* **Modo Dashboard (Back-facing):** Panel analítico en tiempo real con distribución de residuos por material, horas pico de generación y tasa de reciclaje efectivo frente a rechazo.

### 3. Sostenibilidad
* **Métricas de impacto estimadas:** Traduce cada objeto detectado a equivalentes ambientales mediante factores de conversión configurables (kilos de material recuperado y gramos de $CO_2$ evitados).
* **Prevención de contaminación cruzada:** Reglas activas y avisos breves en pantalla (como vaciar líquidos o descartar empaques con grasa) para proteger la calidad del material reciclable.
* **Gestión operativa:** Seguimiento del volumen acumulado por contenedor para optimizar el trabajo del personal de limpieza y recolección.

---

## Valores agregados del sistema

### 1. Analítica avanzada y enfoque DATA
* **Reporte ESG en 1 clic:** Exportación automática desde el dashboard en formato **PDF** (resumen ejecutivo) y **CSV** (datos tabulares) con totales recuperados, $CO_2$ evitado y tasas de reciclaje para auditorías ambientales.
* **Predicción de llenado y alertas:** Estimación del porcentaje de ocupación y del tiempo restante hasta el llenado (*ETA de vaciado*) según la tasa de uso por hora, con alertas visuales al superar el 80% de capacidad.
* **Índice de "Contaminación Evitada":** Registro de los residuos no reciclables o dudosos interceptados y redirigidos correctamente antes de contaminar contenedores reciclables.

### 2. Madurez técnica en Visión Artificial
* **Aprendizaje Activo (*Human-in-the-Loop*):** Botón *"¿Error? Corregir"* en pantalla para casos de baja confianza o error. Al corregirlo, el sistema guarda el recorte de la imagen y la nueva etiqueta en una cola de reentrenamiento para mejora continua.
* **Detección Multi-Objeto simultánea:** Capacidad de reconocer varios residuos en un mismo cuadro (por ejemplo, una lata y una servilleta a la vez) mostrando instrucciones divididas simultáneamente.
* **Inferencia Local (*Edge AI*):** Procesamiento ejecutado directamente en el equipo local sin APIs externas en la nube, lo que elimina costos por consulta, protege la privacidad (no se suben videos a internet) y permite operar sin conexión Wi-Fi.

### 3. Accesibilidad y experiencia de usuario
* **Guía por voz y diseño inclusivo:** Síntesis de voz en español mediante *Web Speech API* (con opción de silenciar) y contenedores identificados por color de alto contraste junto con formas geométricas distintas para usuarios con daltonismo.
* **Gamificación institucional (Eco-Puntos por QR):** Suma de puntos por equipo o área y generación de un código QR dinámico para consultar el impacto acumulado desde el móvil.
* **Micro-educación contextual:** Mensajes breves y dinámicos asociados a cada material detectado para fomentar mejores hábitos de reciclaje en el momento exacto del descarte.