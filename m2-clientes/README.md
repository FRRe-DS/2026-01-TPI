# Módulo 2 - Gestión de Clientes (TPI 2026)

Microservicio de clientes de la plataforma de movilidad. Implementa el contrato común de M2,
acordado entre el Grupo 1 y el Grupo 17: [`../contratos/m2_clientes/openapi.yml`](../contratos/m2_clientes/openapi.yml).

Hoy cubre las etapas 1 a 4: salud, perfil (RF-2.1), direcciones frecuentes (RF-2.2), preferencias (RF-2.3), estado de cuenta con bloqueos (RF-2.6), historial de viajes (RF-2.4) y calificaciones al conductor (RF-2.5). El historial y las calificaciones consultan los viajes mediante la API de M6.

## Cómo instalarlo y correrlo

Las instrucciones completas (requisitos, Keycloak, MongoDB, esta API y el front) están en el README principal:
**[../README.md → Cómo instalarlo y correrlo](../README.md#-cómo-instalarlo-y-correrlo-windows)**

Resumen para correr esta API, con Keycloak y MongoDB ya levantados:

```powershell
cd C:\Proyectos\2026-01-TPI\m2-clientes
.\venv\Scripts\Activate.ps1      # la primera vez: py -3.13 -m venv venv y pip install -r requirements.txt
uvicorn main:app --reload
```

Swagger: http://localhost:8000/docs

Para correr las pruebas (no necesitan Keycloak ni MongoDB):

```powershell
pip install -r requirements-dev.txt   # solo la primera vez
python -m pytest
```

## Configuración

La exportación opcional de métricas y trazas OTLP se explica en la
[guía de telemetría](../docs/telemetria.md), con variables de Grafana Cloud y pasos de prueba.

Se lee de variables de entorno o de un archivo `.env` en esta carpeta (RNF-06). Los valores por defecto
sirven para correr todo en la computadora de cada uno; para cambiarlos, copiar `.env.example` como `.env`.

| Variable               | Para qué                                                                                                                                                      | Por defecto                           |
| ---------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------- |
| `MONGO_URL`            | Conexión a MongoDB                                                                                                                                            | `mongodb://localhost:27017`           |
| `MONGO_DB`             | Nombre de la base                                                                                                                                             | `m2_clientes_db`                      |
| `MONGO_TIMEOUT_MS`     | Cuánto se espera a la base antes de responder `503`                                                                                                           | `2000`                                |
| `M6_URL`               | URL base de la API de M6 (Viajes)                                                                                                                             | `http://localhost:3006`               |
| `M6_TIMEOUT_SEGUNDOS`  | Tiempo máximo de espera por intento al consultar M6                                                                                                           | `2`                                   |
| `RETRY_AFTER_SEGUNDOS` | Segundos indicados en el encabezado `Retry-After` cuando M6 no está disponible.                                                                               | `5`                                   |
| `JWKS_URL`             | Claves públicas de M1 para validar el token                                                                                                                   | Keycloak local, realm `ds-2026-realm` |
| `JWT_ISSUER`           | Emisor esperado del token (vacío = no se verifica)                                                                                                            | vacío                                 |
| `JWT_AUDIENCE`         | Audiencia esperada del token (`aud`; vacío = no se verifica). Con un realm que la emita: `m2-clientes`                                                        | vacío                                 |
| `EXIGIR_SCOPES`        | Exigir el scope de cada operación, como dice el contrato. Activarlo solo con un Keycloak que emita `clientes:read`, `clientes:write` y `clientes.estado:read` | `false`                               |
| `CORS_ORIGINS`         | Orígenes del front, separados por coma                                                                                                                        | `http://localhost:5173`               |
| `REDIS_URL`            | Redis para la caché del estado de cuenta (RNF-11). Vacío = sin caché: todo va a MongoDB                                                                       | vacío                                 |
| `CACHE_ESTADO_SEGUNDOS`| Cuánto dura en la caché el estado de cuenta (se invalida antes al bloquear o levantar)                                                                        | `60`                                  |
| `RABBITMQ_URL`         | RabbitMQ para publicar los eventos (RNF-10). Lo usa solo `publicador.py`, no la API. Vacío = no se publican: quedan pendientes en MongoDB                     | vacío                                 |
| `PUBLICADOR_INTERVALO_SEGUNDOS` | Cada cuánto busca eventos pendientes el publicador                                                                                                  | `2`                                   |
| `PUBLICADOR_REINTENTO_SEGUNDOS` | Cuánto espera el publicador antes de reintentar si RabbitMQ o MongoDB no responden                                                                  | `5`                                   |

## Archivos

| Archivo                                                                                                                    | Qué hace                                                                                                                                             |
| -------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------- |
| `main.py`                                                                                                                  | Arma la app: middleware, manejo de errores y rutas                                                                                                   |
| `rutas/comunes.py`                                                                                                         | Lo que comparten las rutas: `Idempotency-Key`, paginación, búsqueda del perfil, fecha actual                                                         |
| `rutas/salud.py`, `perfil.py`, `direcciones.py`, `preferencias.py`, `estado_cuenta.py`, `bloqueos.py`, `calificaciones.py` | Endpoints, un archivo por recurso del contrato. `bloqueos.py` tiene también la regla de vigencia que usan el perfil y el estado de cuenta            |
| `integraciones/m6.py`                                                                                                      | Conector a M6 (Viajes): permite consultar viajes individuales y listar el historial mediante su API, con timeout y reintentos ante fallos.           |
| `rutas/historial.py`                                                                                                       | Endpoint del historial de viajes del cliente (RF-2.4): consulta M6, transforma los datos al contrato de M2 y determina si cada viaje fue calificado. |
| `eventos.py`                                                                                                               | Eventos por RabbitMQ con outbox: qué se guarda en la calificación, cómo es el mensaje y cómo se publican los pendientes                              |
| `publicador.py`                                                                                                            | Proceso aparte que publica los eventos pendientes en RabbitMQ (servicio `m2-publicador` de los composes)                                            |
| `models.py`                                                                                                                | Modelos del perfil con los nombres y las reglas del contrato                                                                                         |
| `security.py`                                                                                                              | Validación del token y de los roles (`CLIENTE`, `OPERADOR`, `SERVICIO`)                                                                              |
| `errores.py`                                                                                                               | Respuestas de error en formato `application/problem+json` (RFC 9457)                                                                                 |
| `middleware.py`                                                                                                            | `X-Request-Id`, límite de 1 MiB (`413`) y `Content-Type` JSON (`415`)                                                                                |
| `config.py`                                                                                                                | Configuración por variables de entorno                                                                                                               |
| `database.py`                                                                                                              | Conexión a MongoDB (el `_id` de cada perfil es el `clienteId`)                                                                                       |
| `tests/`                                                                                                                   | Pruebas automáticas: de API (validan cada respuesta contra el contrato) y unitarias (`test_unitarias.py`, funciones sueltas sin HTTP)                |
| `requirements.txt`                                                                                                         | Librerías de Python (usar Python 3.12 o 3.13)                                                                                                        |
| `requirements-dev.txt`                                                                                                     | Librerías para las pruebas                                                                                                                           |
| `docker-compose.yml`                                                                                                       | MongoDB, Redis, RabbitMQ y M6 locales y, con `--profile api`, la API y el publicador de eventos en contenedores                                      |
| `Dockerfile`, `.dockerignore`                                                                                              | Imagen de la API: Python 3.13 slim, usuario sin privilegios, healthcheck contra `/health`. No copia el `.env` ni los tests                           |

## Decisiones de la etapa 1

- **`clienteId` = `sub` del token**, como dice el contrato. Se usa como `_id` en MongoDB, así que un usuario
  no puede tener dos perfiles (un segundo `POST` da `409`).
- **Roles exactos, en mayúsculas.** Se leen de `realm_access.roles` (Keycloak) y de un claim `roles` en la raíz,
  por si el formato que se acuerde para M1 (issue #9 del Grupo 17) los pone ahí.
- **`estado`:** desde la etapa 3 se calcula a partir de los bloqueos vigentes (ver abajo).
- **`Idempotency-Key` se exige en el `POST`.** Desde la etapa 5, un reintento con la misma clave devuelve la
  respuesta original (ver `idempotencia.py`); con otra clave, el perfil existente da `409`.
- **Sin baja del perfil:** el contrato no la tiene (RF-2.1 pide crear, consultar y actualizar).

## Decisiones de la etapa 2

- **Direcciones en su propia colección** (`direcciones`, con el `clienteId` del dueño e índice por cliente y fecha),
  porque se listan paginadas y se editan de a una. **Las preferencias van dentro del perfil** (campo `preferencias`),
  porque son una por cliente.
- **Listado de direcciones: las más nuevas primero.** El contrato no fija el orden.
- **Una dirección de otro cliente da `404`** para la ruta pedida (al `CLIENTE` antes le corta el `403` por no ser el dueño).
- **`PUT` de preferencias reemplaza todo:** lo que no se manda (por ejemplo, las observaciones) se borra.
- **Las fechas se recortan a milisegundos** antes de guardarlas, porque MongoDB no guarda más precisión;
  así lo que devuelve un `POST` es igual a lo que devuelve después un `GET`.

## Decisiones de la etapa 3

- **Bloqueos en su propia colección** (`bloqueos`, con el `clienteId` del bloqueado e índice por cliente y fecha).
  Nunca se borran: levantar uno agrega `levantadoEn`, `levantadoPor` y `motivoLevantamiento`.
- **`vigente` no se guarda, se calcula al leer:** un bloqueo está vigente si no fue levantado y no pasó su `hasta`.
  Así uno con fecha de fin vence solo, sin un proceso que lo actualice.
- **`estado` del cliente:** `BLOQUEADO` si tiene al menos un bloqueo vigente; si no, `ACTIVO`. Se calcula igual en el
  estado de cuenta y en el perfil. Puede tener varios bloqueos a la vez (por motivos distintos).
- **`desde` es el momento en que se registra:** el contrato no deja elegir el inicio.
- **`hasta` tiene que venir con zona horaria** (si no, `400`) y ser futura (si no, `422` con
  `type: /errores/fin-de-bloqueo-pasado`). Se guarda en UTC y con milisegundos.
- **Solo se levanta lo vigente:** uno ya levantado o ya vencido da `409` (`type: /errores/bloqueo-no-vigente`).
  La actualización es condicional, así que si dos operadores lo levantan a la vez, uno recibe `409`.
- **Un bloqueo de otro cliente da `404`** para la ruta pedida, igual que las direcciones.
- **`SERVICIO` solo entra al estado de cuenta.** Su `sub` nombra al módulo, así que no se aplica la regla de dueño.
- **`Idempotency-Key` en `crearBloqueo`:** se exige. Desde la etapa 5, un reintento con la misma clave devuelve el bloqueo original en vez de crear otro.

## Decisiones de las calificaciones (etapa 4, tarea T03)

- **Colección propia** (`calificaciones`) con un **índice único por `(clienteId, viajeId)`**. El duplicado lo frena
  MongoDB al guardar, no un "if ya existe" en el código: si llegan dos pedidos a la vez, el `if` dejaría pasar los
  dos (RNF-08). El `DuplicateKeyError` se convierte en `409` (`type: /errores/calificacion-duplicada`). Hay otro
  índice por `(clienteId, creadoEn)` para el listado.
- **Los índices se crean al arrancar la API.** Si la API arranca antes que MongoDB, el único no existe hasta
  reiniciarla. Con `docker compose --profile api` no pasa, porque la API espera a que MongoDB esté listo.
- **Se le pregunta a M6** (`obtener_viaje`) con el mismo token que mandó el cliente. Viaje inexistente o de otro
  cliente: `404` en los dos casos, para no revelar que el viaje de otro existe. No `COMPLETED`: `422`
  (`type: /errores/viaje-no-completado`). M6 sin responder: `503`.
- **El conductor sale de M6** (`driverId`), nunca del cuerpo: el modelo rechaza un `conductorId` con `400`.
- **`puntaje` estricto:** el contrato dice entero, así que `"5"`, `4.5` o `true` dan `400`
  (sin `strict`, Pydantic tomaría `true` como 1 estrella).
- **`viajeId` en su forma normal** (UUID en minúsculas) antes de guardarlo: escribirlo en mayúsculas no esquiva el
  índice único.
- **Listado: las más nuevas primero.** El contrato no fija el orden.
- **`Idempotency-Key`:** se exige. Un reintento con la misma clave devuelve la calificación original (etapa 5); con otra clave, el índice único da `409`.

## Decisiones de los eventos (RabbitMQ, RNF-10)

- **Un evento:** `calificacion.registrada`, para que M3 actualice el puntaje promedio del conductor (M3 lo guarda,
  pero las calificaciones las registra M2). Se publica en el exchange `m2.eventos` (tipo *topic*, durable) y queda
  en la cola durable `m3.calificaciones`, aunque M3 todavía no esté conectado.
- **Transactional outbox dentro del mismo documento.** Al calificar, el documento de la calificación lleva también
  `evento: {id, tipo, estado: "PENDIENTE"}`. Como es un solo documento, MongoDB guarda los dos juntos o ninguno: no
  hace falta una transacción (el MongoDB de los composes no es un replica set y no las tiene). Guardar en MongoDB y
  después publicar desde la API puede perder el evento si lo segundo falla.
- **La API no se conecta a RabbitMQ.** Lo hace `publicador.py`, un proceso aparte con la misma imagen (servicio
  `m2-publicador`): cada 2 s busca los `PENDIENTE` (índice `(evento.estado, creadoEn)`), los publica con
  confirmación de RabbitMQ (*publisher confirms*), mensajes persistentes y `mandatory`, y recién entonces los marca
  `PUBLICADO` con `publicadoEn`. Si RabbitMQ no responde, reintenta cada 5 s: los eventos esperan y calificar sigue
  respondiendo `201`.
- **Al menos una vez.** Si el publicador se corta entre publicar y marcar, el evento sale de nuevo. Cada mensaje
  lleva `message_id` = `eventoId` para que el consumidor ignore los repetidos (RNF-09).
- **Mensaje mínimo:** `eventoId`, `tipo`, `version`, `ocurridoEn` y `datos` (`calificacionId`, `viajeId`,
  `conductorId`, `puntaje`). Sin el `clienteId` ni el comentario.
- **Un reintento idempotente no genera otro evento:** devuelve la respuesta guardada sin volver a insertar.
- **Para verlo:** con el compose levantado, entrar a http://localhost:15672 (usuario `m2`, contraseña `m2`),
  calificar un viaje y mirar la cola `m3.calificaciones` → *Get messages*.

## Decisiones del historial de viajes (etapa 4, tarea T02)

- El endpoint `GET /api/v1/clientes/{clienteId}/viajes` permite consultar el historial de viajes de un cliente.
- M2 obtiene los viajes mediante el conector `integraciones/m6.py`, sin acceder directamente a la base de datos de M6.
- El conector utiliza un timeout configurable (`M6_TIMEOUT_SEGUNDOS`) y realiza un reintento ante errores de red o respuestas del servidor.
- Si M6 continúa sin estar disponible, M2 responde con `503 Service Unavailable` e incluye el encabezado `Retry-After`.
- M2 adapta los datos recibidos de M6 al modelo de respuesta del historial y consulta sus propias calificaciones para indicar si cada viaje fue calificado.
- La paginación pública comienza en 0; el conector adapta el número de página al formato utilizado por M6, que comienza en 1.

## Seguridad: scopes, audiencia y M1 (contrato del 9/11)

El contrato con scopes lo acordamos con el Grupo 17 (issue #7) y está en FRRe-DS/2026-TPI#18.

- **Rol y scope juntos:** cada operación declara en `requiere_roles(..., scope=...)` el mismo rol y scope que
  su renglón de `security`. Las lecturas piden `clientes:read`, las escrituras `clientes:write` y
  `obtenerEstadoCuenta` pide `clientes.estado:read` a todos (CLIENTE, OPERADOR y SERVICIO). Ese scope no
  sirve para nada más: es el que reciben M5 y M9 (RNF-19). El parámetro `scope` es obligatorio, y una prueba
  compara cada ruta con el contrato.
- **`EXIGIR_SCOPES` apagado por defecto:** el Keycloak local y el de la cátedra todavía no emiten esos scopes.
  Si se exigieran, todo daría `403`. Se activa cuando el realm los tenga (tarea T06 o el realm del Grupo 17).
- **Audiencia por configuración:** el contrato no la fija. Con `JWT_AUDIENCE=m2-clientes`, un token sin esa
  audiencia da `401`.
- **M1 caído da `503`, no `401`:** si no se pueden bajar las claves (JWKS), el token puede estar bien, así que
  se responde `503` con `Retry-After`. Si M1 responde pero el token no coincide con ninguna clave, sigue
  siendo `401`.
- **El front** pide los scopes solo si se configura `VITE_KEYCLOAK_SCOPE`: un Keycloak que no los tiene
  rechaza el inicio de sesión.
