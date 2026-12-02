# MEMORY.md — M2 Clientes (Grupo 1, TPI DS 2026)

Memoria del proyecto entre sesiones. Máximo ~50 líneas: resume o elimina lo que ya no aporte.

## Estado actual

- Despliegue Azure: normalizar a minúsculas los nombres de imagen de API y front; GHCR publica así, pero `github.repository` conserva mayúsculas. Falta validar el despliegue real.

- **Telemetría DevOps (28/11, `feature/telemetria-otel`):** OTLP/HTTP opcional; mismos tres contadores/`resultado` de spec 133 G17, solo rechazos 4xx del endpoint. FastAPI/PyMongo/HTTPX/urllib y RSS/CPU con filtrado. `OTEL_SERVICE_NAME=m2-clientes-grupo-1`; guía `docs/telemetria.md`. No cambia la idempotencia: cada bloqueo creado suma, repetir calificación da 409. 399 pruebas (383 previas + 16 nuevas), incluidos OTLP local, privacidad y destino 503. Rama pusheada; falta verificar ingesta privada y MongoDB/Keycloak reales.
- `.env` locales de backend/front creados por pedido del usuario, ignorados por Git. Endpoint/autorización OTLP reutilizados del `.env` de G17 con permiso explícito, sin registrar valores sensibles; G17 usa `m2-clientes-grupo17` y G1 `m2-clientes-grupo-1`. Identidad/Mongo/M6 del entorno local propio de G1; su mock M6 ya existía. La base `origin/desarrollo-m2` sigue el flujo explícito de AGENTS.md.
- Contrato común de M2 acordado con el Grupo 17 (PR #16 de `FRRe-DS/2026-17-TPI`) y **publicado**: `FRRe-DS/2026-TPI#5` se fusionó en `main` de la cátedra el 21/10. Copia en `contratos/m2_clientes/openapi.yml`.
- Ramas: todo se integra en `desarrollo-m2` y pasa a `main` con un PR; siempre merge commit. Al 9/11 las dos tienen los mismos archivos (PR #16). La rama por defecto sigue siendo `main` (Lucas no tiene permisos de admin y decidió no pedir el cambio): hay que revisar la base de cada PR; el aviso está en el tablero y en la guía de primeros pasos.
- Etapas 1 (perfil, PR #2) y 2 (direcciones y preferencias, PR #3): probadas en real el 21 y el 22/10 (Keycloak, MongoDB, front y Swagger como OPERADOR).
- Etapa 3 (estado de cuenta y bloqueos, RF-2.6) + aviso de cuenta bloqueada en el front: PR #8, mergeado en `desarrollo-m2`. Probada en real el 7/11 (bloquear y levantar desde Swagger como OPERADOR, aviso en el front): todo OK.
- CI con GitHub Actions (PR #9): pytest + build del front en cada push y PR.
- Publicación de la imagen de la API en GHCR (PR #20, 21/11): la hizo Joaquín Bregant, de la materia DevOps, que ayuda a los grupos con el deploy. Imagen `ghcr.io/frre-ds/2026-01-tpi-api` (convención de todos los grupos: `<repo>-api`, paquete público). Desde el PR #23 (23/11) se publica solo cuando el CI pasa en verde, en pushes del mismo repo (`workflow_run`, que usa la versión de `main`). DevOps no necesita el front publicado y usará su propio compose para todos los módulos: T07 queda con un compose solo para nosotros, sin coordinar con Joaquín. T03 hecha por Julián (PR #19).
- Dockerfiles de la API y del front + `--profile api` en el compose de `m2-clientes` (7/11). Probados en la PC el 7/11 con Docker Desktop (API + MongoDB con `--profile api`, front en `5173:80`): todo OK, incluida la prueba de bloqueos.
- Pruebas: 383 casos, todas exitosas tras completar T02. Las de API prueban la app entera con base y tokens simulados; las del conector M6 usan httpx.MockTransport.
- **T02 (historial de viajes, Juan Manuel, rama `feature/t02-historial`):** implementación terminada en PR #27, mergeado en `desarrollo-m2` el 25/11. Conector M6 con timeout de 2 s, un reintento ante errores de red y 5xx, y conversión de otros 4xx a 503 sin reintento (404 devuelve `None`). Endpoint de historial implementado. Suite completa: 383 pruebas exitosas.
- **T03 (calificaciones, Julián, rama `feature/t03-calificaciones`, 14/11):** las 3 operaciones con 50 pruebas, colección `calificaciones` con índice único `(clienteId, viajeId)` y `puntaje` estricto. Utiliza `obtener_viaje` del conector M6 implementado en T02. Falta el OK de Lucas al diseño de datos (se siguió el de la guía).
- **Scopes (L1a, 9/11, rama `feature/l1-scopes`):** contrato copiado del PR FRRe-DS/2026-TPI#18 (aprobado por los dos grupos; falta el merge de la cátedra). `requiere_roles(*roles, scope=...)` en cada ruta; `EXIGIR_SCOPES` y `JWT_AUDIENCE` apagados por defecto porque ningún Keycloak que usamos emite scopes ni `aud` (decisión de Lucas: no romper el entorno del equipo); JWKS caído da 503; front con `VITE_KEYCLOAK_SCOPE` opcional.
- **Trabajo en equipo (8/11):** somos 9 (Lucas + 8 con poca experiencia, se ayudan con IA). Presentación el jue 19/11: cada uno explica qué hizo y cómo, sin ir línea por línea. Lo que falta está dividido en T01–T08 (equipo) y L1–L2 (Lucas), con guías en `docs/tareas/` y el tablero de responsables y estados en `docs/tareas/README.md`, que es el registro de quién hace qué. Guía de inicio: `docs/primeros-pasos.md`. Copia del plan en el proyecto de claude.ai (`claude/tareas-equipo.md`).
- Pantalla de bienvenida (PR #5). Crear cuenta requiere el registro y el rol por defecto CLIENTE en el realm.
- **Keycloak de la cátedra (3/11):** `FRRe-DS/2026-TPI/keycloak`, realm `ds-2026-realm` con roles por módulo (`clientes-be`…), scopes `clientes:read/write` sin asignar a nadie, sin roles de persona ni `aud`. El profe: `grupo-01` es nuestra aplicación y los usuarios se crean asociados a ella; los scopes de M2 los definimos con el Grupo 17.
- **Contrato (commit 360caad del profe):** agregó `OAuth2Bearer` con scopes. Errores a corregir en un PR conjunto: `cleintes` → `clientes`, `tokenUrl` (`/protocol/openid-connect/token`) y rol + scope en el mismo renglón de `security` (si no, son alternativas).
- **Issue #7 de nuestro repo (Grupo 17, 7/11):** acordando roles + scopes, PR de corrección, realm de desarrollo común del Grupo 17 (roles, audiencia `m2-clientes`, scopes, usuarios) y mantener `/health`. Respondimos de acuerdo y propusimos `clientes.estado:read` para M5 y M9. Esperando respuesta.
- Otros módulos: M5 sin contrato. M6 publicó el suyo (roles `CLIENT`/`SYSTEM`, distintos de los nuestros). M9 lo publicó el 6/11: rechaza reservas con `CLIENTE_NO_HABILITADO` según nuestro estado de cuenta.
- M9 iba a firmar con HS256 mientras M1 fuera simulado (issue #9, 20/10). Ahora la cátedra da Keycloak con cuentas `grupo-NN` (RS256): confirmar con M9 antes de agregar HS256.

## Aprendizajes y errores a evitar

- Verificar la consigna textual: RF-2.1 no pide baja del perfil; RF-2.3 no pide confort; M5 recibe el tipo de vehículo en cada solicitud (RF-5.1).
- Revisar las convenciones de la cátedra antes de pedir cambios: todos los contratos usan `title: DS 2026 API`.
- El Keycloak de `keycloak/` es una adaptación hecha por Matías del TPI **2025** de la cátedra (`ds-2025-realm`, otro proyecto). No es el M1 de 2026.
- El realm trae los roles `Cliente`, `Conductor` y `Operador`, pero el contrato exige `CLIENTE`, `OPERADOR` y `SERVICIO`: hay que crearlos a mano (README, paso 3b2).
- Git desde Linux: usar `git -c core.autocrlf=true`, si no todo aparece modificado. Para crear ramas y commitear hace falta permiso de borrado (archivos `.lock`).
- Los errores de validación de FastAPI se convierten a 400; el 422 queda para reglas de negocio.
- `DuplicateKeyError` es un `PyMongoError`: capturarlo en el endpoint, si no da 503.
- Starlette solo lista en `Allow` los métodos de la primera ruta que coincide; el manejador del 405 los junta todos con `ruta.matches(scope)`, porque desde FastAPI 0.143 `include_router` envuelve las rutas.
- MongoDB guarda milisegundos: usar `ahora()` de `rutas/comunes.py`, si no el POST y el GET devuelven fechas distintas.
- `TestClient` no corre el arranque de la app: los índices (el único de calificaciones) se crean en `base_en_memoria` con `asegurar_indices()`. En producción se crean al arrancar: si MongoDB no estaba, el único falta hasta reiniciar la API.

## Decisiones (y por qué)

- **Adoptamos el contrato del Grupo 17:** cumple todos los RF y resuelve mejor los RNF-03, 09, 13 y 14. Además, RNF-02 pide dos implementaciones por módulo con el mismo contrato.
- **`clienteId` = `sub`, usado como `_id` en MongoDB:** lo pide el contrato y garantiza un solo perfil por usuario.
- **Roles en `realm_access.roles` y en un claim `roles` en la raíz:** sirve con Keycloak y con lo que se acuerde en el #9.
- **Bloqueos (etapa 3):** colección propia; `vigente` se calcula al leer (no levantado y sin pasar `hasta`); `estado` = `BLOQUEADO` si hay alguno vigente. Levantar uno ya levantado o vencido da 409 (lo eligió el usuario). El panel de operador en el front queda para cuando haya usuarios OPERADOR.
- **`Idempotency-Key`** se exige pero no se guarda hasta la etapa 5.
- **Una sola base: MongoDB** (confirmado por el usuario el 22/10). Se descartó MySQL. En el TP2 se sumaron Redis (caché del estado de cuenta, #55) y RabbitMQ (eventos de calificaciones con outbox, #57).
- **Direcciones en su propia colección; preferencias dentro del perfil:** las direcciones se paginan y editan de a una; las preferencias son 1 a 1.
- **`main.py` dividido en `rutas/`** (un archivo por recurso): crece con cada etapa.
- **Listado de direcciones: más nuevas primero** (el contrato no fija orden). Una dirección de otro cliente da 404.
- **Realm de Keycloak preconfigurado (T06, PR #45, 1/12):** `keycloak/realm-config/ds-2026-realm.json` trae roles en mayúsculas, `cliente-demo` y `operador-demo` (`ds2026`), `m2-frontend` y registro con `CLIENTE` por defecto. Para aplicarlo hay que recrear Keycloak (`docker compose down -v` y `up -d` en `keycloak/`). Falta unificarlo con la copia de `infra/terraform/`.
- **Trabajo por etapas en `desarrollo-m2`:** cada etapa se integra ahí y después pasa a `main` con un PR.

## Próximos pasos

1. Hecho al 2/12: idempotencia de los POST (etapa 5, PR #49), T04 (PR #46), T06 (PR #45), T07 (compose único, PR #52, Matías), T08 y caché Redis (PR #55) y eventos de calificaciones por RabbitMQ con outbox (PR #57, Juan Manuel y Lucas). Todo en `main` (PR #58). Presentación final: jueves 3/12. Pendiente fuera del alcance: que M3 consuma `m3.calificaciones` y unificar el realm con el de Terraform.
2. Lucas: scopes/audiencia cuando el realm los emita, mantener contrato compartido, revisar PR y coordinar con M5/M9. Validar telemetría con el stack real antes de integrar.
