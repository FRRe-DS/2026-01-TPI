"""Publicador de eventos de M2 (outbox → RabbitMQ). Ver eventos.py.

Corre como un proceso aparte de la API (en los composes, el servicio m2-publicador, con la misma imagen):

    python publicador.py

Cada PUBLICADOR_INTERVALO_SEGUNDOS busca eventos pendientes y los publica. Si RabbitMQ o MongoDB no
responden, espera y vuelve a intentar: los eventos siguen pendientes y no se pierden.
"""
import logging
import time

import pika

import config
import eventos

log = logging.getLogger("m2.publicador")


def una_vuelta(canal) -> int:
    publicados = eventos.publicar_pendientes(canal)
    if publicados:
        log.info("Publicados %d evento(s) en %s", publicados, eventos.EXCHANGE)
    return publicados


def correr() -> None:
    if not config.RABBITMQ_URL:
        log.warning("RABBITMQ_URL vacío: no hay a dónde publicar. El publicador no hace nada.")
        return
    while True:
        try:
            conexion = pika.BlockingConnection(pika.URLParameters(config.RABBITMQ_URL))
            canal = conexion.channel()
            eventos.preparar(canal)
            log.info("Conectado a RabbitMQ; publicando eventos de %s", eventos.EXCHANGE)
            while True:
                una_vuelta(canal)
                conexion.sleep(config.PUBLICADOR_INTERVALO_SEGUNDOS)  # atiende los latidos de RabbitMQ
        except Exception as error:  # RabbitMQ o MongoDB no responden: se reintenta, nada se pierde
            log.warning("No se pudo publicar (%s). Reintento en %d s.", error, config.PUBLICADOR_REINTENTO_SEGUNDOS)
            time.sleep(config.PUBLICADOR_REINTENTO_SEGUNDOS)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    correr()
