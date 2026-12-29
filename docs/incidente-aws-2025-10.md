# Qué ocurrió en Virginia del Norte el 19 y 20 de octubre de 2025

Revisión documental del 29 de diciembre de 2026 (UTC) · [Aplicar las lecciones al DRP de EKS](08-drp-eks.md)

**Veredicto.** La explicación acierta al identificar el origen en la automatización DNS de DynamoDB en
`us-east-1`. Mezcla los tiempos de varios servicios y exagera las garantías de la arquitectura propuesta.
La decisión más importante para el plan de recuperación es saber **dónde queda guardada una escritura
cuando el cliente recibe el éxito**.

## Cómo se propagó la falla

El [informe posterior al incidente de AWS](https://aws.amazon.com/message/101925/) distingue tres
periodos de impacto. La tabla conserva el horario del informe, PDT (UTC−7). En Colombia se suman dos horas.
La ventana principal fue de **14 h 32 min**, de 01:48 a 16:20 del **20 de octubre en Colombia**.

| Hora PDT | Evidencia y alcance |
| --- | --- |
| 19 oct 23:48 | Fallan nuevas conexiones al endpoint público regional de DynamoDB. |
| 20 oct 01:15 | Algunos servicios internos ya pueden reconectar gracias a mitigaciones. |
| 02:25 → 02:40 | AWS restablece la información DNS a las 02:25 (2 h 37 min). Los clientes recuperan conexiones al expirar cachés hasta las 02:40 (2 h 52 min). |
| 02:25 en adelante | EC2 intenta recuperar el control de los servidores físicos. Hacia las 05:28 vuelven a progresar lanzamientos con restricciones. La propagación de red se normaliza hacia las 10:36 y EC2 completa la recuperación a las 13:50. |
| 05:30 → 14:09 | Ventana de afectación de algunos NLB. AWS mitiga errores de conexión a las 09:36 y vuelve a habilitar la conmutación automática a las 14:09. |
| 14:20 | Fin de la ventana principal. AWS registra trabajos de recuperación de ciertos clústeres Redshift hasta el día 21. |

**Importa el orden.** Un ejecutor DNS validó su plan una sola vez. Tras retrasarse, instaló una versión
antigua sobre una más reciente mientras otro ejecutor iniciaba la limpieza. La limpieza borró el plan
antiguo que acababa de quedar activo. El endpoint se quedó sin direcciones IP y la automatización
ya no pudo repararlo sola. La publicación tardía ocurrió **antes de que se eliminara ese plan**.

```mermaid
flowchart TD
    DNS["DNS de DynamoDB sin direcciones"] --> D["Fallan conexiones nuevas en la región"]
    D --> I["Errores de inicio de sesión y de STS"]
    D --> L["EC2 no renueva las concesiones de gestión de hosts"]
    L --> C["Reintentos internos y congestión en DWFM"]
    C --> N["Se acumulan configuraciones de red pendientes"]
    N --> B["Comprobaciones de salud de NLB oscilan"]
    B --> S["Menos capacidad y nuevos errores en STS y Lambda"]
    C --> K["Dificultades para aumentar capacidad en EKS"]
```

El diagrama resume dependencias del [informe de AWS, apartados EC2, NLB y otros servicios](https://aws.amazon.com/message/101925/).
DWFM es el componente de EC2 que coordina la gestión de los hosts mediante concesiones temporales
(*leases*). Estas concesiones internas son independientes de las políticas IAM del cliente.

## Qué se puede afirmar

| Afirmación | Evaluación | Qué cambia en el diseño |
| --- | --- | --- |
| IAM inició la caída o todos los tokens dejaron de ser válidos | **Incorrecta o sin sustento.** AWS documenta fallos de inicio de sesión, errores y latencia de STS en dos episodios y una dependencia de IAM en Redshift. No documenta invalidación general de sesiones. | Prueba inicio de sesión y renovación de credenciales por separado. Distingue el [plano de control de IAM de su plano de datos regional](https://docs.aws.amazon.com/whitepapers/latest/aws-fault-isolation-boundaries/global-services.html). |
| Millones de reintentos de clientes derribaron EC2 y los balanceadores durante otras 12 horas | **Sin sustento para la cifra y esa atribución.** Hubo congestión de renovaciones en DWFM, retraso de red y oscilación de comprobaciones de NLB. Las instancias EC2 preexistentes permanecieron sanas según AWS. | Conserva capacidad en servicio. Acota tiempos de espera y [reintentos con espera creciente y aleatoria](https://aws.amazon.com/builders-library/timeouts-retries-and-backoff-with-jitter/). |
| Todo EKS y RDS quedó fuera de servicio | **Excesiva.** AWS señala fallos al iniciar contenedores y demoras de escalado en ECS, EKS y Fargate. El informe no basta para atribuir el mismo impacto a todo RDS. | Verifica servicio, operación, región y eventos de la cuenta en [AWS Health](https://health.aws.amazon.com/health/status). Diferencia servir solicitudes de crear capacidad. |
| Multi-AZ no ayudó a nadie y con dos regiones bastaba | **Falsa como regla general.** Varias zonas comparten dependencias regionales. AWS describe tanto capacidad que siguió atendiendo como un traslado del soporte afectado por otra dependencia. | Ensaya dos fallos distintos. Aplica [estabilidad estática](https://docs.aws.amazon.com/whitepapers/latest/aws-fault-isolation-boundaries/static-stability.html) y prueba la región de respaldo sin la primaria. |
| STS global siempre termina en Virginia | **Desactualizada.** En regiones habilitadas por defecto, con resolución DNS de Amazon, la petición puede atenderse localmente. Con otros resolutores o regiones de activación opcional puede ir a Virginia. | Fija [endpoints regionales de STS](https://docs.aws.amazon.com/IAM/latest/UserGuide/id_credentials_temp_region-endpoints.html) y comprueba la región que atendió la petición. |
| Multi-AZ siempre recupera en dos minutos con RPO cero | **No es universal.** Para una [instancia RDS Multi-AZ](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/Concepts.MultiAZ.Failover.html) AWS cita 60–120 s típicos y casos más largos. | Identifica motor, implementación y alcance zonal. Mide también reconexión de clientes y transacciones. |
| Aurora Global Database garantiza menos de un segundo perdido y promoción en menos de un minuto | **Incorrecta como garantía.** En un [failover imprevisto](https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/aurora-global-database-disaster-recovery.html) el RPO suele ser de segundos y el RTO puede ser de minutos. La sincronización de un *switchover* planificado sí permite RPO cero. | El retraso típico no limita la pérdida máxima. Las [réplicas de lectura RDS](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_ReadRepl.html) también replican de forma asíncrona. |
| Basta activar Global Tables | **Incompleta.** [MREC es el modo por defecto](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/V2globaltables_HowItWorks.html) y replica de forma asíncrona. [MRSC](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/global-tables-mrsc.html) cubre escrituras confirmadas con restricciones. | Verifica el modo, las regiones, la unidad atómica y el punto de confirmación de la aplicación. |
| Activo-activo es siempre ideal y el costo será de 1,3 a 2 veces | **No demostrado.** La opción depende de la consistencia necesaria, los picos de demanda, el riesgo y los costos fijos y variables. | Compara [estrategias de recuperación](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel13-bp02.html) con mediciones y cotizaciones para el caso real. |

## Alcance de las noticias

En Colombia hay reportes de intermitencias en [Bancolombia y Nequi](https://www.larepublica.co/finanzas/bancolombia-y-nequi-continuan-presentando-intermitencias-en-sus-servicios-digitales-4252439).
[Davivienda indicó](https://www.elpais.com.co/economia/davivienda-se-pronuncio-tras-caida-global-de-sus-sistemas-que-dijo-2056.html)
afectación de la aplicación y la atención telefónica, con otros canales disponibles.
También hubo reportes sobre [Snapchat y Reddit](https://anewz.tv/world/world-news/14455/amazons-aws-struggles-to-recover-after-major-outage/news)
y [Zoom](https://abcnews.com/Business/widespread-internet-outage-aws-monday/story?id=126672671).
Son fuentes sobre el impacto percibido. Con ellas no se puede reconstruir la arquitectura de cada empresa,
atribuirle una dependencia concreta de IAM ni afirmar pérdida de dinero o de datos.

**Qué conservar de las recomendaciones.** Prepara capacidad y permisos antes del incidente, prueba
las dependencias reales de la aplicación y cambia el tráfico mediante mecanismos ya configurados.
Si un canal solo puede mostrar información antigua, identifica su fecha y restringe las operaciones
según la política del negocio. Un saldo en caché no acredita que se pueda autorizar una transferencia.

[Volver al índice](../README.md) · [Construir y ensayar el plan](08-drp-eks.md)
