# Estado de cuenta (RF-2.6): si el cliente está habilitado y qué bloqueos vigentes tiene.
# Es la única operación que admite SERVICIO: la consultan M5 y M9 antes de aceptar un viaje o una reserva.
#
# Por eso se guarda en la caché de Redis (cache.py, RNF-11): la primera consulta va a MongoDB y las
# siguientes, durante CACHE_ESTADO_SEGUNDOS, salen de Redis. Bloquear o levantar un bloqueo borra la
# entrada (rutas/bloqueos.py), así nunca se responde un estado viejo después de un cambio.
import math
from uuid import UUID

from fastapi import APIRouter, Depends

import cache
import config
from models import EstadoCliente, EstadoCuenta
from rutas.bloqueos import a_bloqueo, bloqueos_vigentes
from rutas.comunes import a_json, ahora, buscar_perfil_o_404
from security import CLIENTE, LEER_ESTADO, OPERADOR, SERVICIO, Usuario, requiere_roles, verificar_dueno
from telemetria import consultas_estado_cuenta, medir_operacion

router = APIRouter(prefix="/api/v1/clientes/{clienteId}/estado-cuenta", tags=["Estado de cuenta"])


@router.get("", operation_id="obtenerEstadoCuenta")
@medir_operacion(consultas_estado_cuenta, "exitosa", "rechazada")
def obtener_estado_cuenta(clienteId: UUID,
                          usuario: Usuario = Depends(requiere_roles(CLIENTE, OPERADOR, SERVICIO, scope=LEER_ESTADO))):
    cliente_id = str(clienteId)
    verificar_dueno(usuario, cliente_id)  # el CLIENTE solo ve el suyo; OPERADOR y SERVICIO, cualquiera
    # El token y el rol se validan siempre, antes de mirar la caché
    clave = cache.clave_estado_cuenta(cliente_id)
    guardado = cache.obtener(clave)
    if guardado is not None:
        return guardado

    buscar_perfil_o_404(cliente_id)  # un 404 no se guarda: el perfil se puede crear después
    momento = ahora()
    docs = bloqueos_vigentes(cliente_id)
    vigentes = [a_bloqueo(d, momento) for d in docs]
    estado = EstadoCliente.BLOQUEADO if vigentes else EstadoCliente.ACTIVO
    respuesta = a_json(EstadoCuenta(clienteId=cliente_id, estado=estado, bloqueosVigentes=vigentes))
    cache.guardar(clave, respuesta, _segundos_en_cache(docs, momento))
    return respuesta


def _segundos_en_cache(docs: list[dict], momento) -> int:
    """Lo que dura la entrada: CACHE_ESTADO_SEGUNDOS, pero nunca más allá del primer bloqueo que vence solo.

    Así un bloqueo con fecha `hasta` deja de aparecer a tiempo, aunque nadie lo levante.
    """
    segundos = config.CACHE_ESTADO_SEGUNDOS
    for doc in docs:
        if doc.get("hasta"):
            segundos = min(segundos, math.floor((doc["hasta"] - momento).total_seconds()))
    return segundos
