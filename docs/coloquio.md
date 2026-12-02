# Guía para el coloquio individual · M2 Clientes (Grupo 1)

La consigna de la cátedra (*"Trabajo Práctico Final (Presentación y coloquio)"*) pide que **cada uno** demuestre y explique técnicamente, como mínimo, **una funcionalidad del módulo**, recorriendo el flujo completo:

- **API:** endpoints, contratos y validaciones;
- **Negocio:** reglas de negocio y procesamiento;
- **Persistencia:** acceso a datos y operaciones sobre la base;
- **Servicios e infraestructura:** Redis, RabbitMQ y otros componentes;
- **Integración:** comunicación con otros módulos y servicios.

> *"No será suficiente demostrar que una funcionalidad opera correctamente, deberán explicar cómo está implementada y cómo interactúan los componentes involucrados."* Se evalúa a cada uno por separado.

Esta guía es para preparar **esa parte**. La demo grupal está en [`demo.md`](demo.md) y los diagramas, en [`diagramas.md`](diagramas.md).

**Presentación: jueves 3/12. Somos el 9.º grupo** (después del Grupo 9 y antes del Grupo 6).

---

## 1. Quién explica qué

Cada uno toma la funcionalidad más cercana a lo que hizo. **Es una propuesta: hay que confirmarla con Lucas.**

| Integrante | Hizo | Funcionalidad para el coloquio |
|---|---|---|
| Lucas | L1, L2, Redis, RabbitMQ | Seguridad (token, roles, scopes) e idempotencia de los `POST` |
| David | T06 | **RF-2.1** Crear y ver el perfil, desde el login en Keycloak |
| Ignacio | T08 | **RF-2.2** Direcciones frecuentes, más los datos de demo |
| Ámbar | T01 | **RF-2.3** Preferencias, más el M6 simulado |
| Juan Manuel | T02, RabbitMQ | **RF-2.4** Historial de viajes (conector a M6) |
| Julián | T03 | **RF-2.5** Calificar al conductor (API), más el evento por RabbitMQ |
| Carina | T04 | **RF-2.5** Calificar desde el front: del botón a la base |
| Valentina | T05 | **RF-2.6** Bloquear y levantar un bloqueo (operador) |
| Matías | T07 | **RF-2.6** Estado de cuenta para M5 y M9, con la caché en Redis, más Docker y el compose |

## 2. Cómo prepararla

Para tu funcionalidad tenés que poder contestar estas cinco preguntas. En la sección 3 están las respuestas ubicadas en el código: **abrí cada archivo, leé esas funciones** y contalo con tus palabras.

| Capa | Qué tenés que poder explicar |
|---|---|
| **API** | Qué endpoint es (método y ruta), su `operationId` en el contrato, qué roles admite, qué recibe y qué códigos devuelve |
| **Negocio** | Qué reglas se aplican antes de guardar y qué pasa si no se cumplen |
| **Persistencia** | En qué colección se guarda, con qué operación de PyMongo y qué índice usa |
| **Servicios e infraestructura** | Qué servicios intervienen (Keycloak, MongoDB, Redis, RabbitMQ, Docker) y para qué |
| **Integración** | Si habla con otro módulo, cómo lo hace y qué pasa si el otro no responde |

Una forma de practicar: abrí Swagger (<http://localhost:8000/docs>), ejecutá tu endpoint y seguí el pedido por el código, archivo por archivo, en el orden en que pasa (diagrama de capas en la sección 5).

---

## 3. Cada funcionalidad, capa por capa

### Lucas · Seguridad e idempotencia

- **API:** todas las rutas declaran `requiere_roles(ROL..., scope=...)`, con el mismo rol y scope que el `security` del contrato. `test_seguridad.py` compara cada ruta con el contrato.
- **Negocio:** en `security.py`, `usuario_actual` valida la firma con las claves públicas de Keycloak (`PyJWKClient`, con caché) y el vencimiento. `requiere_roles` revisa el rol y el scope (el scope, solo con `EXIGIR_SCOPES=true`). `verificar_dueno` hace que un `CLIENTE` solo toque lo suyo. Si no se pueden bajar las claves, `503`, no `401`.
- **Persistencia:** `idempotencia.ejecutar` reserva la clave en la colección `idempotencia` (`_id` = usuario + operación + clave, estado `EN_CURSO`), hace el trabajo una sola vez y guarda la respuesta `201` (`COMPLETADO`). Misma clave y otro cuerpo da `422`. Un índice TTL borra las claves a las 24 h.
- **Integración:** Keycloak hace de M1. El contrato y los scopes se acordaron con el Grupo 17 (PR #18 de la cátedra).

### David · RF-2.1 Perfil

- **API:** `POST /api/v1/clientes` (`crearCliente`, solo `CLIENTE`, exige `Idempotency-Key`), y `GET` y `PATCH /api/v1/clientes/{clienteId}`. Están en `rutas/perfil.py`.
- **Negocio:** el `clienteId` **es** el `sub` del token, así que no viene en el cuerpo. `ClienteNuevo` (`models.py`) valida el teléfono en formato E.164 y no admite campos de más (`extra="forbid"`). El `PATCH` cambia solo lo que se manda y rechaza los `null`. El `estado` (`ACTIVO`/`BLOQUEADO`) se calcula con `estado_del_cliente`.
- **Persistencia:** colección `clientes`, con `_id` = `clienteId`. Un segundo perfil choca con el `_id` (`DuplicateKeyError`) y da `409`. La fecha de nacimiento se guarda como texto ISO, porque MongoDB no tiene tipo `date`.
- **Infraestructura e integración:** el realm `ds-2026-realm` (T06) trae los roles, los usuarios de demo y el cliente `m2-frontend`. El front hace el login con `keycloak-js`, y la API valida el token con las claves públicas de Keycloak.

### Ignacio · RF-2.2 Direcciones frecuentes y datos de demo

- **API:** `GET` y `POST /api/v1/clientes/{clienteId}/direcciones`, y `GET`, `PATCH` y `DELETE .../direcciones/{direccionId}`, en `rutas/direcciones.py`. Leer: `CLIENTE` u `OPERADOR`. Escribir: solo `CLIENTE`.
- **Negocio:** `DireccionNueva` valida el tipo (`FAVORITA`/`RECIENTE`), un alias de hasta 50 caracteres, el texto y que las coordenadas estén en rango. Una dirección se busca **siempre** por `_id` y `clienteId`, así que la de otro cliente da `404` y no se revela que existe.
- **Persistencia:** colección propia `direcciones` (no dentro del perfil), porque se listan paginadas y se editan de a una. El índice `(clienteId, creadoEn desc)` sirve para el listado "más nuevas primero". La paginación la hace `paginar`: `page` desde 0 y `size` hasta 100.
- **Datos de demo (T08):** `scripts/cargar_demo.py` carga el perfil, 4 direcciones, las preferencias y un bloqueo levantado, con los mismos modelos y campos que la API. Se puede correr varias veces sin duplicar, porque cada dato tiene un `_id` fijo (`uuid5` a partir del `clienteId`) y solo se inserta si no existe. No borra nada.

### Ámbar · RF-2.3 Preferencias y M6 simulado

- **API:** `GET` y `PUT /api/v1/clientes/{clienteId}/preferencias`, en `rutas/preferencias.py`.
- **Negocio:** el modelo `Preferencias` admite tipos de vehículo `AUTO`/`MOTO`, canales `EMAIL`/`SMS`/`PUSH` y necesidades de accesibilidad, sin repetidos (`uniqueItems`). Si el cliente nunca las guardó, el `GET` devuelve listas vacías.
- **Persistencia:** van **dentro** del documento del perfil (campo `preferencias`), porque son 1 a 1 con el cliente. Se guardan con `update_one` y `$set`. El `PUT` reemplaza todo, así que repetirlo deja lo mismo: es idempotente por naturaleza.
- **Integración e infraestructura:** el M6 simulado (`mocks/m6`, T01) es una mini API en FastAPI que responde como M6. Puede simular demoras (`DEMORA_SEGUNDOS`) y fallas (`FALLAR=si`), que es justo lo que hace falta para probar el timeout y el `503` del conector.

### Juan Manuel · RF-2.4 Historial de viajes

- **API:** `GET /api/v1/clientes/{clienteId}/viajes` (`listarHistorialViajes`), en `rutas/historial.py`.
- **Negocio:** convierte la respuesta de M6 a nuestro contrato (`ViajeResumen`). `CAR`/`MOTORCYCLE` pasa a `AUTO`/`MOTO`, y la paginación de M6 (desde 1) pasa a la nuestra (desde 0). Además marca `calificado`.
- **Persistencia:** los viajes **no se guardan** en M2 (RNF-05). Solo se consulta `calificaciones` con `$in`, para saber cuáles ya calificó.
- **Integración:** `integraciones/m6.py`, con `listar_viajes` y `obtener_viaje`. Usa `httpx` con 2 s por intento, un reintento ante errores de red o 5xx, y `503` con `Retry-After` si M6 sigue sin responder. Reenvía el mismo token del cliente.

### Julián · RF-2.5 Calificar al conductor (API y evento)

- **API:** `POST /api/v1/clientes/{clienteId}/calificaciones` (`calificarConductor`), más el `GET` del listado y el de una calificación. Están en `rutas/calificaciones.py`.
- **Negocio:** el puntaje es un entero **estricto** de 1 a 5 (`"5"` o `true` dan `400`). Se le pregunta a M6 si el viaje existe, si es de este cliente (si no, `404`) y si está `COMPLETED` (si no, `422`). El `conductorId` sale de M6, nunca del cuerpo, para que nadie califique a otro conductor.
- **Persistencia:** colección `calificaciones` con índice **único** `(clienteId, viajeId)`. Lo garantiza la base y no un `if`: si llegan dos pedidos a la vez, los dos pasarían el `if`, pero el índice deja guardar solo uno. El `DuplicateKeyError` se convierte en `409`.
- **Infraestructura (RabbitMQ, outbox):** en el **mismo** `insert_one` se guarda el campo `evento` como `PENDIENTE` (`eventos.evento_pendiente()`). Como es un solo documento, se guardan los dos juntos o ninguno. Un proceso aparte, `publicador.py` (servicio `m2-publicador`), lo publica en el exchange `m2.eventos` (cola `m3.calificaciones`, para M3) y lo marca `PUBLICADO` recién cuando RabbitMQ confirma. **La API nunca se conecta a RabbitMQ**: si está caído, calificar funciona igual y el evento sale cuando vuelve.
- **Integración:** `m6.obtener_viaje` (si M6 no responde, `503`). El evento es para M3, que lleva el puntaje promedio de cada conductor. El mensaje no lleva datos del cliente.

### Carina · RF-2.5 Calificar desde el front

- **Front:** `HistorialCard.jsx` muestra los viajes y el botón **Calificar**, con estrellas, solo en viajes terminados y sin calificar. Las llamadas van solo por `api.js` (`listarViajes`, `calificarConductor`), que manda el token y una `Idempotency-Key` nueva.
- **API, negocio y persistencia:** el mismo recorrido que Julián, pero visto desde el botón: front → API → M6 → MongoDB (diagrama 3 de `diagramas.md`).
- **Errores:** cómo se muestran en pantalla el `409` (ya calificado), el `422` (viaje no terminado) y el `503` (M6 caído). Llegan como `ErrorApi`, con su `status`.

### Valentina · RF-2.6 Bloquear y levantar (operador)

- **API:** `GET` y `POST /api/v1/clientes/{clienteId}/bloqueos`, y `GET` y `PATCH .../bloqueos/{bloqueoId}`. Solo `OPERADOR`. El código está en `rutas/bloqueos.py` y la pantalla es `PanelOperador.jsx`.
- **Negocio:** un bloqueo está **vigente** si no fue levantado y no pasó su `hasta`. Eso **no se guarda**: se calcula al leer (`esta_vigente` en Python, `filtro_vigentes` en MongoDB). Un `hasta` en el pasado da `422`. Levantar uno que ya no está vigente da `409`.
- **Persistencia:** colección `bloqueos`. **Nunca se borran:** levantar uno es un `update_one` que agrega `levantadoEn`, `levantadoPor` y `motivoLevantamiento`. La actualización es **condicional** (solo si sigue vigente): si dos operadores lo levantan a la vez, uno gana y el otro recibe `409` (RNF-08).
- **Infraestructura (Redis):** al bloquear o levantar se llama a `cache.invalidar(...)`, que borra el estado de cuenta guardado en Redis. Por eso el cliente ve el aviso al instante, sin esperar a que venza la caché.
- **Integración:** el resultado lo ven el perfil (`estado`), el aviso del front, y M5 y M9 (ver Matías).

### Matías · RF-2.6 Estado de cuenta para otros módulos, Redis y Docker

- **API:** `GET /api/v1/clientes/{clienteId}/estado-cuenta` (`obtenerEstadoCuenta`), en `rutas/estado_cuenta.py`. Es la **única** operación que acepta el rol `SERVICIO`, con su propio scope, `clientes.estado:read`.
- **Negocio:** responde `ACTIVO` si no hay bloqueos vigentes y `BLOQUEADO` si hay alguno, con la lista de los vigentes. El token y el rol se validan **antes** de mirar la caché.
- **Persistencia y caché (Redis):** primero busca en Redis (`cache.obtener`). Si no está, lee `bloqueos` con `filtro_vigentes` y lo guarda en Redis por 60 s (`CACHE_ESTADO_SEGUNDOS`). Si algún bloqueo vence antes, lo guarda solo hasta ese momento (`_segundos_en_cache`). Redis es **opcional**: si no responde, se sigue contra MongoDB. Es una mejora de velocidad, no la fuente de verdad.
- **Integración:** M9 rechaza reservas con `CLIENTE_NO_HABILITADO` según esta respuesta, y M5 hace lo mismo con los viajes. Usan un token de servicio (`client_credentials`). Por eso es lo más consultado, y por eso tiene caché.
- **Infraestructura:** el `docker-compose.yml` de la raíz levanta 10 contenedores con *healthchecks* y `depends_on`: Keycloak y su Postgres, MongoDB, Redis, RabbitMQ, M6 y su Postgres, la API, el publicador y el front. La imagen de la API es `python:3.13-slim`, corre sin root y tiene `HEALTHCHECK` contra `/health`. Se publica en GHCR cuando el CI pasa en verde.

---

## 4. Preguntas que nos pueden hacer (a cualquiera)

| Pregunta | Respuesta corta |
|---|---|
| ¿Para qué usan Redis? | Para cachear el estado de cuenta, que es lo que más consultan M5 y M9. Dura 60 s y se borra al bloquear o levantar un bloqueo, así nunca se responde un estado viejo. Si Redis se cae, la API sigue contra MongoDB. |
| ¿Para qué usan RabbitMQ? | Para avisarle a M3 cada calificación nueva, sin que M2 tenga que llamarlo ni esperarlo. M3 la usa para el puntaje promedio del conductor. |
| ¿Qué es el *outbox* y por qué lo usan? | El evento se guarda en el mismo documento que la calificación, y un proceso aparte lo publica. Así no puede quedar una calificación sin evento, ni un evento sin calificación, y calificar no depende de que RabbitMQ esté arriba. |
| ¿Y si un evento se publica dos veces? | Puede pasar si el publicador se corta justo después de publicar. Cada mensaje lleva un `message_id` fijo, y quien lo consume lo usa para ignorar los repetidos. |
| ¿Por qué MongoDB? | Los datos de M2 son documentos de un cliente (el perfil, con las preferencias adentro) y no necesitan *joins*. Los índices únicos y las actualizaciones condicionales cubren la concurrencia. |
| ¿Por qué no copian los viajes de M6? | Cada módulo es dueño de sus datos (RNF-05). Si los copiáramos, se desactualizarían. Se piden por su API. |
| ¿Qué pasa si M6 se cae? | 2 s por intento, un reintento y `503` con `Retry-After`. Nunca se queda colgado. |
| ¿Cómo evitan duplicados? | Con tres cosas: `Idempotency-Key` en los `POST` (reintentos), índices únicos (perfil por `_id`, una calificación por viaje) y actualizaciones condicionales (levantar un bloqueo). |
| ¿Por qué 400 y no 422 en un dato mal formado? | Lo fija el contrato: `400` es formato inválido y `422` es una regla de negocio (viaje no terminado, clave reutilizada). |
| ¿Cómo saben que cumplen el contrato? | Las 562 pruebas validan cada respuesta contra los esquemas del `openapi.yml` y verifican que solo se usen los códigos declarados. Corren en el CI en cada push. |
| ¿Qué es el otro M2? | El del Grupo 17. Los dos cumplen el mismo contrato, así que M5 o M9 pueden usar cualquiera de los dos. |

## 5. Por dónde pasa un pedido dentro de la API

Sirve para recorrer cualquier funcionalidad en orden. Si una etapa falla, corta ahí y responde un error `application/problem+json` (`errores.py`).

```mermaid
flowchart TB
    P["Pedido HTTP"] --> MW
    MW["<b>middleware.py</b><br/>X-Request-Id · cuerpo ≤ 1 MiB · Content-Type JSON"]
    MW -->|"413 / 415"| ERR
    MW --> SEC["<b>security.py</b><br/>requiere_roles: firma y vencimiento del token (JWKS),<br/>rol + scope · verificar_dueno"]
    SEC -->|"401 / 403 / 503 si no hay JWKS"| ERR
    SEC --> MOD["<b>models.py</b> (Pydantic)<br/>formato de los datos, extra=forbid, sin null"]
    MOD -->|"400"| ERR
    MOD --> RUT["<b>rutas/*.py</b><br/>reglas de negocio de cada operación"]
    RUT -->|"404 / 409 / 422"| ERR
    RUT --> IDEM["<b>idempotencia.py</b><br/>POST: reserva la Idempotency-Key<br/>y guarda la respuesta"]
    RUT --> INT["<b>integraciones/m6.py</b><br/>2 s por intento, 1 reintento"]
    INT -->|"503 si M6 no responde"| ERR
    RUT --> CACHE["<b>cache.py</b><br/>Redis: estado de cuenta (opcional)"]
    RUT --> DB["<b>database.py</b><br/>colecciones e índices de MongoDB"]
    DB -.->|"evento PENDIENTE<br/>(outbox)"| PUB["<b>publicador.py</b><br/>proceso aparte → RabbitMQ"]
    ERR["<b>errores.py</b><br/>respuesta problem+json"]
```

## 6. Tu diapositiva

Una por persona, con este formato:

- **Qué hice:** qué parte es y qué problema resuelve (2 o 3 frases).
- **Cómo funciona:** el recorrido API → negocio → persistencia → integración (podés usar un diagrama de `diagramas.md`).
- **Una decisión importante y por qué** (por ejemplo, "el índice único en vez de un `if`").
- **Cómo se prueba:** las pruebas automáticas y lo que se ve en la demo.
- **Qué me costó** y cómo lo resolví.

## 7. Antes del jueves

- [ ] Confirmar con Lucas quién explica qué (sección 1).
- [ ] Cada uno leyó los archivos de su funcionalidad y la recorrió en Swagger.
- [ ] Cada uno la contó en voz alta y otro le hizo preguntas de la sección 4.
- [ ] Cada uno mandó su diapositiva.
- [ ] Ensayo de la demo según [`demo.md`](demo.md), en la PC de la presentación.
