# Idempotencia de los POST (etapa 5, RNF-09).
#
# Quien llama manda una Idempotency-Key (se recomienda un UUID). Si el pedido se reintenta, por ejemplo
# porque se cortó la red antes de recibir la respuesta, el contrato pide:
# - misma clave y mismo pedido: devolver la respuesta original, sin volver a crear nada;
# - misma clave y otro pedido: 422.
#
# Cómo funciona:
# 1. Antes de hacer nada se "reserva" la clave: se guarda en la colección idempotencia un documento
#    EN_CURSO. El _id sale de (usuario, operación, clave), así la misma clave de dos usuarios distintos
#    no choca, y el índice único del _id decide si llegan dos pedidos iguales al mismo tiempo (RNF-08).
# 2. Si la reserva sale bien, se hace el trabajo. Si termina en 201, se guarda la respuesta
#    (status, cuerpo y Location) y el documento pasa a COMPLETADO.
# 3. Si el trabajo falla (404, 409, 422, 503...), se borra la reserva: los errores no se guardan,
#    así un reintento con la misma clave vuelve a intentarlo (por ejemplo, cuando M6 vuelve a responder).
# 4. Los documentos se borran solos a las 24 h (índice TTL en database.py).
import hashlib
import json
from datetime import timedelta
from typing import Callable

from fastapi import Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from pymongo.errors import DuplicateKeyError

import database
from errores import ErrorDominio
from rutas.comunes import ahora

EN_CURSO = "EN_CURSO"
COMPLETADO = "COMPLETADO"
# Si una reserva quedó EN_CURSO más que esto (por ejemplo, se cayó la API a mitad de camino),
# otro pedido con la misma clave la puede retomar
RESERVA_VENCIDA = timedelta(seconds=30)


def _id_de_la_clave(usuario: str, operacion: str, clave: str) -> str:
    return hashlib.sha256(f"{usuario}|{operacion}|{clave}".encode()).hexdigest()


def _huella_del_pedido(ruta: str, datos: BaseModel) -> str:
    """Resumen del pedido (ruta + cuerpo ya validado). Dos pedidos iguales dan la misma huella."""
    cuerpo = datos.model_dump(mode="json", exclude_unset=True)
    texto = json.dumps({"ruta": ruta, "cuerpo": cuerpo}, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(texto.encode()).hexdigest()


def _respuesta_guardada(doc: dict) -> JSONResponse:
    guardada = doc["respuesta"]
    encabezados = {"Location": guardada["location"]} if guardada.get("location") else None
    respuesta = JSONResponse(guardada["cuerpo"], status_code=guardada["status"], headers=encabezados)
    respuesta.es_repeticion = True  # para que la telemetría no la cuente como una creación nueva
    return respuesta


def _reservar(id_clave: str, huella: str) -> JSONResponse | None:
    """Reserva la clave. Devuelve la respuesta original si el pedido ya se había completado."""
    coleccion = database.coleccion_idempotencia()
    momento = ahora()
    try:
        coleccion.insert_one({"_id": id_clave, "huella": huella, "estado": EN_CURSO, "creadoEn": momento})
        return None  # clave nueva: hay que hacer el trabajo
    except DuplicateKeyError:
        existente = coleccion.find_one({"_id": id_clave})

    if existente is None:
        # Se borró justo en el medio (el otro pedido falló): se intenta reservar de nuevo
        return _reservar(id_clave, huella)
    if existente["huella"] != huella:
        raise ErrorDominio(422, "/errores/idempotency-key-reutilizada",
                           "La Idempotency-Key ya se usó con otro pedido",
                           "Usá una Idempotency-Key nueva para un pedido distinto.")
    if existente["estado"] == COMPLETADO:
        return _respuesta_guardada(existente)

    # Sigue EN_CURSO: otro pedido igual se está procesando ahora mismo
    if existente["creadoEn"] <= momento - RESERVA_VENCIDA:
        # Quedó colgada: se retoma, siempre que nadie la haya retomado antes (actualización condicional)
        resultado = coleccion.update_one(
            {"_id": id_clave, "estado": EN_CURSO, "creadoEn": existente["creadoEn"]},
            {"$set": {"creadoEn": momento}},
        )
        if resultado.modified_count == 1:
            return None
    raise ErrorDominio(503, "about:blank", "Pedido en curso",
                       "Hay otro pedido con la misma Idempotency-Key procesándose. Reintentá en unos segundos.",
                       headers={"Retry-After": "1"})


def ejecutar(
    usuario: str,
    operacion: str,
    clave: str,
    request: Request,
    datos: BaseModel,
    trabajo: Callable[[], JSONResponse],
) -> JSONResponse:
    """Hace `trabajo()` una sola vez por (usuario, operación, clave) y guarda su respuesta.

    `trabajo` es una función sin parámetros que hace lo del POST y devuelve la respuesta 201.
    """
    id_clave = _id_de_la_clave(usuario, operacion, clave)
    original = _reservar(id_clave, _huella_del_pedido(request.url.path, datos))
    if original is not None:
        return original

    coleccion = database.coleccion_idempotencia()
    try:
        respuesta = trabajo()
    except BaseException:
        # Los errores no se guardan: se libera la clave para que un reintento vuelva a probar
        coleccion.delete_one({"_id": id_clave, "estado": EN_CURSO})
        raise

    coleccion.update_one(
        {"_id": id_clave},
        {"$set": {
            "estado": COMPLETADO,
            "respuesta": {
                "status": respuesta.status_code,
                "cuerpo": json.loads(respuesta.body),
                "location": respuesta.headers.get("location"),
            },
        }},
    )
    return respuesta
