# Telemetría M2 · Grupo 1

Implementada en `feature/telemetria-otel`, tomando la spec 133 y la rama local
`impl/133-telemetria` de G17 como referencia. Sin nueva spec, cambios al contrato,
reglas de negocio, datos, autenticación o archivos de G17.

## Métricas

Mismo meter **`modulo-clientes`**, nombres y etiqueta `resultado` que G17:

| Contador | `resultado` | Para qué sirve |
|---|---|---|
| `m2_bloqueos_creados_total` | `creado`, `rechazado` | Altas efectivas y rechazos al bloquear. |
| `m2_estado_cuenta_consultas_total` | `exitosa`, `rechazada` | Uso de la consulta de habilitación. |
| `m2_calificaciones_registradas_total` | `creada`, `rechazada` | Calificaciones y rechazos de las reglas del viaje. |

Los decoradores envuelven los endpoints después de las dependencias/validaciones de
FastAPI: éxito al volver y rechazo solo por 4xx lanzados desde el endpoint (incluidos
403 de dueño y 404 de perfil). Autenticación, roles, scopes, formato y 5xx no suman rechazo
de negocio; se observan en HTTP/trazas. Los contadores se reinician con el proceso.

También se exportan duración/solicitudes HTTP, solicitudes en curso, RSS y tiempo de CPU
del proceso; trazas de FastAPI, PyMongo, HTTPX (M6) y urllib (JWKS de Keycloak), con sus
relaciones padre/hijo. Se filtran URLs concretas, query strings, encabezados, cuerpos,
sentencias y eventos/descripciones de excepción. No se exportan logs a Loki.
Sin endpoint no se activan instrumentaciones/exportadores. Con endpoint se exporta en
segundo plano; el lifespan vacía lotes al detener uvicorn. Inicio/cierre usan su logger.

## Avance frente a G17

| Área | Grupo 1 | Grupo 17 |
|---|---|---|
| API | Perfil, direcciones, preferencias, estado, bloqueos, historial y calificaciones. | Mismas capacidades del dominio. |
| Front | Perfil, direcciones, preferencias y operador; historial/calificaciones pendientes (T04). | Panel para las 20 operaciones. |
| Idempotencia | Clave obligatoria sin respuesta guardada. Repetir bloqueo crea otro; repetir calificación da 409. | Respuestas persistidas y control de concurrencia. |
| Estado | MongoDB en cada pedido. | PostgreSQL y caché opcional Redis con TTL e invalidación. |
| M6 | HTTP, timeout y un reintento; reenvía token del cliente; mock disponible. | Integración con contrato M6 y token de servicio de Keycloak. |
| Técnica | Python/FastAPI/MongoDB y RSS/CPU. | Node/Fastify/PostgreSQL/Redis y runtime Node. |

Las tres métricas son comparables, con la salvedad de los reintentos: G1 cuenta cada
creación real de bloqueo, incluso con clave repetida. No se implementa idempotencia aquí.

La spec 133 revisada en `spec/133-telemetria` es más reciente que su implementación local:
G17 cuenta cualquier `catch`, incluidos 5xx, como rechazo; cuenta respuestas idempotentes
como éxitos y activa todas las auto-instrumentaciones sin el filtrado pedido por la spec.
Inicia el SDK antes de `arranque.ts`, pero eso no demuestra por sí solo cobertura ESM.
G1 conserva nombres/etiquetas y sigue la definición de la spec. G17 queda intacto.

## Variables

Backend G1, **`m2-clientes/.env`** (copiar `.env.example` si todavía no existe), para uvicorn:

```dotenv
MONGO_URL=mongodb://localhost:27017
MONGO_DB=m2_clientes_db
MONGO_TIMEOUT_MS=2000
M6_URL=http://localhost:3000
M6_TIMEOUT_SEGUNDOS=2
JWKS_URL=http://localhost:8080/realms/ds-2026-realm/protocol/openid-connect/certs
JWT_ISSUER=
JWT_AUDIENCE=
EXIGIR_SCOPES=false
CORS_ORIGINS=http://localhost:5173
OTEL_EXPORTER_OTLP_ENDPOINT=https://<HOST-OTLP-DE-TU-STACK>/otlp
OTEL_EXPORTER_OTLP_HEADERS=Authorization=Basic%20<BASE64-DE-GRAFANA>
OTEL_SERVICE_NAME=m2-clientes-grupo-1
OTEL_METRIC_EXPORT_INTERVAL=10000
```

Copiá endpoint/autorización reales del stack. El Base64 representa `<instance-id>:<token>`
y también es secreto; en Python usá **`Basic%20`**, sin volver a codificar el Base64.
Se agregan `/v1/metrics` y `/v1/traces`, usando HTTP/protobuf. Endpoint vacío desactiva
telemetría; intervalo en milisegundos (SDK: 60000 si se omite). Estos valores de seguridad
son los del entorno local existente; con otro realm ajustá issuer/audience/scopes a sus tokens.

Frontend G1, **`frontend/.env`**:

```dotenv
VITE_API_URL=http://localhost:8000
VITE_KEYCLOAK_URL=http://localhost:8080
VITE_KEYCLOAK_REALM=ds-2026-realm
VITE_KEYCLOAK_CLIENT_ID=m2-frontend
VITE_KEYCLOAK_SCOPE=
```

Sin variables OTEL ni secretos Grafana en el front. Reiniciá Vite al cambiar `VITE_*`.

Backend G17, **`.env` en su raíz**, solo referencia y sin cambiar sus otras variables:

```dotenv
OTEL_EXPORTER_OTLP_ENDPOINT=https://<MISMO-HOST-OTLP>/otlp
OTEL_EXPORTER_OTLP_HEADERS=Authorization=Basic <MISMO-BASE64>
OTEL_SERVICE_NAME=m2-clientes-grupo17
```

El `.env` local de G17 usa `m2-clientes-grupo17` (confirmado con autorización del usuario).
Conservá ese nombre para no cambiar las series existentes. Compose lee ese `.env`; para Node directo,
pasá las variables al entorno del proceso (su código no carga `.env` automáticamente).
Su Compose no reenvía `OTEL_METRIC_EXPORT_INTERVAL`: queda el intervalo SDK, normalmente
60 s. No se trasladan las variables `M2_*` de G17 a Python.

## Levantar G1

Desde la raíz `2026-01-TPI`, con Docker Desktop iniciado, Python 3.13 y Node 22 o superior.
Si G17 ocupa 8080/3000, reutilizá un Keycloak compatible ajustando variables o detené los
servicios que ocupan esos puertos. No ejecutes dos APIs en el mismo puerto.

```powershell
docker compose -f keycloak/docker-compose.yml --env-file keycloak/.env up -d
docker compose -f m2-clientes/docker-compose.yml --profile api up -d mongodb m6-simulado
cd m2-clientes
py -3.13 -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt -r requirements-dev.txt
# Creá/editá .env antes de iniciar uvicorn.
python -m uvicorn main:app --reload --port 8000
```

Si ya tenés entorno 3.13, usalo e instalá requirements actualizados. API en
`http://localhost:8000`, Swagger `/docs`, salud `/health`; mock M6 en 3000.
Alternativa: desde `m2-clientes`, configurá `.env` y ejecutá
`docker compose --profile api up -d --build` en lugar de uvicorn. Compose reenvía las
cuatro variables OTEL y usa los nombres internos de MongoDB/M6 existentes.
La imagen publicada anteriormente no contiene estos cambios: usá build local.

Frontend en otra terminal, desde la raíz:

```powershell
cd frontend
npm ci
npm run dev
```

Abrí `http://localhost:5173`. Prepará Keycloak según README principal, paso 3: cliente
público `m2-frontend`, Standard flow, redirect `http://localhost:5173/*`, Web origins
`http://localhost:5173`, roles exactos `CLIENTE`/`OPERADOR`. Usá un usuario de cada rol;
la cuenta de servicio `grupo-01` no sirve para login interactivo. No se modifica el realm.

## Generar tráfico

1. Ingresá como CLIENTE (`cliente-demo`, contraseña configurada localmente) y creá el perfil.
   Copiá `clienteId` desde la respuesta de `/api/v1/clientes` en Network del navegador.
2. En otra sesión/perfil del navegador ingresá como OPERADOR. En **Panel del operador**,
   pegá el UUID y pulsá **Buscar**: suma consulta de estado `exitosa`.
3. Completá **Motivo** y pulsá **Bloquear cuenta**: suma bloqueo `creado` y vuelve a
   consultar estado. Recargar el front del cliente bloqueado consulta estado también;
   el componente del cliente ACTIVO no llama al endpoint de estado.
4. Intentá un bloqueo con **Hasta** pasada: 422 y bloqueo `rechazado`. Buscar un cliente
   inexistente con UUID válido suma consulta de estado `rechazada`.
5. **Calificaciones no tiene pantalla todavía.** Copiá el access token CLIENTE desde
   Network para uso local (no lo guardes en archivos) y ejecutá:

```powershell
$clienteId = '<UUID-del-cliente-con-perfil>'
$tokenCliente = '<access_token-del-CLIENTE>'
$headersCliente = @{ Authorization = "Bearer $tokenCliente" }
# Listar primero: el mock genera los viajes en memoria al hacer este pedido.
$historial = Invoke-RestMethod "http://localhost:8000/api/v1/clientes/$clienteId/viajes" -Headers $headersCliente
$viaje = $historial.items | Where-Object { $_.estado -eq 'COMPLETED' -and -not $_.calificado } | Select-Object -First 1
$headersCliente['Idempotency-Key'] = [guid]::NewGuid().ToString()
$cuerpo = @{ viajeId = $viaje.viajeId; puntaje = 5 } | ConvertTo-Json
Invoke-RestMethod "http://localhost:8000/api/v1/clientes/$clienteId/calificaciones" `
    -Method Post -Headers $headersCliente -ContentType 'application/json' -Body $cuerpo
```

El 201 suma calificación `creada`; repetir el POST da 409 y suma `rechazada`. También
podés hacerlo desde `/docs` con token e Idempotency-Key. Tras reiniciar el mock, listá
de nuevo: `GET /trips/{id}` solo encuentra viajes generados en ese proceso.
Esperá 10–30 s con el ejemplo G1. Para `rate`/`increase` generá varias operaciones
durante al menos un minuto: un único dato inicial no permite calcular tasas.

## Grafana Cloud: mismo dashboard

No hace falta otra instancia, datasource, Collector, Prometheus ni dashboard.

1. **Grafana Cloud Portal → tu stack existente → OpenTelemetry → Configure**: copiá
   endpoint y autorización. Si generás token, permisos `metrics:write` y `traces:write`
   del stack. No uses URLs de remote write/Tempo como base OTLP. Configurá solo el backend.
2. En **Explore**, mismo datasource Prometheus de G17, consultá:

   ```promql
   m2_estado_cuenta_consultas_total{job="m2-clientes-grupo-1"}
   ```

   Sin namespace, Grafana traduce `service.name` a `job`. Los contadores aparecen
   al ejecutar cada operación, no cuentan los documentos que ya había en la base.
3. Dashboard → **Settings → Variables → Add variable**: tipo **Custom**, nombre
   **`servicio`**, valores **`m2-clientes-grupo17,m2-clientes-grupo-1`**, **Multi-value** para
   comparar ambos. Si ya hay selector, agregá G1 allí.
4. En los tres paneles de negocio, reemplazá `job="m2-clientes-grupo17"` por
   **`job=~"${servicio:regex}"`** (agregalo si no hay filtro). Conservá nombres,
   `resultado` y datasource. Ejemplos con leyenda **`{{job}} · {{resultado}}`**:

   ```promql
   sum by (job, resultado) (rate(m2_bloqueos_creados_total{job=~"${servicio:regex}"}[$__rate_interval]))
   sum by (job, resultado) (rate(m2_estado_cuenta_consultas_total{job=~"${servicio:regex}"}[$__rate_interval]))
   sum by (job, resultado) (rate(m2_calificaciones_registradas_total{job=~"${servicio:regex}"}[$__rate_interval]))
   ```

   Para cantidades del rango elegido usá `increase(...[$__range])` en lugar de `rate`.
5. Conservá paneles Node/SQL/Redis de G17 y agregá equivalentes G1 al mismo dashboard:

   ```promql
   # Requests/s
   sum(rate(http_server_duration_milliseconds_count{job="m2-clientes-grupo-1"}[$__rate_interval]))
   # Porcentaje 5xx
   100 * sum(rate(http_server_duration_milliseconds_count{job="m2-clientes-grupo-1",http_status_code=~"5.."}[$__rate_interval]))
       / sum(rate(http_server_duration_milliseconds_count{job="m2-clientes-grupo-1"}[$__rate_interval]))
   # p95 en segundos
   histogram_quantile(0.95, sum by (le) (rate(http_server_duration_milliseconds_bucket{job="m2-clientes-grupo-1"}[$__rate_interval]))) / 1000
   # RSS en bytes
   sum(process_memory_usage_bytes{job="m2-clientes-grupo-1"})
   # Núcleos de CPU usados por el proceso
   sum(rate(process_cpu_time_seconds_total{job="m2-clientes-grupo-1"}[$__rate_interval]))
   ```

   Son nombres de las convenciones por defecto. Confirmalos en el explorador: Grafana
   normaliza puntos/unidades/sufijos según la ingesta. Si el stack preserva nombres OTLP
   o cambia convenciones HTTP, elegí la serie equivalente. RSS Python no es heap Node;
   no mezcles histogramas en milisegundos con otros en segundos.
6. **Explore → Tempo**: **`{ resource.service.name = "m2-clientes-grupo-1" }`**. Abrí una
   traza de calificación: FastAPI → M6 y JWKS/Keycloak cuando se bajan las claves (hay caché).
   MongoDB real genera spans PyMongo; `mongomock` no. Investigá aquí los 5xx sin sumar
   rechazo de negocio. No se exportan nuevos logs a Loki.

No hay JSON del dashboard en los repositorios ni se inspeccionó tu cuenta: estas son
las consultas y pasos concretos; falta verificar tu ingesta privada con credenciales reales.
Referencias: [configurar OTLP](https://grafana.com/docs/grafana-cloud/send-data/otlp/send-data-otlp/),
[conversión de nombres/labels](https://grafana.com/docs/grafana-cloud/send-data/otlp/otlp-format-considerations/),
[exportadores Python](https://opentelemetry.io/docs/languages/python/exporters/).

## Verificación

En `m2-clientes`: `python -m pytest`. Las pruebas anteriores protegen contrato/reglas.
`tests/test_telemetria.py` verifica contadores/etiquetas/reintentos, exclusión de 5xx,
modo desactivado y endpoint inválido sin revelarlo. Otra prueba usa un receptor OTLP
local y un proceso Python nuevo: decodifica protobuf, verifica autorización/privacidad,
HTTP/CPU/RSS y trazas HTTPX/urllib con padres/hijos, sin credenciales reales. Se repite
con el receptor devolviendo 503 para comprobar que la API y el cierre siguen funcionando.
