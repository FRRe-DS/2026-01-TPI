# Eventos de calificaciones por RabbitMQ con outbox (RNF-10): el evento se guarda junto con la calificación
# y el publicador lo manda a RabbitMQ; si RabbitMQ falla, queda pendiente y se publica después.
# RabbitMQ se reemplaza por un canal simulado que anota lo que se publica.
import json
import uuid

import pika
import pytest

import config
import eventos
import publicador
from conftest import auth, crear_perfil
from integraciones import m6


class CanalFalso:
    """Imita un canal de pika: guarda lo publicado, o falla si se le pide."""

    def __init__(self, fallar=False):
        self.publicados = []
        self.fallar = fallar
        self.declarado = {}

    def exchange_declare(self, **kw):
        self.declarado["exchange"] = kw

    def queue_declare(self, **kw):
        self.declarado["cola"] = kw

    def queue_bind(self, **kw):
        self.declarado["bind"] = kw

    def confirm_delivery(self):
        self.declarado["confirmacion"] = True

    def basic_publish(self, **kw):
        if self.fallar:
            raise pika.exceptions.AMQPConnectionError("RabbitMQ caído")
        self.publicados.append(kw)


@pytest.fixture
def sub():
    return str(uuid.uuid4())


def calificar(cliente_http, sub, monkeypatch, clave="cal-1", conductor=None):
    viaje_id = str(uuid.uuid4())
    conductor = conductor or str(uuid.uuid4())
    monkeypatch.setattr(m6, "obtener_viaje", lambda vid, aut: {
        "id": vid, "clientId": sub, "driverId": conductor, "state": "COMPLETED"})
    r = cliente_http.post(f"/api/v1/clientes/{sub}/calificaciones",
                          json={"viajeId": viaje_id, "puntaje": 4, "comentario": "Muy amable"},
                          headers=auth(["CLIENTE"], sub, **{"Idempotency-Key": clave}))
    assert r.status_code == 201
    return r.json()


def test_calificar_deja_el_evento_pendiente_en_el_mismo_documento(cliente_http, sub, monkeypatch, base_en_memoria):
    crear_perfil(cliente_http, sub)
    calificacion = calificar(cliente_http, sub, monkeypatch)
    doc = base_en_memoria["calificaciones"].find_one({"_id": calificacion["calificacionId"]})
    assert doc["evento"]["estado"] == eventos.PENDIENTE
    assert doc["evento"]["tipo"] == "calificacion.registrada"
    assert "evento" not in calificacion  # el evento es interno: no sale en la respuesta


def test_publica_y_marca_publicado(cliente_http, sub, monkeypatch, base_en_memoria):
    crear_perfil(cliente_http, sub)
    conductor = str(uuid.uuid4())
    calificacion = calificar(cliente_http, sub, monkeypatch, conductor=conductor)

    canal = CanalFalso()
    assert eventos.publicar_pendientes(canal) == 1
    enviado = canal.publicados[0]
    assert enviado["exchange"] == "m2.eventos"
    assert enviado["routing_key"] == "calificacion.registrada"
    assert enviado["mandatory"] is True
    assert enviado["properties"].delivery_mode == pika.DeliveryMode.Persistent.value
    cuerpo = json.loads(enviado["body"])
    assert enviado["properties"].message_id == cuerpo["eventoId"]
    assert cuerpo["datos"] == {"calificacionId": calificacion["calificacionId"], "viajeId": calificacion["viajeId"],
                               "conductorId": conductor, "puntaje": 4}
    assert "clienteId" not in json.dumps(cuerpo) and "Muy amable" not in json.dumps(cuerpo)  # nada del cliente

    doc = base_en_memoria["calificaciones"].find_one({"_id": calificacion["calificacionId"]})
    assert doc["evento"]["estado"] == eventos.PUBLICADO
    # La segunda vuelta no vuelve a publicar nada
    assert eventos.publicar_pendientes(CanalFalso()) == 0


def test_si_rabbitmq_falla_el_evento_queda_pendiente_y_sale_despues(cliente_http, sub, monkeypatch, base_en_memoria):
    crear_perfil(cliente_http, sub)
    calificar(cliente_http, sub, monkeypatch)
    with pytest.raises(pika.exceptions.AMQPConnectionError):
        eventos.publicar_pendientes(CanalFalso(fallar=True))
    assert base_en_memoria["calificaciones"].count_documents({"evento.estado": eventos.PENDIENTE}) == 1

    canal = CanalFalso()
    assert eventos.publicar_pendientes(canal) == 1
    assert len(canal.publicados) == 1


def test_un_reintento_idempotente_no_genera_otro_evento(cliente_http, sub, monkeypatch):
    crear_perfil(cliente_http, sub)
    viaje_id = str(uuid.uuid4())
    monkeypatch.setattr(m6, "obtener_viaje", lambda vid, aut: {
        "id": vid, "clientId": sub, "driverId": str(uuid.uuid4()), "state": "COMPLETED"})
    for _ in range(2):
        r = cliente_http.post(f"/api/v1/clientes/{sub}/calificaciones", json={"viajeId": viaje_id, "puntaje": 5},
                              headers=auth(["CLIENTE"], sub, **{"Idempotency-Key": "misma"}))
        assert r.status_code == 201
    canal = CanalFalso()
    assert eventos.publicar_pendientes(canal) == 1


def test_publica_en_orden_de_creacion(cliente_http, monkeypatch):
    for i in range(3):
        sub = str(uuid.uuid4())
        crear_perfil(cliente_http, sub)
        calificar(cliente_http, sub, monkeypatch, clave=f"k{i}")
    canal = CanalFalso()
    assert eventos.publicar_pendientes(canal) == 3
    fechas = [json.loads(p["body"])["ocurridoEn"] for p in canal.publicados]
    assert fechas == sorted(fechas)


def test_preparar_declara_exchange_cola_y_confirmaciones():
    canal = CanalFalso()
    eventos.preparar(canal)
    assert canal.declarado["exchange"] == {"exchange": "m2.eventos", "exchange_type": "topic", "durable": True}
    assert canal.declarado["cola"] == {"queue": "m3.calificaciones", "durable": True}
    assert canal.declarado["bind"]["routing_key"] == "calificacion.registrada"
    assert canal.declarado["confirmacion"] is True


def test_publicador_sin_rabbitmq_url_no_hace_nada(monkeypatch):
    monkeypatch.setattr(config, "RABBITMQ_URL", "")
    publicador.correr()  # vuelve enseguida, sin intentar conectarse


def test_una_vuelta_del_publicador(cliente_http, sub, monkeypatch):
    crear_perfil(cliente_http, sub)
    calificar(cliente_http, sub, monkeypatch)
    assert publicador.una_vuelta(CanalFalso()) == 1
    assert publicador.una_vuelta(CanalFalso()) == 0


class _Cortar(BaseException):
    """Sale del bucle infinito del publicador en las pruebas (no la atrapa el except Exception)."""


class ConexionFalsa:
    def __init__(self, canal):
        self.canal = canal

    def channel(self):
        return self.canal

    def sleep(self, segundos):
        raise _Cortar()


def test_publicador_se_conecta_prepara_y_publica(cliente_http, sub, monkeypatch, base_en_memoria):
    crear_perfil(cliente_http, sub)
    calificar(cliente_http, sub, monkeypatch)
    canal = CanalFalso()
    monkeypatch.setattr(config, "RABBITMQ_URL", "amqp://m2:clave@rabbitmq:5672/")
    monkeypatch.setattr(pika, "BlockingConnection", lambda parametros: ConexionFalsa(canal))
    with pytest.raises(_Cortar):
        publicador.correr()
    assert canal.declarado["confirmacion"] is True
    assert len(canal.publicados) == 1
    assert base_en_memoria["calificaciones"].count_documents({"evento.estado": eventos.PUBLICADO}) == 1


def test_publicador_reintenta_si_rabbitmq_no_responde(monkeypatch):
    intentos = []

    def conectar(parametros):
        intentos.append(parametros)
        raise pika.exceptions.AMQPConnectionError("caído")

    def esperar(segundos):
        assert segundos == config.PUBLICADOR_REINTENTO_SEGUNDOS
        if len(intentos) == 2:
            raise _Cortar()

    monkeypatch.setattr(config, "RABBITMQ_URL", "amqp://m2:clave@rabbitmq:5672/")
    monkeypatch.setattr(pika, "BlockingConnection", conectar)
    monkeypatch.setattr(publicador.time, "sleep", esperar)
    with pytest.raises(_Cortar):
        publicador.correr()
    assert len(intentos) == 2  # no se rinde: vuelve a intentar
