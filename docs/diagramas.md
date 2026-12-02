# Diagramas de M2 Clientes

Cómo está armado M2 y cómo viajan los pedidos más importantes (RNF-20). Están escritos en [Mermaid](https://mermaid.js.org/): GitHub los dibuja solo. Si cambia el código, hay que actualizar el diagrama en el mismo PR.

## 1. Arquitectura

Qué piezas hay y quién habla con quién. Todo es **REST** y cada pedido lleva un token de Keycloak. M2 nunca lee la base de otro módulo (RNF-05): a M6 le pregunta por su API.

```mermaid
flowchart LR
    subgraph usuarios["Usuarios"]
        CLI["Cliente<br/>(rol CLIENTE)"]
        OPE["Operador<br/>(rol OPERADOR)"]
    end

    subgraph m2["M2 · Clientes (Grupo 1)"]
        FRONT["Front<br/>React + Mantine<br/>:5173"]
        API["API<br/>FastAPI<br/>:8000"]
        MONGO[("MongoDB<br/>clientes, direcciones,<br/>bloqueos, calificaciones,<br/>idempotencia")]
        REDIS[("Redis<br/>caché del estado de cuenta<br/>(opcional)")]
        PUB["Publicador<br/>de eventos"]
    end

    RMQ[["RabbitMQ<br/>exchange m2.eventos"]]
    M3["M3 · Conductores"]

    KC["Keycloak (M1)<br/>realm ds-2026-realm<br/>:8080"]
    M6["M6 · Viajes<br/>(imagen del Grupo 12)<br/>:3006"]
    M5["M5 · Despacho"]
    M9["M9 · Reservas"]

    CLI --> FRONT
    OPE --> FRONT
    FRONT -->|"login (PKCE)"| KC
    FRONT -->|"REST + token"| API
    API -->|"claves públicas (JWKS)"| KC
    API -->|"lee y escribe"| MONGO
    API -.->|"caché (TTL 60 s)"| REDIS
    API -->|"historial y viaje terminado<br/>(timeout 2 s, 1 reintento)"| M6
    M5 -->|"estado de cuenta<br/>(rol SERVICIO)"| API
    M9 -->|"estado de cuenta<br/>(rol SERVICIO)"| API
    PUB -->|"eventos pendientes<br/>(outbox)"| MONGO
    PUB -->|"calificacion.registrada"| RMQ
    RMQ -.->|"cola m3.calificaciones<br/>(falta acordar con M3)"| M3
```

- **Front:** el cliente ve y edita su perfil, sus direcciones, sus preferencias y su historial, y califica viajes. El operador busca clientes, los bloquea y levanta bloqueos.
- **API:** valida el token (firma, vencimiento, rol y scope) y aplica las reglas del contrato (`contratos/m2_clientes/openapi.yml`).
- **MongoDB:** solo la usa M2. Los bloqueos y las calificaciones nunca se borran.
- **Redis:** caché del estado de cuenta (RNF-11). Es opcional: si no está, la API consulta MongoDB.
- **Publicador y RabbitMQ:** cada calificación se guarda con su evento pendiente (outbox); el publicador lo manda a RabbitMQ y lo marca publicado (RNF-10). La API no depende de RabbitMQ.
- **M6:** se consulta para el historial y para saber si un viaje terminó antes de aceptar una calificación.
- **M5 y M9:** antes de aceptar un viaje o una reserva preguntan si el cliente está habilitado.

## 2. Secuencia: el cliente ve su perfil

Desde que el cliente entra al front hasta que ve sus datos.

```mermaid
sequenceDiagram
    autonumber
    actor C as Cliente
    participant F as Front
    participant K as Keycloak
    participant A as API M2
    participant DB as MongoDB

    C->>F: Abre http://localhost:5173
    F->>K: Redirige al login (código + PKCE)
    C->>K: Usuario y contraseña
    K-->>F: Token JWT (sub, roles: CLIENTE)
    F->>A: GET /api/v1/clientes/{sub}<br/>Authorization: Bearer token
    A->>K: Claves públicas (JWKS), solo si no están en caché
    K-->>A: Claves
    A->>A: Valida firma, vencimiento y rol.<br/>Un CLIENTE solo ve su propio perfil (si no, 403)
    A->>DB: Busca el perfil (_id = sub)
    alt El perfil existe
        DB-->>A: Perfil
        A->>DB: ¿Tiene bloqueos vigentes?
        DB-->>A: Bloqueos
        A-->>F: 200 perfil con estado ACTIVO o BLOQUEADO
        F-->>C: Muestra el perfil (y el aviso si está bloqueado)
    else Todavía no tiene perfil
        DB-->>A: Nada
        A-->>F: 404
        F-->>C: Formulario para crear el perfil
    end
```

## 3. Secuencia: calificar un viaje

El cliente califica al conductor de un viaje terminado. M2 le pregunta a M6 por el viaje y guarda la calificación, una sola por viaje.

```mermaid
sequenceDiagram
    autonumber
    actor C as Cliente
    participant F as Front
    participant A as API M2
    participant DB as MongoDB
    participant M6 as M6 Viajes
    participant P as Publicador
    participant R as RabbitMQ

    C->>F: Toca "Calificar" y elige las estrellas
    F->>A: POST /api/v1/clientes/{id}/calificaciones<br/>Idempotency-Key: uuid · {viajeId, puntaje, comentario}
    A->>A: Valida token y rol CLIENTE (solo lo suyo)
    A->>DB: Reserva la Idempotency-Key
    alt Es un reintento con la misma clave
        DB-->>A: Respuesta guardada
        A-->>F: 201 original (no se repite nada)
    else Clave nueva
        A->>M6: GET /trips/{viajeId} (con el token del cliente)
        alt M6 no responde o rechaza el pedido
            M6--xA: Timeout, error o 4xx
            A-->>F: 503 con Retry-After
            F-->>C: "El servicio de viajes no responde"
        else El viaje no existe o es de otro cliente
            M6-->>A: 404 o clientId distinto
            A-->>F: 404
        else El viaje no terminó
            M6-->>A: state distinto de COMPLETED
            A-->>F: 422
        else Viaje terminado
            M6-->>A: Viaje (state COMPLETED, driverId)
            A->>DB: Inserta la calificación con su evento PENDIENTE<br/>(un solo documento, índice único clienteId + viajeId)
            alt Ya estaba calificado
                DB-->>A: Clave duplicada
                A-->>F: 409
            else Primera vez
                DB-->>A: OK
                A->>DB: Guarda la respuesta con la Idempotency-Key
                A-->>F: 201 calificación (conductorId de M6)
                F-->>C: "¡Gracias por calificar!" y el viaje pasa a "Ya calificaste"
            end
        end
    end

    Note over P,R: Aparte, cada 2 s (la API no espera esto)
    P->>DB: Busca eventos PENDIENTE
    P->>R: Publica calificacion.registrada (m2.eventos)
    R-->>P: Confirmación
    P->>DB: Marca el evento PUBLICADO
```

- El `conductorId` sale de M6, nunca del cuerpo del pedido.
- El índice único de MongoDB es el que garantiza una calificación por viaje, aunque lleguen dos pedidos al mismo tiempo (RNF-08).
- El evento para M3 se guarda en el mismo documento que la calificación (*transactional outbox*). Si RabbitMQ está caído, el evento espera `PENDIENTE` y sale cuando vuelve; calificar no se entera (RNF-10).

## 4. Secuencia: M9 pregunta si el cliente está habilitado

Antes de aceptar una reserva, M9 (o M5, antes de despachar un viaje) consulta el estado de cuenta con un token de servicio.

```mermaid
sequenceDiagram
    autonumber
    participant M9 as M9 Reservas
    participant K as Keycloak
    participant A as API M2
    participant R as Redis
    participant DB as MongoDB

    M9->>K: Token de servicio (client_credentials)
    K-->>M9: Token JWT (roles: SERVICIO)
    M9->>A: GET /api/v1/clientes/{clienteId}/estado-cuenta<br/>Authorization: Bearer token
    A->>A: Valida token y rol SERVICIO<br/>(scope clientes.estado:read si EXIGIR_SCOPES)
    A->>R: ¿Está en la caché?
    alt Está en la caché
        R-->>A: Estado guardado
        A-->>M9: 200 {estado, bloqueosVigentes}
    else No está (o Redis no responde)
        A->>DB: Busca el perfil
        alt El cliente no existe
            A-->>M9: 404 (no se guarda en la caché)
        else Existe
            A->>DB: Bloqueos no levantados y sin vencer
            DB-->>A: Bloqueos vigentes
            A->>R: Guarda el estado (vence a los 60 s o<br/>cuando vence el primer bloqueo con fin)
            A-->>M9: 200 {estado: ACTIVO o BLOQUEADO, bloqueosVigentes}
        end
    end
    M9->>M9: Si está BLOQUEADO, rechaza la reserva
```

- "Vigente" no se guarda: se calcula en cada consulta (no levantado y sin pasar su fecha `hasta`). Por eso un bloqueo con fin vence solo.
- Cuando un operador bloquea o levanta un bloqueo, la API borra la entrada de la caché: la consulta siguiente ya ve el cambio.
- Si MongoDB no responde, la API devuelve `503`, y M9 decide si reintenta. Si el que no responde es Redis, la API sigue contra MongoDB.
