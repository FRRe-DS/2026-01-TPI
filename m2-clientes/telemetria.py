# OTLP/HTTP directo a Grafana Cloud; sin endpoint, la API de métricas queda en modo no-op.
import json
import logging
import re
from functools import wraps
from urllib.parse import unquote
from uuid import uuid4

from opentelemetry import metrics, trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.trace import ReadableSpan
from opentelemetry.trace import Status
from starlette.exceptions import HTTPException

import config
from errores import ErrorDominio

log = logging.getLogger("uvicorn.error")
meter = metrics.get_meter("modulo-clientes")
bloqueos_creados = meter.create_counter("m2_bloqueos_creados_total")
consultas_estado_cuenta = meter.create_counter("m2_estado_cuenta_consultas_total")
calificaciones_registradas = meter.create_counter("m2_calificaciones_registradas_total")

# Lista permitida: ni URLs con UUID/query, ni cuerpos, tokens, sentencias o excepciones (RNF-19).
ATRIBUTOS_TECNICOS = {
    "http.method", "http.request.method", "http.route", "http.status_code", "http.response.status_code",
    "db.system", "db.system.name", "db.operation", "db.operation.name", "resultado", "type",
}


class ExportadorTrazas(OTLPSpanExporter):
    def export(self, spans):
        limpios = []
        for span in spans:
            atributos = {k: v for k, v in span.attributes.items() if k in ATRIBUTOS_TECNICOS}
            nombre = (atributos.get("http.route") or atributos.get("db.operation.name")
                      or atributos.get("db.operation") or atributos.get("http.request.method")
                      or atributos.get("http.method") or span.kind.name)
            limpios.append(ReadableSpan(
                name=nombre, context=span.context, parent=span.parent, resource=span.resource,
                attributes=atributos, kind=span.kind, status=Status(span.status.status_code),
                start_time=span.start_time, end_time=span.end_time,
                instrumentation_scope=span.instrumentation_scope,
            ))
        return super().export(limpios)


def medir_operacion(contador, exito, rechazo):
    """Envuelve solo el endpoint: autenticación y validación de FastAPI quedan fuera del negocio."""
    def decorar(operacion):
        @wraps(operacion)
        def medida(*args, **kwargs):
            try:
                respuesta = operacion(*args, **kwargs)
            except (ErrorDominio, HTTPException) as exc:
                estado = exc.status if isinstance(exc, ErrorDominio) else exc.status_code
                if 400 <= estado < 500:
                    contador.add(1, {"resultado": rechazo})
                raise
            # Un reintento con la misma Idempotency-Key devuelve la respuesta guardada: no es una creación nueva
            if not getattr(respuesta, "es_repeticion", False):
                contador.add(1, {"resultado": exito})
            return respuesta
        return medida
    return decorar


def inicializar_telemetria():
    if not config.OTEL_EXPORTER_OTLP_ENDPOINT:
        return None

    from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
    from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
    from opentelemetry.instrumentation.pymongo import PymongoInstrumentor
    from opentelemetry.instrumentation.system_metrics import SystemMetricsInstrumentor
    from opentelemetry.instrumentation.urllib import URLLibInstrumentor
    from opentelemetry.sdk.metrics import MeterProvider
    from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
    from opentelemetry.sdk.metrics.view import View
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor
    # El parser del SDK registra el valor de los encabezados inválidos; evitamos revelar credenciales.
    try:
        encabezados = {
            unquote(k.strip()): unquote(v.strip())
            for k, v in (parte.split("=", 1) for parte in config.OTEL_EXPORTER_OTLP_HEADERS.split(",") if parte.strip())
        }
        if any(not re.fullmatch(r"[!#$%&'*+.^_`|~0-9A-Za-z-]+", k)
               or not v.isascii() or "\r" in v or "\n" in v or (v and v[0] in " \t")
               for k, v in encabezados.items()):
            raise ValueError
    except ValueError:
        raise ValueError("OTEL_EXPORTER_OTLP_HEADERS debe contener encabezados nombre=valor válidos") from None
    recurso = Resource({"service.name": config.OTEL_SERVICE_NAME, "service.instance.id": str(uuid4())})
    destino = config.OTEL_EXPORTER_OTLP_ENDPOINT.rstrip("/")
    trazas = TracerProvider(resource=recurso)
    trazas.add_span_processor(BatchSpanProcessor(ExportadorTrazas(
        endpoint=f"{destino}/v1/traces", headers=encabezados,
    )))
    metricas = MeterProvider(
        resource=recurso,
        metric_readers=[PeriodicExportingMetricReader(OTLPMetricExporter(
            endpoint=f"{destino}/v1/metrics", headers=encabezados,
        ))],
        views=[View(instrument_name="*", attribute_keys=ATRIBUTOS_TECNICOS)],
    )
    trace.set_tracer_provider(trazas)
    metrics.set_meter_provider(metricas)
    # Antes de importar database: PyMongo registra el listener cuando construye MongoClient.
    PymongoInstrumentor().instrument(tracer_provider=trazas, capture_statement=False)
    HTTPXClientInstrumentor().instrument(tracer_provider=trazas, meter_provider=metricas)
    URLLibInstrumentor().instrument(tracer_provider=trazas, meter_provider=metricas)
    SystemMetricsInstrumentor(config={
        "process.memory.usage": None, "process.cpu.time": ["user", "system"],
    }).instrument(meter_provider=metricas)
    log.info(json.dumps({"evento": "telemetria_activa", "servicio": config.OTEL_SERVICE_NAME}))

    def detener():
        try:
            metricas.shutdown()
        finally:
            trazas.shutdown()
        log.info(json.dumps({"evento": "telemetria_detenida"}))

    return detener


def instrumentar_app(app):
    if config.OTEL_EXPORTER_OTLP_ENDPOINT:
        from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

        FastAPIInstrumentor.instrument_app(
            app, exclude_spans=["receive", "send"],
            http_capture_headers_server_request=[], http_capture_headers_server_response=[],
        )
