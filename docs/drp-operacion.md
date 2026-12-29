# Procedimiento de conmutación regional y retorno para EKS

[Diseño y requisitos del DRP](08-drp-eks.md) · [Acta para completar en privado](../examples/drp/acta.md)

**Alcance.** API de pedidos inmutables, tabla DynamoDB MRSC operativa, dos clústeres EKS preparados.
Región A en Virginia, región B en Ohio y testigo en Oregón. Objetivos de 900 segundos y cero pérdida
de pedidos confirmados. Adapta este borrador, asigna personas y pruébalo antes de usarlo en una guardia.
La orden para cambiar tráfico real corresponde a la autoridad del incidente.

## Antes del incidente

- **Negocio** aprueba la operación mínima, el nivel de servicio (SLO), la carga y las exclusiones.
  **Coordinación de incidentes** mantiene guardia y suplente con autoridad para conmutar. **Plataforma**
  opera rutas. **Aplicación y Datos** validan recibos. **Comunicaciones** informa a usuarios y registra hitos.
- Conserva fuera de A la copia vigente de esta guía, la versión desplegada, datos de contacto, credenciales
  de emergencia conforme a la política y el inventario privado de cuenta, rol, región, tabla, controles y
  endpoints. Verifica el perfil y la cuenta antes de operar. Ensaya la autenticación sin depender de Virginia.
- Prueba una ruta regional autenticada hacia B que no altere el tráfico normal. Identifica la región que
  respondió mediante trazas verificables. Las sondas en dos redes externas comprueban la ruta habitual.
  Conserva sus resultados fuera de A y sincroniza relojes en UTC.
- En condiciones normales verifica el estado de ambas réplicas, del testigo, de las claves y de los
  respaldos. Mide cuántas solicitudes sostiene B sin escalar, la vigencia de secretos y el tiempo de
  reconexión de clientes con DNS en caché. Identifica las conexiones que duran más de 15 minutos.

## Decisión inicial

| Señal | Acción |
| --- | --- |
| Solo falla una AZ y las demás sostienen el SLO | Mantén el tráfico regional. Si procede, evacúa la AZ mediante [zonal shift para el balanceador compatible](https://docs.aws.amazon.com/elasticloadbalancing/latest/application/zonal-shift.html). Mide el resultado y cancela el desplazamiento al estabilizarse la zona. |
| Falla el escalado o la administración pero el usuario puede operar | Congela cambios, vigila saturación y prepara B. Evita reiniciar Pods que están sirviendo. |
| Se incumple el SLO en A y B opera de forma independiente | Activa la secuencia regional. El reloj ya está corriendo. |
| También falla B, hay alteración lógica, acceso comprometido o evidencia de doble efecto | Detén la conmutación automática, restringe la operación afectada, comunica la indisponibilidad y escala a Datos y Seguridad. Preserva evidencia. Investiga y restaura en aislamiento si corresponde. |

## Presupuesto de 15 minutos

Los intervalos son acumulados desde el impacto. Son un presupuesto de diseño. Una alarma tardía consume
el tiempo disponible y jamás reinicia el reloj.

| Tiempo | Responsable y acción | Evidencia necesaria para avanzar |
| --- | --- | --- |
| 00:00–02:00 | Guardia registra el primer impacto, contrasta las dos sondas y las métricas de errores y latencia. | Hora inicial, alcance y síntoma de usuario. Ejemplo de alerta rápida, tres fallos seguidos cada 10 s desde ambas redes. |
| 02:00–04:00 | Coordinación declara el incidente, suspende despliegues, elige ruta zonal o regional y autoriza el cambio condicionado a comprobar B. | Decisión, responsable y comunicación inicial. |
| 04:00–07:00 | Aplicación y Datos comprueban B directamente con credenciales renovadas. Leen recibos anteriores, crean y releen un pedido sintético y repiten un ID ya confirmado. | Lectura fuerte, escritura y deduplicación correctas, versión y capacidad válidas. Sin corrupción, efectos duplicados ni dependencia obligatoria de A. |
| 07:00–09:00 | Plataforma cambia ambos controles de ARC y vuelve a consultarlos. | A en `Off`, B en `On`. Verifica las respuestas DNS desde redes diferentes. |
| 09:00–13:00 | Plataforma y Aplicación verifican la llegada a B, la renovación de conexiones y el pico pactado. Datos concilia en paralelo. | Tráfico real de prueba por la URL habitual, región de atención B, errores y latencia dentro de objetivo. |
| 13:00–15:00 | Guardia completa dos minutos continuos dentro del SLO. Coordinación registra la hora final y comunica el resultado. | Evidencia de creación y consulta correctas. Si la ventana se rompe, vuelve a medir los 120 s sin cambiar la hora inicial. |

Si terminas una etapa antes, avanza. Si al minuto 13 aún no comienza una ventana válida, escala el riesgo
de incumplimiento. Al superar los 900 s marca el RTO como incumplido y continúa la recuperación segura.
Una página de estado, una respuesta HTTP de salud o un servicio de solo lectura no satisfacen el contrato.

### Cambio de tráfico con ARC

1. Desde fuera de A, comprueba que el operador, la cuenta y el par de ARN de controles coincidan con el
   inventario aprobado. Elige un par de región y URL de los [cinco endpoints del clúster](https://docs.aws.amazon.com/r53recovery/latest/dg/getting-started-cli-routing.control-state.html).
   La firma debe usar la región de ese endpoint. Consulta ambos controles con `GetRoutingControlState`.
2. **El cambio afecta a clientes.** Solo con B habilitada para servir y autorización registrada, usa la
   automatización ensayada del [plano de datos de ARC](https://docs.aws.amazon.com/r53recovery/latest/dg/data-and-control-planes.html).
   Envía A en `Off` y B en `On` en la misma petición [UpdateRoutingControlStates](https://docs.aws.amazon.com/routing-control/latest/APIReference/API_UpdateRoutingControlStates.html).
   Conserva activas las reglas de seguridad. Si el estado de partida es inesperado, investiga antes de cambiarlo.
3. Ante un timeout, rota al siguiente endpoint disponible con su región y consulta el estado antes de reintentar.
   Verifica la ruta completa desde el cliente. Si ARC no está accesible, escala por el camino alternativo
   previamente ensayado. No improvises cambios en IAM o en el [plano de control de Route 53](https://docs.aws.amazon.com/Route53/latest/DeveloperGuide/route-53-concepts.html).
4. Mantén la misma protección contra reintentos en A y B durante la transición. Si un cliente todavía llega
   a A, solo recibe éxito tras una confirmación MRSC válida. Si A está aislada, devuelve error temporal y
   conserva el ID. La aplicación del ejemplo admite ese solapamiento. Si hay tareas exclusivas o sistemas
   de un solo escritor, verifica antes su bloqueo en origen. Ante cualquier duda, detente.

## Cómo medir el simulacro

> [!CAUTION]
> Limita el ejercicio a recursos de prueba identificados y presupuestados. Autoriza ventana, alcance,
> observadores, reversión, límite de carga, duración máxima y condición de parada. Aborta si se afecta
> producción, salen datos del entorno, falla el observador o aparecen efectos inesperados.

1. **Prepara un conjunto cerrado.** Asigna un prefijo único al ensayo. Desde fuera de A registra cada ID
   intentado, contenido canónico, instante UTC, región, respuesta y recibo. Empieza antes del corte, incluye
   una operación justo antes del fallo y mantén la carga durante la interrupción y después. Reserva pedidos
   testigo confirmados en A que nunca se reenvíen. Verifícalos directamente en B antes de permitir que
   vuelva A. Si falta un recibo confirmado, conserva la evidencia del fallo antes de cualquier reparación.
   Una reinserción o una copia tardía podría ocultar la pérdida.
2. **Inyecta una falla por ensayo.** Primero corta solo la ruta a A en el entorno controlado. Repite con
   escalado indisponible, sesión que vence, cliente con DNS antiguo y respuesta perdida después del commit.
   Prueba aparte [aislamiento de una réplica con AWS FIS](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/global-tables-mrsc.html)
   con parada automática. Eso no simula por sí solo la pérdida de toda una región. Finalmente combina el
   aislamiento de A y sus dependencias bajo carga, con B y el testigo conectados. Ensaya también la pérdida
   de comunicación necesaria para confirmar en un entorno controlado y exige rechazo seguro en ese caso.
3. **Cronometra desde el impacto.** Usa el instante de inyección como inicio conocido. En incidentes reales
   reconstruye el primer impacto observable, documenta la incertidumbre y evita certificar el plazo si faltan
   datos. Registra UTC en segundos, redondea el inicio hacia abajo y el final hacia arriba. Mide el tiempo
   transcurrido también con reloj monotónico. El fin incluye la ventana estable.
4. **Cierra la muestra.** Detén el generador una vez completada la ventana. Drena solicitudes en vuelo y
   concilia resultados inciertos por ID mediante lectura fuerte y, si procede, reintento idempotente. Conserva
   el registro inicial de incertidumbre. Si aparece una operación válida que no recibió respuesta, registra su
   resolución con el cliente y el recibo original. No inventes confirmaciones para cuadrar cifras.
5. **Compara con B antes de recuperar A.** Enumera los registros del ensayo completo en la tabla base
   con lectura fuerte y paginación, tras detener las escrituras de prueba. Contrasta cada ID y contenido
   contra el diario externo. Si hay otros efectos, compara sus diarios por separado. Una lectura fallida
   no equivale a un ítem ausente. Una muestra parcial, un contador o el último ID no prueban RPO cero.

### Registrar la evidencia

Copia el [formato JSON](../examples/drp/ensayo.json) a almacenamiento privado. Usa las siete marcas
UTC en orden, con formato `AAAA-MM-DDTHH:MM:SSZ`. Cada marca corresponde a un hito del procedimiento.
`destino_verificado` registra el momento en que B pasa las pruebas directas. `cambio_ruta` indica que ARC
confirmó el estado solicitado. `estable_desde` y `verificacion_final` delimitan la ventana real medida.

- `slo_cumplido_en_b` es un booleano respaldado por métricas y trazas externas. Documenta el SLO,
  la mezcla de operaciones y el enlace a la medición en el [acta privada](../examples/drp/acta.md).
- `confirmadas` y `recuperadas` contienen pares de ID y contenido canónico. Para el ensayo real incluye
  en el segundo campo la referencia del recibo original, el resultado y los datos íntegros acordados,
  serializados del mismo modo en ambos lados. Así detectas una reinserción con el mismo ID. Un reintento
  puede producir dos recibos idénticos y un solo registro. `pendientes` incluye los ID sin resultado determinado.
- El verificador devuelve **0** si la evidencia aportada cumple, **1** ante incumplimiento o pendientes y
  **2** ante evidencia no evaluable, como IDs contradictorios o duplicados en destino. Solo 0 permite
  continuar la revisión. La herramienta no verifica el origen, la exhaustividad ni la veracidad de los datos.

Publica por separado tiempo observado, confirmaciones faltantes, discrepancias y pendientes. Un efecto duplicado
es un fallo de integridad aunque no se haya perdido información. Si la conciliación tarda más, registra su
hora de cierre aparte y mantén el RPO sin confirmar hasta completarla. Si la operación de negocio requiere
conciliar antes de reabrir, incluye ese tiempo en el RTO. Repite tras cambios críticos y con la periodicidad
acordada. Conserva los resultados fallidos y el peor tiempo observado.

## Retorno a A y reversión

**Si B falla al cambiar**, revierte el tráfico solo si A pasa las mismas pruebas de salud, integridad,
capacidad y acceso. Si ninguna región puede confirmar con seguridad, bloquea nuevas confirmaciones,
informa a usuarios y continúa desde el último registro verificable.

Para un retorno planificado, mantén B sirviendo mientras A se recupera. Comprueba versión, credenciales,
rutas y capacidad en A. Espera a que la réplica vuelva a admitir lecturas fuertes y escrituras. Lee desde A
pedidos confirmados en B durante la contingencia. Ejecuta las sondas de alta y reintento por la ruta directa de A.

Con autorización, invierte el par de controles a A `On` y B `Off`. Verifica DNS, sesiones, SLO y conciliación.
Si falla, regresa a B solo después de comprobarla. Conserva las escrituras nuevas en la misma tabla global.
No restaures encima una copia anterior al corte. Registra la duración del retorno y el estado final de las alarmas.

## Retiro de un entorno de prueba

Detén inyecciones y generadores, restaura la ruta segura, retira registros y comprobaciones de prueba y
luego los controles, panel y clúster ARC dedicados. Revisa las dependencias y [limpieza de EKS](06-costos-y-limpieza.md)
en cada región. Los scripts del laboratorio básico no autorizan eliminar estas pilas.

**Atención a datos y costos.** La [plantilla de tabla](../examples/drp/solicitudes-mrsc.yaml) usa
`Retain`. Borrar la pila deja la tabla y sus cargos. Inventaría los recursos por nombre físico antes del retiro.
Con la retención aprobada y el respaldo verificado, separa la tabla de la pila conservándola. Solo para borrar
datos sintéticos autorizados, desde la región original de la tabla retira en una misma actualización la otra
réplica y el testigo según el [procedimiento MRSC](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/global-tables-mrsc.html).
Esto elimina esa réplica y termina la protección regional. Espera el estado regional activo y verifica que
no queden participantes remotos antes de retirar la tabla local si corresponde. Revisa backups, claves, logs,
endpoints, balanceadores, IP y facturación por región. Asigna propietario y caducidad a todo lo retenido.

[Volver a la guía](08-drp-eks.md) · [Índice](../README.md)
