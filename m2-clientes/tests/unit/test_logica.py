# tests/unit/test_logica.py
# Pruebas unitarias de las funciones de lógica de negocio puras:
# vigencia de bloqueos, paginación, fechas y X-Request-Id.
# Sin HTTP, sin base de datos real (usa mongomock cuando necesita una colección).
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import mongomock
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from middleware import _FORMATO_REQUEST_ID
from rutas.bloqueos import (
    a_milisegundos_utc,
    esta_vigente,
    filtro_no_vigentes,
    filtro_vigentes,
)
from rutas.comunes import ahora, paginar

AHORA = datetime(2026, 11, 26, 20, 0, tzinfo=timezone.utc)


# ------------------------------------------------------------------ esta_vigente

class TestEstaVigente:
    def test_sin_hasta_ni_levantado_es_vigente(self):
        assert esta_vigente({}, AHORA) is True

    def test_hasta_en_el_futuro_es_vigente(self):
        assert esta_vigente({"hasta": AHORA + timedelta(minutes=1)}, AHORA) is True

    def test_hasta_igual_al_momento_no_es_vigente(self):
        assert esta_vigente({"hasta": AHORA}, AHORA) is False

    def test_hasta_en_el_pasado_no_es_vigente(self):
        assert esta_vigente({"hasta": AHORA - timedelta(days=1)}, AHORA) is False

    def test_levantado_no_es_vigente(self):
        assert esta_vigente({"levantadoEn": AHORA - timedelta(hours=1)}, AHORA) is False

    def test_levantado_antes_de_su_fin_no_es_vigente(self):
        assert esta_vigente(
            {"hasta": AHORA + timedelta(days=1), "levantadoEn": AHORA}, AHORA
        ) is False


# ------------------------------------------------------------------ filtros de MongoDB vs esta_vigente

CASOS = [
    ({}, True),
    ({"hasta": AHORA + timedelta(minutes=1)}, True),
    ({"hasta": AHORA}, False),
    ({"hasta": AHORA - timedelta(days=1)}, False),
    ({"levantadoEn": AHORA - timedelta(hours=1)}, False),
    ({"hasta": AHORA + timedelta(days=1), "levantadoEn": AHORA}, False),
]


def test_filtros_mongo_coinciden_con_esta_vigente():
    """Los filtros de MongoDB y la función Python deben dar siempre el mismo resultado."""
    col = mongomock.MongoClient(tz_aware=True)["u"]["bloqueos"]
    col.insert_many([{"_id": i, **campos} for i, (campos, _) in enumerate(CASOS)])
    esperados_vigentes = {i for i, (_, vigente) in enumerate(CASOS) if vigente}
    assert {d["_id"] for d in col.find(filtro_vigentes(AHORA))} == esperados_vigentes
    esperados_no_vigentes = set(range(len(CASOS))) - esperados_vigentes
    assert {d["_id"] for d in col.find(filtro_no_vigentes(AHORA))} == esperados_no_vigentes


# ------------------------------------------------------------------ a_milisegundos_utc

class TestAMilisegundosUtc:
    def test_convierte_a_utc_y_recorta_microsegundos(self):
        argentina = timezone(timedelta(hours=-3))
        fecha = a_milisegundos_utc(datetime(2026, 11, 26, 17, 0, 0, 999999, tzinfo=argentina))
        assert fecha.tzinfo == timezone.utc
        assert fecha == datetime(2026, 11, 26, 20, 0, 0, 999000, tzinfo=timezone.utc)

    def test_ya_en_utc_no_cambia_horas(self):
        fecha = datetime(2026, 6, 1, 12, 30, 0, 500000, tzinfo=timezone.utc)
        resultado = a_milisegundos_utc(fecha)
        assert resultado.hour == 12
        assert resultado.microsecond == 500000  # 500ms exactos → se conservan


# ------------------------------------------------------------------ ahora()

class TestAhora:
    def test_devuelve_utc(self):
        assert ahora().tzinfo == timezone.utc

    def test_microsegundos_multiplo_de_1000(self):
        # MongoDB guarda milisegundos; los microsegundos sobrantes causarían diferencias POST↔GET
        assert ahora().microsecond % 1000 == 0


# ------------------------------------------------------------------ paginar

class TestPaginar:
    @pytest.fixture
    def col(self):
        c = mongomock.MongoClient()["u"]["items"]
        c.insert_many([{"_id": i, "v": i} for i in range(5)])
        return c

    @pytest.mark.parametrize("page,size,esperados,total_paginas", [
        (0, 2, [0, 1], 3),
        (1, 2, [2, 3], 3),
        (2, 2, [4],   3),
        (3, 2, [],    3),     # más allá del final → lista vacía, no error
        (0, 100, [0, 1, 2, 3, 4], 1),
    ])
    def test_paginas(self, col, page, size, esperados, total_paginas):
        docs, datos = paginar(col, {}, [("v", 1)], page, size)
        assert [d["v"] for d in docs] == esperados
        assert datos["totalPaginas"] == total_paginas
        assert datos["totalElementos"] == 5
        assert datos["page"] == page
        assert datos["size"] == size

    def test_coleccion_vacia(self):
        col = mongomock.MongoClient()["u"]["vacia"]
        docs, datos = paginar(col, {}, [("v", 1)], 0, 20)
        assert docs == []
        assert datos["totalElementos"] == 0
        assert datos["totalPaginas"] == 0


# ------------------------------------------------------------------ X-Request-Id

class TestXRequestId:
    @pytest.mark.parametrize("valor", ["abc-123", "a.b_c-D", "x" * 128])
    def test_formatos_validos(self, valor):
        assert _FORMATO_REQUEST_ID.match(valor)

    @pytest.mark.parametrize("valor", ["", "x" * 129, "con espacio", "ñandú", "a/b", "a!b"])
    def test_formatos_invalidos(self, valor):
        assert not _FORMATO_REQUEST_ID.match(valor)
