# E2E de sistema: pega por HTTP a la API desplegada en contenedores (docker-compose.test.yml),
# con MongoDB real y validación real del token contra un JWKS. A diferencia de test_flujo_cliente.py
# (que corre la app en el mismo proceso con mongomock), acá no se parchea nada: se prueba la imagen
# tal como se publica.
#
# Se saltea si no está definida E2E_BASE_URL, así `python -m pytest` sigue andando sin Docker.
# Ver los comandos en docker-compose.test.yml.
import os
import sys
import time
import uuid
from pathlib import Path

import httpx
import jwt
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from contrato import validar  # noqa: E402

BASE_URL = os.getenv("E2E_BASE_URL", "").rstrip("/")
CLAVE = Path(__file__).resolve().parent / ".claves" / "privada.pem"
KID = "m2-e2e"  # el mismo de preparar_claves.py

pytestmark = pytest.mark.skipif(not BASE_URL, reason="E2E de sistema: definí E2E_BASE_URL (ver docker-compose.test.yml)")


# ------------------------------------------------------------ Ayudas

def _token(roles, sub, clave_pem=None):
    payload = {
        "sub": sub,
        "realm_access": {"roles": list(roles)},
        "scope": "openid clientes:read clientes:write clientes.estado:read",
        "exp": int(time.time()) + 300,
    }
    return jwt.encode(payload, clave_pem or CLAVE.read_bytes(), algorithm="RS256", headers={"kid": KID})


def _auth(roles, sub, idempotente=False):
    h = {"Authorization": f"Bearer {_token(roles, sub)}", "X-Request-Id": f"e2e-{uuid.uuid4().hex[:12]}"}
    if idempotente:
        h["Idempotency-Key"] = str(uuid.uuid4())
    return h


def _problema(r, status, tipo=None):
    assert r.status_code == status, r.text
    assert r.headers["content-type"].startswith("application/problem+json")
    validar("Problema", r.json())
    if tipo:
        assert r.json()["type"] == tipo
    return r.json()


@pytest.fixture(scope="module")
def api():
    with httpx.Client(base_url=BASE_URL, timeout=10) as c:
        yield c


# ------------------------------------------------------------ Flujo crítico

def test_health_con_base_real(api):
    """La API responde y llega a su MongoDB (no hay mock: un 503 acá es un problema de despliegue)."""
    r = api.get("/health")
    assert r.status_code == 200, r.text
    validar("Salud", r.json())


def test_flujo_cliente_completo(api):
    """
    Flujo de negocio de M2 de punta a punta, como lo recorrerían el front y el operador:
    registro → consulta → edición → dirección frecuente → bloqueo por operador
    → estado de cuenta BLOQUEADO (lo que consultan M5/M9 antes de aceptar un viaje)
    → levantamiento → ACTIVO otra vez.
    """
    sub = str(uuid.uuid4())
    operador = str(uuid.uuid4())
    perfil = {"nombre": "Ana", "apellido": "Gómez", "telefono": "+5493624000000"}

    # 1. Registro
    r = api.post("/api/v1/clientes", json=perfil, headers=_auth(["CLIENTE"], sub, idempotente=True))
    assert r.status_code == 201, r.text
    creado = r.json()
    validar("Cliente", creado)
    assert creado["clienteId"] == sub and creado["estado"] == "ACTIVO"
    assert r.headers["Location"] == f"/api/v1/clientes/{sub}"

    # 2. Un segundo registro lo frena el _id único de MongoDB real (no un if en memoria)
    r = api.post("/api/v1/clientes", json=perfil, headers=_auth(["CLIENTE"], sub, idempotente=True))
    _problema(r, 409, "/errores/cliente-existente")

    # 3. Consulta: lo persistido es lo que se devolvió al crear
    r = api.get(f"/api/v1/clientes/{sub}", headers=_auth(["CLIENTE"], sub))
    assert r.status_code == 200 and r.json() == creado

    # 4. Edición parcial
    r = api.patch(f"/api/v1/clientes/{sub}", json={"telefono": "+5493624999999"}, headers=_auth(["CLIENTE"], sub))
    assert r.status_code == 200, r.text
    validar("Cliente", r.json())
    assert r.json()["telefono"] == "+5493624999999" and r.json()["nombre"] == "Ana"

    # 5. Dirección frecuente y su listado paginado
    direccion = {
        "tipo": "FAVORITA",
        "alias": "Casa",
        "texto": "Av. Sarmiento 1200, Resistencia",
        "coordenadas": {"latitud": -27.4606, "longitud": -58.9839},
    }
    r = api.post(f"/api/v1/clientes/{sub}/direcciones", json=direccion,
                 headers=_auth(["CLIENTE"], sub, idempotente=True))
    assert r.status_code == 201, r.text
    validar("Direccion", r.json())
    r = api.get(f"/api/v1/clientes/{sub}/direcciones", headers=_auth(["CLIENTE"], sub))
    assert r.status_code == 200
    validar("PaginaDirecciones", r.json())
    assert [d["alias"] for d in r.json()["items"]] == ["Casa"]

    # 6. El operador bloquea al cliente
    r = api.post(f"/api/v1/clientes/{sub}/bloqueos", json={"motivo": "Prueba E2E"},
                 headers=_auth(["OPERADOR"], operador, idempotente=True))
    assert r.status_code == 201, r.text
    validar("Bloqueo", r.json())
    bloqueo_id = r.json()["bloqueoId"]

    # 7. El estado de cuenta (y el perfil) reflejan el bloqueo
    r = api.get(f"/api/v1/clientes/{sub}/estado-cuenta", headers=_auth(["CLIENTE"], sub))
    assert r.status_code == 200
    validar("EstadoCuenta", r.json())
    assert r.json()["estado"] == "BLOQUEADO" and len(r.json()["bloqueosVigentes"]) == 1
    assert api.get(f"/api/v1/clientes/{sub}", headers=_auth(["CLIENTE"], sub)).json()["estado"] == "BLOQUEADO"

    # 8. Se levanta; levantarlo de nuevo es 409 (solo se levanta lo vigente)
    r = api.patch(f"/api/v1/clientes/{sub}/bloqueos/{bloqueo_id}", json={"motivo": "Regularizado"},
                  headers=_auth(["OPERADOR"], operador))
    assert r.status_code == 200, r.text
    assert r.json()["vigente"] is False
    r = api.patch(f"/api/v1/clientes/{sub}/bloqueos/{bloqueo_id}", json={"motivo": "Otra vez"},
                  headers=_auth(["OPERADOR"], operador))
    _problema(r, 409)

    # 9. Vuelve a ACTIVO
    r = api.get(f"/api/v1/clientes/{sub}/estado-cuenta", headers=_auth(["CLIENTE"], sub))
    assert r.json()["estado"] == "ACTIVO" and r.json()["bloqueosVigentes"] == []


# ------------------------------------------------------------ Seguridad con el JWKS real

def test_token_firmado_con_otra_clave_da_401(api):
    """La API valida la firma contra el JWKS publicado por M1, no acepta cualquier RS256."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa

    ajena = rsa.generate_private_key(public_exponent=65537, key_size=2048).private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    )
    sub = str(uuid.uuid4())
    r = api.get(f"/api/v1/clientes/{sub}", headers={"Authorization": f"Bearer {_token(['CLIENTE'], sub, ajena)}"})
    _problema(r, 401)


def test_cliente_no_puede_ver_perfil_ajeno(api):
    dueno, intruso = str(uuid.uuid4()), str(uuid.uuid4())
    api.post("/api/v1/clientes", json={"nombre": "Luis", "apellido": "Paz", "telefono": "+5493624111111"},
             headers=_auth(["CLIENTE"], dueno, idempotente=True))
    r = api.get(f"/api/v1/clientes/{dueno}", headers=_auth(["CLIENTE"], intruso))
    _problema(r, 403)


def test_x_request_id_viaja_de_punta_a_punta(api):
    """Clave para la observabilidad: el id que manda el cliente vuelve igual (correlación de trazas/logs)."""
    r = api.get("/health", headers={"X-Request-Id": "e2e-correlacion-001"})
    assert r.headers["X-Request-Id"] == "e2e-correlacion-001"
