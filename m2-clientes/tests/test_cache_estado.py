# Caché del estado de cuenta en Redis (RNF-11): TTL, invalidación y que la API siga andando sin Redis.
# Se usa fakeredis: un Redis en memoria que se comporta como el real, sin levantar ningún servidor.
import uuid
from datetime import timedelta

import fakeredis
import pytest

import cache
import config
from conftest import auth, crear_perfil
from rutas.comunes import ahora


@pytest.fixture
def redis_falso(monkeypatch):
    servidor = fakeredis.FakeServer()
    cliente = fakeredis.FakeRedis(server=servidor)
    monkeypatch.setattr(config, "REDIS_URL", "redis://redis-de-prueba:6379/0")
    monkeypatch.setattr(cache, "_cliente", cliente)
    return servidor, cliente


@pytest.fixture
def sub():
    return str(uuid.uuid4())


def estado(cliente_http, sub, roles=("SERVICIO",)):
    return cliente_http.get(f"/api/v1/clientes/{sub}/estado-cuenta", headers=auth(list(roles)))


def bloquear(cliente_http, sub, **extra):
    return cliente_http.post(f"/api/v1/clientes/{sub}/bloqueos", json={"motivo": "Deuda", **extra},
                             headers=auth(["OPERADOR"], **{"Idempotency-Key": str(uuid.uuid4())}))


def test_la_segunda_consulta_sale_de_la_cache(cliente_http, sub, redis_falso, base_en_memoria):
    _, redis = redis_falso
    crear_perfil(cliente_http, sub)
    assert estado(cliente_http, sub).json()["estado"] == "ACTIVO"
    assert redis.ttl(cache.clave_estado_cuenta(sub)) == config.CACHE_ESTADO_SEGUNDOS

    # Un bloqueo escrito directo en la base, sin pasar por la API: la caché todavía no se enteró
    base_en_memoria["bloqueos"].insert_one({"_id": str(uuid.uuid4()), "clienteId": sub, "motivo": "x",
                                            "desde": ahora(), "creadoEn": ahora(), "creadoPor": sub})
    assert estado(cliente_http, sub).json()["estado"] == "ACTIVO"


def test_bloquear_y_levantar_invalidan_la_cache(cliente_http, sub, redis_falso):
    crear_perfil(cliente_http, sub)
    assert estado(cliente_http, sub).json()["estado"] == "ACTIVO"

    bloqueo = bloquear(cliente_http, sub).json()
    respuesta = estado(cliente_http, sub).json()
    assert respuesta["estado"] == "BLOQUEADO"
    assert [b["bloqueoId"] for b in respuesta["bloqueosVigentes"]] == [bloqueo["bloqueoId"]]

    levantar = cliente_http.patch(f"/api/v1/clientes/{sub}/bloqueos/{bloqueo['bloqueoId']}",
                                  json={"motivo": "Pagó"}, headers=auth(["OPERADOR"]))
    assert levantar.status_code == 200
    assert estado(cliente_http, sub).json()["estado"] == "ACTIVO"


def test_la_cache_no_dura_mas_que_un_bloqueo_que_vence_solo(cliente_http, sub, redis_falso):
    _, redis = redis_falso
    crear_perfil(cliente_http, sub)
    hasta = (ahora() + timedelta(seconds=20)).isoformat().replace("+00:00", "Z")
    assert bloquear(cliente_http, sub, hasta=hasta).status_code == 201
    assert estado(cliente_http, sub).json()["estado"] == "BLOQUEADO"
    assert 0 < redis.ttl(cache.clave_estado_cuenta(sub)) <= 20


def test_la_cache_no_saltea_la_regla_del_dueno(cliente_http, sub, redis_falso):
    crear_perfil(cliente_http, sub)
    assert estado(cliente_http, sub).status_code == 200  # queda en caché
    otro = cliente_http.get(f"/api/v1/clientes/{sub}/estado-cuenta", headers=auth(["CLIENTE"], str(uuid.uuid4())))
    assert otro.status_code == 403


def test_un_404_no_queda_en_cache(cliente_http, sub, redis_falso):
    _, redis = redis_falso
    assert estado(cliente_http, sub).status_code == 404
    assert redis.get(cache.clave_estado_cuenta(sub)) is None
    crear_perfil(cliente_http, sub)
    assert estado(cliente_http, sub).status_code == 200


def test_sin_redis_la_api_sigue_contra_mongodb(cliente_http, sub, redis_falso):
    servidor, _ = redis_falso
    servidor.connected = False  # Redis caído: cada operación lanza ConnectionError
    crear_perfil(cliente_http, sub)
    assert estado(cliente_http, sub).json()["estado"] == "ACTIVO"
    assert bloquear(cliente_http, sub).status_code == 201
    assert estado(cliente_http, sub).json()["estado"] == "BLOQUEADO"


def test_sin_redis_url_la_cache_esta_apagada(monkeypatch):
    monkeypatch.setattr(config, "REDIS_URL", "")
    monkeypatch.setattr(cache, "_cliente", None)
    assert cache.obtener("cualquiera") is None
    cache.guardar("cualquiera", {"a": 1}, 60)  # no hace nada ni falla
    cache.invalidar("cualquiera")
