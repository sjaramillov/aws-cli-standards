# Acta de simulacro de recuperación regional

Copia esta plantilla al repositorio **privado** del ejercicio. Conserva recibos, identificadores,
registros técnicos y enlaces internos fuera del proyecto público.

## Autorización y alcance

| Campo | Completar antes de empezar |
| --- | --- |
| Ejercicio, fecha UTC y versión del servicio y del DRP | ___ |
| Responsable de incidente, suplente, plataforma, aplicación, datos y comunicaciones | ___ |
| Aprobador de negocio, inicio, fin máximo, costos y autorización de parada | ___ |
| Operación, unidad atómica, qué constituye una confirmación y exclusiones | ___ |
| Regiones, testigo, dependencias y fallos simulados o fuera de alcance | ___ |
| Capacidad en B, solicitudes/s por operación, tasa de éxito, p95 y ventana estable | ___ |
| Puntos de observación, precisión de reloj y diario independiente de recibos | ___ |
| Condición de aborto, reversión y recuperación ante corrupción | ___ |

## Bitácora

Copia las marcas al [formato de ensayo](ensayo.json). Expresa los tiempos en UTC.

| Hito | Hora | Evidencia u observador |
| --- | --- | --- |
| Primer impacto o inyección | ___ | ___ |
| Detección | ___ | ___ |
| Decisión | ___ | ___ |
| B verificada directamente | ___ | ___ |
| Cambio de ruta confirmado | ___ | ___ |
| Inicio de ventana estable por la URL habitual en B | ___ | ___ |
| Fin de verificación del servicio | ___ | ___ |
| Cierre de la conciliación | ___ | ___ |
| Retorno verificado o decisión de permanecer en B | ___ | ___ |

## Dictamen

| Control | Medición, enlace y responsable |
| --- | --- |
| Tiempo de recuperación observado frente a 900 s | ___ |
| SLO real por minuto, carga y procedencia de las sondas | ___ |
| Intentos, confirmaciones únicas, registros en B, faltantes y alterados | ___ |
| Reintentos, duplicados, operaciones extra e inciertas y resolución | ___ |
| RPO cero para el alcance ensayado, demostrado / incumplido / sin evidencia | ___ |
| Verificación de exclusión de escritores o condición idempotente | ___ |
| Resultado de restauración aislada y de retorno, por separado | ___ |
| Revisión de costos, residuos, retención, propietario y fecha de retiro | ___ |
| Decisión final, riesgos, correcciones, responsable, vencimiento y próxima prueba | ___ |

Aplica el [procedimiento de evaluación](../../docs/drp-operacion.md#cómo-medir-el-simulacro).
Los campos vacíos, los resultados pendientes o la ausencia de evidencia impiden aprobar el ejercicio.
