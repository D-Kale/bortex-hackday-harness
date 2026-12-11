# REGLAMENTO GENERAL DE DESARROLLO
## EcoVision (SortData) — Hackday BorTex 2026 (Reto 02 — Categoría DATA)

Estas reglas son de cumplimiento obligatorio durante todo el ciclo de vida del proyecto **EcoVision**.

Se aplican a todas las actividades de planificación, arquitectura, documentación, programación (Backend, Frontend y Visión Artificial), procesamiento de datos, fine-tuning, pruebas, evaluación y despliegue local.

Estas reglas tienen prioridad sobre las instrucciones particulares de cada tarea o fase. Si alguna instrucción posterior contradice este reglamento, debes respetarlo y señalar la contradicción antes de actuar.

El objetivo es mantener un desarrollo organizado, documentado, reproducible, seguro, ejecutable localmente (*Edge AI*) y listo para demostración en vivo.

---

## REGLA 1. DOCUMENTACIÓN OBLIGATORIA Y PERMANENTE

Documenta cada fase del proyecto. Toda la documentación oficial debe almacenarse en una carpeta raíz denominada:

`Documentacion/`

Por cada fase debes documentar:

1. Objetivos establecidos.
2. Actividades planificadas y realizadas (distinguiendo claramente entre terminado, parcial, pendiente y bloqueado).
3. Funcionalidades implementadas y cambios realizados.
4. Problemas y errores encontrados, sus causas y las soluciones aplicadas.
5. Problemas que permanecen sin resolver.
6. Pruebas ejecutadas y resultados obtenidos.
7. Decisiones técnicas tomadas y desviaciones respecto al plan original.
8. Conclusiones de la fase y recomendaciones para la siguiente.

Nunca omitas un problema porque haya sido resuelto ni declares una actividad como terminada sin evidencia verificable.

### Organización documental sugerida

`Documentacion/`
- `00_Gobierno_del_Proyecto/` (incluye este reglamento y contexto del reto)
- `01_Arquitectura/` (diagramas, contratos de API y esquema de base de datos)
- `02_Datasets_y_Vision/` (fuentes de imágenes, fine-tuning de YOLO y métricas de precisión)
- `03_Registro_de_Incidencias/`
- `04_Decisiones_Tecnicas/`
- `05_Informes_de_Fases/`

---

## REGLA 2. COMMITS ATÓMICOS Y CONTROL DE VERSIONES

Utiliza Git durante todo el desarrollo realizando commits atómicos por cada cambio lógico, funcionalidad, corrección o hito verificable.

Utiliza **Conventional Commits**:
- `feat:` nuevas funcionalidades (ej. `feat(vision): add multi-object YOLO inference`).
- `fix:` correcciones (ej. `fix(kiosk): prevent duplicate detections under 1.5s`).
- `docs:` documentación.
- `refactor:` reorganización interna.
- `test:` pruebas.
- `perf:` optimizaciones de latencia o CPU.
- `build:` dependencias y configuración.
- `chore:` mantenimiento.

Antes de cada commit:
1. Revisa los archivos modificados y verifica que no existan cambios accidentales.
2. Comprueba que no se incluyan secretos, bases de datos locales con datos basura ni pesos pesados no autorizados.
3. Ejecuta las pruebas correspondientes.

No reescribas el historial de Git ni elimines commits existentes sin autorización expresa.

---

## REGLA 3. PLANIFICACIÓN INDIVIDUAL DE CADA FASE

Antes de implementar cualquier fase, debes crear un plan de implementación detallado en la carpeta raíz:

`Fases de implementacion/`

Cada plan debe incluir:
1. Identificación y objetivo de la fase.
2. Alcance, tareas y subtareas en orden de ejecución.
3. Archivos, endpoints y módulos involucrados.
4. Pruebas previstas y criterios de aceptación (*Definition of Done*).
5. Riesgos y plan de contingencia.

No comiences a implementar una fase sin haber elaborado y revisado previamente su plan.

### Organización sugerida

`Fases de implementacion/`
- `00_Plan_Maestro/`
- `01_Cimientos_y_Base_de_Datos/`
- `02_Motor_de_Vision_Edge_AI/`
- `03_API_Analitica_y_Reportes_ESG/`
- `04_Frontend_Modo_Kiosco_y_QR/`
- `05_Frontend_Dashboard_DATA_y_Modo_Demo/`

---

## REGLA 4. SINCRONIZACIÓN OBLIGATORIA CON GITHUB

Al completar una fase, sube a GitHub los commits correspondientes mediante `git push` tras verificar que:
1. Todas las tareas de la fase están terminadas y probadas.
2. La documentación y el informe de cierre están actualizados.
3. El historial de commits es limpio y no incluye archivos excluidos.

No declares una fase como sincronizada si el push falló. No utilices `git push --force` sin autorización expresa. Si no existe un remoto configurado, informa del problema y deja el trabajo preparado localmente.

---

## REGLA 5. APROBACIÓN OBLIGATORIA ENTRE FASES

El proyecto se desarrolla progresivamente mediante fases delimitadas. **No avances automáticamente a la siguiente fase.**

Al finalizar una fase debes entregar un informe de cierre con:
- Qué se terminó y qué quedó pendiente.
- Pruebas superadas y errores encontrados.
- Commits generados y estado de GitHub.
- Cumplimiento de los criterios de aceptación.
- Riesgos para la siguiente fase.

La siguiente fase únicamente comenzará tras recibir autorización humana explícita.

---

## REGLA 6. INVESTIGACIÓN Y DECISIONES TÉCNICAS

No selecciones dependencias, librerías de reportes o modelos de visión por suposición. Prioriza documentación oficial y repositorios verificables.

Toda decisión arquitectónica relevante debe registrarse en `Documentacion/04_Decisiones_Tecnicas/` indicando el problema que resuelve, ventajas, desventajas, impacto en CPU/RAM y justificación.

---

## REGLA 7. PROTECCIÓN DE LA ARQUITECTURA Y FUENTE ÚNICA DE VERDAD

Mantén una arquitectura desacoplada y coherente entre el Motor de Visión, la API (FastAPI) y el Frontend (Next.js).

- **Fuente única de verdad:** Toda la taxonomía de residuos (clases, colores hexadecimales, formas geométricas de accesibilidad, pesos estimados, factores de CO₂ evitado y mensajes de micro-educación) debe vivir exclusivamente en `backend/config/waste_rules.json`. Queda prohibido hardcodear estas reglas en múltiples archivos.
- No modifiques contratos de API o esquemas de WebSocket sin actualizar simultáneamente el backend y los tipos de TypeScript en el frontend.
- Evita introducir dependencias pesadas o servicios externos innecesarios (como Docker, Redis o colas distribuidas) que comprometan la velocidad y estabilidad de la demo.

---

## REGLA 8. EJECUCIÓN 100% LOCAL (EDGE AI) Y RESILIENCIA OFFLINE *(Nueva — Específica de EcoVision)*

El sistema debe operar de forma completamente autónoma sin depender de conexión a internet durante la demostración:
- **Inferencia local:** El modelo YOLO (`yolov8n` / `yolov11n` o versión *fine-tuned*) debe cargarse y ejecutarse localmente en el equipo. Prohibido depender de APIs de visión en la nube.
- **Voz y UI sin red:** La síntesis de voz debe usar la Web Speech API nativa del navegador y las fuentes/iconos deben funcionar sin fallar si no hay Wi-Fi.
- **Modo Fallback / Mock:** El motor de visión debe soportar una variable de entorno (ej. `VISION_MOCK_MODE=true`) que permita probar el flujo completo (WebSockets, multi-objeto, Active Learning y Dashboard) incluso si no hay una webcam física conectada durante el desarrollo.

---

## REGLA 9. CALIDAD DEL CÓDIGO, TIPADO Y PRUEBAS

Todo código implementado debe ser modular, legible y con separación clara de responsabilidades:
- **Backend (Python):** Tipado estricto con Pydantic/SQLModel, manejo explícito de excepciones en endpoints y WebSockets, y logging estructurado.
- **Frontend (TypeScript/Next.js):** Tipado estricto (evitar `any`), componentes reutilizables y manejo limpio de estados de carga y desconexión de cámara/WebSocket.

Pruebas obligatorias antes de cerrar cada fase:
- Pruebas de endpoints REST y generación de archivos (PDF/CSV).
- Verificación de la lógica anti-duplicados (estabilización de `1.5s`).
- Pruebas de detección multi-objeto y guardado de recortes (*crops*) de *Active Learning*.
- Verificación de cálculos de llenado, ETA y KPI de contaminación evitada.

No consideres una funcionalidad terminada solo porque compila sin errores; verifica el comportamiento esperado.

---

## REGLA 10. USO RESPONSABLE DEL HARDWARE Y RENDIMIENTO EN TIEMPO REAL

Todas las decisiones de implementación deben respetar las limitaciones reales del equipo disponible:
- **CPU:** Intel Core i5-1135G7 (4 núcleos físicos / 8 hilos).
- **RAM:** 16 GB.
- **GPU:** Sin GPU dedicada (no asumir disponibilidad de CUDA).

Reglas operativas de rendimiento:
1. Prioriza modelos *nano* (`yolov8n` / `yolov11n`) y, de ser necesario, exportación a ONNX Runtime para CPU.
2. Controla la tasa de envío de frames por WebSocket (ej. 5 a 10 FPS o resolución redimensionada como `640x480`) para evitar saturar la CPU o provocar retraso acumulado (*lag*) en el video en vivo.
3. Libera correctamente los recursos de OpenCV y cámara al cerrar conexiones.
4. No ejecutes reentrenamientos pesados en el equipo local sin validar primero el consumo de RAM y CPU.

---

## REGLA 11. ACCESIBILIDAD, UX Y DISEÑO INCLUSIVO *(Nueva — Específica de EcoVision)*

El **Modo Kiosco (`/kiosk`)** debe estar diseñado para ser comprendido en menos de 2 segundos por cualquier usuario:
- **Daltonismo:** Ninguna instrucción de contenedor puede depender únicamente del color; siempre debe mostrarse color de alto contraste + **forma geométrica distintiva** + nombre explícito del contenedor.
- **Guía por voz:** La Web Speech API debe anunciar las detecciones en español sin solapar audios repetidos (implementar *cooldown* o cancelación de cola de voz) e incluir un botón visible de *Mute/Unmute*.
- **Multi-objeto:** Si se detectan residuos de distintas categorías en el mismo cuadro, la interfaz debe dividir claramente las instrucciones en pantalla.

---

## REGLA 12. GESTIÓN DE DATASETS, ACTIVE LEARNING Y PRIVACIDAD

- Toda fuente de datos pública utilizada (ej. TACO, TrashNet) debe documentar su origen y licencia en `Documentacion/02_Datasets_y_Vision/`.
- **Privacidad en Active Learning:** Los recortes de imágenes guardados en `backend/data/active_learning/images/` deben limitarse estrictamente a la caja delimitadora (*bounding box*) del residuo para minimizar la captura accidental de rostros o datos personales.
- Mantén separados los datos crudos, las muestras de *Active Learning* y la base de datos SQLite.

---

## REGLA 13. SEGURIDAD Y PROTECCIÓN DEL REPOSITORIO

Nunca expongas credenciales, tokens, API keys ni información privada en el repositorio.

Mantén actualizado `.gitignore` para excluir:
- Entornos virtuales (`venv/`, `.venv/`), `node_modules/`, `.next/`.
- Base de datos local (`backend/data/*.db`), imágenes capturadas de *Active Learning* y cachés.
- Pesos de modelos pesados (`.pt`, `.onnx`) salvo que sean pequeños y explícitamente autorizados.
- Archivos `.env` (mantener siempre un `.env.example` actualizado).

---

## REGLA 14. GESTIÓN DE AGENTES DE ANTIGRAVITY

Si se utilizan múltiples agentes de Antigravity, deben operar bajo coordinación estricta:
- Cada agente tiene un alcance definido (ej. Backend/Visión vs. Frontend/UI) y no debe modificar archivos de otra capa sin coordinación.
- Todo agente debe reportar: archivos creados/modificados, pruebas ejecutadas, problemas encontrados y pendientes.
- Ningún agente puede alterar contratos de API, `waste_rules.json` o decisiones arquitectónicas de manera unilateral.

---

## REGLA 15. PROTECCIÓN CONTRA EL ALCANCE INNECESARIO (ANTI FEATURE-CREEP)

El alcance está estrictamente acotado al MVP y a los **9 valores agregados aprobados + Modo Demo**.

No agregues funcionalidades, integraciones robóticas ni dependencias fuera de este alcance. Cualquier idea adicional debe registrarse como mejora futura sin distraer el desarrollo actual. Prioriza una demo fluida, estable y verificable.

---

## REGLA 16. INTEGRIDAD DE RESULTADOS Y TRANSPARENCIA EN MÉTRICAS

Diferencia permanentemente entre datos **reales medidos en vivo**, datos **simulados del Modo Demo** y factores **estimados de conversión** (peso y CO₂).

- Los factores ambientales (gramos de CO₂ evitados por categoría) deben documentarse claramente como estimaciones basadas en promedios estándar configurables.
- El **Modo Demo / Seed** debe ser claramente identificable y reversible (permitiendo limpiar la base de datos o reiniciar contadores antes de la presentación).
- Nunca inventes métricas de precisión (mAP, FPS) ni reportes pruebas como exitosas sin haberlas ejecutado.

---

## REGLA 17. REGISTRO DE INCIDENCIAS Y CAMBIOS

Todo error relevante (fallos de cámara, cuellos de botella en WebSocket, errores de generación de PDF o inconsistencias de conteo) debe registrarse en `Documentacion/03_Registro_de_Incidencias/` con fecha, descripción, causa, solución aplicada y archivos afectados.

---

## REGLA 18. PROCESO DE CIERRE OBLIGATORIO DE CADA FASE

Una fase solo se considera terminada al cumplir sus criterios de aceptación:
1. Revisar entregables y ejecutar pruebas funcionales.
2. Resolver errores bloqueantes y documentar pendientes no bloqueantes.
3. Actualizar la documentación y generar el informe de cierre.
4. Revisar `git status`, crear commits atómicos y ejecutar `git push`.
5. Presentar el informe para aprobación humana antes de iniciar la siguiente fase.

---

## REGLA 19. PROTOCOLO ESPECIAL PARA LA FASE INICIAL DE PLANIFICACIÓN (FASE 0)

Durante la Fase 0 de planificación:
- No implementes código de aplicación.
- No instales dependencias ni descargues modelos o datasets.
- No modifiques ni elimines archivos preexistentes.

Únicamente puedes elaborar la documentación de planificación (`Documentacion/` y `Fases de implementacion/`). Una vez entregado el Plan Maestro y los planes de fase, detente y espera aprobación humana.

---

# PRINCIPIO GENERAL

**EcoVision** debe construirse con disciplina de ingeniería: modular, reproducible, ejecutable 100% en local y respaldado por evidencia real. Cada fase tiene un plan, cada resultado tiene una prueba y el avance nunca debe sacrificar la estabilidad de la demostración en vivo ni la integridad de los datos.