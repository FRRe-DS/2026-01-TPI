# Preparación de los tests: base en memoria (mongomock) y tokens firmados con una clave de prueba,
# así los tests no necesitan MongoDB ni Keycloak corriendo.
import sys
import time
import uuid
from pathlib import Path

import jwt
import mongomock
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import database  # noqa: E402
import security  # noqa: E402
from main import app  # noqa: E402

def pytest_configure(config):
    # mongomock usa datetime.utcnow() para el índice TTL de idempotencia: el aviso es de la librería, no nuestro
    config.addinivalue_line("filterwarnings", "ignore:datetime.datetime.utcnow:DeprecationWarning:mongomock")


_CLAVE_PRIVADA = rsa.generate_private_key(public_exponent=65537, key_size=2048)
_CLAVE_PUBLICA = _CLAVE_PRIVADA.public_key()


@pytest.fixture(autouse=True)
def base_en_memoria(monkeypatch):
    mongo = mongomock.MongoClient(tz_aware=True)
    db = mongo["test"]
    monkeypatch.setattr(database, "coleccion_clientes", lambda: db["clientes"])
    monkeypatch.setattr(database, "coleccion_direcciones", lambda: db["direcciones"])
    monkeypatch.setattr(database, "coleccion_bloqueos", lambda: db["bloqueos"])
    monkeypatch.setattr(database, "coleccion_calificaciones", lambda: db["calificaciones"])
    monkeypatch.setattr(database, "coleccion_idempotencia", lambda: db["idempotencia"])
    monkeypatch.setattr(database, "base_disponible", lambda: True)
    monkeypatch.setattr(security, "obtener_clave", lambda token: _CLAVE_PUBLICA)
    # Los mismos índices que en producción: sin el único de calificaciones, el 409 no se podría probar.
    # (TestClient no corre el arranque de la app, que es donde se crean normalmente)
    database.asegurar_indices()
    return db


@pytest.fixture
def cliente_http():
    # raise_server_exceptions=False: un error inesperado se ve como lo vería el usuario (500)
    return TestClient(app, raise_server_exceptions=False)


def token(roles, sub=None, vence_en=300, scope=None, aud=None):
    """Token firmado con la clave de prueba. `scope` es el texto del claim (por ejemplo "clientes:read")."""
    payload = {
        "sub": sub or str(uuid.uuid4()),
        "realm_access": {"roles": list(roles)},
        "exp": int(time.time()) + vence_en,
    }
    if scope is not None:
        payload["scope"] = scope
    if aud is not None:
        payload["aud"] = aud
    return jwt.encode(payload, _CLAVE_PRIVADA, algorithm="RS256")


def auth(roles, sub=None, **extra):
    encabezados = {"Authorization": f"Bearer {token(roles, sub)}"}
    encabezados.update(extra)
    return encabezados


# ------------------------------------------------------------ Ayudas comunes a todos los tests

PERFIL = {"nombre": "Ana", "apellido": "Gómez", "telefono": "+5493624000000"}


def crear_perfil(cliente_http, sub, cuerpo=None):
    return cliente_http.post(
        "/api/v1/clientes",
        json=cuerpo if cuerpo is not None else PERFIL,
        headers=auth(["CLIENTE"], sub, **{"Idempotency-Key": str(uuid.uuid4())}),
    )


def es_problema(r, status, generico=True):
    """Verifica que sea un error problem+json del contrato, con X-Request-Id."""
    from contrato import validar

    assert r.status_code == status, r.text
    assert r.headers["content-type"].startswith("application/problem+json")
    cuerpo = r.json()
    validar("Problema", cuerpo)
    if generico:
        validar("ProblemaGenerico", cuerpo)
    assert r.headers.get("X-Request-Id")
    return cuerpo
