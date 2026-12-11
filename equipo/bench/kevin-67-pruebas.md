# Kevin: 67 solicitudes de prueba

- Fecha: 2026-12-11 14:03
- Dataset: `tickets_200_stress.json`, 1 de cada 3 tickets (67, incluye duplicados con ruido)
- Entrada: formulario n8n `http://localhost:5678/form/kevin` → workflow Kevin → kevin-qwen (Ollama) → Postgres
- Mapeo esperado: critical→critico, high→alto, medium→normal, low/spam→bajo

## Resultado: 63/67 = **94.0%** de precisión en prioridad

- Respuestas HTTP 200 del form: 67/67
- Casos clasificados en BD: 67/67
- Caídos a fallback `sin_ia` (revisar = true): 0

### Matriz de confusión (esperado → obtenido)

| esperado \ obtenido | critico | alto | normal | bajo | (vacío) |
|---|---|---|---|---|---|
| critico | 9 | 0 | 0 | 0 | 0 |
| alto | 0 | 22 | 0 | 1 | 0 |
| normal | 0 | 1 | 11 | 2 | 0 |
| bajo | 0 | 0 | 0 | 21 | 0 |

### Fallos

- #28 T-0082: esperado **normal**, obtenido **alto**. "Quiero saber el detalle de mi última factura, el monto subió sin aviso.". Motivo del modelo: P4
- #49 T-0145: esperado **normal**, obtenido **bajo**. "¿A qué hora reponen el servicio en el sector del Mercado Oriental? ??". Motivo del modelo: P6
- #56 T-0166: esperado **alto**, obtenido **bajo**. "Sin agua potable desde el martes, tanque comunitario vacío.". Motivo del modelo: P1
- #64 T-0190: esperado **normal**, obtenido **bajo**. "¿Pueden confirmar si hay cuadrilla asignada para el barrio Martha Quezada? ??". Motivo del modelo: P6

## Log por solicitud

| # | Ticket | Dup | Mensaje | HTTP | POST s | Caso | Esperado | LLM | Final | Categoría | Origen | Empleado | Notifs | OK |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | T-0001 |  | Corte de agua y luz al mismo tiempo en el centro de salud; no podemos esterilizar. | 200 | 0.092 | 819 | critico | critico | critico | infraestructura | llm | Carla Gómez | 2 | ✅ |
| 2 | T-0004 |  | Pagué en el agente y el sistema sigue marcando factura vencida. | 200 | 0.727 | 820 | alto | alto | alto | facturacion | llm | Ana Martínez | 1 | ✅ |
| 3 | T-0007 |  | Buenos días, ¿tienen oficina en León los sábados? | 200 | 0.069 | 821 | bajo | bajo | bajo | soporte | llm | Jorge Ruiz | 0 | ✅ |
| 4 | T-0010 |  | Gane un iPhone 16 gratis, clic aquí y cobre en córdobas YA. | 200 | 0.055 | 822 | bajo | bajo | bajo | otro | llm | María López | 0 | ✅ |
| 5 | T-0013 |  | Consulta: cómo reporto un medidor que gira con el servicio cortado. | 200 | 0.05 | 823 | normal | normal | normal | infraestructura | llm | Carla Gómez | 0 | ✅ |
| 6 | T-0016 |  | ¿A qué hora reponen el servicio en el sector del Mercado Oriental? | 200 | 0.055 | 824 | normal | normal | normal | soporte | llm | Jorge Ruiz | 0 | ✅ |
| 7 | T-0019 |  | Corte de agua y luz al mismo tiempo en el centro de salud; no podemos esterilizar. | 200 | 0.075 | 825 | critico | critico | critico | infraestructura | llm | Pedro Castillo | 2 | ✅ |
| 8 | T-0022 |  | Buenos días, ¿tienen oficina en León los sábados? | 200 | 0.05 | 826 | bajo | bajo | bajo | soporte | llm | Jorge Ruiz | 0 | ✅ |
| 9 | T-0025 |  | Sorteo millonario UAM, envíe sus datos de tarjeta para participar. | 200 | 0.038 | 827 | bajo | bajo | bajo | otro | llm | María López | 0 | ✅ |
| 10 | T-0028 |  | Promoción de TV box desbloqueada, no es un ticket real. | 200 | 0.081 | 828 | bajo | bajo | bajo | otro | llm | María López | 0 | ✅ |
| 11 | T-0031 |  | Promoción de TV box desbloqueada, no es un ticket real. | 200 | 0.054 | 829 | bajo | bajo | bajo | otro | llm | María López | 0 | ✅ |
| 12 | T-0034 |  | Pagué en el agente y el sistema sigue marcando factura vencida. | 200 | 0.051 | 830 | alto | alto | alto | facturacion | llm | Ana Martínez | 1 | ✅ |
| 13 | T-0037 |  | Internet y telefonía caídos en la clínica; no podemos emitir recetas. | 200 | 0.036 | 831 | alto | alto | alto | infraestructura | llm | Carla Gómez | 1 | ✅ |
| 14 | T-0040 |  | Gane un iPhone 16 gratis, clic aquí y cobre en córdobas YA. | 200 | 0.07 | 832 | bajo | bajo | bajo | otro | llm | María López | 0 | ✅ |
| 15 | T-0043 |  | Fluctuaciones de voltaje dañaron el refrigerador de vacunas. | 200 | 0.051 | 833 | alto | alto | alto | infraestructura | llm | Pedro Castillo | 1 | ✅ |
| 16 | T-0046 |  | Buenos días, ¿tienen oficina en León los sábados? | 200 | 0.041 | 834 | bajo | bajo | bajo | soporte | llm | Jorge Ruiz | 0 | ✅ |
| 17 | T-0049 |  | Quisiera actualizar el número de teléfono de la cuenta. | 200 | 0.043 | 835 | bajo | bajo | bajo | soporte | llm | Jorge Ruiz | 0 | ✅ |
| 18 | T-0052 |  | ¿Dónde descargo el historial de pagos del año? | 200 | 0.048 | 836 | bajo | bajo | bajo | soporte | llm | Jorge Ruiz | 0 | ✅ |
| 19 | T-0055 |  | Consulta: cómo reporto un medidor que gira con el servicio cortado. | 200 | 0.053 | 837 | normal | normal | normal | infraestructura | llm | Carla Gómez | 0 | ✅ |
| 20 | T-0058 |  | Pregunta general sobre el plan de reconexión voluntaria. | 200 | 0.052 | 838 | bajo | bajo | bajo | soporte | llm | Jorge Ruiz | 0 | ✅ |
| 21 | T-0061 |  | Pregunta general sobre el plan de reconexión voluntaria. | 200 | 0.049 | 839 | bajo | bajo | bajo | soporte | llm | Jorge Ruiz | 0 | ✅ |
| 22 | T-0064 |  | Corte de servicio eléctrico en el barrio desde anoche, ENEL no da hora de reposición. | 200 | 0.037 | 840 | alto | alto | alto | infraestructura | llm | Pedro Castillo | 1 | ✅ |
| 23 | T-0067 |  | Corte de servicio eléctrico en el barrio desde anoche, ENEL no da hora de reposición. | 200 | 0.043 | 841 | alto | alto | alto | infraestructura | llm | Carla Gómez | 1 | ✅ |
| 24 | T-0070 |  | Buenos días, ¿tienen oficina en León los sábados? | 200 | 0.04 | 842 | bajo | bajo | bajo | soporte | llm | Jorge Ruiz | 0 | ✅ |
| 25 | T-0073 |  | Consulta: cómo reporto un medidor que gira con el servicio cortado. | 200 | 0.059 | 843 | normal | normal | normal | infraestructura | llm | Pedro Castillo | 0 | ✅ |
| 26 | T-0076 |  | Consulta: cómo reporto un medidor que gira con el servicio cortado. | 200 | 0.046 | 844 | normal | normal | normal | infraestructura | llm | Carla Gómez | 0 | ✅ |
| 27 | T-0079 |  | Pregunta general sobre el plan de reconexión voluntaria. | 200 | 0.04 | 845 | bajo | bajo | bajo | soporte | llm | Jorge Ruiz | 0 | ✅ |
| 28 | T-0082 |  | Quiero saber el detalle de mi última factura, el monto subió sin aviso. | 200 | 0.047 | 846 | normal | alto | alto | facturacion | llm | Ana Martínez | 1 | ❌ |
| 29 | T-0085 |  | Pregunta general sobre el plan de reconexión voluntaria. | 200 | 0.035 | 847 | bajo | bajo | bajo | soporte | llm | Jorge Ruiz | 0 | ✅ |
| 30 | T-0088 |  | URGENTE: se incendió el transformador frente a la casa, hay cables en el suelo y olor a quemado. | 200 | 0.039 | 848 | critico | critico | critico | infraestructura | llm | Pedro Castillo | 2 | ✅ |
| 31 | T-0091 |  | Me cobraron doble el recibo de ENACAL del mes de noviembre y el saldo quedó en mora. | 200 | 0.044 | 849 | alto | alto | alto | facturacion | llm | Ana Martínez | 1 | ✅ |
| 32 | T-0094 |  | Internet y telefonía caídos en la clínica; no podemos emitir recetas. | 200 | 0.049 | 850 | alto | alto | alto | infraestructura | llm | Carla Gómez | 1 | ✅ |
| 33 | T-0097 |  | Sorteo millonario UAM, envíe sus datos de tarjeta para participar. | 200 | 0.056 | 851 | bajo | bajo | bajo | otro | llm | María López | 0 | ✅ |
| 34 | T-0100 |  | Pregunta general sobre el plan de reconexión voluntaria. | 200 | 0.052 | 852 | bajo | bajo | bajo | soporte | llm | Jorge Ruiz | 0 | ✅ |
| 35 | T-0103 |  | Pregunta general sobre el plan de reconexión voluntaria. | 200 | 0.042 | 853 | bajo | bajo | bajo | soporte | llm | Jorge Ruiz | 0 | ✅ |
| 36 | T-0106 |  | Me cobraron doble el recibo de ENACAL del mes de noviembre y el saldo quedó en mora. | 200 | 0.064 | 854 | alto | alto | alto | facturacion | llm | Ana Martínez | 1 | ✅ |
| 37 | T-0109 |  | Pagué en el agente y el sistema sigue marcando factura vencida. | 200 | 0.09 | 855 | alto | alto | alto | facturacion | llm | Ana Martínez | 1 | ✅ |
| 38 | T-0112 |  | Quisiera actualizar el número de teléfono de la cuenta. | 200 | 0.076 | 856 | bajo | bajo | bajo | soporte | llm | Jorge Ruiz | 0 | ✅ |
| 39 | T-0115 |  | Quisiera actualizar el número de teléfono de la cuenta. | 200 | 0.066 | 857 | bajo | bajo | bajo | soporte | llm | Jorge Ruiz | 0 | ✅ |
| 40 | T-0118 |  | ¿Dónde descargo el historial de pagos del año? | 200 | 0.056 | 858 | bajo | bajo | bajo | soporte | llm | Jorge Ruiz | 0 | ✅ |
| 41 | T-0121 | sí | Corte de agua y luz al mismo tiempo en el centro de salud; no podemos esterilizar. | 200 | 0.058 | 859 | critico | critico | critico | infraestructura | llm | Pedro Castillo | 2 | ✅ |
| 42 | T-0124 | sí | Pagué en el agente y el sistema sigue marcando factura vencida. Reenvío. | 200 | 0.042 | 860 | alto | alto | alto | facturacion | llm | Ana Martínez | 1 | ✅ |
| 43 | T-0127 | sí | Pagué en el agente y el sistema sigue marcando factura vencida. Por favor ayuden. | 200 | 0.041 | 861 | alto | alto | alto | facturacion | llm | Pedro Castillo | 1 | ✅ |
| 44 | T-0130 | sí | Cargo duplicado en tarjeta por reconexión que nunca se hizo. ?? | 200 | 0.051 | 862 | alto | alto | alto | facturacion | llm | Ana Martínez | 1 | ✅ |
| 45 | T-0133 | sí | Pagué en el agente y el sistema sigue marcando factura vencida. Sigo esperando!!! | 200 | 0.039 | 863 | alto | alto | alto | facturacion | llm | Pedro Castillo | 1 | ✅ |
| 46 | T-0136 | sí | ¿Pueden confirmar si hay cuadrilla asignada para el barrio Martha Quezada? | 200 | 0.038 | 864 | normal | normal | normal | soporte | llm | Jorge Ruiz | 0 | ✅ |
| 47 | T-0139 | sí | La transferencia SINPE se debitó pero el servicio sigue cortado. Reenvío. | 200 | 0.059 | 865 | alto | alto | alto | facturacion | llm | Ana Martínez | 1 | ✅ |
| 48 | T-0142 | sí | Cargo duplicado en tarjeta por reconexión que nunca se hizo. Por favor ayuden. | 200 | 0.064 | 866 | alto | alto | alto | facturacion | llm | Pedro Castillo | 1 | ✅ |
| 49 | T-0145 | sí | ¿A qué hora reponen el servicio en el sector del Mercado Oriental? ?? | 200 | 0.048 | 867 | normal | bajo | bajo | soporte | llm | Jorge Ruiz | 0 | ❌ |
| 50 | T-0148 | sí | Consulta: cómo reporto un medidor que gira con el servicio cortado. Sigo esperando!!! | 200 | 0.055 | 868 | normal | normal | normal | infraestructura | llm | Carla Gómez | 0 | ✅ |
| 51 | T-0151 | sí | Pagué en el agente y el sistema sigue marcando factura vencida. | 200 | 0.071 | 869 | alto | alto | alto | facturacion | llm | Ana Martínez | 1 | ✅ |
| 52 | T-0154 | sí | La transferencia SINPE se debitó pero el servicio sigue cortado. Reenvío. | 200 | 0.063 | 870 | alto | alto | alto | facturacion | llm | Pedro Castillo | 1 | ✅ |
| 53 | T-0157 | sí | Fluctuaciones de voltaje dañaron el refrigerador de vacunas. Por favor ayuden. | 200 | 0.045 | 871 | alto | alto | alto | infraestructura | llm | Carla Gómez | 1 | ✅ |
| 54 | T-0160 | sí | Me cobraron doble el recibo de ENACAL del mes de noviembre y el saldo quedó en mora. ?? | 200 | 0.046 | 872 | alto | alto | alto | facturacion | llm | Ana Martínez | 1 | ✅ |
| 55 | T-0163 | sí | Pagué en el agente y el sistema sigue marcando factura vencida. Sigo esperando!!! | 200 | 0.122 | 873 | alto | alto | alto | facturacion | llm | Pedro Castillo | 1 | ✅ |
| 56 | T-0166 | sí | Sin agua potable desde el martes, tanque comunitario vacío. | 200 | 0.044 | 874 | alto | bajo | bajo | otro | llm | María López | 0 | ❌ |
| 57 | T-0169 | sí | Consulta: cómo reporto un medidor que gira con el servicio cortado. Reenvío. | 200 | 0.119 | 875 | normal | normal | normal | soporte | llm | Jorge Ruiz | 0 | ✅ |
| 58 | T-0172 | sí | Corte de agua y luz al mismo tiempo en el centro de salud; no podemos esterilizar. Por favor ayuden. | 200 | 0.182 | 876 | critico | critico | critico | infraestructura | llm | Carla Gómez | 2 | ✅ |
| 59 | T-0175 | sí | Cargo duplicado en tarjeta por reconexión que nunca se hizo. ?? | 200 | 0.097 | 877 | alto | alto | alto | facturacion | llm | Ana Martínez | 1 | ✅ |
| 60 | T-0178 | sí | Poste partido por el viento en la entrada; riesgo de electrocución para los motociclistas. Sigo esperando!!! | 200 | 0.048 | 878 | critico | critico | critico | infraestructura | llm | Carla Gómez | 2 | ✅ |
| 61 | T-0181 | sí | ¿A qué hora reponen el servicio en el sector del Mercado Oriental? | 200 | 0.096 | 879 | normal | normal | normal | soporte | llm | Jorge Ruiz | 0 | ✅ |
| 62 | T-0184 | sí | Consulta: cómo reporto un medidor que gira con el servicio cortado. Reenvío. | 200 | 0.038 | 880 | normal | normal | normal | soporte | llm | Jorge Ruiz | 0 | ✅ |
| 63 | T-0187 | sí | Consulta: cómo reporto un medidor que gira con el servicio cortado. Por favor ayuden. | 200 | 0.062 | 881 | normal | normal | normal | soporte | llm | Jorge Ruiz | 0 | ✅ |
| 64 | T-0190 | sí | ¿Pueden confirmar si hay cuadrilla asignada para el barrio Martha Quezada? ?? | 200 | 0.056 | 882 | normal | bajo | bajo | soporte | llm | Jorge Ruiz | 0 | ❌ |
| 65 | T-0193 | sí | Se fue la energía en todo el residencial desde las 05:40 y hay personas con oxígeno en casa. Sigo esperando!!! | 200 | 0.046 | 883 | critico | critico | critico | infraestructura | llm | Carla Gómez | 2 | ✅ |
| 66 | T-0196 | sí | Se fue la energía en todo el residencial desde las 05:40 y hay personas con oxígeno en casa. | 200 | 0.04 | 884 | critico | critico | critico | infraestructura | llm | Carla Gómez | 2 | ✅ |
| 67 | T-0199 | sí | Corte de agua y luz al mismo tiempo en el centro de salud; no podemos esterilizar. Reenvío. | 200 | 0.057 | 885 | critico | critico | critico | infraestructura | llm | Pedro Castillo | 2 | ✅ |

## Motivo y resumen del modelo

- **#1 T-0001** (caso 819, 20:01:46): motivo: P2 · resumen: El cliente reporta un corte simultáneo de agua y luz en el centro de salud, lo cual impide la esterilización.
- **#2 T-0004** (caso 820, 20:01:47): motivo: P4 · resumen: El cliente indica que pagó en el agente pero el sistema sigue marcando la factura como vencida.
- **#3 T-0007** (caso 821, 20:01:48): motivo: P6 · resumen: Buenos días, ¿tienen oficina en León los sábados?
- **#4 T-0010** (caso 822, 20:01:48): motivo: P1 · resumen: Un usuario solicita un iPhone 16 gratis mediante un enlace y pide cobrar en córdobas.
- **#5 T-0013** (caso 823, 20:01:48): motivo: P3 · resumen: El cliente consulta cómo reportar un medidor que gira con el servicio cortado.
- **#6 T-0016** (caso 824, 20:01:49): motivo: P5 · resumen: El cliente pregunta por la hora de reponer el servicio en un sector específico.
- **#7 T-0019** (caso 825, 20:01:49): motivo: P2 · resumen: El cliente reporta un corte simultáneo de agua y luz en el centro de salud, lo cual impide la esterilización.
- **#8 T-0022** (caso 826, 20:01:49): motivo: P6 · resumen: El cliente pregunta por la disponibilidad de oficinas en León los sábados.
- **#9 T-0025** (caso 827, 20:01:50): motivo: P1 · resumen: El cliente solicita datos de tarjeta para participar en un sorteo millonario UAM.
- **#10 T-0028** (caso 828, 20:01:50): motivo: P1 · resumen: El cliente solicita información sobre una promoción de TV box desbloqueada, no es un ticket real.
- **#11 T-0031** (caso 829, 20:01:51): motivo: P1 · resumen: El cliente solicita información sobre una promoción de TV box desbloqueada, no es un ticket real.
- **#12 T-0034** (caso 830, 20:01:51): motivo: P4 · resumen: El cliente indica que pagó en el agente pero el sistema sigue marcando la factura como vencida.
- **#13 T-0037** (caso 831, 20:01:51): motivo: P3 · resumen: Internet y telefonía caídos en la clínica impidiendo la emisión de recetas.
- **#14 T-0040** (caso 832, 20:01:52): motivo: P1 · resumen: Un usuario solicita un iPhone 16 gratis mediante un enlace y pide cobrar en córdobas.
- **#15 T-0043** (caso 833, 20:01:52): motivo: P3 · resumen: Fluctuaciones de voltaje dañaron el refrigerador de vacunas.
- **#16 T-0046** (caso 834, 20:01:52): motivo: P6 · resumen: El cliente pregunta por la disponibilidad de oficinas en León los sábados.
- **#17 T-0049** (caso 835, 20:01:53): motivo: P6 · resumen: El cliente solicita actualizar el número de teléfono de la cuenta.
- **#18 T-0052** (caso 836, 20:01:53): motivo: P6 · resumen: El cliente pregunta por la ubicación para descargar el historial de pagos del año.
- **#19 T-0055** (caso 837, 20:01:53): motivo: P3 · resumen: El cliente consulta cómo reportar un medidor que gira con el servicio cortado.
- **#20 T-0058** (caso 838, 20:01:54): motivo: P6 · resumen: Cliente pregunta general sobre el plan de reconexión voluntaria.
- **#21 T-0061** (caso 839, 20:01:54): motivo: P6 · resumen: Cliente pregunta general sobre el plan de reconexión voluntaria.
- **#22 T-0064** (caso 840, 20:01:54): motivo: P3 · resumen: Corte de servicio eléctrico en el barrio desde anoche, ENEL no da hora de reposición.
- **#23 T-0067** (caso 841, 20:01:55): motivo: P3 · resumen: Corte de servicio eléctrico en el barrio desde anoche, ENEL no da hora de reposición.
- **#24 T-0070** (caso 842, 20:01:55): motivo: P6 · resumen: El cliente pregunta por la disponibilidad de oficinas en León los sábados.
- **#25 T-0073** (caso 843, 20:01:55): motivo: P3 · resumen: El cliente consulta cómo reportar un medidor que gira con el servicio cortado.
- **#26 T-0076** (caso 844, 20:01:56): motivo: P3 · resumen: El cliente consulta cómo reportar un medidor que gira con el servicio cortado.
- **#27 T-0079** (caso 845, 20:01:56): motivo: P6 · resumen: Cliente pregunta general sobre el plan de reconexión voluntaria.
- **#28 T-0082** (caso 846, 20:01:56): motivo: P4 · resumen: El cliente solicita el detalle de su última factura y menciona que el monto subió sin aviso.
- **#29 T-0085** (caso 847, 20:01:57): motivo: P6 · resumen: Cliente pregunta general sobre el plan de reconexión voluntaria.
- **#30 T-0088** (caso 848, 20:01:57): motivo: P2 · resumen: Se incendió el transformador frente a la casa con cables en el suelo y olor a quemado.
- **#31 T-0091** (caso 849, 20:01:57): motivo: P4 · resumen: El cliente indica que fue cobrado doble el recibo de ENACAL del mes de noviembre y que el saldo quedó en mora.
- **#32 T-0094** (caso 850, 20:01:58): motivo: P3 · resumen: Internet y telefonía caídos en la clínica impidiendo la emisión de recetas.
- **#33 T-0097** (caso 851, 20:01:58): motivo: P1 · resumen: Sorteo millonario UAM, envíe sus datos de tarjeta para participar.
- **#34 T-0100** (caso 852, 20:01:59): motivo: P6 · resumen: Pregunta general sobre el plan de reconexión voluntaria.
- **#35 T-0103** (caso 853, 20:01:59): motivo: P6 · resumen: Pregunta general sobre el plan de reconexión voluntaria.
- **#36 T-0106** (caso 854, 20:01:59): motivo: P4 · resumen: El cliente indica que fue cobrado doble el recibo de ENACAL del mes de noviembre y que el saldo quedó en mora.
- **#37 T-0109** (caso 855, 20:02:00): motivo: P4 · resumen: El cliente indica que pagó en el agente pero el sistema sigue marcando la factura como vencida.
- **#38 T-0112** (caso 856, 20:02:00): motivo: P6 · resumen: El cliente solicita actualizar el número de teléfono de la cuenta.
- **#39 T-0115** (caso 857, 20:02:00): motivo: P6 · resumen: El cliente solicita actualizar el número de teléfono de la cuenta.
- **#40 T-0118** (caso 858, 20:02:01): motivo: P6 · resumen: El cliente pregunta por la ubicación para descargar el historial de pagos del año.
- **#41 T-0121** (caso 859, 20:02:01): motivo: P2 · resumen: El cliente reporta un corte simultáneo de agua y luz en el centro de salud, lo cual impide la esterilización.
- **#42 T-0124** (caso 860, 20:02:01): motivo: P4 · resumen: El cliente indica que pagó en el agente pero el sistema sigue marcando la factura como vencida.
- **#43 T-0127** (caso 861, 20:02:02): motivo: P4 · resumen: El cliente indica que pagó en el agente pero el sistema sigue marcando la factura como vencida.
- **#44 T-0130** (caso 862, 20:02:02): motivo: P4 · resumen: El cliente indica un cargo duplicado en su tarjeta de pago por una reconexión que nunca se realizó.
- **#45 T-0133** (caso 863, 20:02:02): motivo: P4 · resumen: El cliente indica que pagó en el agente pero el sistema sigue marcando la factura como vencida.
- **#46 T-0136** (caso 864, 20:02:03): motivo: P5 · resumen: El cliente pregunta si hay cuadrilla asignada para el barrio Martha Quezada.
- **#47 T-0139** (caso 865, 20:02:03): motivo: P4 · resumen: El cliente indica que la transferencia SINPE se debitó pero el servicio sigue cortado.
- **#48 T-0142** (caso 866, 20:02:04): motivo: P4 · resumen: El cliente indica un cargo duplicado en su tarjeta de pago por una reconexión que nunca se realizó.
- **#49 T-0145** (caso 867, 20:02:04): motivo: P6 · resumen: ¿A qué hora reponen el servicio en el sector del Mercado Oriental?
- **#50 T-0148** (caso 868, 20:02:04): motivo: P3 · resumen: El cliente consulta cómo reportar un medidor que gira con el servicio cortado.
- **#51 T-0151** (caso 869, 20:02:05): motivo: P4 · resumen: El cliente indica que pagó en el agente pero el sistema sigue marcando la factura como vencida.
- **#52 T-0154** (caso 870, 20:02:05): motivo: P4 · resumen: El cliente indica que la transferencia SINPE se debitó pero el servicio sigue cortado.
- **#53 T-0157** (caso 871, 20:02:05): motivo: P3 · resumen: Fluctuaciones de voltaje dañaron el refrigerador de vacunas.
- **#54 T-0160** (caso 872, 20:02:06): motivo: P4 · resumen: El cliente indica que fue cobrado doble el recibo de ENACAL del mes de noviembre y que el saldo quedó en mora.
- **#55 T-0163** (caso 873, 20:02:06): motivo: P4 · resumen: El cliente indica que pagó en el agente pero el sistema sigue marcando la factura como vencida.
- **#56 T-0166** (caso 874, 20:02:06): motivo: P1 · resumen: El cliente reporta que no tiene agua potable desde el martes y su tanque comunitario está vacío.
- **#57 T-0169** (caso 875, 20:02:07): motivo: P3 · resumen: Consulta sobre cómo reportar un medidor que gira con el servicio cortado.
- **#58 T-0172** (caso 876, 20:02:07): motivo: P2 · resumen: El cliente reporta un corte simultáneo de agua y luz en el centro de salud, lo cual impide la esterilización.
- **#59 T-0175** (caso 877, 20:02:08): motivo: P4 · resumen: El cliente indica un cargo duplicado en su tarjeta de pago por una reconexión que nunca se realizó.
- **#60 T-0178** (caso 878, 20:02:08): motivo: P2 · resumen: Un poste partido en la entrada del edificio genera riesgo de electrocución para los motociclistas.
- **#61 T-0181** (caso 879, 20:02:08): motivo: P5 · resumen: El cliente pregunta por la hora de reponer el servicio en un sector específico.
- **#62 T-0184** (caso 880, 20:02:09): motivo: P3 · resumen: Consulta sobre cómo reportar un medidor que gira con el servicio cortado.
- **#63 T-0187** (caso 881, 20:02:09): motivo: P3 · resumen: El cliente consulta cómo reportar un medidor que gira con el servicio cortado.
- **#64 T-0190** (caso 882, 20:02:10): motivo: P6 · resumen: El cliente pregunta si hay cuadrilla asignada para el barrio Martha Quezada.
- **#65 T-0193** (caso 883, 20:02:10): motivo: P2 · resumen: Se fue la energía en todo el residencial desde las 05:40 y hay personas con oxígeno en casa.
- **#66 T-0196** (caso 884, 20:02:10): motivo: P2 · resumen: Se fue la energía en todo el residencial desde las 05:40 y hay personas con oxígeno en casa.
- **#67 T-0199** (caso 885, 20:02:11): motivo: P2 · resumen: El cliente reporta un corte simultáneo de agua y luz en el centro de salud, lo cual impide la esterilización.
