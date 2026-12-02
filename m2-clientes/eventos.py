# Eventos de M2 por RabbitMQ (RNF-10) con el patrón transactional outbox.
#
# Hoy hay un evento: "calificacion.registrada". Lo puede consumir M3 para actualizar el puntaje promedio
# de cada conductor (M3 lo guarda en Conductor.puntaje_promedio, pero las calificaciones las registra M2).
#
# Cómo funciona el outbox:
# 1. Al guardar una calificación, el MISMO documento lleva el evento marcado como PENDIENTE
#    (ver rutas/calificaciones.py). Como es un solo documento, MongoDB guarda los dos juntos o ninguno:
#    no puede quedar una calificación sin su evento, ni un evento sin calificación. No hacen falta
#    transacciones (que el MongoDB simple de los composes no tiene).
# 2. Un proceso aparte, publicador.py, busca cada pocos segundos los eventos PENDIENTE, los publica en
#    RabbitMQ y recién cuando RabbitMQ confirma que los recibió los marca PUBLICADO.
# 3. Si RabbitMQ está caído, los eventos esperan PENDIENTE y se publican cuando vuelva: no se pierde nada,
#    y calificar nunca depende de RabbitMQ.
#
# Un evento se puede publicar más de una vez (por ejemplo, si el publicador se corta justo después de
# publicar y antes de marcarlo). Por eso cada mensaje lleva un message_id fijo: quien lo consume lo usa
# para ignorar los repetidos (RNF-09, idempotencia de los consumidores).
import json
import logging
import uuid

import pika

import database
from rutas.comunes import ahora

log = logging.getLogger("m2.eventos")

EXCHANGE = "m2.eventos"  # exchange de tipo topic: cada consumidor se suscribe a los eventos que le interesan
CALIFICACION_REGISTRADA = "calificacion.registrada"
# Cola durable donde quedan los eventos para M3, aunque M3 todavía no esté conectado
COLA_M3 = "m3.calificaciones"

PENDIENTE = "PENDIENTE"
PUBLICADO = "PUBLICADO"


def evento_pendiente() -> dict:
    """Lo que se agrega al documento de la calificación al guardarla (el outbox)."""
    return {"id": str(uuid.uuid4()), "tipo": CALIFICACION_REGISTRADA, "estado": PENDIENTE}


def mensaje(doc: dict) -> dict:
    """El cuerpo del evento. Solo lo que necesita quien lo consume: ni el cliente ni el comentario."""
    return {
        "eventoId": doc["evento"]["id"],
        "tipo": doc["evento"]["tipo"],
        "version": 1,
        "ocurridoEn": doc["creadoEn"].isoformat().replace("+00:00", "Z"),
        "datos": {
            "calificacionId": doc["_id"],
            "viajeId": doc["viajeId"],
            "conductorId": doc["conductorId"],
            "puntaje": doc["puntaje"],
        },
    }


def preparar(canal) -> None:
    """Declara el exchange y la cola de M3. Se puede llamar muchas veces: si ya existen, no cambia nada."""
    canal.exchange_declare(exchange=EXCHANGE, exchange_type="topic", durable=True)
    canal.queue_declare(queue=COLA_M3, durable=True)
    canal.queue_bind(queue=COLA_M3, exchange=EXCHANGE, routing_key=CALIFICACION_REGISTRADA)
    canal.confirm_delivery()  # basic_publish espera la confirmación de RabbitMQ (o lanza un error)


def publicar_pendientes(canal, limite: int = 100) -> int:
    """Publica los eventos PENDIENTE, de los más viejos a los más nuevos. Devuelve cuántos publicó.

    Si RabbitMQ falla, el error sale hacia afuera y el evento queda PENDIENTE para el próximo intento.
    """
    coleccion = database.coleccion_calificaciones()
    publicados = 0
    for doc in coleccion.find({"evento.estado": PENDIENTE}).sort("creadoEn", 1).limit(limite):
        cuerpo = mensaje(doc)
        canal.basic_publish(
            exchange=EXCHANGE,
            routing_key=doc["evento"]["tipo"],
            body=json.dumps(cuerpo).encode(),
            properties=pika.BasicProperties(
                content_type="application/json",
                delivery_mode=pika.DeliveryMode.Persistent,  # sobrevive a un reinicio de RabbitMQ
                message_id=cuerpo["eventoId"],
                type=cuerpo["tipo"],
            ),
            mandatory=True,  # si ninguna cola lo recibe, es un error y el evento queda PENDIENTE
        )
        coleccion.update_one(
            {"_id": doc["_id"], "evento.estado": PENDIENTE},
            {"$set": {"evento.estado": PUBLICADO, "evento.publicadoEn": ahora()}},
        )
        publicados += 1
    return publicados
