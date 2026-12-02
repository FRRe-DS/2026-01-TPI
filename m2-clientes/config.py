# Configuración de M2 por variables de entorno (RNF-06).
# Si existe un archivo .env en esta carpeta, se leen de ahí; si no, se usan los
# valores por defecto, que sirven para correr todo en la computadora de cada uno.
import os
from urllib.parse import urlsplit

from dotenv import load_dotenv

load_dotenv()

# Base de datos
MONGO_URL = os.getenv("MONGO_URL", "mongodb://localhost:27017")
MONGO_DB = os.getenv("MONGO_DB", "m2_clientes_db")
# Cuánto espera M2 a la base antes de responder 503 (en milisegundos)
MONGO_TIMEOUT_MS = int(os.getenv("MONGO_TIMEOUT_MS", "2000"))
# Viajes(M6)
M6_URL = os.getenv("M6_URL", "http://localhost:3006")
M6_TIMEOUT_SEGUNDOS = int(os.getenv("M6_TIMEOUT_SEGUNDOS", "2"))

# Identidad (M1). De acá se bajan las claves públicas para validar la firma del token.
JWKS_URL = os.getenv(
    "JWKS_URL",
    "http://localhost:8080/realms/ds-2026-realm/protocol/openid-connect/certs",
)
# Emisor esperado del token (claim "iss"). Vacío = no se verifica, hasta que M1 lo defina (#9).
JWT_ISSUER = os.getenv("JWT_ISSUER", "")
# Audiencia esperada del token (claim "aud"). Vacío = no se verifica. Con el realm de desarrollo del
# Grupo 17 va "m2-clientes"; el de la cátedra todavía no la emite.
JWT_AUDIENCE = os.getenv("JWT_AUDIENCE", "")
# Exigir el scope de cada operación (contrato, FRRe-DS/2026-TPI#18). Apagado por defecto: los Keycloak
# locales todavía no emiten clientes:read, clientes:write ni clientes.estado:read.
EXIGIR_SCOPES = os.getenv("EXIGIR_SCOPES", "false").strip().lower() in (
    "1",
    "true",
    "si",
    "sí",
    "yes",
)

# Orígenes que pueden llamar a la API desde el navegador (el front), separados por coma
CORS_ORIGINS = [
    o.strip()
    for o in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",")
    if o.strip()
]

# Caché en Redis (RNF-11), opcional. Vacío = caché apagada: todo se consulta en MongoDB.
# Con Docker Compose se usa redis://redis:6379/0; corriendo con uvicorn, redis://localhost:6379/0.
REDIS_URL = os.getenv("REDIS_URL", "").strip()
# Cuánto dura en la caché el estado de cuenta de un cliente. Se invalida antes si cambia un bloqueo.
CACHE_ESTADO_SEGUNDOS = int(os.getenv("CACHE_ESTADO_SEGUNDOS", "60"))

# Límite del cuerpo de los pedidos: 1 MiB, como dice el contrato
MAX_BODY_BYTES = 1024 * 1024

# Segundos que se sugieren en Retry-After cuando la base o M1 no responden
RETRY_AFTER_SEGUNDOS = 5

# Telemetría opcional (RNF-06, RNF-14, RNF-19). Las credenciales van en encabezados, nunca en la URL.
OTEL_EXPORTER_OTLP_ENDPOINT = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "").strip()
if OTEL_EXPORTER_OTLP_ENDPOINT:
    try:
        destino = urlsplit(OTEL_EXPORTER_OTLP_ENDPOINT)
        valido = (destino.scheme in ("http", "https") and destino.hostname
                  and not destino.username and not destino.password
                  and not destino.query and not destino.fragment)
        destino.port  # También valida el formato y rango del puerto.
    except ValueError:
        valido = False
    if not valido:
        raise ValueError("OTEL_EXPORTER_OTLP_ENDPOINT debe ser una URL HTTP(S) sin credenciales, query ni fragmento")
OTEL_EXPORTER_OTLP_HEADERS = os.getenv("OTEL_EXPORTER_OTLP_HEADERS", "")
OTEL_SERVICE_NAME = os.getenv("OTEL_SERVICE_NAME", "").strip() or "m2-clientes-grupo-1"

# Eventos por RabbitMQ (RNF-10). Los publica publicador.py, no la API. Vacío = no se publican
# (quedan pendientes en MongoDB hasta que haya RabbitMQ). En Docker: amqp://m2:<contraseña>@rabbitmq:5672/
RABBITMQ_URL = os.getenv("RABBITMQ_URL", "").strip()
# Cada cuánto busca eventos pendientes el publicador, y cuánto espera si RabbitMQ o MongoDB no responden
PUBLICADOR_INTERVALO_SEGUNDOS = int(os.getenv("PUBLICADOR_INTERVALO_SEGUNDOS", "2"))
PUBLICADOR_REINTENTO_SEGUNDOS = int(os.getenv("PUBLICADOR_REINTENTO_SEGUNDOS", "5"))
