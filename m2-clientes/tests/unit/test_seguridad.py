# tests/unit/test_seguridad.py
# Pruebas unitarias de security.py: extracción de roles/scopes del token,
# regla de dueño y verificación del token. Sin HTTP, sin base de datos.
import sys
import time
import uuid
from pathlib import Path

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import config
import security
from security import (
    CLIENTE,
    ESCRIBIR,
    LEER,
    OPERADOR,
    SERVICIO,
    Usuario,
    requiere_roles,
    usuario_actual,
    verificar_dueno,
)

_PRIVADA = rsa.generate_private_key(public_exponent=65537, key_size=2048)
_PUBLICA = _PRIVADA.public_key()


def _cred(token_str: str) -> HTTPAuthorizationCredentials:
    return HTTPAuthorizationCredentials(scheme="Bearer", credentials=token_str)


def _token(roles, sub=None, vence_en=300):
    payload = {
        "sub": sub or str(uuid.uuid4()),
        "realm_access": {"roles": list(roles)},
        "exp": int(time.time()) + vence_en,
    }
    return jwt.encode(payload, _PRIVADA, algorithm="RS256")


# ------------------------------------------------------------------ _roles_del_token

class TestRolesDelToken:
    def test_roles_en_realm_access(self):
        assert security._roles_del_token({"realm_access": {"roles": ["CLIENTE"]}}) == {"CLIENTE"}

    def test_roles_en_raiz(self):
        assert security._roles_del_token({"roles": ["SERVICIO"]}) == {"SERVICIO"}

    def test_roles_en_ambos_lugares_se_unen(self):
        payload = {"realm_access": {"roles": ["CLIENTE"]}, "roles": ["OPERADOR"]}
        assert security._roles_del_token(payload) == {"CLIENTE", "OPERADOR"}

    @pytest.mark.parametrize("payload", [
        {},
        {"realm_access": {}},
        {"realm_access": {"roles": None}},
        {"roles": None},
    ])
    def test_sin_roles_devuelve_vacio(self, payload):
        assert security._roles_del_token(payload) == set()


# ------------------------------------------------------------------ _scopes_del_token

class TestScopesDelToken:
    @pytest.mark.parametrize("payload,esperado", [
        ({"scope": "openid clientes:read"}, {"openid", "clientes:read"}),
        ({"scope": "clientes:read  clientes.estado:read"}, {"clientes:read", "clientes.estado:read"}),
        ({"scope": ""}, set()),
        ({}, set()),
        ({"scope": None}, set()),
        ({"scope": ["clientes:read"]}, set()),  # lista no es estándar
    ])
    def test_extrae_scopes(self, payload, esperado):
        assert security._scopes_del_token(payload) == esperado


# ------------------------------------------------------------------ usuario_actual

class TestUsuarioActual:
    def test_token_valido_devuelve_usuario(self, monkeypatch):
        monkeypatch.setattr(security, "obtener_clave", lambda _: _PUBLICA)
        sub = str(uuid.uuid4())
        u = usuario_actual(_cred(_token(["CLIENTE"], sub)))
        assert u.sub == sub
        assert "CLIENTE" in u.roles

    def test_sin_credenciales_da_401(self):
        with pytest.raises(HTTPException) as exc_info:
            usuario_actual(None)
        assert exc_info.value.status_code == 401

    def test_token_expirado_da_401(self, monkeypatch):
        monkeypatch.setattr(security, "obtener_clave", lambda _: _PUBLICA)
        t = _token(["CLIENTE"], vence_en=-10)
        with pytest.raises(HTTPException) as exc_info:
            usuario_actual(_cred(t))
        assert exc_info.value.status_code == 401

    def test_token_firmado_con_otra_clave_da_401(self, monkeypatch):
        otra = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        monkeypatch.setattr(security, "obtener_clave", lambda _: _PUBLICA)
        t = jwt.encode({"sub": "x", "exp": int(time.time()) + 300}, otra, algorithm="RS256")
        with pytest.raises(HTTPException) as exc_info:
            usuario_actual(_cred(t))
        assert exc_info.value.status_code == 401

    def test_token_sin_sub_da_401(self, monkeypatch):
        monkeypatch.setattr(security, "obtener_clave", lambda _: _PUBLICA)
        t = jwt.encode({"exp": int(time.time()) + 300}, _PRIVADA, algorithm="RS256")
        with pytest.raises(HTTPException) as exc_info:
            usuario_actual(_cred(t))
        assert exc_info.value.status_code == 401

    def test_token_hs256_rechazado(self, monkeypatch):
        """Solo se acepta RS256 (issue #9)."""
        monkeypatch.setattr(security, "obtener_clave", lambda _: _PUBLICA)
        t = jwt.encode({"sub": "x", "exp": int(time.time()) + 300}, "secreto", algorithm="HS256")
        with pytest.raises(HTTPException) as exc_info:
            usuario_actual(_cred(t))
        assert exc_info.value.status_code == 401


# ------------------------------------------------------------------ requiere_roles y verificar_dueno

class TestRequiereRoles:
    def test_filtra_solo_roles_admitidos(self):
        verificar = requiere_roles(CLIENTE, OPERADOR, scope=LEER)
        u = verificar(Usuario(sub="a", roles={CLIENTE, SERVICIO}))
        assert u.roles == {CLIENTE}

    def test_sin_rol_admitido_da_403(self):
        with pytest.raises(HTTPException) as exc_info:
            requiere_roles(OPERADOR, scope=LEER)(Usuario(sub="a", roles={CLIENTE}))
        assert exc_info.value.status_code == 403

    def test_cliente_dueno_pasa(self):
        verificar_dueno(Usuario(sub="abc", roles={CLIENTE}), "abc")

    def test_cliente_no_dueno_da_403(self):
        with pytest.raises(HTTPException) as exc_info:
            verificar_dueno(Usuario(sub="abc", roles={CLIENTE}), "otro")
        assert exc_info.value.status_code == 403

    def test_operador_puede_ver_cualquier_cliente(self):
        u = requiere_roles(CLIENTE, OPERADOR, scope=LEER)(
            Usuario(sub="abc", roles={CLIENTE, OPERADOR})
        )
        verificar_dueno(u, "cualquier-id")  # no lanza

    def test_operador_no_salta_regla_en_operacion_solo_cliente(self):
        u = requiere_roles(CLIENTE, scope=ESCRIBIR)(
            Usuario(sub="abc", roles={CLIENTE, OPERADOR})
        )
        with pytest.raises(HTTPException) as exc_info:
            verificar_dueno(u, "otro")
        assert exc_info.value.status_code == 403

    def test_scope_exigido_y_presente_pasa(self, monkeypatch):
        monkeypatch.setattr(config, "EXIGIR_SCOPES", True)
        verificar = requiere_roles(CLIENTE, scope=LEER)
        u = verificar(Usuario(sub="a", roles={CLIENTE}, scopes={LEER}))
        assert u.sub == "a"

    def test_scope_exigido_y_ausente_da_403(self, monkeypatch):
        monkeypatch.setattr(config, "EXIGIR_SCOPES", True)
        with pytest.raises(HTTPException) as exc_info:
            requiere_roles(CLIENTE, scope=LEER)(
                Usuario(sub="a", roles={CLIENTE}, scopes={ESCRIBIR})
            )
        assert exc_info.value.status_code == 403
