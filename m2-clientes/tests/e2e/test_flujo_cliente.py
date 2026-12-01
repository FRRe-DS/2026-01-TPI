# tests/e2e/test_flujo_cliente.py
#
# Tests E2E: levantan la API real con TestClient (sin mock de base, usando mongomock
# vía conftest), ejecutan flujos completos de punta a punta y verifican las respuestas
# contra el contrato OpenAPI.
#
# "E2E" aquí significa que se ejercita toda la pila: middleware, router, lógica de negocio,
# capa de base de datos y manejo de errores, igual que lo haría un cliente HTTP externo.
# Se usa TestClient (Starlette/FastAPI) en lugar de Playwright porque la aplicación es
# una API REST sin interfaz de navegador; para un frontend React el test E2E correcto
# sería Playwright, pero ese componente no tiene tests de UI en este repositorio.
#
# Si en el futuro el frontend expone una URL en el CI, se agregará un conftest.py con
# el fixture `page` de pytest-playwright y un test_frontend_e2e.py aquí.
import sys
import uuid
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from conftest import PERFIL, auth, crear_perfil, es_problema, token
from contrato import validar


# ------------------------------------------------------------------ Flujo 1: ciclo de vida completo de un perfil

class TestFlujoPerfilCompleto:
    """
    Escenario: un cliente se registra, consulta y actualiza su perfil.
    Verifica la secuencia POST → GET → PATCH → GET y que los datos persisten.
    """

    def test_registro_consulta_y_actualizacion(self, cliente_http):
        sub = str(uuid.uuid4())

        # 1. Crear perfil
        r_crear = crear_perfil(cliente_http, sub)
        assert r_crear.status_code == 201, r_crear.text
        perfil_creado = r_crear.json()
        validar("Cliente", perfil_creado)
        assert perfil_creado["clienteId"] == sub
        assert perfil_creado["estado"] == "ACTIVO"
        assert r_crear.headers["Location"] == f"/api/v1/clientes/{sub}"

        # 2. Consultar el mismo perfil
        r_get = cliente_http.get(f"/api/v1/clientes/{sub}", headers=auth(["CLIENTE"], sub))
        assert r_get.status_code == 200
        assert r_get.json() == perfil_creado  # POST y GET deben ser idénticos

        # 3. Actualizar solo el teléfono
        r_patch = cliente_http.patch(
            f"/api/v1/clientes/{sub}",
            json={"telefono": "+5493624999999"},
            headers=auth(["CLIENTE"], sub),
        )
        assert r_patch.status_code == 200
        actualizado = r_patch.json()
        validar("Cliente", actualizado)
        assert actualizado["telefono"] == "+5493624999999"
        assert actualizado["nombre"] == perfil_creado["nombre"]   # los demás campos se conservan
        assert actualizado["actualizadoEn"] >= perfil_creado["actualizadoEn"]

        # 4. Verificar que el GET refleja el PATCH
        r_get2 = cliente_http.get(f"/api/v1/clientes/{sub}", headers=auth(["CLIENTE"], sub))
        assert r_get2.json()["telefono"] == "+5493624999999"


# ------------------------------------------------------------------ Flujo 2: ciclo de vida de direcciones

class TestFlujoDirecciones:
    """
    Escenario: un cliente agrega una dirección, la consulta, la actualiza y la elimina.
    """

    def test_ciclo_completo_de_direccion(self, cliente_http):
        sub = str(uuid.uuid4())
        crear_perfil(cliente_http, sub)

        # Agregar dirección
        r_post = cliente_http.post(
            f"/api/v1/clientes/{sub}/direcciones",
            json={
                "tipo": "FAVORITA",
                "alias": "Casa",
                "texto": "Av. Mitre 100, Resistencia",
                "coordenadas": {"latitud": -27.45, "longitud": -58.98},
            },
            headers=auth(["CLIENTE"], sub, **{"Idempotency-Key": str(uuid.uuid4())}),
        )
        assert r_post.status_code == 201, r_post.text
        dir_id = r_post.json()["direccionId"]
        validar("Direccion", r_post.json())

        # Consultar la dirección
        r_get = cliente_http.get(
            f"/api/v1/clientes/{sub}/direcciones/{dir_id}",
            headers=auth(["CLIENTE"], sub),
        )
        assert r_get.status_code == 200
        assert r_get.json()["alias"] == "Casa"

        # Actualizar alias
        r_patch = cliente_http.patch(
            f"/api/v1/clientes/{sub}/direcciones/{dir_id}",
            json={"alias": "Nuevo alias"},
            headers=auth(["CLIENTE"], sub),
        )
        assert r_patch.status_code == 200
        assert r_patch.json()["alias"] == "Nuevo alias"

        # Eliminar
        r_delete = cliente_http.delete(
            f"/api/v1/clientes/{sub}/direcciones/{dir_id}",
            headers=auth(["CLIENTE"], sub),
        )
        assert r_delete.status_code == 204

        # Verificar que ya no existe
        r_get2 = cliente_http.get(
            f"/api/v1/clientes/{sub}/direcciones/{dir_id}",
            headers=auth(["CLIENTE"], sub),
        )
        es_problema(r_get2, 404)


# ------------------------------------------------------------------ Flujo 3: bloqueo y estado de cuenta

class TestFlujoBloqueoYEstadoCuenta:
    """
    Escenario: un operador bloquea a un cliente y luego lo desbloquea.
    Se verifica que el estado de cuenta cambia de ACTIVO → BLOQUEADO → ACTIVO.
    """

    def test_bloqueo_y_levantamiento(self, cliente_http):
        sub = str(uuid.uuid4())
        op_sub = str(uuid.uuid4())
        crear_perfil(cliente_http, sub)

        # Estado inicial: ACTIVO
        r_estado = cliente_http.get(
            f"/api/v1/clientes/{sub}/estado-cuenta",
            headers=auth(["CLIENTE"], sub),
        )
        assert r_estado.status_code == 200
        assert r_estado.json()["estado"] == "ACTIVO"
        assert r_estado.json()["bloqueosVigentes"] == []

        # Operador crea un bloqueo
        r_bloqueo = cliente_http.post(
            f"/api/v1/clientes/{sub}/bloqueos",
            json={"motivo": "Incumplimiento de términos"},
            headers=auth(["OPERADOR"], op_sub, **{"Idempotency-Key": str(uuid.uuid4())}),
        )
        assert r_bloqueo.status_code == 201, r_bloqueo.text
        bloqueo_id = r_bloqueo.json()["bloqueoId"]
        assert r_bloqueo.json()["vigente"] is True

        # Estado del cliente: ahora BLOQUEADO
        r_estado2 = cliente_http.get(
            f"/api/v1/clientes/{sub}/estado-cuenta",
            headers=auth(["CLIENTE"], sub),
        )
        assert r_estado2.json()["estado"] == "BLOQUEADO"
        assert len(r_estado2.json()["bloqueosVigentes"]) == 1

        # Operador levanta el bloqueo
        r_levantar = cliente_http.patch(
            f"/api/v1/clientes/{sub}/bloqueos/{bloqueo_id}",
            json={"motivo": "Situación regularizada"},
            headers=auth(["OPERADOR"], op_sub),
        )
        assert r_levantar.status_code == 200
        assert r_levantar.json()["vigente"] is False

        # Estado: vuelve a ACTIVO
        r_estado3 = cliente_http.get(
            f"/api/v1/clientes/{sub}/estado-cuenta",
            headers=auth(["CLIENTE"], sub),
        )
        assert r_estado3.json()["estado"] == "ACTIVO"
        assert r_estado3.json()["bloqueosVigentes"] == []


# ------------------------------------------------------------------ Flujo 4: preferencias

class TestFlujoPreferencias:
    """
    Escenario: un cliente configura sus preferencias y las actualiza.
    """

    def test_preferencias_por_defecto_y_actualizacion(self, cliente_http):
        sub = str(uuid.uuid4())
        crear_perfil(cliente_http, sub)

        # GET sin haber guardado → preferencias por defecto (listas vacías)
        r_get = cliente_http.get(
            f"/api/v1/clientes/{sub}/preferencias",
            headers=auth(["CLIENTE"], sub),
        )
        assert r_get.status_code == 200
        pref = r_get.json()
        assert pref["tiposVehiculo"] == []
        assert pref["canales"] == []

        # PUT con valores reales
        r_put = cliente_http.put(
            f"/api/v1/clientes/{sub}/preferencias",
            json={
                "tiposVehiculo": ["AUTO"],
                "canales": ["EMAIL", "PUSH"],
                "accesibilidad": [],
            },
            headers=auth(["CLIENTE"], sub),
        )
        assert r_put.status_code == 200
        assert "AUTO" in r_put.json()["tiposVehiculo"]

        # Verificar que el GET refleja el PUT
        r_get2 = cliente_http.get(
            f"/api/v1/clientes/{sub}/preferencias",
            headers=auth(["CLIENTE"], sub),
        )
        assert r_get2.json()["tiposVehiculo"] == ["AUTO"]


# ------------------------------------------------------------------ Flujo 5: salud y reglas transversales

class TestFlujoSaludYReglas:
    def test_health_sin_token(self, cliente_http):
        r = cliente_http.get("/health")
        assert r.status_code == 200
        validar("Salud", r.json())
        assert r.headers["X-Request-Id"]

    def test_x_request_id_se_propaga(self, cliente_http):
        rid = "test-e2e-rid-001"
        r = cliente_http.get("/health", headers={"X-Request-Id": rid})
        assert r.headers["X-Request-Id"] == rid

    def test_x_request_id_invalido_se_reemplaza_sin_error(self, cliente_http):
        r = cliente_http.get("/health", headers={"X-Request-Id": "no valido!"})
        assert r.status_code == 200
        assert r.headers["X-Request-Id"] != "no valido!"

    def test_ruta_inexistente_da_404_problem_json(self, cliente_http):
        es_problema(cliente_http.get("/no-existe"), 404)

    def test_metodo_no_permitido_da_405_con_allow(self, cliente_http):
        sub = str(uuid.uuid4())
        r = cliente_http.delete(f"/api/v1/clientes/{sub}", headers=auth(["CLIENTE"], sub))
        es_problema(r, 405)
        assert "PATCH" in r.headers.get("Allow", "") or "GET" in r.headers.get("Allow", "")

    def test_cuerpo_no_json_da_415(self, cliente_http):
        r = cliente_http.post(
            "/api/v1/clientes",
            content="nombre=Ana",
            headers=auth(["CLIENTE"], **{"Content-Type": "text/plain", "Idempotency-Key": "k"}),
        )
        es_problema(r, 415)

    def test_sin_token_da_401(self, cliente_http):
        r = cliente_http.get(f"/api/v1/clientes/{uuid.uuid4()}")
        es_problema(r, 401)
