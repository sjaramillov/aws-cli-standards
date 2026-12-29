# 8. Construir un DRP para EKS con RTO de 15 minutos y RPO cero

Revisión técnica del 29 de diciembre de 2026 (UTC) · [Qué ocurrió en AWS en octubre de 2025](incidente-aws-2025-10.md) · [Procedimiento de emergencia](drp-operacion.md)

**¿Qué prometemos cuando la API devuelve un recibo?** Imagina que a las 12:00:00 se pierde la región
donde Kýron registra los pedidos de la flota. A las 11:59:59 un capitán recibió el comprobante `op-01`.
Debe poder recuperarlo en la segunda región, aunque la primera nunca vuelva. A más tardar a las
12:15:00 los capitanes también deben poder registrar y consultar pedidos nuevos.

Este es un **plan de recuperación ante desastres** (DRP) de referencia. Parte del [modelo de la flota](00-conceptos.md#cómo-leer-la-metáfora).
Aquí hay dos flotas independientes, cada una con su propio plano de control EKS. Los pedidos viven fuera de
Kubernetes. El [laboratorio básico](../examples/workloads/hello.yaml) solo tiene una réplica de una aplicación de
ejemplo y un Service interno. Completarlo no prueba estos objetivos.

| Objetivo | Criterio de aceptación del ejemplo |
| --- | --- |
| RTO (tiempo máximo de recuperación) ≤ 15 min | Desde el impacto hasta completar en B dos minutos continuos con el nivel de servicio acordado, por la ruta habitual del cliente. Incluye detección, decisión, cambio y validación. Máximo 900 s. |
| RPO (pérdida de datos tolerable, expresada en tiempo) = 0 | Ninguna ventana de pérdida admisible. Cada pedido confirmado antes o durante el incidente debe existir íntegro al recuperarse. Compara cada recibo con su registro. |
| Integridad adicional | Un único efecto por ID de operación. Resuelve respuestas inciertas, cambios de contenido y operaciones inesperadas antes de aprobar el ensayo. |

Los [objetivos de recuperación](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel13-bp01.html)
dependen del servicio y el incidente. El alcance aquí es **crear una solicitud inmutable y consultarla por ID
ante la pérdida de una región**. Se asume que B, la tercera región participante, el acceso y la ruta de
recuperación conservan conectividad. El negocio debe aprobar el alcance y los umbrales. Aún hay que medirlos.

## 1. Prueba local sin cuenta de AWS

Desde la raíz del repositorio, con Python 3, compara los recibos del cliente y los registros recuperados.
El [ejemplo sintético](../examples/drp/ensayo.json) simula una respuesta repetida para `op-02`.

```bash
python3 scripts/verificar_drp.py examples/drp/ensayo.json
```

El resultado esperado es `CUMPLE` con **690 s** de recuperación, **120 s** estables y **3** pedidos únicos.
Ahora simula que un pedido confirmado desapareció del destino, sin modificar el archivo del repositorio.

```bash
python3 -c 'import json,sys
d = json.load(open("examples/drp/ensayo.json", encoding="utf-8"))
d["recuperadas"].pop()
json.dump(d, sys.stdout)' | python3 scripts/verificar_drp.py /dev/stdin
```

Obtendrás `NO CUMPLE` y `faltantes=1` pese a recuperar el servicio con tiempo de sobra.
El [verificador](../scripts/verificar_drp.py) contrasta la evidencia que le entregas. No llama a AWS ni
observa el tráfico. Los tres pedidos ilustran la conciliación, sin representar una prueba de carga.
Sigue el [protocolo de medición](drp-operacion.md#cómo-medir-el-simulacro) para
recopilar evidencia independiente.

## 2. Elegir qué se protege

Si A deja de responder **entre la confirmación al cliente y la copia a B**, una réplica asíncrona puede
perder ese pedido. Un minuto menos en la conmutación no lo recuperará. Por eso la primera decisión es
cómo se confirma una escritura.

| Opción de datos | Qué permite afirmar ante una caída regional imprevista |
| --- | --- |
| Backup, snapshot o volumen de una zona | Permite planificar una restauración. La antigüedad de la copia y el tiempo de reconstrucción requieren objetivos propios. |
| [RDS con réplica de lectura](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_ReadRepl.html), [Aurora Global Database](https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/aurora-global-database-disaster-recovery.html) o [DynamoDB MREC](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/V2globaltables_HowItWorks.html) | La replicación entre regiones es asíncrona. Puede faltar una operación ya confirmada. Una conmutación planificada de Aurora sin pérdida no reproduce este desastre. |
| [DynamoDB MRSC](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/global-tables-mrsc.html) | Ofrece RPO cero para escrituras reconocidas. Encaja en este ejemplo de un ítem por pedido. Requiere coordinación entre regiones. No admite las API de transacciones ni TTL de ítems. |
| [Aurora DSQL multirregión](https://docs.aws.amazon.com/aurora-dsql/latest/userguide/disaster-recovery-resiliency.html) | Candidata si una operación modifica varias filas en una transacción SQL. Evalúa compatibilidad, regiones, latencia, [aislamiento por instantánea, conflictos y reintentos](https://docs.aws.amazon.com/aurora-dsql/latest/userguide/working-with-concurrency-control.html) antes de elegirla. |

**Límite importante para pagos.** Guardar una solicitud de transferencia no demuestra que débito, crédito
y liquidación hayan ocurrido juntos. Si esos pasos son parte del compromiso, detén la adopción del ejemplo.
Diseña las invariantes contables y la transacción que las protege, incluye en ella la intención de envío
(*outbox*) cuando corresponda y exige deduplicación y conciliación con el tercero. Para procesos de un único
escritor, exige además exclusión verificable en el recurso de escritura, por ejemplo una generación que el
almacén valide en cada transacción. Ante dudas sobre el escritor anterior, bloquea el nuevo.

También quedan fuera la pérdida simultánea de dos regiones, una corrupción replicada, un borrado malicioso
y el fallo común del proveedor de identidad. Diseña y ensaya recuperación aislada para cada riesgo.
La replicación también propaga errores.

## 3. Diseñar dos regiones independientes

El ejemplo usa *hot standby*. A recibe el tráfico normal. B tiene nodos, Pods y rutas activos y capaces de
absorber todo el pico. Solo recibe pruebas hasta la conmutación. [Otras estrategias](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel13-bp02.html)
pueden ser más económicas. Un *warm standby* reducido necesita escalar y un *pilot light* necesita arrancar
componentes. Ninguna de esas acciones entra en el presupuesto de este diseño.

```mermaid
flowchart TB
    U["Cliente con ID estable"] -->|consulta DNS| DNS["Route 53 · registros de failover"]
    OP["Operador fuera de A"] --> ARC["ARC · controles A y B"]
    ARC -->|estado de los health checks| DNS
    DNS -.->|respuesta normal| A
    DNS -.->|respuesta de contingencia| B
    subgraph RA["A · us-east-1 · Virginia"]
        A["Balanceador A"] --> EA["EKS A · API en varias AZ"]
        EA --> DA["DynamoDB · réplica A"]
    end
    subgraph RB["B · us-east-2 · Ohio"]
        B["Balanceador B"] --> EB["EKS B · API en varias AZ"]
        EB --> DB["DynamoDB · réplica B"]
    end
    DA <--> DB
    DA <--> W["Testigo MRSC · us-west-2 · Oregón"]
    DB <--> W
```

Las flechas punteadas representan la selección DNS. El cliente abre la conexión directamente con el
balanceador elegido. Las flechas inferiores resumen la coordinación interna de una única tabla global.
El testigo conserva datos cifrados del registro de escrituras. No sirve consultas, tampoco es un tercer EKS.

El [modo MRSC](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/global-tables-mrsc.html)
usa tres regiones de un conjunto admitido, con tres réplicas o dos y un testigo. Antes de confirmar,
DynamoDB replica el cambio de forma síncrona en al menos otra región participante. Si cae A, B debe poder
comunicarse con el testigo para escribir y hacer lecturas fuertes. Si B queda aislada, devuelve indisponibilidad
para esas operaciones. **No confirmes localmente para ganar tiempo.** Escala la posible infracción del RTO
y protege las confirmaciones anteriores.

## 4. Construir antes de la emergencia

> [!WARNING]
> Dos clústeres con capacidad completa, tablas, respaldos, red y controles de ARC generan cargos aun sin tráfico.
> Calcula costos de operación, prueba y recuperación en [AWS Pricing Calculator](https://calculator.aws/).
> Incluye nodos y planos de control, IP, NAT o endpoints, balanceadores, registros, claves y transferencia aplicable.
> Revisa residencia del dato también en el testigo. Usa cuentas de prueba autorizadas, datos ficticios y una
> fecha de retiro. Ningún paso de este capítulo está ejecutado en tu cuenta.

### Paso A. Inventario y capacidad

1. Registra la operación crítica, quién la autoriza, qué prueba el recibo y qué sistemas deben funcionar
   para crear y consultar un pedido. Dibuja dependencias de entrada y salida, incluso terceros y autenticación.
2. Acuerda un pico y un objetivo de servicio (SLO). Por ejemplo, en cada minuto de verificación exige
   **100 solicitudes/s** por la ruta pública en B, con creación y consulta autenticadas, al menos **99,9 %**
   correctas y latencia p95 **≤ 500 ms** por operación. Toda creación de la sonda debe poder leerse con el
   contenido correcto. Sustituye estos valores por los acordados y ensaya el pico y las ráfagas.
3. Crea una VPC y un [clúster EKS independiente por región](https://docs.aws.amazon.com/eks/latest/best-practices/reliability.html)
   mediante infraestructura como código (IaC). Distribuye nodos, subredes, salidas, balanceadores y Pods en
   tres zonas de disponibilidad (AZ) por región en este ejemplo. Verifica direcciones IP, cuotas y límites
   del servicio de datos bajo carga en cada región.
4. Usa `topologySpreadConstraints` por `topology.kubernetes.io/zone` y por host, réplicas listas,
   solicitudes de CPU y memoria y comprobaciones de disponibilidad (*readiness*). Verifica la distribución real
   y el tráfico por zona. Un [PodDisruptionBudget](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/)
   limita ciertas interrupciones voluntarias. La pérdida de una AZ puede superar ese presupuesto.

**Cuenta rápida.** Si cada zona sostiene 100 solicitudes/s dentro del SLO, las tres sostienen 300.
Con 180 solicitudes/s se usa el 60 %. Tras perder una zona, las dos restantes operarían al 90 %
(180/200). Si la latencia ya se dispara al 80 %, falta capacidad. Repite el cálculo con el cuello de
botella real y valida sin depender de nuevos nodos. Esa es la prueba de [estabilidad estática](https://docs.aws.amazon.com/whitepapers/latest/aws-fault-isolation-boundaries/static-stability.html).

### Paso B. Crear la tabla de solicitudes

1. En una cuenta de prácticas, prepara **una sola pila** de CloudFormation en `us-east-2` con
   [solicitudes-mrsc.yaml](../examples/drp/solicitudes-mrsc.yaml). La plantilla crea solo la capa de datos.
   Define `AWS::DynamoDB::GlobalTable`, pago por uso, clave de texto `id`, modo `STRONG`, las dos réplicas y el
   testigo del diagrama. Activa recuperación a un punto en el tiempo (PITR) en ambas réplicas. El nombre
   generado aparece en la salida `NombreTabla`.
2. Revisa el conjunto de cambios de tipo `CREATE` con el rol de despliegue autorizado. Debe proponer una tabla
   global nueva. Si ves un reemplazo, datos existentes u otras regiones, detente. Comprueba permisos de la
   [pila en todas las regiones](https://docs.aws.amazon.com/AWSCloudFormation/latest/TemplateReference/aws-resource-dynamodb-globaltable.html)
   y la política de cifrado. La plantilla utiliza el cifrado predeterminado. Para claves propias, prepara
   acceso local a una clave por réplica y prueba la recuperación con esas claves.
3. Tras la aprobación del costo, aplica el conjunto de cambios con el flujo de tu organización y espera
   `CREATE_COMPLETE`. Si falla, revisa los eventos y cualquier recurso retenido antes de reintentar.
   En una migración desde otro sistema, diseña carga inicial, conciliación y corte por separado.
   No cambies el tipo de una tabla existente en la plantilla.
4. Desde una identidad de solo lectura, usa [AWS CLI v2 y un perfil temporal](01-prerrequisitos.md).
   Define `AWS_PROFILE` con tu perfil, `EXPECTED_AWS_ACCOUNT_ID` con la cuenta autorizada y `DR_TABLE`
   con la salida `NombreTabla`.
   Estas consultas son para la preparación, fuera de la emergencia.

```bash
(
  set -eu
  : "${AWS_PROFILE:?falta perfil}" "${EXPECTED_AWS_ACCOUNT_ID:?falta cuenta}" "${DR_TABLE:?falta tabla}"
  for region in us-east-1 us-east-2; do
    cuenta=$(aws sts get-caller-identity --profile "$AWS_PROFILE" --region "$region" \
      --query Account --output text --no-cli-pager)
    test "$cuenta" = "$EXPECTED_AWS_ACCOUNT_ID" || exit 1
    printf 'Región %s\n' "$region"
    aws dynamodb describe-table --profile "$AWS_PROFILE" --region "$region" \
      --table-name "$DR_TABLE" --output json --no-cli-pager \
      --query 'Table.{Tabla:TableStatus,Modo:MultiRegionConsistency,Replicas:Replicas[].[RegionName,ReplicaStatus],Testigo:GlobalTableWitnesses[].[RegionName,WitnessStatus]}'
  done
)
```

Exige `STRONG`, tabla local `ACTIVE` en ambos lados, réplica remota `ACTIVE` y testigo en `us-west-2` con
`WitnessStatus` igual a `ACTIVE`. Un campo ausente requiere investigación. Verifica también PITR por región y
restaura un pedido sintético en una tabla aislada. [DescribeTable](https://docs.aws.amazon.com/cli/latest/reference/dynamodb/describe-table.html)
muestra la configuración. La prueba de servicio exige operaciones de datos.

### Paso C. Definir la confirmación en la API

Usa la misma imagen y contrato en A y B. Cada aplicación accede a su réplica regional. El cliente genera un
ID estable antes del primer envío y lo conserva al reintentar. Incluye la identidad autorizada del propietario
en la clave lógica y comprueba permisos en cada lectura. Guarda en **un solo ítem** el ID, contenido canónico
inmutable, resultado y recibo. Genera una referencia de recibo única para cada intento de inserción y
devuelve siempre la que quedó almacenada. La API del ejemplo solo permite crear y consultar.

```text
crear(id, pedido):
    intentar PutItem con ConditionExpression = "attribute_not_exists(id)"
    si DynamoDB confirma, devolver el recibo guardado
    ante condición incumplida o respuesta incierta, consultar ese ID con lectura fuerte
        mismo propietario y contenido → devolver el recibo original
        contenido distinto → rechazar el conflicto sin sobrescribir
        resultado desconocido → reintentar con el mismo ID y la misma condición
    al agotar el plazo, informar resultado pendiente de conciliación sin declarar éxito
```

La [escritura condicional](https://docs.aws.amazon.com/amazondynamodb/latest/APIReference/API_PutItem.html)
evita sobrescribir el comprobante. Usa `GetItem` con `ConsistentRead=true` sobre la tabla base. Las
[lecturas por defecto y los índices secundarios globales](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/HowItWorks.ReadConsistency.html)
pueden devolver datos anteriores. Ante `ReplicatedWriteConflictException`, limita los reintentos con espera
creciente y aleatoria. Un timeout no demuestra que la escritura fallara.

**Prueba decisiva.** Confirma `op-01` en A y léela inmediatamente en B. Envía de nuevo el mismo ID y contenido
a B y exige el mismo recibo. Cambia el pedido conservando el ID y exige rechazo. Repite con envíos simultáneos
y una respuesta perdida tras la escritura. Incluso si quedan conexiones abiertas hacia A, ambas regiones aplican
la misma condición en la misma tabla. La seguridad de este modelo depende de que ningún otro proceso pueda
sobrescribir el pedido ni producir un segundo efecto.

### Paso D. Preparar las dependencias regionales

| Componente | Qué debe poder demostrar B con A inaccesible |
| --- | --- |
| Red, DNS y TLS | El cliente resuelve y negocia el mismo nombre. El balanceador llega a Pods listos. VPC, rutas, salida, políticas de red, certificados y endpoints privados permiten acceso local a los servicios requeridos. |
| Identidad | El operador entra por una ruta de emergencia ensayada con MFA. Access Entries, RBAC y roles ya existen. Un Pod renueva credenciales con [Pod Identity y EKS Auth](https://docs.aws.amazon.com/eks/latest/userguide/pod-id-agent-setup.html) o con IRSA y [STS regional](https://docs.aws.amazon.com/IAM/latest/UserGuide/id_credentials_temp_region-endpoints.html) según el diseño. El usuario final también puede autenticarse. |
| Versión y secretos | Revisa el mismo digest en ECR regional, incluso [imágenes anteriores a la regla de replicación](https://docs.aws.amazon.com/AmazonECR/latest/userguide/replication-backfill.html). Prueba [secretos locales y rotación](https://docs.aws.amazon.com/secretsmanager/latest/userguide/replicate-secrets.html), permisos y descifrado. CI, GitOps y estado de IaC no están en la ruta de emergencia. |
| Estado adicional | Inventaría volúmenes, objetos, sesiones, colas, cron y consumidores. Aquí son prescindibles o reconstruibles. Si una cola, un archivo o un tercero contiene la única evidencia de éxito, el alcance de RPO cero queda sin demostrar. |
| Operación | Sondas externas, alarmas, bitácora, guardias, credenciales y procedimiento accesibles desde fuera de A. Prueba la renovación de sesión durante el ensayo. |

### Paso E. Configurar la conmutación

Crea antes del ensayo los dos balanceadores y un clúster de [Amazon Application Recovery Controller (ARC)](https://docs.aws.amazon.com/r53recovery/latest/dg/introduction-components-routing.html).
En un panel configura un control por región, A en `On` y B en `Off`. Vincula cada control a su comprobación
de estado de Route 53. Usa dos registros de *failover* del mismo nombre y tipo, primario A y secundario B,
cada uno apuntando a su balanceador con la comprobación correspondiente. Repite para IPv6 si lo sirves.
Prueba la [regla de seguridad](https://docs.aws.amazon.com/r53recovery/latest/dg/routing-control.safety-rules.html)
que exige al menos un control activo. Si ambos registros parecen enfermos,
[Route 53 puede devolver el primario](https://docs.aws.amazon.com/Route53/latest/DeveloperGuide/health-checks-how-route-53-chooses-records.html).

El control de ARC expresa una decisión operativa. Mide la salud real con sondas independientes que lean y
escriban por la ruta regional antes de desviar clientes. Prepara los cinco pares de región y endpoint de ARC
y los identificadores de los controles fuera de A. Ensaya la rotación de endpoints y las cachés DNS de
clientes reales. DNS no cierra conexiones existentes ni bloquea escrituras al origen.

**Siguiente paso.** Ejecuta en un entorno autorizado el [procedimiento de conmutación, retorno y retiro](drp-operacion.md)
y guarda el [acta de evidencias](../examples/drp/acta.md) fuera del repositorio público.

[Volver al índice](../README.md) · [Estándar empresarial](07-estandar-empresarial.md)
