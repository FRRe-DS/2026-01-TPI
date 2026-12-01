# Idempotencia de los POST (etapa 5, RNF-09): con la misma Idempotency-Key y el mismo pedido se devuelve
# la respuesta original sin repetir el efecto; con la misma clave y otro pedido, 422.
import uuid
from datetime import timedelta

import pytest

import idempotencia
from conftest import PERFIL, auth, crear_perfil, es_problema
from integraciones import m6
from models import ClienteNuevo
from rutas.comunes import ahora

CASA = {"tipo": "FAVORITA", "alias": "Casa", "texto": "Av. Sarmiento 1234, Resistencia, Chaco",
        "coordenadas": {"latitud": -27.4512, "longitud": -58.9867}}


@pytest.fixture
def sub():
    return str(uuid.uuid4())


def con_clave(roles, sub, clave):
    return auth(roles, sub, **{"Idempotency-Key": clave})


# ------------------------------------------------------------------ Perfil


def test_reintento_del_perfil_devuelve_la_respuesta_original(cliente_http, sub):
    primera = cliente_http.post("/api/v1/clientes", json=PERFIL, headers=con_clave(["CLIENTE"], sub, "k1"))
    segunda = cliente_http.post("/api/v1/clientes", json=PERFIL, headers=con_clave(["CLIENTE"], sub, "k1"))

    assert primera.status_code == 201
    assert segunda.status_code == 201
    assert segunda.json() == primera.json()
    assert segunda.headers["Location"] == primera.headers["Location"]


def test_perfil_con_otra_clave_sigue_dando_409(cliente_http, sub):
    assert cliente_http.post("/api/v1/clientes", json=PERFIL, headers=con_clave(["CLIENTE"], sub, "k1")).status_code == 201
    r = cliente_http.post("/api/v1/clientes", json=PERFIL, headers=con_clave(["CLIENTE"], sub, "k2"))
    assert es_problema(r, 409, generico=False)["type"] == "/errores/cliente-existente"


def test_misma_clave_con_otro_cuerpo_da_422(cliente_http, sub):
    cliente_http.post("/api/v1/clientes", json=PERFIL, headers=con_clave(["CLIENTE"], sub, "k1"))
    otro = {**PERFIL, "nombre": "Otra"}
    r = cliente_http.post("/api/v1/clientes", json=otro, headers=con_clave(["CLIENTE"], sub, "k1"))
    assert es_problema(r, 422, generico=False)["type"] == "/errores/idempotency-key-reutilizada"


def test_la_misma_clave_de_dos_usuarios_no_choca(cliente_http):
    a, b = str(uuid.uuid4()), str(uuid.uuid4())
    ra = cliente_http.post("/api/v1/clientes", json=PERFIL, headers=con_clave(["CLIENTE"], a, "misma"))
    rb = cliente_http.post("/api/v1/clientes", json=PERFIL, headers=con_clave(["CLIENTE"], b, "misma"))
    assert ra.status_code == 201 and rb.status_code == 201
    assert ra.json()["clienteId"] == a
    assert rb.json()["clienteId"] == b


# ------------------------------------------------------------------ Direcciones


def test_reintento_de_direccion_no_crea_otra(cliente_http, sub):
    crear_perfil(cliente_http, sub)
    ruta = f"/api/v1/clientes/{sub}/direcciones"
    primera = cliente_http.post(ruta, json=CASA, headers=con_clave(["CLIENTE"], sub, "dir-1"))
    segunda = cliente_http.post(ruta, json=CASA, headers=con_clave(["CLIENTE"], sub, "dir-1"))

    assert primera.status_code == segunda.status_code == 201
    assert segunda.json() == primera.json()
    listado = cliente_http.get(ruta, headers=auth(["CLIENTE"], sub)).json()
    assert listado["totalElementos"] == 1


def test_el_mismo_cuerpo_con_otra_clave_crea_otra_direccion(cliente_http, sub):
    crear_perfil(cliente_http, sub)
    ruta = f"/api/v1/clientes/{sub}/direcciones"
    a = cliente_http.post(ruta, json=CASA, headers=con_clave(["CLIENTE"], sub, "dir-1"))
    b = cliente_http.post(ruta, json=CASA, headers=con_clave(["CLIENTE"], sub, "dir-2"))
    assert a.json()["direccionId"] != b.json()["direccionId"]


def test_un_error_no_se_guarda_y_el_reintento_vuelve_a_probar(cliente_http, sub):
    ruta = f"/api/v1/clientes/{sub}/direcciones"
    # Sin perfil: 404. Ese error no queda guardado con la clave...
    es_problema(cliente_http.post(ruta, json=CASA, headers=con_clave(["CLIENTE"], sub, "dir-1")), 404)
    # ...así que, después de crear el perfil, el mismo reintento funciona
    crear_perfil(cliente_http, sub)
    assert cliente_http.post(ruta, json=CASA, headers=con_clave(["CLIENTE"], sub, "dir-1")).status_code == 201


# ------------------------------------------------------------------ Bloqueos


def test_reintento_de_bloqueo_no_crea_otro(cliente_http, sub):
    crear_perfil(cliente_http, sub)
    operador = str(uuid.uuid4())
    ruta = f"/api/v1/clientes/{sub}/bloqueos"
    cuerpo = {"motivo": "Deuda pendiente"}
    primera = cliente_http.post(ruta, json=cuerpo, headers=con_clave(["OPERADOR"], operador, "bloq-1"))
    segunda = cliente_http.post(ruta, json=cuerpo, headers=con_clave(["OPERADOR"], operador, "bloq-1"))

    assert primera.status_code == segunda.status_code == 201
    assert segunda.json()["bloqueoId"] == primera.json()["bloqueoId"]
    listado = cliente_http.get(ruta, headers=auth(["OPERADOR"], operador)).json()
    assert listado["totalElementos"] == 1


def test_misma_clave_para_otro_cliente_da_422(cliente_http):
    a, b = str(uuid.uuid4()), str(uuid.uuid4())
    crear_perfil(cliente_http, a)
    crear_perfil(cliente_http, b)
    operador = str(uuid.uuid4())
    cuerpo = {"motivo": "Deuda pendiente"}
    ok = cliente_http.post(f"/api/v1/clientes/{a}/bloqueos", json=cuerpo, headers=con_clave(["OPERADOR"], operador, "k"))
    assert ok.status_code == 201
    r = cliente_http.post(f"/api/v1/clientes/{b}/bloqueos", json=cuerpo, headers=con_clave(["OPERADOR"], operador, "k"))
    es_problema(r, 422, generico=False)


# ------------------------------------------------------------------ Calificaciones


def test_reintento_de_calificacion_devuelve_la_original(cliente_http, sub, monkeypatch):
    crear_perfil(cliente_http, sub)
    viaje_id = str(uuid.uuid4())
    llamadas = []

    def obtener_viaje(id_viaje, autorizacion):
        llamadas.append(id_viaje)
        return {"id": id_viaje, "clientId": sub, "driverId": str(uuid.uuid4()), "state": "COMPLETED"}

    monkeypatch.setattr(m6, "obtener_viaje", obtener_viaje)
    ruta = f"/api/v1/clientes/{sub}/calificaciones"
    cuerpo = {"viajeId": viaje_id, "puntaje": 5}
    primera = cliente_http.post(ruta, json=cuerpo, headers=con_clave(["CLIENTE"], sub, "cal-1"))
    segunda = cliente_http.post(ruta, json=cuerpo, headers=con_clave(["CLIENTE"], sub, "cal-1"))

    assert primera.status_code == segunda.status_code == 201
    assert segunda.json() == primera.json()
    assert len(llamadas) == 1  # el reintento no vuelve a consultar a M6
    # Con otra clave, el índice único sigue frenando la segunda calificación
    otra = cliente_http.post(ruta, json=cuerpo, headers=con_clave(["CLIENTE"], sub, "cal-2"))
    assert es_problema(otra, 409, generico=False)["type"] == "/errores/calificacion-duplicada"


# ------------------------------------------------------------------ Pedidos simultáneos


def _reservar_a_mano(base_en_memoria, sub, operacion, clave, hace):
    """Deja una reserva EN_CURSO como la dejaría otro pedido que todavía se está procesando."""
    id_clave = idempotencia._id_de_la_clave(sub, operacion, clave)
    huella = idempotencia._huella_del_pedido("/api/v1/clientes", ClienteNuevo(**PERFIL))
    base_en_memoria["idempotencia"].insert_one(
        {"_id": id_clave, "huella": huella, "estado": idempotencia.EN_CURSO, "creadoEn": ahora() - hace})


def test_otro_pedido_igual_en_curso_da_503_con_retry_after(cliente_http, sub, base_en_memoria):
    _reservar_a_mano(base_en_memoria, sub, "crearCliente", "k1", hace=timedelta(seconds=1))
    r = cliente_http.post("/api/v1/clientes", json=PERFIL, headers=con_clave(["CLIENTE"], sub, "k1"))
    es_problema(r, 503)
    assert r.headers["Retry-After"] == "1"
    assert base_en_memoria["clientes"].count_documents({}) == 0


def test_una_reserva_colgada_se_retoma(cliente_http, sub, base_en_memoria):
    _reservar_a_mano(base_en_memoria, sub, "crearCliente", "k1", hace=timedelta(minutes=5))
    r = cliente_http.post("/api/v1/clientes", json=PERFIL, headers=con_clave(["CLIENTE"], sub, "k1"))
    assert r.status_code == 201
    # Y queda guardada: el siguiente reintento devuelve la misma respuesta
    otra = cliente_http.post("/api/v1/clientes", json=PERFIL, headers=con_clave(["CLIENTE"], sub, "k1"))
    assert otra.json() == r.json()


def test_los_codigos_usados_estan_en_el_contrato():
    from contrato import respuestas_declaradas

    for operacion in ("crearCliente", "crearDireccion", "crearBloqueo", "calificarConductor"):
        assert {201, 422, 503} <= respuestas_declaradas(operacion)
