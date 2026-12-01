# Caché en Redis (RNF-11: estado efímero, TTL e invalidación).
#
# Hoy se usa para el estado de cuenta, que es lo que más se consulta: M5 y M9 lo piden antes de cada viaje
# o reserva. Ver rutas/estado_cuenta.py (lee y guarda) y rutas/bloqueos.py (invalida al bloquear o levantar).
#
# Redis es OPCIONAL: es una mejora de velocidad, no una fuente de verdad.
# - Sin REDIS_URL (por ejemplo, en las pruebas o corriendo con uvicorn sin Redis), la caché está apagada.
# - Si Redis no responde, se avisa en el log y la API sigue trabajando directo contra MongoDB.
# Por eso ninguna función de acá lanza errores de Redis hacia afuera.
import json
import logging

import redis

import config

log = logging.getLogger("m2.cache")

_cliente: redis.Redis | None = None


def _redis() -> redis.Redis | None:
    """El cliente de Redis, creado la primera vez que se usa. None si la caché está apagada."""
    global _cliente
    if not config.REDIS_URL:
        return None
    if _cliente is None:
        # Tiempos cortos: si Redis tarda, conviene ir a MongoDB antes que hacer esperar a quien consulta
        _cliente = redis.Redis.from_url(config.REDIS_URL, socket_connect_timeout=0.5, socket_timeout=0.5)
    return _cliente


def clave_estado_cuenta(cliente_id: str) -> str:
    return f"m2:estado-cuenta:{cliente_id}"


def obtener(clave: str) -> dict | None:
    """Lo guardado en la caché, o None si no está, venció o Redis no responde."""
    cliente = _redis()
    if cliente is None:
        return None
    try:
        valor = cliente.get(clave)
    except redis.RedisError as error:
        log.warning("Redis no responde al leer %s: %s. Se sigue con MongoDB.", clave, error)
        return None
    return json.loads(valor) if valor is not None else None


def guardar(clave: str, valor: dict, segundos: int) -> None:
    """Guarda `valor` en la caché; Redis lo borra solo pasados `segundos` (TTL)."""
    cliente = _redis()
    if cliente is None or segundos <= 0:
        return
    try:
        cliente.set(clave, json.dumps(valor), ex=segundos)
    except redis.RedisError as error:
        log.warning("Redis no responde al guardar %s: %s.", clave, error)


def invalidar(clave: str) -> None:
    """Borra la entrada para que la próxima consulta se recalcule con los datos nuevos."""
    cliente = _redis()
    if cliente is None:
        return
    try:
        cliente.delete(clave)
    except redis.RedisError as error:
        # Si no se pudo borrar, la entrada vieja vence sola en, como mucho, CACHE_ESTADO_SEGUNDOS
        log.warning("Redis no responde al invalidar %s: %s.", clave, error)
