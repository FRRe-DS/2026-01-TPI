# 🚕 Plataforma de Movilidad Urbana — Módulo M2: Clientes

[![CI](https://github.com/FRRe-DS/2026-01-TPI/actions/workflows/ci.yml/badge.svg?branch=desarrollo-m2)](https://github.com/FRRe-DS/2026-01-TPI/actions/workflows/ci.yml)

> **¿Sos del equipo y recién empezás?** Seguí la [guía de primeros pasos](docs/primeros-pasos.md) y después buscá tu tarea en el [tablero](docs/tareas/README.md).

**DevOps:** [Telemetría OpenTelemetry y Grafana Cloud](docs/telemetria.md): métricas, variables, arranque y pasos para reutilizar el dashboard del Grupo 17.

**Trabajo Práctico Integrador 2026**  
**Institución:** Universidad Tecnológica Nacional – Facultad Regional Resistencia (UTN FRRe)  
**Cátedra:** Desarrollo de Software  

> **En una línea:** M2 es el servicio que *conoce a los pasajeros*. Guarda quiénes son, a dónde suelen ir, cómo les gusta viajar y qué viajes hicieron, y le pasa esa info a los demás módulos cuando la necesitan.

---

## 👥 Equipo

| Integrante | Legajo |
|---|---|
| **Brandt, Carina Noemí** | 24672 |
| **Sonza, Matias Javier** | 26573 |
| **Paluch Ruberto, Julián** | 27229 |
| **Nuñez, Lucas Emanuel** | 23959 |

---

## 🤔 ¿De qué se trata?

La plataforma es una app de viajes tipo Uber/Cabify, dividida en **módulos** (M1, M2, M3…). Cada módulo es un **microservicio**: un programa independiente, con su propia base de datos, que se encarga de una sola parte del negocio y se comunica con los demás.

A nosotros nos toca **M2: Clientes**. Pensalo como la **"ficha del pasajero"**: todo lo que la plataforma necesita saber de la persona que pide el viaje.

### ¿Qué hace concretamente?

| Requisito | Qué significa en criollo |
|---|---|
| **RF-2.1 / RF-2.6** — Perfil y estado de cuenta | Alta, consulta y modificación de los datos del cliente (nombre, apellido, teléfono y fecha de nacimiento; el mail queda en M1, el módulo de identidad). También saber si la cuenta está activa o bloqueada: un operador puede bloquear una cuenta, por ejemplo ante un reclamo, y levantar el bloqueo después. Los bloqueos nunca se borran: queda el historial. |
| **RF-2.2 / RF-2.3** — Direcciones y preferencias | Guardar lugares frecuentes ("Casa", "Facu", "Trabajo"), favoritos o recientes, para no escribirlos cada vez, y cómo le gusta viajar: tipo de vehículo (auto o moto), por qué canales recibir avisos (email, SMS, notificaciones) y necesidades de accesibilidad. |
| **RF-2.4** — Historial de viajes | Un resumen de los viajes que hizo el cliente. No lo guardamos nosotros: cada vez que el cliente lo pide, M2 se lo pregunta a M6 (el módulo de viajes) por su API. Si M6 no contesta a tiempo, M2 responde con un error claro en vez de quedarse esperando. |
| **RF-2.5** — Calificar al conductor | Después de un viaje terminado, el cliente puntúa al conductor (de 1 a 5). Se permite **una sola calificación por viaje**: un segundo intento se rechaza. Y si por un corte de internet la app manda el mismo pedido dos veces, no se duplica: a eso se le dice ser **idempotente**. |

---

## 🔌 ¿Con quién habla M2?

```mermaid
flowchart LR
    FRONT["App / Front"] -->|"REST: perfil, direcciones, preferencias…"| M2["M2 · Clientes"]
    M5["M5 · Despacho"] -->|"REST: estado de cuenta"| M2
    M9["M9 · Reservas"] -->|"REST: estado de cuenta"| M2
    M2 -->|"REST: historial y viaje terminado"| M6["M6 · Viajes"]
```

Todo se comunica por **REST**: alguien pregunta y el otro responde en el momento. Lo que intercambiamos está fijado en el [contrato común de M2](contratos/m2_clientes/openapi.yml), acordado con el Grupo 17:

- **El front** usa casi todo: perfil, direcciones, preferencias, historial y calificaciones.
- **M5 (Despacho) y M9 (Reservas)** solo consultan el **estado de cuenta**, para saber si el cliente está habilitado antes de aceptar una solicitud o una reserva (RF-9.3). Usan un token con rol `SERVICIO`.
- **M2 le pregunta a M6 (Viajes)** el historial del cliente y si un viaje terminó antes de aceptar una calificación. Nunca lee la base de M6 (RNF-05). Si M6 no contesta, M2 espera 2 segundos, reintenta una vez y, si sigue sin respuesta, devuelve `503`.

Además, M2 publica un evento asíncrono por **RabbitMQ**: cada calificación registrada (`calificacion.registrada`) queda en la cola `m3.calificaciones` para que M3 actualice el puntaje promedio del conductor. Se publica con el patrón *transactional outbox* (ver [`m2-clientes/README.md`](m2-clientes/README.md#decisiones-de-los-eventos-rabbitmq-rnf-10)).

Además, cada pedido que llega trae un **token de Keycloak** que dice quién es el usuario y qué rol tiene (`CLIENTE`, `CONDUCTOR`, `OPERADOR` o `SERVICIO`, escritos así, en mayúsculas, como dice el contrato). Así sabemos, por ejemplo, que solo un operador puede bloquear una cuenta.

---

## 🧰 ¿Qué vamos a usar y para qué?

| Herramienta | Para qué la usamos | ¿Por qué esta? |
|---|---|---|
| **Python 3.13 + FastAPI** | Construir la API REST | Es rápido de escribir, valida los datos solo y genera la documentación interactiva (Swagger) automáticamente. |
| **Pydantic** | Definir cómo es un Cliente, una Dirección, etc. | Si alguien manda un teléfono mal escrito o le falta un campo, la API lo rechaza sola con un error claro, sin escribir validaciones a mano. |
| **MongoDB** | Toda la información de M2: perfiles, direcciones, preferencias, bloqueos y calificaciones | Un documento JSON flexible se adapta bien a datos como las direcciones (un cliente puede tener 0 o 10) o las preferencias (listas de opciones). Usamos una sola base para todo el módulo. |
| **Keycloak** | Login y roles (en desarrollo) | Hace de M1 (identidad) mientras el consorcio define cómo va a ser el M1 real (issue #9 del Grupo 17). Es una adaptación del que dio la cátedra en el TPI 2025, configurado en [keycloak/](keycloak/). No reinventamos la autenticación: solo validamos el token. |
| **Redis** | Caché y datos que vencen (RNF-11) | Guarda datos en memoria, mucho más rápido que la base, y se les puede poner vencimiento. En M2 es la caché del estado de cuenta, que M5 y M9 consultan en cada solicitud: dura 60 segundos y se borra al bloquear o levantar un bloqueo. Es opcional: si Redis no está, la API consulta MongoDB. |
| **RabbitMQ** | Mensajería asíncrona (RNF-10) | Un módulo deja un mensaje en una cola y sigue con lo suyo; el otro lo lee cuando puede, y si está caído el mensaje lo espera. En M2 avisa cada calificación registrada, para M3. Lo publica un proceso aparte (`m2-publicador`) a partir de un outbox en MongoDB: calificar nunca depende de RabbitMQ. |
| **GitHub Actions** | Integración continua (RNF-17) | En cada push y en cada PR corre las pruebas de la API y compila el front, sin instalar nada: si algo se rompe, el PR lo muestra antes de mergear. Está en [`.github/workflows/ci.yml`](.github/workflows/ci.yml). |
| **Docker + docker-compose** | Levantar todo con un comando | Todos corremos exactamente las mismas versiones. Generamos imágenes versionadas (formato estándar OCI), así "en mi máquina anda" deja de ser excusa. |

### 12-Factor App, en dos patadas

El servicio sigue la metodología **12-Factor App** (RNF-06). En la práctica significa:

- **La configuración no va en el código.** URLs de las bases, contraseñas y puertos van en variables de entorno (`.env`). El mismo código corre en tu compu, en la de un compañero o en un servidor; lo único que cambia es el `.env`.
- **El servicio no guarda nada "adentro".** Todo lo importante vive en las bases de datos, así que podemos apagar el contenedor y levantar otro (o tres) sin perder información.
- **Dependencias explícitas.** Todo lo que hace falta para correrlo está en `requirements.txt` y en la imagen Docker.

---

## 🚦 ¿En qué estado está?

**Hecho**

- [x] Contrato OpenAPI común de M2, acordado con el Grupo 17 ([`contratos/m2_clientes/openapi.yml`](contratos/m2_clientes/openapi.yml); publicado en la cátedra con FRRe-DS/2026-TPI#5) (RNF-03)
- [x] API base con FastAPI y documentación Swagger
- [x] **Etapa 1 del contrato:** perfil del cliente (alta, consulta y modificación parcial) con el `sub` del token como `clienteId` (RF-2.1)
- [x] Roles por operación (`CLIENTE`, `OPERADOR`) y regla de propiedad: un cliente solo ve y modifica su propio perfil (`403` si no es suyo)
- [x] Errores en formato `application/problem+json` (RFC 9457), `405` con `Allow`, `413`, `415` y `503` si la base no responde
- [x] `GET /health` sin token y `X-Request-Id` en todas las respuestas (RNF-14)
- [x] Configuración por variables de entorno (`.env`): MongoDB, Keycloak y CORS (RNF-06)
- [x] Imágenes Docker de la API y del front (`Dockerfile` en `m2-clientes/` y en `frontend/`): sin root, con healthcheck y etiquetas OCI. La API se puede levantar junto a MongoDB con `docker compose --profile api up -d` (RNF-04)
- [x] Imágenes de la API y del front publicadas en GitHub Packages cuando el CI pasa en un push a `desarrollo-m2` o `main`: `ghcr.io/frre-ds/2026-01-tpi-api` y `ghcr.io/frre-ds/2026-01-tpi-front` (workflow `publicar.yml`, PR #20, #23 y #36, de Joaquín Bregant, de la materia DevOps) (RNF-04, RNF-17)
- [x] Integración continua con GitHub Actions: pruebas de la API y build del front en cada push y en cada PR (RNF-17)
- [x] Pruebas automáticas (RNF-07), 398 casos: de API, que verifican cada respuesta contra el contrato, y unitarias de la lógica propia (roles, scopes, paginación, fechas, modelos, vigencia de los bloqueos)
- [x] Scopes del contrato acordados con el Grupo 17 (FRRe-DS/2026-TPI#18): cada operación pide rol y scope juntos, configurable con `EXIGIR_SCOPES` (apagado mientras los Keycloak no emitan los scopes); audiencia opcional (`JWT_AUDIENCE`); `503` si M1 no responde (RNF-12)
- [x] **Etapa 2 del contrato:** direcciones frecuentes (listado paginado con filtro por tipo, alta, consulta, modificación y baja) y preferencias de vehículo, comunicación y accesibilidad (RF-2.2, RF-2.3)
- [x] Front en React + Mantine con login de Keycloak para crear y editar el perfil, las direcciones y las preferencias
- [x] **Etapa 3 del contrato:** estado de cuenta (para el cliente, el operador y los módulos con rol `SERVICIO`, como M5 y M9) y bloqueos administrativos: el operador los registra, con fecha de fin opcional, y los levanta; nunca se borran (RF-2.6). El front avisa al cliente si su cuenta está bloqueada
- [x] **Etapa 4, calificaciones (T03):** el cliente califica de 1 a 5 al conductor de un viaje terminado, una sola vez por viaje (lo garantiza un índice único en MongoDB); el conductor y el estado del viaje salen de M6 (RF-2.5)
- [x] **Etapa 4, historial de viajes (T02):** el cliente ve sus viajes, pedidos a M6, con el tipo de vehículo, el estado y si ya los calificó (RF-2.4). Conector a M6 con timeout de 2 s, un reintento y `503` con `Retry-After` si M6 no responde o rechaza el pedido. Acepta el tipo de vehículo del contrato de la cátedra (`CAR`/`MOTORCYCLE`) y el que usan los M6 reales (`AUTO`/`MOTO`)
- [x] Integración con el M6 real: la imagen del Grupo 12 (`ghcr.io/frre-ds/m6-viajes-g12`), la misma del despliegue, se levanta con MongoDB y valida nuestros tokens de Keycloak. Probado de punta a punta: historial y calificaciones (ver paso 9). El M6 simulado de `mocks/m6` (T01) queda como opción
- [x] Panel del operador en el front: buscar un cliente, ver su estado de cuenta, bloquearlo y levantar bloqueos (T05)
- [x] **Etapa 5, idempotencia:** en todos los `POST`, la misma `Idempotency-Key` con el mismo pedido devuelve la respuesta original sin crear nada de nuevo; con otro pedido, `422`. Las claves se guardan 24 h en MongoDB (RNF-09)
- [x] Compose único en la raíz (`docker-compose.yml`) para levantar todo el stack con un comando y guía para otros grupos (`docs/usar-m2.md`) (T07, RNF-04)
- [x] Diagramas de arquitectura y de secuencia ([`docs/diagramas.md`](docs/diagramas.md)), script de datos de demo (`m2-clientes/scripts/cargar_demo.py`) y guion de la demo ([`docs/demo.md`](docs/demo.md)) (T08, RNF-20)
- [x] Caché del estado de cuenta en Redis (RNF-11): vence a los 60 s, se invalida al bloquear o levantar un bloqueo y nunca dura más que un bloqueo con fecha de fin. Si Redis no responde, la API sigue contra MongoDB
- [x] Eventos por RabbitMQ (RNF-10): cada calificación se publica como `calificacion.registrada` en el exchange `m2.eventos` (cola `m3.calificaciones`) con el patrón *transactional outbox*: el evento se guarda en el mismo documento que la calificación y lo publica el servicio `m2-publicador`. Si RabbitMQ no está, los eventos esperan y salen cuando vuelve

**Pendiente**

- [ ] Realm común de Keycloak, cuando esté (RNF-04)
- [ ] Que M3 consuma el evento `calificacion.registrada` (falta acordarlo con M3)

---

## 🚀 Cómo instalarlo y correrlo (Windows)

Hay que levantar cuatro piezas: **Keycloak** (login), **MongoDB** (base de datos), la **API de M2** y el **front**. Keycloak y MongoDB corren en Docker; la API en Python y el front en Node.js.

```mermaid
flowchart LR
    FRONT["Front (React)<br/>localhost:5173"] -->|"1. login"| KC["Keycloak<br/>localhost:8080"]
    FRONT -->|"2. pedido + token"| API["API M2<br/>localhost:8000"]
    API -->|"3. valida token"| KC
    API -->|"4. datos"| MONGO[("MongoDB<br/>localhost:27017")]
```

### Levantar todo con un comando (Docker)

Si ya tenés **Docker Desktop** corriendo, podés levantar el stack completo (Keycloak + Postgres, MongoDB, Redis, RabbitMQ, M6 real del Grupo 12 + Postgres, la API de M2, el publicador de eventos y el front) desde la raíz del repo sin instalar Python ni Node.js:

```powershell
cd C:\Proyectos\2026-01-TPI
docker compose up -d --build
docker compose ps        # esperar ~1 minuto a que aparezcan "healthy"
```

> Si tenías levantados los composes de `keycloak/` y `m2-clientes/` (pasos 2 y 8), apagalos antes con `docker compose down` en cada carpeta: usan los mismos puertos. Este compose tiene sus propias bases, así que la primera vez Keycloak importa el realm de cero y MongoDB arranca vacío.

- **Front:** <http://localhost:5173> (usuarios preconfigurados: `cliente-demo` y `operador-demo`, contraseña `ds2026`)
- **API de M2 (Swagger):** <http://localhost:8000/docs>
- **Keycloak:** <http://localhost:8080> (`admin` / `ds2026`)
- **M6 Viajes (panel de demo):** <http://localhost:3006/>
- **RabbitMQ (consola):** <http://localhost:15672> (`m2` / `m2`). Cada calificación aparece en la cola `m3.calificaciones` (Queues → `m3.calificaciones` → *Get messages*). Logs del publicador: `docker compose logs -f m2-publicador`

Para apagar todo sin borrar los datos: `docker compose down` (evitá `-v` si querés conservar la base).  
Para usar el **M6 simulado** de `mocks/m6` en lugar del M6 real:

```powershell
$env:M6_URL_DOCKER = "http://m6-simulado:3000"
docker compose --profile m6-simulado up -d --build postgres keycloak mongodb redis rabbitmq m6-simulado api m2-publicador front
```

> Si sos de otro grupo y solo querés levantar nuestra API publicada en GHCR sin compilar nada, seguí [`docs/usar-m2.md`](docs/usar-m2.md).

### 1. Instalar (una sola vez)

| Programa | Para qué | Cómo verificar |
|---|---|---|
| [Docker Desktop](https://www.docker.com/products/docker-desktop/) — versión **AMD64** (Intel o AMD), ARM64 solo para procesadores ARM | Corre Keycloak, Postgres y MongoDB | `docker --version` |
| **WSL** — Docker lo pide la primera vez que se abre. En PowerShell **como administrador**: `wsl --install` y reiniciar la PC | Docker lo necesita en Windows | `wsl --status` |
| [Python](https://www.python.org/downloads/windows/) **3.12 o 3.13** — ⚠️ **no** 3.14/3.15: algunas librerías todavía no tienen versión para ellas y `pip install` falla pidiendo "Microsoft Visual C++" | Corre la API | `py list` o `python --version` |
| [Node.js](https://nodejs.org) **LTS** (22.12 o superior) | Corre el front; trae `npm` | `node --version` |

Con el instalador nuevo de python.org se puede agregar la 3.13 con `py install 3.13`.

### 2. Levantar Keycloak, MongoDB y M6

Abrir Docker Desktop y esperar a que diga **Engine running**. Después, en PowerShell:

```powershell
cd C:\Proyectos\2026-01-TPI\keycloak
docker compose up -d

cd ..\m2-clientes
docker compose up -d

docker ps        # tienen que aparecer keycloak, postgres, mongodb, m6-viajes y postgres-m6
```

- En `m2-clientes` se levantan MongoDB y M6 (Viajes): la imagen real del Grupo 12, con su propia base PostgreSQL, en http://localhost:3006. La primera vez tarda porque descarga las imágenes.
- Keycloak tiene que estar en el puerto 8080: M6 valida los tokens contra él. Si otro programa usa ese puerto, Keycloak arranca sin poder publicarlo.

- `docker compose up -d` lee el `docker-compose.yml` de la carpeta, descarga las imágenes la primera vez y deja los contenedores corriendo en segundo plano (`-d`).
- Keycloak tarda 30-60 segundos en arrancar. Se prueba en http://localhost:8080 (consola de administración: `admin` / `ds2026`).

### 3. Configurar Keycloak (automático al importar el realm)

Al levantar Keycloak (`http://localhost:8080` → **Administration Console**, `admin` / `ds2026`), el realm **`ds-2026-realm`** ya viene preconfigurado de forma automática desde `keycloak/realm-config/ds-2026-realm.json` (con los ajustes de **T06**):

* **a) Cliente para el front (`m2-frontend`):** configurado como cliente público (`OpenID Connect`, *Standard flow*, PKCE S256) con `http://localhost:5173/*` en *Valid redirect URIs* / *Valid post logout redirect URIs* y `http://localhost:5173` en *Web origins*. Se puede revisar en *Clients → m2-frontend → Settings → Access settings*.

* **b) Usuarios de prueba (`cliente-demo` y `operador-demo`):** creados con contraseña inicial `ds2026` (*Temporary: Off*) para desarrollo y sus roles asignados (`CLIENTE` y `OPERADOR`, respectivamente).

* **b2) Roles del contrato y cuentas de servicio:** definidos en mayúsculas (`CLIENTE`, `CONDUCTOR`, `OPERADOR` y `SERVICIO`), con `CLIENTE` asignado a `cliente-demo`, `OPERADOR` asignado a `operador-demo` y los roles correspondientes (`OPERADOR` / `SERVICIO`) en la cuenta de servicio de `grupo-01`. Si se modifica un rol en caliente, hay que cerrar sesión y volver a entrar para obtener un token nuevo.

* **c) Registro y duración de tokens:** registro de usuarios habilitado y *Access Token Lifespan* configurado en 1 hora (`3600` segundos) en *Realm settings → Tokens*.

> La configuración se importa automáticamente desde `keycloak/realm-config/ds-2026-realm.json` al inicializar el realm. Si ejecutás `docker compose down -v` y `docker compose up -d` dentro de `keycloak/`, Keycloak vuelve a cargar esta configuración desde cero. Los pasos detallados en la consola solo sirven como referencia o si trabajás contra otra instancia de Keycloak.

### 4. Correr la API de M2 (ventana de PowerShell 1)

La primera vez:

```powershell
cd C:\Proyectos\2026-01-TPI\m2-clientes
py -3.13 -m venv venv                 # crea el entorno virtual con Python 3.13
.\venv\Scripts\Activate.ps1           # lo activa: la línea empieza con (venv)
pip install -r requirements.txt       # instala las librerías
uvicorn main:app --reload             # arranca la API en http://localhost:8000
```

Las veces siguientes alcanza con:

```powershell
cd C:\Proyectos\2026-01-TPI\m2-clientes
.\venv\Scripts\Activate.ps1
uvicorn main:app --reload
```

- Si al activar dice *"la ejecución de scripts está deshabilitada"*: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` (una vez) y volver a activar.
- Si dice *"uvicorn no se reconoce"*: no estás en `m2-clientes` o no activaste el `venv`.
- Las líneas `GET / 404 Not Found` y `GET /favicon.ico 404` son normales: la API no tiene página en `/`.
- Documentación interactiva (Swagger): http://localhost:8000/docs

### 5. Correr el front (ventana de PowerShell 2)

```powershell
cd C:\Proyectos\2026-01-TPI\frontend
npm install        # solo la primera vez o si cambió package.json
npm run dev        # arranca el front en http://localhost:5173
```

Abrir **http://localhost:5173** → aparece la pantalla de bienvenida → **Ya tengo cuenta, ingresar** lleva al login de Keycloak → entrar con `cliente-demo` y la contraseña del paso 3b. Ahí se crea y se edita el perfil. Más detalle en [frontend/README.md](frontend/README.md).

### 6. (Opcional) Probar la API sin el front

Pedir un token con la cuenta de servicio del grupo (rol Operador) y copiarlo al portapapeles:

```powershell
$r = Invoke-RestMethod -Method Post -Uri "http://localhost:8080/realms/ds-2026-realm/protocol/openid-connect/token" -Body @{ grant_type="client_credentials"; client_id="grupo-01"; client_secret="68230b9a-f540-4e16-9f56-19180f303676" }; $r.access_token | Set-Clipboard
```

En http://localhost:8000/docs → **Authorize** → pegar el token → probar los endpoints con **Try it out → Execute**. Si responde `401` con *"El token venció"*, pedir otro y en Authorize hacer Logout y pegar el nuevo.

Esa cuenta tiene rol `OPERADOR` (paso 3b2): puede **consultar** cualquier perfil, pero no crearlo ni modificarlo, porque eso lo hace solo el `CLIENTE` dueño del perfil.

También es la que **bloquea** cuentas. Para probarlo: entrar al front con `cliente-demo`, copiar su `clienteId` (es el `sub` del token; se ve con `GET /api/v1/clientes/...` o en el token decodificado), hacer en Swagger `POST /api/v1/clientes/{clienteId}/bloqueos` con `{"motivo": "Prueba"}` y recargar el front: aparece el aviso de cuenta bloqueada. Con `PATCH .../bloqueos/{bloqueoId}` y `{"motivo": "Listo"}` se levanta.

### 7. Correr las pruebas de la API

No necesitan Keycloak ni MongoDB: usan una base en memoria y tokens de prueba.

```powershell
cd C:\Proyectos\2026-01-TPI\m2-clientes
.\venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt   # solo la primera vez
python -m pytest
```

Hay dos tipos:

- **De API** (`test_perfil.py`, `test_direcciones.py`, `test_preferencias.py`, `test_bloqueos.py`, `test_seguridad.py`): mandan pedidos a la aplicación completa y verifican cada respuesta contra los esquemas del contrato.
- **Unitarias** (`test_unitarias.py`): prueban funciones sueltas, sin HTTP: lectura de roles del token, regla de dueño, paginación, fechas, `X-Request-Id`, reglas de los modelos y vigencia de los bloqueos.

Las mismas pruebas, más el build del front, corren solas en GitHub en cada push y en cada PR (pestaña **Actions** del repo, o el tilde ✔/✖ al lado de cada commit).

### 8. (Opcional) Correr la API y el front en Docker

En vez de uvicorn y `npm run dev`, se pueden correr como contenedores (Keycloak tiene que estar levantado, paso 2):

```powershell
# API + MongoDB + Redis + RabbitMQ + M6 + publicador de eventos (http://localhost:8000/docs). Si ya corre uvicorn, cortalo antes: usan el mismo puerto
cd C:\Proyectos\2026-01-TPI\m2-clientes
docker compose --profile api up -d --build

# Front (http://localhost:5173). Si ya corre npm run dev, cortalo antes
cd ..\frontend
docker build -t ghcr.io/frre-ds/m2-clientes-front:dev .
docker run -d --name m2-front -p 5173:80 ghcr.io/frre-ds/m2-clientes-front:dev
```

- La API toma la configuración del `environment` de `m2-clientes/docker-compose.yml` (MongoDB y M6 por su nombre de servicio y Keycloak por `host.docker.internal`), no del `.env`.
- El front lleva las URLs de la API y de Keycloak adentro del código compilado. Para otras, pasarlas al construir: `docker build --build-arg VITE_API_URL=http://... -t ... .` (las variables son las de `frontend/.env.example`).
- `docker ps` muestra si cada contenedor está `healthy`. Para apagarlos: `docker compose --profile api down` en `m2-clientes` y `docker rm -f m2-front`.

### 9. Viajes de prueba en M6

M2 usa el M6 real del Grupo 12 (paso 2). Para que un cliente tenga viajes en el historial y pueda calificarlos:

1. Crear un viaje para el cliente (su `clienteId` es el **ID** de `cliente-demo` en Keycloak → Users):

   ```powershell
   $cliente = "ID-DE-CLIENTE-DEMO"
   Invoke-RestMethod -Method Post -Uri "http://localhost:3006/api/trips" -ContentType "application/json" -Body (@{ clientId = $cliente } | ConvertTo-Json)
   ```

2. Abrir http://localhost:3006/ (panel de demo del Grupo 12), tocar **Actualizar** y, en la fila del viaje, **Llegó**, **Validar QR e Iniciar** y **Finalizar Viaje**, en ese orden, hasta `COMPLETED`.
3. En Swagger, `GET /api/v1/clientes/{clienteId}/viajes` lo muestra (con el token de operador del paso 6 o el del cliente). Para calificarlo hace falta el token del cliente: `POST /api/v1/clientes/{clienteId}/calificaciones` con `Idempotency-Key` y `{"viajeId": "...", "puntaje": 5}`.

- El botón **Nuevo Viaje** del panel crea el viaje para un cliente al azar; por eso se crea con el comando del punto 1.
- **M6 simulado (opcional):** para probar sin el M6 real, `mocks/m6` tiene un simulador con 6 viajes fijos que no valida el token. Con uvicorn: `docker compose --profile m6-simulado up -d` y `M6_URL=http://localhost:3000` en el `.env`. Con la API en Docker: `$env:M6_URL_DOCKER = "http://m6-simulado:3000"` antes de `docker compose --profile api --profile m6-simulado up -d --build`.

### Para apagar todo

- Ctrl+C en las ventanas de uvicorn y de `npm run dev`.
- `docker compose down` en `keycloak` y en `m2-clientes`. **No** usar `down -v`: borra los datos.

### Problemas comunes

| Problema | Solución |
|---|---|
| Docker: *"WSL is not installed"* | PowerShell como administrador → `wsl --install` → reiniciar |
| `pip install` falla con *"Microsoft Visual C++ 14.0 is required"* | Estás en Python 3.14/3.15. Borrar `venv` (`Remove-Item -Recurse -Force venv`) y recrearlo con `py -3.13 -m venv venv` |
| *"port is already allocated"* | Otro programa usa el puerto 8080, 27017, 6379, 5672, 15672, 8000 o 5173 |
| El front dice que no puede conectar con Keycloak | Keycloak no está corriendo o falta el cliente `m2-frontend` (paso 3a) |
| El front no carga el perfil (error de red/CORS) | La API no está corriendo, o hay que reiniciar uvicorn después de actualizar el código |
| Keycloak no muestra el realm `ds-2026-realm` | En `keycloak`: `docker compose down -v` y `docker compose up -d` (se pierde la configuración del paso 3) |

### Endpoints disponibles hoy

Siguen el contrato común [`contratos/m2_clientes/openapi.yml`](contratos/m2_clientes/openapi.yml). El `clienteId` es el `sub` del token del cliente.

| Método | Ruta | Roles | Qué hace |
|---|---|---|---|
| `GET` | `/health` | sin token | `200` si la API y su base responden; si no, `503` |
| `POST` | `/api/v1/clientes` | `CLIENTE` | Crea el perfil del usuario del token. Exige `Idempotency-Key`. `409` si ya tiene uno |
| `GET` | `/api/v1/clientes/{clienteId}` | `CLIENTE` (el suyo), `OPERADOR` | Trae el perfil |
| `PATCH` | `/api/v1/clientes/{clienteId}` | `CLIENTE` (el suyo) | Cambia solo los campos enviados |
| `GET` | `/api/v1/clientes/{clienteId}/direcciones` | `CLIENTE` (las suyas), `OPERADOR` | Lista paginada (`page` desde 0, `size` hasta 100), más nuevas primero. Filtro opcional `tipo` |
| `POST` | `/api/v1/clientes/{clienteId}/direcciones` | `CLIENTE` (el suyo) | Agrega una dirección (`tipo`, `texto` y opcionalmente `alias` y `coordenadas`). Exige `Idempotency-Key` |
| `GET` | `/api/v1/clientes/{clienteId}/direcciones/{direccionId}` | `CLIENTE` (la suya), `OPERADOR` | Trae una dirección |
| `PATCH` | `/api/v1/clientes/{clienteId}/direcciones/{direccionId}` | `CLIENTE` (la suya) | Cambia solo los campos enviados |
| `DELETE` | `/api/v1/clientes/{clienteId}/direcciones/{direccionId}` | `CLIENTE` (la suya) | Elimina la dirección (`204`) |
| `GET` | `/api/v1/clientes/{clienteId}/preferencias` | `CLIENTE` (las suyas), `OPERADOR` | Trae las preferencias; si nunca se guardaron, listas vacías |
| `PUT` | `/api/v1/clientes/{clienteId}/preferencias` | `CLIENTE` (las suyas) | Reemplaza todas las preferencias |
| `GET` | `/api/v1/clientes/{clienteId}/estado-cuenta` | `CLIENTE` (el suyo), `OPERADOR`, `SERVICIO` | `ACTIVO` o `BLOQUEADO` y los bloqueos vigentes. Es lo que consultan M5 y M9 |
| `GET` | `/api/v1/clientes/{clienteId}/bloqueos` | `OPERADOR` | Historial paginado, más nuevos primero. Filtro opcional `vigente` |
| `POST` | `/api/v1/clientes/{clienteId}/bloqueos` | `OPERADOR` | Bloquea al cliente (`motivo` y opcionalmente `hasta`). Exige `Idempotency-Key`. `422` si `hasta` ya pasó |
| `GET` | `/api/v1/clientes/{clienteId}/bloqueos/{bloqueoId}` | `OPERADOR` | Trae un bloqueo |
| `PATCH` | `/api/v1/clientes/{clienteId}/bloqueos/{bloqueoId}` | `OPERADOR` | Levanta el bloqueo (con `motivo`). `409` si ya no estaba vigente |
| `GET` | `/api/v1/clientes/{clienteId}/viajes` | `CLIENTE` (los suyos), `OPERADOR` | Historial paginado de viajes, pedido a M6, con el campo `calificado`. `503` si M6 no responde |
| `GET` | `/api/v1/clientes/{clienteId}/calificaciones` | `CLIENTE` (las suyas), `OPERADOR` | Lista paginada, más nuevas primero |
| `POST` | `/api/v1/clientes/{clienteId}/calificaciones` | `CLIENTE` (el suyo) | Califica al conductor de un viaje (`viajeId`, `puntaje` de 1 a 5 y `comentario` opcional). Exige `Idempotency-Key`. Consulta a M6: `404` si el viaje no existe o no es suyo, `422` si no terminó, `409` si ya lo calificó, `503` si M6 no responde |
| `GET` | `/api/v1/clientes/{clienteId}/calificaciones/{calificacionId}` | `CLIENTE` (la suya), `OPERADOR` | Trae una calificación |

Todos menos `/health` requieren `Authorization: Bearer <token>`. Los errores vuelven en formato `application/problem+json`, y toda respuesta trae `X-Request-Id`.

Ejemplo para crear con el `POST` (con el encabezado `Idempotency-Key`, por ejemplo un UUID cualquiera):

```json
{
  "nombre": "Ana",
  "apellido": "Gómez",
  "telefono": "+5493624123456",
  "fechaNacimiento": "2000-05-17"
}
```

---

## 📁 Estructura del repo

```
2026-01-TPI/
├── contratos/m2_clientes/    # Contrato OpenAPI común de M2 (acordado con el Grupo 17)
├── docs/                     # Primeros pasos para el equipo y tablero de tareas (docs/tareas/)
├── keycloak/                 # Servidor de identidad (login y roles) + configuración del realm
├── frontend/                 # Front en React + Vite + Mantine (login con Keycloak)
└── m2-clientes/              # Nuestro microservicio
    ├── main.py               # Arma la app: middleware, manejo de errores y rutas
    ├── rutas/                # Endpoints, un archivo por recurso del contrato
    ├── integraciones/        # Conectores a otros módulos (m6.py: viajes, provisorio hasta T02)
    ├── models.py             # Cómo es un Cliente (nombres y reglas del contrato)
    ├── security.py           # Validación del token y de los roles
    ├── errores.py            # Respuestas de error en formato problem+json
    ├── middleware.py         # X-Request-Id, límite de 1 MiB y Content-Type
    ├── config.py             # Configuración por variables de entorno (.env)
    ├── database.py           # Conexión a MongoDB
    ├── tests/                # Pruebas automáticas (pytest)
    ├── requirements.txt      # Librerías de Python
    ├── requirements-dev.txt  # Librerías para las pruebas
    ├── Dockerfile            # Imagen de la API (la del front está en frontend/Dockerfile)
    └── docker-compose.yml    # MongoDB local y, con --profile api, la API en un contenedor
```

---

<details>
<summary><b>📖 Mini glosario (para quien no viene del palo)</b></summary>

- **Microservicio:** un programa chico e independiente que hace una sola cosa bien y se comunica con otros por la red.
- **API REST / endpoint:** la "ventanilla" del servicio. Cada endpoint es una URL a la que le pedís algo (`GET` para consultar, `POST` para crear, etc.).
- **Evento / cola de mensajes:** un aviso que un servicio deja en una cola ("terminó un viaje") para que otro lo lea cuando pueda.
- **Caché:** una copia rápida en memoria de datos que se piden seguido, para no ir a buscarlos a la base cada vez.
- **Contenedor (Docker):** una "cajita" que trae el programa con todo lo que necesita para correr, igual en cualquier máquina.
- **Token:** una credencial digital que dice quién sos y qué permisos tenés, sin mandar la contraseña en cada pedido.
- **Idempotente:** que hacer la misma operación una o diez veces da el mismo resultado.

</details>
