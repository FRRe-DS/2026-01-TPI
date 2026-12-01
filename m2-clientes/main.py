# API de M2 Clientes: arma la aplicación.
# Sigue el contrato común acordado con el Grupo 17: contratos/m2_clientes/openapi.yml
# Los endpoints están en rutas/, un archivo por recurso del contrato.
#
# Cubierto: salud, perfil (etapa 1), direcciones y preferencias (etapa 2), estado de cuenta y bloqueos (etapa 3),
# calificaciones e historial con M6 (etapa 4) e idempotencia de los POST (etapa 5, idempotencia.py).
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

import config
from telemetria import inicializar_telemetria, instrumentar_app

detener_telemetria = inicializar_telemetria()

import database
import errores
from middleware import controles_generales
from rutas import (
    bloqueos,
    calificaciones,
    direcciones,
    estado_cuenta,
    historial,
    perfil,
    preferencias,
    salud,
)


@asynccontextmanager
async def ciclo_de_vida(app: FastAPI):
    try:
        database.asegurar_indices()
        yield
    finally:
        if detener_telemetria:
            detener_telemetria()


app = FastAPI(
    title="DS 2026 API - M2 Clientes (Grupo 1)",
    version="1.0.0",
    description="Implementación del Grupo 1 del contrato común de M2.",
    lifespan=ciclo_de_vida,
)

errores.registrar(app)
app.middleware("http")(controles_generales)
# CORS va último para que quede por fuera de todo y responda los preflight del navegador
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Request-Id", "Location", "Retry-After"],
)

for modulo in (
    salud,
    perfil,
    direcciones,
    preferencias,
    estado_cuenta,
    bloqueos,
    calificaciones,
    historial,
):
    app.include_router(modulo.router)

instrumentar_app(app)
