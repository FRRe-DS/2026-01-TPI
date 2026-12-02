# AGENTS.md — M2 Clientes (Grupo 1, TPI Desarrollo de Software 2026)

Microservicio de **clientes** (módulo M2) de una plataforma distribuida de movilidad urbana bajo demanda, hecho por el Grupo 1 para el TPI de Desarrollo de Software 2026 (UTN FRRe). Administra el perfil del cliente, sus direcciones frecuentes, sus preferencias, el historial de viajes (obtenido de M6), las calificaciones a conductores y el estado de cuenta con bloqueos (RF-2.1 a RF-2.6). Es una de las dos implementaciones de M2: la otra es del Grupo 17, y las dos cumplen el **mismo contrato OpenAPI**.

## Stack y estructura

- **API:** Python 3.13 (3.12 también sirve; con 3.14 o más nuevo `pip install` falla), FastAPI 0.143, Pydantic 2.13, PyMongo 4.18, PyJWT 2.15. Corre con uvicorn en el puerto **8000**.
- **Base:** MongoDB 7.0 en Docker.
- **Identidad (M1):** hoy es un Keycloak 23.0.6 local, con Postgres 16.2, en Docker. Realm `ds-2026-realm`. El formato definitivo del token todavía se está acordando entre los grupos (issue #9 de `FRRe-DS/2026-17-TPI`).
- **Front:** React 19, Vite 8, Mantine 9, keycloak-js 26. Corre en el puerto **5173**.
- **Entorno de desarrollo:** Windows con PowerShell. El repo está en `C:\Proyectos\2026-01-TPI`.

| Ruta | Qué es |
|---|---|
| `contratos/m2_clientes/openapi.yml` | **Contrato común de M2**, copia del de la cátedra (`FRRe-DS/2026-TPI`): PR #5 y, con los scopes, PR #18 (aprobado por los dos grupos el 9/11). Es la fuente de verdad de rutas, campos, roles y códigos de error. |
| `m2-clientes/main.py` | Arma la app: middleware, manejadores de errores y routers. |
| `m2-clientes/rutas/` | Endpoints, un archivo por recurso del contrato (`salud`, `perfil`, `direcciones`, `preferencias`, `estado_cuenta`, `bloqueos`, `calificaciones`, `historial`). `comunes.py` tiene `IdempotencyKey`, `Page`/`Size`, `paginar`, `buscar_perfil_o_404`, `a_json` y `ahora`. `bloqueos.py` tiene la regla de vigencia (`esta_vigente`, `filtro_vigentes`, `estado_del_cliente`). Cubre las etapas 1 a 5. |
| `m2-clientes/cache.py` | Caché en Redis (RNF-11), opcional: `obtener`, `guardar` (con TTL) e `invalidar`. Nunca lanza errores de Redis: si no responde, se sigue con MongoDB. La usa el estado de cuenta. |
| `m2-clientes/eventos.py` | Eventos por RabbitMQ (RNF-10) con outbox: `evento_pendiente()` (lo que se guarda en la calificación), `mensaje(doc)`, `preparar(canal)` (exchange `m2.eventos`, cola `m3.calificaciones`, confirmaciones) y `publicar_pendientes(canal)`. La API no se conecta a RabbitMQ. |
| `m2-clientes/publicador.py` | Proceso aparte (`python publicador.py`, servicio `m2-publicador` de los composes) que publica los eventos pendientes cada `PUBLICADOR_INTERVALO_SEGUNDOS` y reintenta si RabbitMQ o MongoDB no responden. Sin `RABBITMQ_URL` no hace nada. |
| `m2-clientes/idempotencia.py` | Idempotencia de los `POST` (etapa 5): `ejecutar(usuario, operacion, clave, request, datos, trabajo)` reserva la `Idempotency-Key`, hace el trabajo una sola vez y guarda la respuesta `201` para los reintentos. |
| `m2-clientes/integraciones/m6.py` | Conector a M6 (T02): `obtener_viaje` y `listar_viajes`, con 2 s por intento, un reintento y `503` si M6 no responde o rechaza el pedido. Acepta `vehicleType` `CAR`/`MOTORCYCLE` y `AUTO`/`MOTO`. |
| `m2-clientes/security.py` | Validación del token (JWKS de M1, audiencia opcional), lectura de roles y scopes, `requiere_roles(*roles, scope=...)` y `verificar_dueno`. |
| `m2-clientes/errores.py` | Errores en formato `application/problem+json` y todos los manejadores de excepciones. |
| `m2-clientes/middleware.py` | `X-Request-Id`, límite de 1 MiB (`413`) y `Content-Type` JSON (`415`). |
| `m2-clientes/config.py` | Toda la configuración, leída de variables de entorno o de `.env` (ver `.env.example`). |
| `m2-clientes/tests/contrato.py` | Valida las respuestas contra los esquemas del contrato. |
| `frontend/src/api.js` | Único lugar donde el front llama a la API. |
| `m2-clientes/Dockerfile`, `frontend/Dockerfile` | Imágenes OCI (RNF-04). La del front recibe las `VITE_*` como `--build-arg` (Vite las fija al compilar). La API se levanta con MongoDB usando `docker compose --profile api up -d --build` en `m2-clientes/`. |
| `.github/workflows/ci.yml` | CI (RNF-17): en cada push y PR corre build, `pytest` con cobertura mínima del 90 % (Python 3.13), E2E con `m2-clientes/docker-compose.test.yml`, Semgrep, subida de cobertura a Codacy y `npm run build` (Node 22). Detalle en `docs/implementacion-ci-calidad.md`. |
| `.github/workflows/publicar.yml` | Publica la imagen de la API en `ghcr.io/frre-ds/2026-01-tpi-api` (paquete público) cuando el CI termina en verde después de un push de este repo a `desarrollo-m2` o `main` (`workflow_run`), y en tags `v*`. Lo hizo Joaquín Bregant (materia DevOps, ayuda a los grupos con el deploy). El nombre `<repo>-api` es la convención de todos los grupos. Ojo: `workflow_run` usa la versión del workflow que está en `main`, así que un cambio a este archivo recién funciona cuando llega a `main`. |
| `docs/primeros-pasos.md`, `docs/tareas/` | Guía para levantar todo desde cero y las guías de las tareas que faltan, con el **tablero** de responsables y estados (`docs/tareas/README.md`). |
| `keycloak/` | Docker Compose y realm de Keycloak. Lo armó otro integrante y puede venir de la cátedra: `keycloak/.env` tiene credenciales de desarrollo y **sí** está versionado. |

## Comandos

Todos en PowerShell, desde la raíz del repo.

```powershell
# Levantar Keycloak y MongoDB (Docker Desktop abierto)
cd keycloak;    docker compose up -d; cd ..
cd m2-clientes; docker compose up -d; cd ..

# API: la primera vez
cd m2-clientes
py -3.13 -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt -r requirements-dev.txt

# API: correr (Swagger en http://localhost:8000/docs)
.\venv\Scripts\Activate.ps1
uvicorn main:app --reload

# API: pruebas (no necesitan Keycloak ni MongoDB)
python -m pytest

# Front
cd frontend
npm install
npm run dev      # http://localhost:5173
npm run build    # verifica que compile
```

No hay linter ni formateador configurado. No agregues uno sin preguntar.

## Convenciones

- **Idioma:** el código (variables, funciones, archivos), los comentarios, los mensajes de error y los textos del front van en **español**. Los mensajes para el usuario se escriben con voseo ("Solo podés operar sobre tu propio perfil").
- **Nombres:** funciones y variables de Python en `snake_case`. Los campos JSON van en `camelCase`, exactamente como los nombra el contrato (`clienteId`, `fechaNacimiento`, `creadoEn`). Los modelos Pydantic llevan el mismo nombre que el esquema del contrato (`ClienteNuevo`, `ClienteCambios`, `Cliente`).
- **Endpoints:** seguí el patrón de `m2-clientes/rutas/direcciones.py` (un `APIRouter` por recurso, registrado en `main.py`):
  - el decorador con `operation_id` igual al `operationId` del contrato;
  - la dependencia `requiere_roles(...)` con los roles que declara el `security` de esa operación;
  - `verificar_dueno` cuando la ruta lleva `{clienteId}`;
  - `ErrorDominio` para los errores de negocio;
  - `a_json` (con `exclude_none`) para armar la respuesta y `paginar` para los listados;
  - las fechas con `ahora()`, que recorta a milisegundos como MongoDB.
- **Modelos:** `ConfigDict(extra="forbid")` en todos los cuerpos de entrada (equivale a `additionalProperties: false`). En los PATCH, los `null` se rechazan.
- **Pruebas unitarias:** la lógica propia que se puede probar sin HTTP (roles, dueño, paginación, fechas, reglas de los modelos) va en `m2-clientes/tests/test_unitarias.py`. No repitas ahí lo que ya cubren las pruebas de API.
- **Pruebas de API:** un archivo por recurso, con el patrón de `m2-clientes/tests/test_direcciones.py`: `auth([...roles], sub)` para el token, `crear_perfil` y `es_problema(r, status)` de `conftest.py`, y `validar("Esquema", cuerpo)` para chequear contra el contrato. Cada archivo termina con su `test_codigos_usados_estan_en_el_contrato`. Si agregás una colección, parcheala en el fixture `base_en_memoria` de `conftest.py`.
- **Front:** toda llamada nueva va en `frontend/src/api.js`. Los errores llegan como `ErrorApi`, que trae `status`.
- **Comentarios:** que expliquen el porqué, con referencia al RF, al RNF o al contrato cuando aplique.

## Reglas de dominio / trampas conocidas

- **El contrato es compartido con el Grupo 17.** No se agregan, renombran ni sacan rutas, campos, roles ni códigos de respuesta por cuenta propia. Cualquier cambio se acuerda primero con ellos (en un PR de `FRRe-DS/2026-17-TPI`) y después se publica en la cátedra. Si una operación necesita algo que el contrato no tiene, parar y avisar.
- **Solo se devuelven los códigos que el contrato declara para cada operación.** Hay un test que lo verifica; al agregar una operación, sumala al `test_codigos_usados_estan_en_el_contrato` de su archivo de pruebas.
- **`clienteId` = `sub` del token, pero solo en tokens de CLIENTE.** En los de SERVICIO, el `sub` es el nombre del módulo (por ejemplo `m9-reservas`). En MongoDB, el `clienteId` es el `_id` del perfil.
- **Rol y scope juntos (contrato FRRe-DS/2026-TPI#18):** cada endpoint usa `requiere_roles(ROLES..., scope=LEER | ESCRIBIR | LEER_ESTADO)` con el mismo rol y scope que el `security` de su operación. Lecturas `clientes:read`, escrituras `clientes:write`, y `obtenerEstadoCuenta` `clientes.estado:read` (solo esa). `test_seguridad.py` compara cada ruta con el contrato. El scope se exige solo con `EXIGIR_SCOPES=true` (apagado por defecto mientras los Keycloak no emitan los scopes); declararlo es obligatorio igual. La audiencia se verifica solo si `JWT_AUDIENCE` tiene valor. Si no se pueden bajar las claves de M1, `503` (no `401`).
- **Roles exactos, en mayúsculas:** `CLIENTE`, `CONDUCTOR`, `OPERADOR`, `SERVICIO`. `SERVICIO` solo se admite en `obtenerEstadoCuenta` (lo usan M5 y M9); en cualquier otra operación da `403`. El realm de Keycloak trae `Cliente`, `Conductor` y `Operador`, que **no** sirven: hay que crear los roles en mayúsculas a mano (paso 3b2 del README).
- **Errores:**
  - Los genéricos usan `type: about:blank` y un `title` fijo en español (ver `TITULOS` en `errores.py`); el 403 es "Sin permiso".
  - Los de dominio (409, 422, 503 de otro módulo) llevan `type` propio, por ejemplo `/errores/cliente-existente`.
  - El esquema `Problema` **no** tiene `errores[]`: el campo con error se nombra en `detail`.
- **Formato inválido da 400, no 422.** Los errores de validación de FastAPI se convierten a `400`. El `422` queda para reglas de negocio (por ejemplo, un viaje no completado) y para reusar una `Idempotency-Key` con otro cuerpo.
- **Un `X-Request-Id` inválido nunca da 400:** se reemplaza por uno generado. Toda respuesta lo devuelve, incluso un `500`.
- **`DuplicateKeyError` es un `PyMongoError`.** Si no se captura en el endpoint, el manejador global lo convierte en `503`.
- **MongoDB no guarda `date`:** `fechaNacimiento` se guarda como texto ISO (`AAAA-MM-DD`). El cliente de Mongo es `tz_aware=True`, así que todas las fechas y horas van en UTC.
- **MongoDB guarda milisegundos, no microsegundos.** Usá siempre `ahora()` de `rutas/comunes.py`; si no, lo que devuelve un `POST` no coincide con el `GET` siguiente.
- **Desde FastAPI 0.143, `include_router` envuelve las rutas** (`app.router.routes` ya no tiene `path_regex` ni `methods`). Para saber si una ruta existe, usá `ruta.matches(scope)`, como en `middleware.py` y en el `Allow` del 405 en `errores.py`.
- **Una dirección se busca siempre por `_id` y `clienteId`:** la de otro cliente es `404` en esa ruta.
- **Datos de otros módulos, solo por su API** (RNF-05): el historial y la validación de viajes salen de la API de M6, nunca de su base, y no se copian a la nuestra. Para hablar con otros módulos: 2 s por intento, un reintento solo en los GET, y si no hay respuesta, `503` con el `type` de dependencia. La espera máxima publicada en el contrato es 4,2 s; cambiarla es cambiar el contrato. M6 publicó su contrato en la cátedra (`contratos/m6_viajes/openapi.yml`); para probar sin M6 hay que usar un mock.
- **Calificaciones:** el conductor sale de M6, no del cuerpo. Hay una sola por (cliente, viaje), garantizada en la base con índice único; un segundo intento con otra `Idempotency-Key` da `409`.
- **Bloqueos:** nunca se borran. Levantar uno es un `PATCH` con motivo, que registra quién y cuándo lo levantó; si ya no estaba vigente (levantado o vencido), `409`. `vigente` no se guarda: se calcula al leer (no levantado y sin pasar su `hasta`), con `esta_vigente` en Python y `filtro_vigentes` en MongoDB, que tienen que coincidir. El `estado` del cliente (`ACTIVO` o `BLOQUEADO`) sale de ahí, en el perfil y en el estado de cuenta.
- **El contrato no tiene** baja del perfil, listado de clientes, `email` en M2 ni `usadoEn` en las direcciones. Las direcciones `RECIENTE` las carga el cliente, igual que las favoritas.
- **Paginación:** `page` empieza en 0; `size` vale 20 por defecto y como máximo 100. La respuesta lleva `items`, `page`, `size`, `totalElementos` y `totalPaginas`.
- **Caché del estado de cuenta (Redis):** todo cambio que afecte el estado de cuenta (crear o levantar un bloqueo, o cualquier operación nueva que cambie bloqueos) tiene que llamar a `cache.invalidar(cache.clave_estado_cuenta(cliente_id))`. La validación de token y rol va siempre antes de leer la caché.
- **Eventos (RabbitMQ, outbox):** toda calificación nueva se guarda con `"evento": eventos.evento_pendiente()` en el mismo `insert_one`; nunca se publica desde la API ni se agrega un evento con una segunda escritura. La API no se conecta a RabbitMQ: publica solo `publicador.py`. El mensaje no lleva datos personales del cliente (ni `clienteId` ni el comentario). Un evento nuevo sigue el mismo camino: campo en el documento, tipo en `eventos.py` y routing key en el exchange `m2.eventos`.
- **`Idempotency-Key`:** es obligatoria en los POST y todos pasan por `idempotencia.ejecutar`. Misma clave y mismo pedido (ruta y cuerpo): se devuelve la respuesta original sin repetir el efecto. Misma clave y otro pedido: `422` (`/errores/idempotency-key-reutilizada`). Otro pedido igual todavía en curso: `503` con `Retry-After`. Los errores no se guardan (un reintento vuelve a probar) y las claves duran 24 h (índice TTL). La clave es por usuario y operación: la misma clave de dos usuarios no choca. Un `POST` nuevo tiene que usarlo también.
- **Git desde Linux sobre este repo:** los archivos están en CRLF y git los guarda en LF. Desde una shell Linux, usar siempre `git -c core.autocrlf=true ...`; si no, todo el repo aparece como modificado. Desde Windows no hace falta.

## Forma de trabajar

- **El trabajo sigue el plan por etapas.** Cada etapa va en su propia rama `feature/contrato-m2-etapaN`, que sale de `desarrollo-m2` y vuelve a ella con un PR. `main` ya recibió las etapas 1 y 2 (PR #6); lo que sigue se junta en `desarrollo-m2` y pasa a `main` con otro PR. Los PR se mergean con **"Create a merge commit"**, nunca con squash ni rebase: si no, la rama siguiente vuelve a mostrar los commits ya mergeados. **La rama por defecto del repo es `main`** (no la vamos a cambiar): al abrir un PR, la base hay que ponerla a mano en `desarrollo-m2`. Ya pasó una vez (el PR #15 entró en `main` y hubo que traerlo con el #16).
- **Tareas del equipo:** lo que falta está dividido en tareas con guía propia en `docs/tareas/`. Si te piden trabajar en una, leé primero su guía: respetá los nombres de funciones y archivos que fija (otras tareas dependen de ellos) y, al terminar, actualizá su fila en `docs/tareas/README.md` en el mismo PR. Quien te pide ayuda puede estar empezando: explicá lo que hacés.
- **Etapas:**
  1. perfil (hecha);
  2. direcciones y preferencias (hecha);
  3. estado de cuenta y bloqueos (hecha);
  4. calificaciones e historial (M6) (hecha);
  5. idempotencia (hecha).
- **Planificá antes de tocar código** cuando el cambio afecta más de un archivo, toca el contrato o la integración con otros módulos, o cambia cómo se guardan los datos. Mostrá el plan y esperá el visto bueno.
- **Cambios chicos y completos:** una operación del contrato a la vez, con sus pruebas y su parte en el front si corresponde. No mezcles refactors con funcionalidad nueva.
- **Al terminar, explicá:**
  - qué operaciones del contrato quedaron cubiertas;
  - qué decisiones tomaste que el contrato no fijaba;
  - el resultado de las pruebas;
  - qué pasos manuales hacen falta (por ejemplo, en Keycloak);
  - qué no pudiste verificar.

## Memoria

- Al empezar, lee `MEMORY.md` para conocer el estado del proyecto y las decisiones tomadas.
- Al terminar una tarea, actualízalo: estado actual, decisiones importantes (con su porqué) y errores a evitar.
- Mantenlo breve (máximo ~50 líneas): resume o elimina lo que ya no aporte.
- Si algo se convierte en una regla permanente, propón moverlo a `AGENTS.md` en lugar de dejarlo en la memoria.
- No guardes nunca datos sensibles (claves, tokens, datos personales).

## Límites

- **Siempre:**
  - trabajar en una rama, nunca en `main`;
  - correr `python -m pytest` y, si tocaste el front, `npm run build`;
  - agregar pruebas para cada operación o regla nueva;
  - mantener los README al día (los endpoints y el estado del módulo);
  - leer la configuración de `config.py` o de variables de entorno;
  - actualizar `MEMORY.md` al terminar cada tarea.
- **Preguntá antes de:**
  - agregar dependencias (Python o npm) o cambiar versiones;
  - crear archivos o carpetas nuevos fuera de los patrones existentes;
  - cambiar cómo se guardan los datos en MongoDB (estructura de documentos, índices, colecciones);
  - tocar `keycloak/` o el realm;
  - hacer commits, push o abrir PRs;
  - borrar archivos.
- **Nunca:**
  - modificar `contratos/m2_clientes/openapi.yml` para que coincida con el código (es al revés);
  - guardar secretos nuevos en el repo (RNF-06);
  - leer o escribir la base de otro módulo;
  - hacer push a `main` o reescribir su historia;
  - borrar bloqueos o calificaciones;
  - desactivar la validación del token o de roles "para probar".

## Verificación

1. `cd m2-clientes; python -m pytest`: tienen que pasar todas. Las pruebas también validan cada respuesta contra el contrato. El CI las vuelve a correr en el PR: no mergear con el CI en rojo.
2. Si tocaste el front: `cd frontend; npm run build` sin errores.
3. Revisá en `contratos/m2_clientes/openapi.yml` que la operación coincida: ruta, método, roles en `security`, campos y códigos de respuesta.
4. Prueba manual con todo levantado: entrar al front con `cliente-demo`, hacer el flujo afectado y, para operaciones de OPERADOR, probar en Swagger (`/docs`) con el token de la cuenta `grupo-01` (paso 6 del README).
5. Si algo no se pudo verificar (por ejemplo, algo que depende de M6 o de M1), decilo explícitamente al terminar.
