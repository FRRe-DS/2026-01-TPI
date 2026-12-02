# Cómo usar M2 Clientes desde otro módulo

La imagen de la API de **M2 Clientes (Grupo 1)** está publicada como paquete público en GitHub Container Registry (GHCR), así que cualquier grupo puede levantarla sin clonar el repositorio ni compilar nada:

- **Imagen estable (`main`):** `ghcr.io/frre-ds/2026-01-tpi-api:main`
- **Imagen de integración (`desarrollo-m2`):** `ghcr.io/frre-ds/2026-01-tpi-api:desarrollo-m2`

## Compose mínimo

Este `docker-compose.yml` levanta la API de M2 junto con su base de datos MongoDB. Solo hace falta ajustar `JWKS_URL` (al Keycloak o M1 que esté usando tu stack) y `M6_URL` (si vas a probar historial o calificaciones):

```yaml
services:
  m2-mongodb:
    image: mongo:7.0
    volumes:
      - m2_mongo_data:/data/db
    healthcheck:
      test: ["CMD", "mongosh", "--quiet", "--eval", "db.adminCommand('ping').ok"]
      interval: 10s
      timeout: 5s
      retries: 5

  m2-clientes:
    image: ghcr.io/frre-ds/2026-01-tpi-api:main
    ports:
      - "8000:8000"
    environment:
      MONGO_URL: mongodb://m2-mongodb:27017
      MONGO_DB: m2_clientes_db
      # Apuntá al endpoint JWKS de tu instancia de Keycloak / M1
      JWKS_URL: http://keycloak:8080/realms/ds-2026-realm/protocol/openid-connect/certs
      # Opcional: si no usás M6, las rutas de historial y calificaciones devuelven 503
      M6_URL: http://m6-viajes:3006
      CORS_ORIGINS: http://localhost:5173
    depends_on:
      m2-mongodb:
        condition: service_healthy

volumes:
  m2_mongo_data:
```

> **Si tu Keycloak corre en tu PC (fuera de este compose):** usá `JWKS_URL: http://host.docker.internal:8080/realms/ds-2026-realm/protocol/openid-connect/certs` y agregá `extra_hosts: ["host.docker.internal:host-gateway"]` en el servicio `m2-clientes`.

## Variables de entorno

Las mismas que figuran en [`m2-clientes/.env.example`](../m2-clientes/.env.example):

| Variable | Qué configura | Valor por defecto |
|---|---|---|
| `MONGO_URL` | URI de conexión a MongoDB | `mongodb://localhost:27017` |
| `MONGO_DB` | Nombre de la base de datos | `m2_clientes_db` |
| `MONGO_TIMEOUT_MS` | Espera máxima a MongoDB antes de responder `503` (ms) | `2000` |
| `JWKS_URL` | URL de claves públicas (JWKS) de M1/Keycloak para validar JWT | `http://localhost:8080/realms/ds-2026-realm/protocol/openid-connect/certs` |
| `JWT_ISSUER` | Emisor esperado (`iss`). Vacío = no se valida | *(vacío)* |
| `JWT_AUDIENCE` | Audiencia esperada (`aud`, ej. `m2-clientes`). Vacío = no se valida | *(vacío)* |
| `EXIGIR_SCOPES` | Si es `true`, exige los scopes del contrato (`clientes:read`, `clientes:write`, `clientes.estado:read`) | `false` |
| `M6_URL` | URL base de la API de M6 (Viajes) | `http://localhost:3006` |
| `M6_TIMEOUT_SEGUNDOS` | Timeout por intento al consultar M6 (reintenta 1 vez) | `2` |
| `CORS_ORIGINS` | Orígenes permitidos para navegadores, separados por coma | `http://localhost:5173` |
| `REDIS_URL` | *(Opcional)* Redis para la caché del estado de cuenta. Vacío = sin caché, todo va a MongoDB | *(vacío)* |
| `CACHE_ESTADO_SEGUNDOS` | Cuánto dura en la caché el estado de cuenta | `60` |
| `RABBITMQ_URL` | *(Opcional)* RabbitMQ para los eventos. Lo usa solo el publicador (`python publicador.py`), no la API | *(vacío)* |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | *(Opcional)* Endpoint OTLP de telemetría. Vacío = desactivado | *(vacío)* |
| `OTEL_EXPORTER_OTLP_HEADERS` | *(Opcional)* Encabezados de autenticación OTLP | *(vacío)* |
| `OTEL_SERVICE_NAME` | *(Opcional)* Nombre del servicio en métricas y trazas | `m2-clientes-grupo-1` |
| `OTEL_METRIC_EXPORT_INTERVAL` | *(Opcional)* Intervalo de exportación de métricas en ms | `10000` |

## Verificación rápida

1. **Salud (sin token):** `GET http://localhost:8000/health` → responde `200` con `{"estado": "ok"}` cuando la API y MongoDB están disponibles.
2. **Documentación interactiva (Swagger):** `http://localhost:8000/docs`.
3. **Consulta de habilitación para otros módulos (M5 / M9):** `GET /api/v1/clientes/{clienteId}/estado-cuenta` con `Authorization: Bearer <token>` que tenga rol `SERVICIO` (y scope `clientes.estado:read` si `EXIGIR_SCOPES=true`). El contrato completo está en [`contratos/m2_clientes/openapi.yml`](../contratos/m2_clientes/openapi.yml).

## Eventos para otros módulos (RabbitMQ)

M2 publica un evento cada vez que un cliente califica a un conductor, pensado para que **M3** actualice el puntaje promedio:

- **Exchange:** `m2.eventos` (tipo *topic*, durable). **Routing key:** `calificacion.registrada`.
- **Cola:** `m3.calificaciones` (durable), ya creada y atada al exchange por M2. Los mensajes son persistentes y quedan esperando aunque el consumidor no esté conectado.
- **Cuerpo (JSON):**
  ```json
  {
    "eventoId": "uuid", "tipo": "calificacion.registrada", "version": 1, "ocurridoEn": "2026-12-02T03:50:12.345Z",
    "datos": { "calificacionId": "uuid", "viajeId": "uuid", "conductorId": "uuid", "puntaje": 4 }
  }
  ```
- **Entrega al menos una vez:** el mismo evento puede llegar dos veces. Usá `eventoId` (también va como `message_id`) para ignorar los repetidos.

Para publicarlos, además de la API hace falta RabbitMQ y el publicador, con la misma imagen y otro comando:

```yaml
  m2-rabbitmq:
    image: rabbitmq:3.13-management-alpine
    environment:
      RABBITMQ_DEFAULT_USER: m2
      RABBITMQ_DEFAULT_PASS: m2
    healthcheck:
      test: ["CMD", "rabbitmq-diagnostics", "-q", "ping"]
      interval: 10s
      timeout: 10s
      retries: 10

  m2-publicador:
    image: ghcr.io/frre-ds/2026-01-tpi-api:main
    command: ["python", "publicador.py"]
    healthcheck:
      disable: true
    environment:
      MONGO_URL: mongodb://m2-mongodb:27017
      MONGO_DB: m2_clientes_db
      RABBITMQ_URL: amqp://m2:m2@m2-rabbitmq:5672/
    depends_on:
      m2-mongodb:
        condition: service_healthy
      m2-rabbitmq:
        condition: service_healthy
```

Si RabbitMQ no está, la API funciona igual: los eventos quedan pendientes en MongoDB y salen cuando el publicador puede conectarse.
