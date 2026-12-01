import json
import os
import subprocess
import sys
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

import pytest
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import InMemoryMetricReader
from pymongo.errors import ConnectionFailure

import database
import telemetria
from conftest import auth, crear_perfil
from errores import ErrorDominio
from integraciones import m6


@pytest.fixture
def metricas(monkeypatch):
    lector = InMemoryMetricReader()
    proveedor = MeterProvider(metric_readers=[lector])
    meter = proveedor.get_meter("modulo-clientes")
    for contador, nombre in (
        (telemetria.bloqueos_creados, "m2_bloqueos_creados_total"),
        (telemetria.consultas_estado_cuenta, "m2_estado_cuenta_consultas_total"),
        (telemetria.calificaciones_registradas, "m2_calificaciones_registradas_total"),
    ):
        real = meter.create_counter(nombre)
        monkeypatch.setattr(contador, "add", real.add)
    yield lector
    proveedor.shutdown()


def valores(lector):
    datos = lector.get_metrics_data()
    if datos is None:
        return {}
    return {
        (metrica.name, punto.attributes["resultado"]): punto.value
        for recurso in datos.resource_metrics for scope in recurso.scope_metrics
        for metrica in scope.metrics for punto in metrica.data.data_points
    }


def test_tres_contadores_y_reintentos_reales(cliente_http, metricas, monkeypatch):
    sub, viaje = str(uuid.uuid4()), str(uuid.uuid4())
    assert crear_perfil(cliente_http, sub).status_code == 201
    base = f"/api/v1/clientes/{sub}"
    encabezados = auth(["OPERADOR"], **{"Idempotency-Key": "prueba-bloqueo"})
    # El reintento con la misma clave devuelve el bloqueo original: se cuenta una sola creación.
    for _ in range(2):
        assert cliente_http.post(f"{base}/bloqueos", json={"motivo": "Prueba"},
                                 headers=encabezados).status_code == 201
    assert cliente_http.get(f"{base}/estado-cuenta", headers=auth(["CLIENTE"], sub)).status_code == 200
    monkeypatch.setattr(m6, "obtener_viaje", lambda *args: {
        "clientId": sub, "driverId": str(uuid.uuid4()), "state": "COMPLETED",
    })
    # Cada intento con su propia Idempotency-Key: con la misma, el segundo devolvería el 201 original
    for clave, esperado in (("prueba-calificacion-1", 201), ("prueba-calificacion-2", 409)):
        encabezados = auth(["CLIENTE"], sub, **{"Idempotency-Key": clave})
        assert cliente_http.post(f"{base}/calificaciones", json={"viajeId": viaje, "puntaje": 5},
                                 headers=encabezados).status_code == esperado
    assert valores(metricas) == {
        ("m2_bloqueos_creados_total", "creado"): 1,
        ("m2_estado_cuenta_consultas_total", "exitosa"): 1,
        ("m2_calificaciones_registradas_total", "creada"): 1,
        ("m2_calificaciones_registradas_total", "rechazada"): 1,
    }


def test_rechazos_del_dominio(cliente_http, metricas, monkeypatch):
    sub = str(uuid.uuid4())
    base = f"/api/v1/clientes/{sub}"
    assert cliente_http.post(f"{base}/bloqueos", json={"motivo": "Prueba"},
                             headers=auth(["OPERADOR"], **{"Idempotency-Key": "prueba"})).status_code == 404
    assert crear_perfil(cliente_http, sub).status_code == 201
    assert cliente_http.get(f"{base}/estado-cuenta", headers=auth(["CLIENTE"])).status_code == 403
    monkeypatch.setattr(m6, "obtener_viaje", lambda *args: {"clientId": sub, "state": "IN_PROGRESS"})
    assert cliente_http.post(f"{base}/calificaciones", json={"viajeId": str(uuid.uuid4()), "puntaje": 5},
                             headers=auth(["CLIENTE"], sub, **{"Idempotency-Key": "prueba"})).status_code == 422
    assert valores(metricas) == {
        ("m2_bloqueos_creados_total", "rechazado"): 1,
        ("m2_estado_cuenta_consultas_total", "rechazada"): 1,
        ("m2_calificaciones_registradas_total", "rechazada"): 1,
    }


def test_autenticacion_y_validacion_no_son_rechazos_de_negocio(cliente_http, metricas):
    base = f"/api/v1/clientes/{uuid.uuid4()}"
    assert cliente_http.get(f"{base}/estado-cuenta").status_code == 401
    assert cliente_http.post(f"{base}/bloqueos", json={"motivo": "Prueba"},
                             headers=auth(["CLIENTE"], **{"Idempotency-Key": "prueba"})).status_code == 403
    assert cliente_http.post(f"{base}/bloqueos", json={},
                             headers=auth(["OPERADOR"], **{"Idempotency-Key": "prueba"})).status_code == 400
    assert valores(metricas) == {}


@pytest.mark.parametrize("recurso,roles,cuerpo", [
    ("bloqueos", ["OPERADOR"], {"motivo": "Prueba"}),
    ("estado-cuenta", ["CLIENTE"], None),
    ("calificaciones", ["CLIENTE"], {"viajeId": str(uuid.uuid4()), "puntaje": 5}),
])
def test_base_caida_no_cuenta_rechazos(cliente_http, metricas, monkeypatch, recurso, roles, cuerpo):
    sub = str(uuid.uuid4())
    def sin_base():
        raise ConnectionFailure("Prueba")
    monkeypatch.setattr(database, "coleccion_clientes", sin_base)
    respuesta = cliente_http.request("GET" if cuerpo is None else "POST",
                                    f"/api/v1/clientes/{sub}/{recurso}", json=cuerpo,
                                    headers=auth(roles, sub, **{"Idempotency-Key": "prueba"}))
    assert respuesta.status_code == 503
    assert valores(metricas) == {}


def test_m6_caido_no_cuenta_rechazos(cliente_http, metricas, monkeypatch):
    sub = str(uuid.uuid4())
    assert crear_perfil(cliente_http, sub).status_code == 201
    def sin_m6(*args):
        raise ErrorDominio(503, "/errores/dependencia-no-disponible", "M6 no responde")
    monkeypatch.setattr(m6, "obtener_viaje", sin_m6)
    assert cliente_http.post(f"/api/v1/clientes/{sub}/calificaciones",
                             json={"viajeId": str(uuid.uuid4()), "puntaje": 5},
                             headers=auth(["CLIENTE"], sub, **{"Idempotency-Key": "prueba"})).status_code == 503
    assert valores(metricas) == {}


def ejecutar(codigo, **variables):
    entorno = {k: v for k, v in os.environ.items() if not k.startswith("OTEL_")}
    entorno.update(variables)
    return subprocess.run([sys.executable, "-c", codigo], env=entorno,
                          cwd=Path(__file__).resolve().parent.parent, capture_output=True, text=True, timeout=30)


@pytest.mark.parametrize("endpoint", ["ftp://servidor", "texto", "https://u:secreto@host/otlp",
                                     "https://host:mal/otlp", "https://host/otlp?token=secreto"])
def test_endpoint_invalido_no_expone_su_valor(endpoint):
    resultado = ejecutar("import config", OTEL_EXPORTER_OTLP_ENDPOINT=endpoint)
    assert resultado.returncode != 0
    assert "OTEL_EXPORTER_OTLP_ENDPOINT" in resultado.stderr
    assert endpoint not in resultado.stderr


def test_sin_endpoint_no_inicia_exportadores():
    resultado = ejecutar("import telemetria; assert telemetria.inicializar_telemetria() is None",
                        OTEL_EXPORTER_OTLP_ENDPOINT="")
    assert resultado.returncode == 0, resultado.stderr


@pytest.mark.parametrize("encabezado", ["secreto-sin-nombre", "Authorization=%20Basic%20secreto-token",
                                        "Authorization=%09Basic%20secreto-token"])
def test_encabezados_invalidos_no_exponen_credenciales(encabezado):
    resultado = ejecutar("import telemetria; telemetria.inicializar_telemetria()",
                        OTEL_EXPORTER_OTLP_ENDPOINT="http://127.0.0.1:4318",
                        OTEL_EXPORTER_OTLP_HEADERS=encabezado)
    assert resultado.returncode != 0
    assert "OTEL_EXPORTER_OTLP_HEADERS" in resultado.stderr
    assert "secreto-sin-nombre" not in resultado.stderr
    assert "secreto-token" not in resultado.stderr


@pytest.mark.parametrize("estado_destino", [200, 503])
def test_exportacion_otlp_real_y_privacidad(estado_destino):
    from jwt.algorithms import RSAAlgorithm
    from opentelemetry.proto.collector.metrics.v1.metrics_service_pb2 import ExportMetricsServiceRequest
    from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import ExportTraceServiceRequest
    from conftest import _CLAVE_PUBLICA

    jwks = {"keys": [RSAAlgorithm.to_jwk(_CLAVE_PUBLICA, as_dict=True)]}
    recibidos = []
    class Receptor(BaseHTTPRequestHandler):
        def do_GET(self):
            datos = jwks if self.path == "/jwks" else {
                "clientId": "11111111-1111-4111-8111-111111111111",
                "driverId": "22222222-2222-4222-8222-222222222222", "state": "COMPLETED",
            }
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(datos).encode())

        def do_POST(self):
            recibidos.append((self.path, self.headers.get("Authorization"),
                              self.rfile.read(int(self.headers["Content-Length"]))))
            self.send_response(estado_destino)
            self.send_header("Content-Type", "application/x-protobuf")
            self.end_headers()

        def log_message(self, *args):
            pass

    servidor = ThreadingHTTPServer(("127.0.0.1", 0), Receptor)
    hilo = Thread(target=servidor.serve_forever, daemon=True)
    hilo.start()
    try:
        resultado = ejecutar('''
import sys
sys.path.insert(0, "tests")
from unittest.mock import patch
from fastapi.testclient import TestClient
from conftest import auth, crear_perfil
import database
import mongomock
import security
from conftest import _CLAVE_PUBLICA
from main import app
db = mongomock.MongoClient(tz_aware=True).test
sub = "11111111-1111-4111-8111-111111111111"
with patch.object(database, "coleccion_clientes", lambda: db.clientes), \
     patch.object(database, "coleccion_direcciones", lambda: db.direcciones), \
     patch.object(database, "coleccion_bloqueos", lambda: db.bloqueos), \
     patch.object(database, "coleccion_calificaciones", lambda: db.calificaciones), \
     patch.object(database, "coleccion_idempotencia", lambda: db.idempotencia), \
     patch.object(security, "obtener_clave", lambda token: (security._jwks_client.fetch_data(), _CLAVE_PUBLICA)[1]):
    with TestClient(app, raise_server_exceptions=False) as cliente:
        creado = crear_perfil(cliente, sub)
        assert creado.status_code == 201, creado.text
        assert cliente.get(f"/api/v1/clientes/{sub}/estado-cuenta?secreto-query=valor",
                           headers=auth(["CLIENTE"], sub)).status_code == 200
        assert cliente.post(f"/api/v1/clientes/{sub}/bloqueos", json={"motivo": "secreto-motivo"},
                            headers=auth(["OPERADOR"], **{"Idempotency-Key": "prueba"})).status_code == 201
        assert cliente.post(f"/api/v1/clientes/{sub}/calificaciones",
                            json={"viajeId": "33333333-3333-4333-8333-333333333333", "puntaje": 5},
                            headers=auth(["CLIENTE"], sub, **{"Idempotency-Key": "prueba"})).status_code == 201
        # URL desconocida y cuerpo inválido tampoco pueden filtrar datos a la telemetría.
        assert cliente.get("/desconocida/secreto-ruta").status_code == 404
        assert cliente.post(f"/api/v1/clientes/{sub}/bloqueos", json={"secreto-cuerpo": "valor"},
                            headers=auth(["OPERADOR"], **{"Idempotency-Key": "secreto-clave"})).status_code == 400
''', OTEL_EXPORTER_OTLP_ENDPOINT=f"http://127.0.0.1:{servidor.server_port}/otlp",
            OTEL_EXPORTER_OTLP_HEADERS="Authorization=Basic%20secreto-token",
            OTEL_SERVICE_NAME="m2-clientes-grupo-1", OTEL_METRIC_EXPORT_INTERVAL="100",
            OTEL_BSP_SCHEDULE_DELAY="100", OTEL_EXPORTER_OTLP_TIMEOUT="0.2",
            M6_URL=f"http://127.0.0.1:{servidor.server_port}",
            JWKS_URL=f"http://127.0.0.1:{servidor.server_port}/jwks")
    finally:
        servidor.shutdown()
        servidor.server_close()
        hilo.join(timeout=5)
    assert resultado.returncode == 0, resultado.stderr
    assert recibidos
    metricas, spans, scopes = [], [], set()
    for ruta, autorizacion, cuerpo in recibidos:
        assert autorizacion == "Basic secreto-token"
        if ruta == "/otlp/v1/metrics":
            mensaje = ExportMetricsServiceRequest.FromString(cuerpo)
            metricas.extend(m.name for r in mensaje.resource_metrics for s in r.scope_metrics for m in s.metrics)
        else:
            assert ruta == "/otlp/v1/traces"
            mensaje = ExportTraceServiceRequest.FromString(cuerpo)
            spans.extend(s for r in mensaje.resource_spans for scope in r.scope_spans for s in scope.spans)
            scopes.update(scope.scope.name for r in mensaje.resource_spans for scope in r.scope_spans)
        texto = str(mensaje)
        assert "m2-clientes-grupo-1" in texto
        for privado in ("11111111-1111-4111-8111-111111111111", "33333333-3333-4333-8333-333333333333",
                        "secreto-", "eyJ"):
            assert privado not in texto
    assert "m2_estado_cuenta_consultas_total" in metricas
    assert "m2_bloqueos_creados_total" in metricas
    assert "m2_calificaciones_registradas_total" in metricas
    assert "http.server.duration" in metricas or "http.server.request.duration" in metricas
    assert "process.memory.usage" in metricas
    assert "process.cpu.time" in metricas
    assert any(s.name == "/api/v1/clientes/{clienteId}/estado-cuenta" for s in spans)
    clientes = [s for s in spans if s.kind == 3]  # SpanKind.CLIENT de httpx (M6) y urllib (JWKS).
    assert {"opentelemetry.instrumentation.httpx", "opentelemetry.instrumentation.urllib"} <= scopes
    assert len(clientes) >= 2
    servidores = {s.span_id: s for s in spans if s.kind == 2}
    assert all(s.parent_span_id in servidores for s in clientes)
