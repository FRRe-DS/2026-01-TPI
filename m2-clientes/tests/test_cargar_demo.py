# Script de datos de demo (T08): carga lo que la API después lee y no duplica si se corre dos veces.
import importlib.util
import os
import uuid

import pytest

from conftest import auth

_RUTA = os.path.join(os.path.dirname(os.path.dirname(__file__)), "scripts", "cargar_demo.py")
_spec = importlib.util.spec_from_file_location("cargar_demo", _RUTA)
cargar_demo = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cargar_demo)


@pytest.fixture
def sub():
    return str(uuid.uuid4())


def test_carga_datos_que_la_api_lee(cliente_http, sub):
    assert cargar_demo.cargar(sub) == {"perfil": 1, "direcciones": 4, "preferencias": 1, "bloqueos": 1}

    perfil = cliente_http.get(f"/api/v1/clientes/{sub}", headers=auth(["CLIENTE"], sub))
    assert perfil.status_code == 200
    assert perfil.json()["estado"] == "ACTIVO"  # el bloqueo de demo está levantado

    direcciones = cliente_http.get(f"/api/v1/clientes/{sub}/direcciones", headers=auth(["CLIENTE"], sub)).json()
    assert direcciones["totalElementos"] == 4
    assert {d["alias"] for d in direcciones["items"] if d.get("alias")} == {"Casa", "Facultad", "Trabajo"}

    preferencias = cliente_http.get(f"/api/v1/clientes/{sub}/preferencias", headers=auth(["CLIENTE"], sub)).json()
    assert preferencias["tiposVehiculo"] == ["AUTO", "MOTO"]

    bloqueos = cliente_http.get(f"/api/v1/clientes/{sub}/bloqueos", headers=auth(["OPERADOR"])).json()
    assert bloqueos["totalElementos"] == 1
    assert bloqueos["items"][0]["vigente"] is False
    assert bloqueos["items"][0]["motivoLevantamiento"]


def test_correrlo_dos_veces_no_duplica(base_en_memoria, sub):
    cargar_demo.cargar(sub)
    assert cargar_demo.cargar(sub) == {"perfil": 0, "direcciones": 0, "preferencias": 0, "bloqueos": 0}
    assert base_en_memoria["direcciones"].count_documents({"clienteId": sub}) == 4
    assert base_en_memoria["bloqueos"].count_documents({"clienteId": sub}) == 1


def test_no_pisa_un_perfil_ni_preferencias_existentes(base_en_memoria, sub):
    base_en_memoria["clientes"].insert_one({"_id": sub, "nombre": "Real", "apellido": "Cliente",
                                            "telefono": "+5493620000000", "preferencias": {"tiposVehiculo": []}})
    agregado = cargar_demo.cargar(sub)
    assert agregado["perfil"] == 0 and agregado["preferencias"] == 0
    guardado = base_en_memoria["clientes"].find_one({"_id": sub})
    assert guardado["nombre"] == "Real"
    assert guardado["preferencias"] == {"tiposVehiculo": []}


def test_clienteid_invalido(capsys, base_en_memoria):
    assert cargar_demo.main(["no-es-un-uuid"]) == 2
    assert cargar_demo.main([]) == 2
